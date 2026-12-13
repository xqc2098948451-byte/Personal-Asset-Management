"""Resolve formal account valuation inputs from already admitted public evidence."""
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db.models import Q

from pam.authentication import managed_accounts
from pam.core.transactions import read_generation, read_transaction
from pam.core.values import require_utc
from pam.calculation.bond_quote_inputs import holding_quote_key
from pam.market.official_profiles import QUOTE_SOURCE_VERSION

MAX_ACCOUNTS = 16
SHANGHAI = ZoneInfo('Asia/Shanghai')


def investors():
    if not managed_accounts.enabled():
        raise ValueError('FORMAL_ACCOUNT_MODE_REQUIRED')
    return get_user_model().objects.filter(pk__in=managed_accounts.investor_ids()).order_by('pk')


@lru_cache(maxsize=1)
def _nav_contracts():
    from pam.market import dividend_live_nav, fund_live_nav, gold_nav

    contracts = {contract.code: contract for contract in fund_live_nav.nav_targets()}
    contracts.update((code, dividend_live_nav.resolve_contract(code)) for code in dividend_live_nav.new_codes())
    contracts.update((code, gold_nav.resolve_contract(code)) for code in gold_nav.new_codes())
    contracts.setdefault('000307', gold_nav.resolve_contract('000307'))
    return contracts


@dataclass(frozen=True)
class NAVDemand:
    codes: frozenset[str]
    unmapped_count: int


def managed_nav_demand(*, owner_ids, at):
    """Return approved exact-share demand for a bounded batch of eligible books."""
    from pam.accounts.models import DCADeductionRecord
    from pam.market.nav_collection_scope import collection_nav_codes

    if (type(owner_ids) is not tuple or len(owner_ids) > MAX_ACCOUNTS
            or any(type(pk) is not int or pk <= 0 for pk in owner_ids)):
        raise ValueError('FORMAL_NAV_ACCOUNT_SCOPE')
    allowed = _nav_contracts().keys()
    with read_transaction():
        eligible = tuple(investors().filter(pk__in=owner_ids).values_list('pk', flat=True))
        required = collection_nav_codes(owner_ids=eligible, at=at)
        required.update(DCADeductionRecord.objects.filter(plan__owner_id__in=eligible, created_at__lte=at)
            .filter(status__in=('PENDING_NAV', 'CONFIRMED')).values_list('plan__fund__fund_code', flat=True))
    return NAVDemand(frozenset(required & allowed), len(required - allowed))


def _nav_inputs(codes, day, at):
    from pam.market.freshness import DataEvaluation
    from pam.market.models import MarketSource
    from pam.market import nav_disclosure_policy
    from pam.market.observations import select_latest

    observations, freshness = [], []
    contracts = _nav_contracts()
    for code in sorted(codes):
        contract = contracts[code]
        source = MarketSource.objects.filter(identifier=contract.spec.identifier, version=contract.spec.version).first()
        selection = (select_latest(source.pk, contract.key, through_date=day, captured_by=at)
                     if source is not None else None)
        if not selection or not selection.rows:
            future = source is not None and select_latest(source.pk, contract.key).rows
            freshness.append(DataEvaluation('MISSING', 'FUTURE_INPUT_DATE' if future else 'NO_ACCEPTED_OBSERVATION', None))
            continue
        observations.extend(row.pk for row in selection.rows)
        freshness.append(DataEvaluation('CONFLICT', 'UNRESOLVED_CONFLICT', selection.rows[0].as_of_date)
                         if selection.status == 'CONFLICT' else nav_disclosure_policy.evaluate(
                             contract, selection.rows[0].as_of_date, at))
    return tuple(sorted(set(observations), key=str)), freshness


def holding_sell_quotes(keys, *, at, day):
    """Select current pointers for exact (source identifier, bond code) pairs."""
    from pam.market.models import BondQuoteCurrent

    codes_by_source = {}
    for source_id, code in keys:
        codes_by_source.setdefault(source_id, set()).add(code)
    if not codes_by_source:
        return {}
    scope = Q()
    for source_id, codes in codes_by_source.items():
        scope |= Q(source__identifier=source_id, instrument_code__in=codes)
    rows = BondQuoteCurrent.objects.as_of(at).filter(scope, source__version=QUOTE_SOURCE_VERSION,
        side='CLIENT_SELL', price_basis='DIRTY', currency='CNY', face_unit=100,
        quote__snapshot__created_at__lte=at, quote__snapshot__quote_date__lte=day
    ).order_by('source__identifier', 'instrument_code').values_list('quote_id', 'quote__snapshot__quote_date')
    return dict(rows)


def _business_inputs(config, accounts, strategy):
    """Read implicit capture inputs on the same snapshot as the explicit IDs."""
    from pam.accounts.cashflow import snapshot_cashflow
    from pam.accounts.dca_deduction import cutoff, _status_at
    from pam.accounts.dca_effects import capture_effects
    from pam.accounts.dca_schedule import capture_budget, consumed_accrual_days
    from pam.accounts.financial_state import add_months, snapshot_financial_state
    from pam.accounts.models import DCACashBinding, DCADeductionRecord, HoldingRevision, BondHoldingRevision
    from pam.calculation.inputs import confirmation_inputs, _leaf
    from pam.market.fx_rates import captured_fx_rate
    from pam.market.models import Observation
    from pam.strategy.models import FmsaSnapshot

    owner, day, at = config['owner_id'], config['valuation_date'], config['valuation_at']
    generation = config['expected_generation']
    cashflow = snapshot_cashflow(owner, day, valuation_at=at)
    events = cashflow['events']
    state = snapshot_financial_state(owner, day, at)
    debts = state['payload']['liabilities'] if state else []
    horizon = max([day] + [date.fromisoformat(d['schedule']['rows'][-1]['date']) if 'schedule' in d
        else add_months(date.fromisoformat(d['first_due']), d['count']-1) for d in debts])
    consumed = consumed_accrual_days(owner, events=events, captured_at=at, through=day)
    bindings = list(DCACashBinding.objects.filter(plan__owner_id=owner, cash_position__owner_id=owner,
        bound_at__lte=at).order_by('pk').values_list('plan_id', 'cash_position_id', 'bound_at'))
    records = DCADeductionRecord.objects.filter(plan__owner_id=owner, deduction_date__lte=day,
        created_at__lte=at).order_by('pk')
    # The latest confirmation alone does not identify all eligible archive roots.
    archives = [list(model.objects.filter(holding__owner_id=owner, holding__archived_at__isnull=False,
        operation='ARCHIVE', as_of_date__lte=day, created_at__lte=at,
        confirmation__published_generation__lte=generation).order_by('pk').values_list('pk', flat=True))
        for model in (HoldingRevision, BondHoldingRevision)] if events else []
    facts = dict(strategy_hash=strategy.content_hash, accounts=accounts, archives=archives,
        confirmations=confirmation_inputs(owner, bond_cutoff=(day, at, generation)),
        financial_state=state, cashflow=cashflow, fx=captured_fx_rate(day, captured_by=at),
        bindings=bindings, cutoff_reached=bool(bindings) and at >= cutoff(day),
        deductions=[(r.pk, _status_at(r, at)) for r in records],
        effects=capture_effects(owner, accounts, day, at, cashflow=cashflow),
        budget=capture_budget(owner, day, captured_at=at, events=events, end=horizon, consumed=consumed),
        conflicts=[row.pk for row in Observation.objects.filter(pk__in=config['observation_ids']).order_by('pk')
                   if _leaf(row, 'observation')['conflicted']])
    if strategy.schema_version == 4:
        from pam.calculation.capital_state import capture_capital
        facts['capital'] = capture_capital(owner, day, at, accounts)
        facts['fmsa_id'] = FmsaSnapshot.objects.filter(fetched_at__lte=at).order_by(
            '-fetched_at', '-pk').values_list('pk', flat=True).first()
    return facts


def managed_input_config(owner_id, *, at, with_business_inputs=False):
    from pam.calculation.inputs import account_inputs
    from pam.calculation.purchase_scope import purchase_input_ids
    from pam.market.bond_metric_store import current_metrics
    from pam.market.freshness import DataEvaluation
    from pam.market.models import MarketState
    from pam.market.yield_models import YieldBenchmarkSnapshot
    from pam.risk.rules import DataStatus, aggregate_data_status
    from pam.strategy.service import configuration, current_activation
    from .trial_runtime import EXECUTION_PROMPT_POLICY, _configured_freshness

    require_utc(at)
    if not investors().filter(pk=owner_id).exists():
        raise ValueError('FORMAL_ACCOUNT_UNAVAILABLE')
    generation = read_generation()
    market_generation = MarketState.objects.values_list('data_generation', flat=True).get(pk=1)
    day = at.astimezone(SHANGHAI).date()
    strategy = current_activation(owner_id=owner_id).strategy_version
    parameters = configuration(strategy)['parameters']
    accounts = account_inputs(owner_id)
    demand = managed_nav_demand(owner_ids=(owner_id,), at=at)
    observations, freshness = _nav_inputs(demand.codes, day, at)
    if demand.unmapped_count:
        freshness.append(DataEvaluation('MISSING', 'NO_ACCEPTED_OBSERVATION', None))

    bond_keys = set()
    for account in accounts:
        entity_type = account['reference']['entity_type']
        account_day = date.fromisoformat(account['data']['as_of_date'])
        scope = 'cash' if entity_type == 'cash_position_revision' else 'manual_holdings'
        freshness.append(_configured_freshness(account_day, at, parameters, scope))
        if entity_type == 'bond_holding_revision' and account['data']['face_amount_minor'] > 0:
            bond_keys.add(holding_quote_key(account['entity']))
    quotes = holding_sell_quotes(bond_keys, at=at, day=day)
    freshness.extend(_configured_freshness(quote_day, at, parameters, 'abc_quote') for quote_day in quotes.values())
    if len(quotes) < len(bond_keys) or not freshness:
        freshness.append(DataEvaluation('MISSING', 'NO_ACCEPTED_OBSERVATION', None))
    metrics = tuple(row.pk for row in current_metrics(tuple(quotes)).values() if row.computed_at <= at)
    benchmark = YieldBenchmarkSnapshot.objects.filter(business_date__lte=day, captured_at__lte=at).order_by(
        '-business_date', '-captured_at', '-id').values_list('id', flat=True).first()
    status = aggregate_data_status(tuple(DataStatus(row.status) for row in freshness)).value
    reason = next(row.reason for row in freshness if row.status == status)
    config = dict(owner_id=owner_id, strategy_version_id=strategy.pk, valuation_date=day, valuation_at=at,
        observation_ids=observations, bond_quote_ids=tuple(quotes), bond_metric_ids=metrics,
        bond_metrics_enabled=True, data_status=status, data_status_reason=reason,
        execution_policy=EXECUTION_PROMPT_POLICY, expected_generation=generation, expected_market_generation=market_generation,
        calculation_closure_enabled=True, yield_benchmark_id=benchmark, financial_state_enabled=True,
        active_nav_only=True, **purchase_input_ids(accounts, at))
    if with_business_inputs:
        return config, _business_inputs(config, accounts, strategy)
    return config
