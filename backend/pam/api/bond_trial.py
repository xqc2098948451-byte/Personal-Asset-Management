"""Owner-only temporary calculations over immutable accepted quote inputs."""
from contextlib import nullcontext
from datetime import date
from decimal import Decimal, DecimalException
from types import SimpleNamespace
from pam.calculation.bonds.admission import trial_admission
from pam.calculation.bonds.budget import calculation_budget,check_budget
from django.db.models import OuterRef,Exists

from pam.core.transactions import read_generation, read_transaction

from pam.accounts.api import endpoint, _body, _response
from pam.accounts.errors import ConfirmationError
from pam.accounts.financial_state import digest
from pam.calculation.bonds.portfolio_trial import trial_portfolio
from pam.calculation.bonds.rollover_recommendations import rollover_recommendations
from pam.market.bond_calculation_terms import from_payload, term_payload
from pam.market.bond_metric_store import current_metrics, digest as metric_digest, input_key
from pam.market.models import BondMetricSnapshot, BondQuoteCurrent, BondQuotePublication, BondReferenceSnapshot
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK, QUOTE_SOURCE_VERSION
from pam.strategy.service import current_activation
from .common import CurrentAssetReadContext, AssetReadError
from .bonds import _current_quote_rows, bank_fields, selected_quote_bank
from .display_snapshot_response import cached_response
from .display_snapshots import enabled as display_snapshots_enabled
from .metrics import public_value
from .read_cache import market_generation, publication_stamp, response_cache, valuation_stamp

CURVES={'TREASURY':'CYCC000','CDB':'CYCC021','ADBC':'CYCC023','EXIMBANK':'CYCC024','LOCAL_GOVERNMENT':'CYCC84A'}
def _context(owner_id, bank=DEFAULT_BOND_BANK):
    try:ctx=CurrentAssetReadContext.load(owner_id)
    except AssetReadError as exc:
        if exc.code!='CURRENT_ASSESSMENT_UNAVAILABLE':raise
        ctx=SimpleNamespace(run_id=None,manifest=dict(accounts=[],market=[],confirmations=[]))
    # The captured asset context is frozen. Attach admission identity to a
    # separate read adapter, preserving the exact captured manifest.
    return SimpleNamespace(owner_id=owner_id,run_id=ctx.run_id,manifest=ctx.manifest,bank_code=bank)


def baseline_conflicts(captured,current,captured_terms,current_terms):
    conflicts=[]
    if sorted(captured)!=sorted(current):conflicts.append('ACTUAL_HOLDINGS_AHEAD_OF_CAPTURE')
    for code,terms in captured_terms.items():
        if current_terms.get(code)!=terms:conflicts.append('CONTRACT_CHANGED:'+code)
    return conflicts


def _materialize(ctx):
    bank = getattr(ctx, 'bank_code', DEFAULT_BOND_BANK)
    pointers=list(BondQuoteCurrent.objects.filter(source__identifier=BANK_PROFILES[bank].source_id,source__version=QUOTE_SOURCE_VERSION,
        price_basis='DIRTY',currency='CNY',face_unit=100).select_related('quote').order_by('instrument_code','side')[:2049])
    if len(pointers)>2048:raise ValueError('TRIAL_QUOTE_BOUND')
    quotes = tuple(_current_quote_rows(pointers, include_companions=True))
    if len(quotes) > 4096:
        raise ValueError('TRIAL_QUOTE_BOUND')
    cache=current_metrics(tuple(quote.pk for quote in quotes))
    grouped={};bindings=[]
    for quote in quotes:
        check_budget()
        metric=cache.get(quote.pk)
        if not metric or metric.payload['status']!='READY':continue
        if metric.payload_hash!=metric_digest(metric.payload) or metric.input_key!=input_key(quote,metric.reference):
            raise ValueError('TRIAL_METRIC_BINDING')
        terms=from_payload(metric.payload['terms'])
        key = (quote.instrument_code, quote.snapshot.quote_date, terms)
        grouped.setdefault(key, {}).setdefault(quote.side, quote)
        bindings.append((str(quote.pk),str(metric.pk),metric.payload_hash))
    instruments={}
    for (code, day, terms), sides in grouped.items():
        if set(sides) != {'CLIENT_BUY', 'CLIENT_SELL'} or code in instruments and instruments[code]['date'] >= day:
            continue
        buy, sell = sides['CLIENT_BUY'], sides['CLIENT_SELL']
        instruments[code]=dict(code=code,name=buy.bond_name,terms=terms,buy=Decimal(buy.price),sell=Decimal(sell.price),
            date=day,category=buy.category,curve_id=CURVES[buy.category])
    latest = max((instrument['date'] for instrument in instruments.values()), default=None)
    instruments = {code: instrument for code, instrument in instruments.items() if instrument['date'] == latest}
    holdings=[];missing=[];identities=[]
    for account in ctx.manifest['accounts']:
        if account['reference']['entity_type']!='bond_holding_revision' or account['data']['operation']=='ARCHIVE':continue
        face=Decimal(account['data']['face_amount_minor'])/100
        if not face:continue
        code=account['entity']['bond_code'];identities.append(account['reference']['id'])
        holding_bank = account['entity'].get('bank_code', DEFAULT_BOND_BANK)
        if holding_bank != bank:
            missing.append(f'HOLDING_BANK_MISMATCH:{code}')
        elif code not in instruments:
            missing.append(code)
        lots=account['data'].get('purchase_lots')
        if lots is None:
            lots=[dict(settlement_date=None,face_amount=dict(value=str(face),unit='CNY',scale=2),
                total_cost=dict(value=str(Decimal(account['data']['total_cost_minor'])/100),unit='CNY',scale=2))]
        if holding_bank == bank:
            holdings.append(dict(code=code,face=face,lots=lots))
    actual=[]
    owner=getattr(ctx,'owner_id',None)
    if owner:
        from pam.accounts.models import BondHoldingRevision
        newer=BondHoldingRevision.objects.filter(holding_id=OuterRef('holding_id'),confirmation__published_generation__gt=OuterRef('confirmation__published_generation'))
        actual=[str(pk) for pk in BondHoldingRevision.objects.filter(holding__owner_id=owner).filter(~Exists(newer)).exclude(operation='ARCHIVE').values_list('pk',flat=True)[:1025]]
        if len(actual)>1024:raise ValueError('TRIAL_HOLDING_BOUND')
    captured=[a['reference']['id'] for a in ctx.manifest['accounts'] if a['reference']['entity_type']=='bond_holding_revision' and a['data']['operation']!='ARCHIVE']
    captured_terms={l['data']['payload']['terms']['code']:l['data']['payload']['terms'] for l in ctx.manifest['market'] if l['model']=='bond_metric_snapshot' and l['data']['payload']['status']=='READY'}
    current_terms={code:term_payload(value['terms']) for code,value in instruments.items()}
    conflicts=baseline_conflicts(captured,actual,captured_terms,current_terms) if owner else []
    for holding in holdings:
        code = holding['code']
        if code not in captured_terms:
            conflicts.append('CAPTURED_CONTRACT_MISSING:'+code)
        elif code not in instruments:
            holding['maturity_date'] = date.fromisoformat(captured_terms[code]['maturity'])
    bundles=[l for l in ctx.manifest['market'] if l['model']=='yield_benchmark_snapshot']
    bundle=bundles[0]['data'] if len(bundles)==1 else None
    from pam.market.weighted_yield import benchmark_for_strategy
    weighted = None if bundle is None else benchmark_for_strategy(bundle['payload'], ctx.manifest.get('strategy_configuration', {}).get('parameters', {}))
    curves={} if bundle is None else {s['curve_id']:sorted((Decimal(m)/12,Decimal(v)/100)
        for m,v in s['points_percent'].items()) for s in bundle['payload']['benchmark']['provenance']['sources']}
    return dict(bank_code=bank,as_of=latest,instruments=instruments,holdings=holdings,missing=missing,bindings=sorted(bindings),
        holding_revisions=sorted(identities),actual_revisions=sorted(actual),conflicts=conflicts,benchmark=None if bundle is None else Decimal(weighted['rate_fraction']),
        curve_date=None if bundle is None else date.fromisoformat(bundle['business_date']),curves=curves,
        curve_identity=None if not bundles else bundles[0]['identity'])


def fingerprint(data,run_id):
    # Production binds exact immutable IDs; synthetic tests bind full pure input.
    bank = data.get('bank_code', DEFAULT_BOND_BANK)
    # Preserve hashes already minted for the legacy default bank.
    return digest(dict(run_id=run_id, **({'bank_code': bank} if bank != DEFAULT_BOND_BANK else {}),
        bindings=data.get('bindings',[]),holdings=data.get('holding_revisions',[]),
        curve=data.get('curve_identity'),actual=data.get('actual_revisions',[]),conflicts=data.get('conflicts',[]),as_of=None if data['as_of'] is None else data['as_of'].isoformat()))


def market_context_stamp():
    return (market_generation(),
        publication_stamp(BondQuotePublication.objects.all(), 'created_at'),
        publication_stamp(BondMetricSnapshot.objects.all(), 'computed_at'),
        publication_stamp(BondReferenceSnapshot.objects.all(), 'observed_at'))


def _context_data(ctx, data):
    recommendations = rollover_recommendations(data)
    return public_value(dict(context_hash=fingerprint(data,ctx.run_id),run_id=ctx.run_id,
        **bank_fields(BANK_PROFILES[data.get('bank_code', DEFAULT_BOND_BANK)].source_id),
        as_of=data['as_of'],benchmark=data['benchmark'],missing_holdings=data['missing']+data.get('conflicts',[]),
        instruments=[dict(code=k,name=v['name'],buy=v['buy'],sell=v['sell']) for k,v in sorted(data['instruments'].items())],
        holdings=[dict(code=h['code'],units=h['face']/100) for h in data['holdings']],
        curve_date=recommendations['curve_date'],curve_basis=recommendations['curve_basis'],recommendations=recommendations,
        basis='QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY'))


def _read_context(owner_id, bank=DEFAULT_BOND_BANK, *, projection=False):
    key = data = None
    # The display worker already runs in read-only autocommit and checks the
    # source token again at publication. A live GET needs a read transaction.
    with trial_admission(owner_id, record_attempt=False), calculation_budget():
        with nullcontext() if projection else read_transaction():
            if not projection and not display_snapshots_enabled():
                valuation = valuation_stamp(owner_id)
                generation = valuation[1]
                key = ('bond_trial', owner_id, bank, (valuation, *market_context_stamp()))
                data = response_cache.get(key)
            else:
                generation = read_generation()
            if data is None:
                ctx = _context(owner_id) if bank == DEFAULT_BOND_BANK else _context(owner_id, bank)
                inputs = _materialize(ctx)
        if data is None:
            data = _context_data(ctx, inputs)
            if key is not None:
                response_cache.put(key, data)
    return data, generation


@endpoint('GET')
def context(request):
    if set(request.GET) - {'bank_code'} or len(request.GET.getlist('bank_code')) > 1:
        raise ConfirmationError()
    try:
        bank = selected_quote_bank(request.GET)
    except AssetReadError:
        raise ConfirmationError() from None
    try:
        # The context hash is submitted with a trial. An obsolete result would
        # send the caller straight into TRIAL_CONTEXT_CHANGED on POST.
        if bank == DEFAULT_BOND_BANK:
            cached = cached_response(request, {}, require_current=True)
            if cached is not None:
                return cached
        data, generation = _read_context(request.user.pk, bank)
        return _response(request, data, generation=generation)
    except (ValueError,KeyError,AssetReadError,DecimalException):
        raise ConfirmationError('BOND_TRIAL_INPUT_UNAVAILABLE',503) from None


def _display_context(owner_id, query):
    data, generation = _read_context(owner_id, projection=True)
    return dict(data=data, data_generation=generation,
        strategy_version_id=str(current_activation(owner_id).strategy_version_id))


context._display_reader = _display_context


@endpoint('POST')
def calculate(request):
    body=_body(request,{'context_hash','trial'}, optional={'bank_code'})
    if type(body['trial']) is not dict:raise ConfirmationError('INVALID_BOND_TRIAL')
    bank = body.get('bank_code', DEFAULT_BOND_BANK)
    if type(bank) is not str or bank not in BANK_PROFILES:
        raise ConfirmationError('INVALID_BOND_TRIAL')
    try:
        with trial_admission(request.user.pk),calculation_budget():
            with read_transaction():
                ctx = _context(request.user.pk) if bank == DEFAULT_BOND_BANK else _context(request.user.pk, bank)
                data = _materialize(ctx)
            return _calculate_bound(request,body,ctx,data)
    except (ValueError,OSError) as exc:
        if str(exc) in ('TRIAL_BUSY','TRIAL_RATE_LIMITED'):raise ConfirmationError(str(exc),429) from None
        raise ConfirmationError('BOND_TRIAL_BUDGET_OR_ADMISSION_UNAVAILABLE',503) from None


def _calculate_bound(request,body,ctx,data):
    try:
        if body['context_hash']!=fingerprint(data,ctx.run_id):raise ConfirmationError('TRIAL_CONTEXT_CHANGED',409)
        if (data.get('missing') or data.get('conflicts') or ctx.run_id is None) and body['trial'].get('mode')!='EMPTY':raise ValueError('CURRENT_HOLDING_INPUT_MISSING')
        result=trial_portfolio(data,body['trial'])
        return _response(request,public_value(result))
    except (ValueError,KeyError,TypeError,AssetReadError,DecimalException) as exc:
        # Fixed codes only; never disclose submitted prices/amounts or raw source content.
        allowed={'OVERSELL','SCENARIO_FUNDS_INSUFFICIENT','CURRENT_HOLDING_INPUT_MISSING','MIXED_QUOTE_DATE',
            'QUOTE_OR_TERMS_MISSING','TRIAL_MODE_OR_HORIZON','TRIAL_LINE_BOUND','CURVE_TENOR_OUTSIDE'}
        if str(exc)=='TRIAL_DEADLINE':raise ConfirmationError('BOND_TRIAL_DEADLINE',503) from None
        code=str(exc) if str(exc) in allowed else 'INVALID_BOND_TRIAL'
        raise ConfirmationError(code) from None
