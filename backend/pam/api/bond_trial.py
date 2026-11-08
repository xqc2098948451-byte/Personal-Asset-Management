"""Owner-only temporary calculations over immutable accepted quote inputs."""
from datetime import date
from decimal import Decimal, DecimalException
from threading import Lock

from django.db import transaction

from pam.accounts.api import endpoint, _body, _response
from pam.accounts.errors import ConfirmationError
from pam.accounts.financial_state import digest
from pam.calculation.bonds.portfolio_trial import trial_portfolio
from pam.market.bond_calculation_terms import from_payload
from pam.market.bond_metric_store import current_metrics, digest as metric_digest, input_key
from pam.market.models import BondQuoteCurrent
from .common import CurrentAssetReadContext, AssetReadError
from .bonds import _current_quote_rows
from .metrics import public_value

CURVES={'TREASURY':'CYCC000','CDB':'CYCC021','ADBC':'CYCC023','EXIMBANK':'CYCC024','LOCAL_GOVERNMENT':'CYCC84A'}
_lock=Lock()  # One bounded temporary calculation per web process; never a scheduler job.


def _materialize(ctx):
    pointers=list(BondQuoteCurrent.objects.filter(source__identifier='SOURCE05',source__version='2',
        price_basis='DIRTY',currency='CNY',face_unit=100).select_related('quote').order_by('instrument_code','side')[:2049])
    if len(pointers)>2048:raise ValueError('TRIAL_QUOTE_BOUND')
    cache=current_metrics(tuple(p.quote_id for p in pointers))
    grouped={};bindings=[]
    for quote in _current_quote_rows(pointers):
        metric=cache.get(quote.pk)
        if not metric or metric.payload['status']!='READY':continue
        if metric.payload_hash!=metric_digest(metric.payload) or metric.input_key!=input_key(quote,metric.reference):
            raise ValueError('TRIAL_METRIC_BINDING')
        terms=from_payload(metric.payload['terms'])
        grouped.setdefault(quote.instrument_code,{})[quote.side]=(quote,terms)
        bindings.append((str(quote.pk),str(metric.pk),metric.payload_hash))
    instruments={}
    latest=max((q.snapshot.quote_date for sides in grouped.values() for q,t in sides.values()),default=None)
    for code,sides in grouped.items():
        if set(sides)!={'CLIENT_BUY','CLIENT_SELL'}:continue
        buy,terms=sides['CLIENT_BUY'];sell,other=sides['CLIENT_SELL']
        if terms!=other or buy.snapshot.quote_date!=latest or sell.snapshot.quote_date!=latest:continue
        instruments[code]=dict(code=code,name=buy.bond_name,terms=terms,buy=Decimal(buy.price),sell=Decimal(sell.price),
            date=latest,curve_id=CURVES[buy.category])
    holdings=[];missing=[];identities=[]
    for account in ctx.manifest['accounts']:
        if account['reference']['entity_type']!='bond_holding_revision' or account['data']['operation']=='ARCHIVE':continue
        face=Decimal(account['data']['face_amount_minor'])/100
        if not face:continue
        code=account['entity']['bond_code'];identities.append(account['reference']['id'])
        if code not in instruments:missing.append(code)
        lots=account['data'].get('purchase_lots')
        if lots is None:
            lots=[dict(settlement_date=None,face_amount=dict(value=str(face),unit='CNY',scale=2),
                total_cost=dict(value=str(Decimal(account['data']['total_cost_minor'])/100),unit='CNY',scale=2))]
        holdings.append(dict(code=code,face=face,lots=lots))
    bundles=[l for l in ctx.manifest['market'] if l['model']=='yield_benchmark_snapshot']
    bundle=bundles[0]['data'] if len(bundles)==1 else None
    curves={} if bundle is None else {s['curve_id']:sorted((Decimal(m)/12,Decimal(v)/100)
        for m,v in s['points_percent'].items()) for s in bundle['payload']['benchmark']['sources']}
    return dict(as_of=latest,instruments=instruments,holdings=holdings,missing=missing,bindings=sorted(bindings),
        holding_revisions=sorted(identities),benchmark=None if bundle is None else Decimal(bundle['payload']['benchmark']['rate_fraction']),
        curve_date=None if bundle is None else date.fromisoformat(bundle['business_date']),curves=curves,
        curve_identity=None if not bundles else bundles[0]['identity'])


def fingerprint(data,run_id):
    # Production binds exact immutable IDs; synthetic tests bind full pure input.
    return digest(dict(run_id=run_id,bindings=data.get('bindings',[]),holdings=data.get('holding_revisions',[]),
        curve=data.get('curve_identity'),as_of=None if data['as_of'] is None else data['as_of'].isoformat()))


@endpoint('GET')
def context(request):
    if request.GET:raise ConfirmationError()
    try:
        with transaction.atomic():
            ctx=CurrentAssetReadContext.load(request.user.pk);data=_materialize(ctx)
        return _response(request,public_value(dict(context_hash=fingerprint(data,ctx.run_id),run_id=ctx.run_id,
            as_of=data['as_of'],benchmark=data['benchmark'],missing_holdings=data['missing'],
            instruments=[dict(code=k,name=v['name'],buy=v['buy'],sell=v['sell']) for k,v in sorted(data['instruments'].items())],
            holdings=[dict(code=h['code'],units=h['face']/100) for h in data['holdings']],
            basis='QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY')))
    except (ValueError,KeyError,AssetReadError,DecimalException):
        raise ConfirmationError('BOND_TRIAL_INPUT_UNAVAILABLE',503) from None


@endpoint('POST')
def calculate(request):
    body=_body(request,{'context_hash','trial'})
    if not _lock.acquire(blocking=False):raise ConfirmationError('BOND_TRIAL_BUSY',429)
    try:
        with transaction.atomic():
            ctx=CurrentAssetReadContext.load(request.user.pk);data=_materialize(ctx)
        if body['context_hash']!=fingerprint(data,ctx.run_id):raise ConfirmationError('TRIAL_CONTEXT_CHANGED',409)
        if data.get('missing') and body['trial'].get('mode')!='EMPTY':raise ValueError('CURRENT_HOLDING_INPUT_MISSING')
        result=trial_portfolio(data,body['trial'])
        return _response(request,public_value(result))
    except (ValueError,KeyError,TypeError,AssetReadError,DecimalException) as exc:
        # Fixed codes only; never disclose submitted prices/amounts or raw source content.
        allowed={'OVERSELL','SCENARIO_FUNDS_INSUFFICIENT','CURRENT_HOLDING_INPUT_MISSING','MIXED_QUOTE_DATE',
            'QUOTE_OR_TERMS_MISSING','TRIAL_MODE_OR_HORIZON','TRIAL_LINE_BOUND','CURVE_TENOR_OUTSIDE'}
        code=str(exc) if str(exc) in allowed else 'INVALID_BOND_TRIAL'
        raise ConfirmationError(code) from None
    finally:_lock.release()
