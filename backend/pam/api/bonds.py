"""Bond portfolio/quotes/cashflows; never solve bond metrics in the API."""
from pam.market.bond_quote_store import accepted_quote
from pam.market.models import BondQuoteCurrent, BondQuoteRefreshState
from pam.market.official_profiles import BANK_PROFILES, DEFAULT_BOND_BANK, QUOTE_SOURCE_VERSION
from .bond_maturities import holding_maturities
from .common import AssetReadError, asset_get, page
from .display_snapshots import enabled as display_snapshots_enabled
from .holdings import account_facts
from .metrics import decimal_string, metric, unavailable
from .read_cache import ReadCache

_QUOTES_CACHE = ReadCache(max_entries=64, ttl=60)
QUOTE_BANKS = {profile.source_id: code for code, profile in BANK_PROFILES.items()}


def bank_fields(source):
    code = QUOTE_BANKS[source]
    return dict(bank_code=code, bank_name=BANK_PROFILES[code].bank_names[0])


def selected_quote_bank(query, *, allow_all=False):
    code = query.get('bank_code', DEFAULT_BOND_BANK)
    if code in BANK_PROFILES or (allow_all and code == 'ALL'):
        return code
    raise AssetReadError('INVALID_REQUEST')


def _current_quote_rows(pointers, *, include_companions=False):
    """Validate each immutable published snapshot once in this read transaction."""
    checked = {}
    companions = []
    for pointer in pointers:
        snapshot_id=pointer.quote.snapshot_id
        if snapshot_id not in checked:
            first=accepted_quote(pointer.quote_id)
            rows=list(first.snapshot.sides.all())
            for row in rows:row.snapshot=first.snapshot
            checked[snapshot_id] = {(row.instrument_code, row.side): row for row in rows}
        row = checked[snapshot_id].get((pointer.instrument_code, pointer.side))
        if row is None or row.pk != pointer.quote_id:
            raise ValueError('Inconsistent current quote pointer.')
        if include_companions:
            opposite = 'CLIENT_SELL' if row.side == 'CLIENT_BUY' else 'CLIENT_BUY'
            companion = checked[snapshot_id].get((row.instrument_code, opposite))
            if companion is not None:
                companions.append(companion)
        yield row
    if include_companions:
        emitted = {pointer.quote_id for pointer in pointers}
        for row in companions:
            if row.pk not in emitted:
                emitted.add(row.pk)
                yield row


@asset_get(daily_scope='bond')
def bonds(ctx, query):
    holdings=account_facts(ctx, 'bond')
    maturities = holding_maturities({h['asset_code'] for h in holdings}, ctx.valuation_date, ctx.valuation_at)
    for holding in holdings:
        holding.update(maturities[holding['asset_code']])
    from pam.calculation.bonds.presentation import BANDS
    positions = []
    for holding in holdings:
        key = 'bond.' + holding['revision_id']
        dv01_key = key + '.portfolio_dv01'
        positions.append(dict(holding_id=holding['holding_id'], code=holding['asset_code'],
            duration_contribution=metric(ctx, key + '.duration_contribution', 'years'),
            dv01=metric(ctx, dv01_key) if dv01_key in ctx.metrics else holding['dv01'],
            risk_share=metric(ctx, key + '.risk_share', 'fraction')))
    presentation=dict(bands=[dict(key=key, proportion=metric(ctx,'bond_portfolio.maturity.'+key,'fraction'))
        for key,_ in BANDS], positions=positions)
    return dict(holdings=holdings, presentation=presentation, face_amount=metric(ctx, 'bond_portfolio.face_amount'),
        total_cost=metric(ctx, 'bond_portfolio.total_cost'), market_value=metric(ctx, 'allocation.bond'),
        portfolio_ytm=metric(ctx, 'bond_portfolio.ytm', 'fraction'),
        cost_xirr=metric(ctx,'bond_portfolio.cost_xirr','DECIMAL_RATE'),
        modified_duration=metric(ctx, 'bond_portfolio.duration', 'years'),
        weighted_benchmark=metric(ctx, 'bond_reference.weighted_ytm', 'fraction'),
        duration_target=metric(ctx, 'bond_reference.duration_target', 'years'),
        dv01=metric(ctx, 'bond_portfolio.dv01', 'CNY_PER_1BP'),
        maturity_structure=unavailable('MATURITY_STRUCTURE_NOT_PERSISTED_IN_RUN'),
        duration_contribution=unavailable('DURATION_CONTRIBUTION_NOT_PERSISTED_IN_RUN'),
        dv01_contribution=unavailable('DV01_CONTRIBUTION_NOT_PERSISTED_IN_RUN'),
        # Released v1 clients require this exact placeholder. The retired assessment performs no calculation.
        liquidity_status=unavailable('LIQUIDITY_ASSESSMENT_NOT_PERSISTED_IN_RUN'),
        data_date=ctx.input_dates, coverage=ctx.assessment['coverage'],
        rebalance_assessment=ctx.assessment['rebalance_assessment'],
        target_parameters={k: v for k, v in ctx.manifest['strategy_configuration']['parameters'].items()
            if k.startswith(('bond.', 'rebalance.'))},
        cashflows=unavailable('CASHFLOW_INPUT_UNAVAILABLE')), None


@asset_get(selectors=('bank_code',), paginated=True)
def quotes(ctx, query):
    bank = selected_quote_bank(query, allow_all=True)
    sources = tuple(QUOTE_BANKS) if bank == 'ALL' else (BANK_PROFILES[bank].source_id,)
    source_filter = dict(source__identifier__in=sources, source__version=QUOTE_SOURCE_VERSION)
    pointers = list(BondQuoteCurrent.objects.filter(**source_filter, price_basis='DIRTY', currency='CNY',
        face_unit=100).select_related('quote').order_by('instrument_code', 'source__identifier', 'side'))
    refreshes = {state.source_id: state for state in BondQuoteRefreshState.objects.filter(**source_filter)}
    cache_key = None
    if not display_snapshots_enabled():
        cache_key = (
            ctx.run_id,
            bank,
            tuple(sorted((key, state.snapshot_id, state.attempted_at, state.outcome)
                for key, state in refreshes.items())),
            tuple((p.instrument_code, p.side, p.quote_id) for p in pointers),
        )
        cached = _QUOTES_CACHE.get(cache_key)
        if cached is not None:
            return page(cached, query)
    grouped = {}
    from pam.market.bond_metric_store import current_metrics,digest,input_key
    derived=current_metrics(tuple(p.quote_id for p in pointers))
    for row in _current_quote_rows(pointers):
        # WU017 validates the admitted publication, exact side and provenance.
        grouped.setdefault((row.instrument_code, row.snapshot.source.identifier), {})[row.side] = row
    output = []
    for (code, source), sides in sorted(grouped.items()):
        primary = sides.get('CLIENT_BUY') or sides['CLIENT_SELL']
        refresh = refreshes.get(primary.snapshot.source_id)
        item = dict(instrument_code=code, **bank_fields(source), name=primary.bond_name, type=primary.category,
            coupon=decimal_string(primary.coupon), coupon_unit='PERCENT',
            maturity=primary.maturity_date,
            maturity_reason=None if primary.maturity_date else 'ACCEPTED_MATURITY_INPUT_UNAVAILABLE',
            maturity_contract_revision_id=str(primary.maturity_revision_id) if primary.maturity_revision_id else None,
            remaining_maturity=primary.remaining_maturity or None,
            remaining_maturity_reason=None if primary.remaining_maturity else 'SOURCE_FIELD_UNAVAILABLE',
            quote_date={}, coverage=dict(scope='ADMITTED_CURRENT_QUOTE_SIDES',
                available_sides=sorted(sides), full_market_coverage='NOT_ASSERTED'),
            used_in_current_run=bool(sides) and all(ctx.used('bond_quote_side', r.pk) for r in sides.values()),
            data_status=None, data_status_reason='FIELD_LEVEL_STATUS_NOT_AVAILABLE')
        for side, label in (('CLIENT_BUY', 'client_buy'), ('CLIENT_SELL', 'client_sell')):
            row = sides.get(side)
            used = bool(row and ctx.used('bond_quote_side', row.pk))
            fallback = bool(row and refresh and row.snapshot_id != refresh.snapshot_id)
            price = dict(value=decimal_string(row.price) if row else None, unit='CNY_PER_100_FACE',
                side=side, price_basis='DIRTY', currency='CNY',
                quote_id=str(row.pk) if row else None, snapshot_id=str(row.snapshot_id) if row else None,
                quote_date=row.snapshot.quote_date if row else None,
                quote_timestamp=getattr(row, 'quote_timestamp', None),
                availability=('FALLBACK' if fallback else 'CURRENT') if row else 'MISSING',
                fallback_reason=(refresh.outcome if refresh.snapshot_id is None else 'NO_CURRENT_NEW_QUOTE_FOR_SIDE')
                    if fallback else None, used_in_current_run=used,
                valuation_input_binding='IN_CURRENT_RUN' if used else 'NOT_IN_CURRENT_RUN',
                source_refs=[dict(id=str(row.snapshot.source_id), identifier=row.snapshot.source.identifier,
                    version=row.snapshot.source.version)] if row else [],
                fetched_at=row.snapshot.raw_evidence.fetched_at if row else None,
                not_evaluated_reason=None if row else 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE')
            item[label + '_price'] = price
            calculated=derived.get(row.pk)if row else None
            if calculated and (calculated.payload_hash!=digest(calculated.payload)
                    or calculated.input_key!=input_key(row,calculated.reference)):
                raise ValueError('BOND_METRIC_READ_BINDING')
            ready=calculated is not None and calculated.payload['status']=='READY'
            values=calculated.payload['metrics']if ready else{}
            item[label + '_ytm'] = dict(value=decimal_string(values.get('ytm')),
                unit='DECIMAL_RATE', origin=row.ytm_origin if row else 'SYSTEM_CALCULATED',
                status='EVALUATED'if ready else'NOT_EVALUATED',
                reason=None if ready else calculated.payload['reason']if calculated else'BOND_METRICS_NOT_COMPUTED'if row else'ACCEPTED_QUOTE_SIDE_UNAVAILABLE',
                quote_id=str(row.pk) if row else None, quote_date=price['quote_date'],
                source_refs=price['source_refs'], used_in_current_run=bool(calculated and ctx.used('bond_metric_snapshot',calculated.pk)),
                metric_snapshot_id=str(calculated.pk)if calculated else None,
                reference_observed_at=calculated.reference.observed_at if calculated and calculated.reference else None,
                computed_at=calculated.computed_at if calculated else None,
                scope=calculated.payload['scope']if calculated else None,
                modified_duration=decimal_string(values.get('modified_duration')),
                dv01_per_100=decimal_string(values.get('dv01_per_100')))
            item['quote_date'][label] = price['quote_date']
        output.append(item)
    if cache_key is not None:
        _QUOTES_CACHE.put(cache_key, output)
    return page(output, query)


@asset_get(selectors=('instrument_code',), paginated=True)
def cashflows(ctx, query):
    code = query.get('instrument_code')
    owner_id = ctx.manifest.get('owner_id') if isinstance(getattr(ctx, 'manifest', None), dict) else None
    strategy_id = getattr(ctx, 'strategy_version_id', None)
    generation = getattr(ctx, 'data_generation', None)
    if owner_id is not None and strategy_id is not None and generation is not None:
        from .read_cache import response_cache
        key = ('bond-cashflows', owner_id, ctx.run_id, strategy_id, generation, code)
        data = response_cache.get_or_build(key, lambda: _sorted_cashflows(ctx, code))
    else:
        data = _sorted_cashflows(ctx, code)
    data = data.copy()
    data['cashflows'], pagination = page(data['cashflows'], query)
    return data, pagination


def _sorted_cashflows(ctx, code):
    # WU021 v1 has no persisted cashflow output or complete exact convention
    # inputs. A newer current contract is never substituted into this run.
    holdings = account_facts(ctx, 'bond')
    if code is not None and code not in {h['asset_code'] for h in holdings}:
        raise AssetReadError('NOT_FOUND', 404)
    output=[];ready_holdings=set()
    for h in holdings:
        if code is not None and h['asset_code']!=code:continue
        prefix='bond.'+h['revision_id']+'.cashflow.'
        for key in ctx.metrics:
            if key.startswith(prefix):
                output.append(dict(instrument_code=h['asset_code'], date=key[len(prefix):],
                    holding_id=h['holding_id'], revision_id=h['revision_id'], bank_code=h['bank_code'],
                    amount=metric(ctx,key),date_basis='CONTRACTUAL_UNADJUSTED',received=False))
                if output[-1]['amount']['state'] == 'EVALUATED':
                    ready_holdings.add((h['holding_id'], h['asset_code']))
    output.sort(key=lambda r:(r['date'],r['instrument_code'],r['holding_id']))
    contracts = [dict(instrument_code=l['data']['code'], contract_revision_id=l['identity'])
        for l in ctx.manifest['market'] if l['model'] == 'bond_instrument_revision'
        and l['data']['code'] in {h['asset_code'] for h in holdings}
        and (code is None or code == l['data']['code'])]
    eligible={(h['holding_id'], h['asset_code']) for h in holdings if code is None or h['asset_code']==code}
    full=bool(eligible)and eligible<=ready_holdings
    return dict(cashflows=output, coverage='FULL'if full else'PARTIAL'if output else'NOT_EVALUATED', status='EVALUATED'if full else'NOT_EVALUATED',
        reason='CONTRACTUAL_DATE_ESTIMATE'if full else'CASHFLOW_PARTIAL'if output else'CASHFLOW_INPUT_UNAVAILABLE', contract_revisions=contracts,
        run_id=ctx.run_id, valuation_binding='IN_CURRENT_RUN', unit='CNY')
