"""DB-only capture/protection. No source client or implicit latest market selection."""
from dataclasses import dataclass
from datetime import date, datetime
import json
import re
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from django.db import connection
from django.db import models

from pam.accounts.confirmation import current_revision
from pam.accounts.models import (AccountConfirmation, Holding, HoldingRevision, BondHolding,
    BondHoldingRevision, CashPosition, CashPositionRevision, DCAPlan, DCAPlanRevision)
from pam.core.references import EntityRef, RevisionRef
from pam.core.transactions import read_generation, run_short_write
from pam.core.values import require_utc
from pam.market.models import (Observation, BondQuoteSide, BondInstrumentRevision,
    PurchaseConstraintObservation, RetentionPin, PinRelease, MarketState, FundDisclosure)
from pam.market.retention import pin_inputs, declare_window, release_pin_group
from pam.strategy.models import StrategyVersion
from pam.strategy.service import configuration
from .context import MAX_REFERENCES, CalculationContext, TechnicalConventions, digest
from .models import InputCapture, CaptureClosure, CurrentAssessment, ValuationRun, ExactReplayEvidence, json_text
from .fund_summary import POLICY as FUND_SUMMARY_POLICY
from .bond_quote_inputs import holding_quote_key

OWNER = 'WU021_VALUATION_CURRENT'
REPLAY_OWNER = 'WU021_EXACT_REPLAY'
CALCULATOR = 'valuation-risk-publication'
VERSION = 'wu021.v1'
ACCOUNT_MODULES = ('bond', 'cash', 'equity', 'gold')


def row_data(row):
    result = {}
    for field in row._meta.concrete_fields:
        if field.name in ('created_at', 'fetched_at', 'checked_at', 'confirmed_at'):
            continue
        value = getattr(row, field.attname)
        if field.name in ('purchase_terms', 'purchase_lots', 'removed') and value is None:
            continue  # Preserve earlier immutable capture shapes verbatim.
        if isinstance(value, UUID):
            value = str(value)
        elif isinstance(value, (date, datetime)):
            value = value.isoformat()
        result[field.attname] = value
    return result


def account_inputs(owner_id):
    rows = []
    specs = ((Holding.objects.filter(owner_id=owner_id, archived_at=None), HoldingRevision, 'holding'),
        (BondHolding.objects.filter(owner_id=owner_id), BondHoldingRevision, 'holding'),
        (CashPosition.objects.filter(owner_id=owner_id), CashPositionRevision, 'position'),
        (DCAPlan.objects.filter(owner_id=owner_id).filter(
            models.Q(holding__isnull=True) | models.Q(holding__archived_at=None)), DCAPlanRevision, 'plan'))
    for identities, model, field in specs:
        for identity in identities.order_by('pk'):
            revision = current_revision(identity.pk, model, field)
            if revision is None:
                raise ValueError('ACCOUNT_REVISION_MISSING')
            if getattr(revision, 'operation', None) == 'ARCHIVE':
                continue
            if isinstance(revision, DCAPlanRevision) and revision.removed:
                continue
            revision.clean()
            entity = row_data(identity)
            if isinstance(identity, Holding):
                entity['fund_code'] = identity.fund.fund_code
            if isinstance(identity, DCAPlan):
                entity['fund_code'] = identity.fund.fund_code
            if isinstance(identity, BondHolding):
                entity['bond_code'] = identity.instrument.bond_code
            rows.append({'reference': revision.reference.to_dict(), 'data': row_data(revision), 'entity': entity})
    return sorted(rows, key=lambda x: json_text(x['reference']))


def confirmation_binding(row, *, historical=False):
    result = dict(id=str(row.pk), module=row.module, as_of_date=row.as_of_date.isoformat(),
                  content_hash=row.content_hash, generation=row.published_generation)
    if historical:
        result.update(confirmed_at=row.confirmed_at.isoformat(), source_kind=row.source_kind)
    return result


def confirmation_inputs(owner_id, *, bond_cutoff=None):
    result = []
    for module in ACCOUNT_MODULES:
        query = AccountConfirmation.objects.filter(owner_id=owner_id, module=module)
        if module == 'bond' and bond_cutoff is not None:
            day, at, generation = bond_cutoff
            query = query.filter(as_of_date__lte=day, confirmed_at__lte=at, published_generation__lte=generation)
        row = query.order_by('-published_generation').first()
        if row:
            result.append(confirmation_binding(row))
    return result


def _archived_cash_ancestry(owner_id, valuation_date, valuation_at, generation, cashflow, plans, represented):
    from functools import cache
    from .cashflow_archive import archive_cash_ancestry, archive_revision

    rows = {
        kind: model.objects.filter(holding__owner_id=owner_id, holding__archived_at__isnull=False)
        .select_related('holding', 'confirmation')
        for kind, model in (('holding_revision', HoldingRevision), ('bond_holding_revision', BondHoldingRevision))
    }

    def fields(row):
        return {field.attname: getattr(row, field.attname) for field in row._meta.concrete_fields}

    def fact(kind, row):
        return archive_revision(kind, fields(row), fields(row.holding), fields(row.confirmation))

    def roots(actual_holdings, pending_funds):
        for kind, scoped in rows.items():
            relevant = models.Q(holding_id__in={identity for entity, identity in actual_holdings if entity == kind})
            if kind == 'holding_revision':
                for module in ('equity', 'gold'):
                    relevant |= models.Q(holding__module=module,
                        holding__fund_id__in={fund for fund, asset in pending_funds if asset == module})
            for row in scoped.filter(relevant, operation='ARCHIVE', as_of_date__lte=valuation_date,
                    created_at__lte=valuation_at, confirmation__published_generation__lte=generation):
                yield fact(kind, row)

    @cache
    def lookup(kind, identity):
        row = rows[kind].filter(pk=identity).first()
        return fact(kind, row) if row is not None else None

    return archive_cash_ancestry(roots, lookup, cashflow, plans, represented, owner_id=owner_id, valuation_date=valuation_date,
                                 valuation_at=valuation_at, generation=generation)


def resolve_owner(reference):
    if reference == '__protection_scope__':
        return True
    try:
        identity = UUID(reference)
    except (ValueError, TypeError):
        return None
    capture = InputCapture.objects.filter(pk=identity).first()
    if capture is None:
        return None
    run = ValuationRun.objects.filter(capture=capture).first()
    if run is not None:
        return CurrentAssessment.objects.filter(assessment__run=run).exists()
    if CaptureClosure.objects.filter(capture=capture).exists():
        return False
    return True


def register_owners(owners):
    owners.register(OWNER, resolve_owner)
    def replay(reference):
        if reference == '__protection_scope__':
            return True
        try:
            return True if ExactReplayEvidence.objects.filter(pk=UUID(reference)).exists() else None
        except (TypeError, ValueError):
            return None
    owners.register(REPLAY_OWNER, replay)


@dataclass(frozen=True)
class HistoryWindow:
    source_id: UUID
    semantic_key: str
    start: date
    end: date
    calendar: str
    boundary_ids: tuple[UUID, ...]
    calculator: str = 'maximum_drawdown'
    required_complete: bool = True
    adjustment_basis: str = 'UNKNOWN'
    return_basis: str = 'UNKNOWN'
    calendar_version: str | None = None
    calendar_dates: tuple[date, ...] = ()


def _leaf(row, kind):
    data = row_data(row)
    source = getattr(row, 'source', None)
    source_identity = dict(id=str(source.pk), identifier=source.identifier, version=source.version) if source else None
    conflicted = False
    if kind == 'observation':
        siblings = list(Observation.objects.filter(source_id=row.source_id, semantic_key=row.semantic_key,
            as_of_date=row.as_of_date).values('id', 'previous_identity', 'payload_hash'))
        superseded = {r['previous_identity'] for r in siblings if r['previous_identity']}
        conflicted = len({r['payload_hash'] for r in siblings if r['id'] not in superseded}) > 1
    return dict(model=kind, identity=str(row.pk), data=data, leaf_hash=digest(json_text(data)),
        source_identity=source_identity, conflicted=conflicted)


def legacy_market_leaf_business_date(leaf):
    data = leaf['data']
    return leaf.get('business_date', data.get('as_of_date', data.get('document_date')))


def market_leaf_business_date(leaf):
    """Use the dated source facts captured with this exact market input."""
    fields = {
        'yield_benchmark_snapshot': ('business_date',),
        'purchase_constraint': ('effective_date', 'source_date'),
        'fund_disclosure': ('source_date',),
    }.get(leaf['model'], ())
    candidates = [leaf['data'].get(field) for field in fields]
    candidates.append(legacy_market_leaf_business_date(leaf))
    days = [date.fromisoformat(value) for value in candidates if value is not None]
    return max(days).isoformat() if days else None


def context_from(capture):
    p = json.loads(capture.context_manifest)
    def ref(value, cls=EntityRef):
        return cls.from_dict(value['$ref'])
    return CalculationContext(ref(p['strategy_version_ref']),
        tuple(ref(v, EntityRef if v['$ref']['entity_type'] == 'account_confirmation' else RevisionRef)
            for v in p['account_revision_refs']),
        tuple(ref(v) for v in p['market_observation_refs']), TechnicalConventions(**p['conventions']),
        date.fromisoformat(p['valuation_date']), datetime.fromisoformat(p['valuation_at']['$utc'].replace('Z', '+00:00')),
        p['calculator_name'], p['calculator_version'])


def validate_managed_strategy(owner_id, strategy_version_id):
    """Check the account and current strategy within the caller's business write."""
    from django.contrib.auth import get_user_model
    from pam.authentication import managed_accounts
    from pam.strategy.service import current_activation

    if managed_accounts.enabled():
        if not get_user_model().objects.filter(pk=owner_id, pk__in=managed_accounts.investor_ids()).exists():
            raise ValueError('FORMAL_ACCOUNT_UNAVAILABLE')
        if current_activation(owner_id=owner_id).strategy_version_id != strategy_version_id:
            raise ValueError('FORMAL_STRATEGY_CHANGED')


def capture_inputs(*, owner_id, strategy_version_id, valuation_date, valuation_at, owners,
                   observation_ids=(), bond_quote_ids=(), bond_revision_ids=(), constraint_ids=(),
                   bond_metric_ids=(),bond_metrics_enabled=False,fund_disclosure_ids=(),
                   windows=(), data_status=None, data_status_reason=None, execution_policy=(),
                   expected_generation=None, expected_market_generation=None,
                   calculation_closure_enabled=False, yield_benchmark_id=None,
                   nav_disclosure_policy=None, financial_state_enabled=False,
                   active_nav_only=False):
    """Return an immutable persisted capture only after exact inputs are protected.

    Callers choose explicit market IDs. History queries and their boundary pins
    occur in this same writer boundary; there is no read-then-pin gap.
    """
    if type(financial_state_enabled) is not bool:
        raise ValueError('FINANCIAL_POLICY_BOOLEAN')
    require_utc(valuation_at)
    if type(calculation_closure_enabled) is not bool:
        raise ValueError('CALCULATION_CLOSURE_BOOLEAN')
    if yield_benchmark_id is not None and not calculation_closure_enabled:
        raise ValueError('YIELD_CLOSURE_POLICY_REQUIRED')
    if type(bond_metrics_enabled)is not bool:raise ValueError('BOND_METRIC_POLICY_BOOLEAN')
    if bond_metrics_enabled:
        from .bonds.market_metrics import PORTFOLIO_POLICY, VERSION as bond_policy
        policy_manifest = {'bond_metric_policy_version': bond_policy, 'bond_portfolio_policy': PORTFOLIO_POLICY}
    else:policy_manifest={}
    from .purchase_scope import POLICY as PURCHASE_SCOPE_POLICY
    policy_manifest['purchase_scope_policy'] = PURCHASE_SCOPE_POLICY
    policy_manifest['fund_summary_policy'] = FUND_SUMMARY_POLICY
    if type(active_nav_only) is not bool:
        raise ValueError('ACTIVE_NAV_POLICY_BOOLEAN')
    if active_nav_only:
        policy_manifest['active_nav_only'] = True
    if nav_disclosure_policy is not None:
        from pam.market.nav_disclosure_policy import NOT_ASSESSED
        if type(nav_disclosure_policy) is not str or nav_disclosure_policy != NOT_ASSESSED:
            raise ValueError('NAV_DISCLOSURE_POLICY')
        policy_manifest['nav_disclosure_policy'] = nav_disclosure_policy
    if type(valuation_date) is not date or data_status not in ('FRESH', 'STALE', 'MISSING', 'CONFLICT'):
        raise ValueError('Explicit valuation date and data classification required.')
    if data_status_reason is not None:
        if type(data_status_reason) is not str or re.fullmatch('[A-Z][A-Z0-9_]{0,99}', data_status_reason) is None:
            raise ValueError('Closed input data status reason required.')
        policy_manifest['data_status_reason'] = data_status_reason
    if not isinstance(windows, tuple) or len(windows) > 32 or any(not isinstance(w, HistoryWindow) for w in windows):
        raise ValueError('Typed immutable windows required.')
    for values in (observation_ids, bond_quote_ids, bond_revision_ids, constraint_ids,bond_metric_ids,fund_disclosure_ids):
        if not isinstance(values, tuple) or len(values) > 1024 or len(set(values)) != len(values):
            raise ValueError('Bounded unique exact input identities required.')
    identity = uuid4()
    def capture():
        validate_managed_strategy(owner_id, strategy_version_id)
        register_owners(owners)
        generation = read_generation()
        market_generation = MarketState.objects.values_list('data_generation', flat=True).get(pk=1)
        if ((expected_generation is not None and (type(expected_generation) is not int or generation != expected_generation))
                or (expected_market_generation is not None and (type(expected_market_generation) is not int
                    or market_generation != expected_market_generation))):
            raise ValueError('TRIAL_INPUT_GENERATION_CHANGED')
        strategy = StrategyVersion.objects.get(pk=strategy_version_id)
        config = configuration(strategy)
        accounts = account_inputs(owner_id)
        if strategy.schema_version == 4:
            from .capital_state import capture_capital
            from .asymmetric_capital import ROUND_37
            # Always mark new captures. Null history and FMSA also occur in v3.4.0.
            policy_manifest['capital_ruleset'] = ROUND_37
            policy_manifest['capital_state'] = capture_capital(owner_id, valuation_date, valuation_at, accounts)
        from pam.accounts.cashflow import snapshot_cashflow
        from pam.accounts.dca_effects import capture_effects
        cashflow = (snapshot_cashflow(owner_id, valuation_date, valuation_at=valuation_at)
            if calculation_closure_enabled or financial_state_enabled else None)
        deductions = capture_effects(owner_id, accounts, valuation_date, valuation_at,
            cashflow=cashflow if calculation_closure_enabled else None)
        if deductions is not None:
            policy_manifest['dca_deduction_effects'] = deductions
        confirmations = confirmation_inputs(owner_id,
            bond_cutoff=(valuation_date, valuation_at, generation) if financial_state_enabled else None)
        if financial_state_enabled:
            from pam.accounts.financial_state import snapshot_financial_state, POLICY as FINANCE_POLICY
            from .liabilities import COVERAGE_POLICY, POLICY as LIABILITY_FORECAST_POLICY
            policy_manifest.update(financial_state_policy=FINANCE_POLICY,
                liability_forecast_policy=LIABILITY_FORECAST_POLICY,
                coverage_evidence_policy=COVERAGE_POLICY,
                financial_state=snapshot_financial_state(owner_id,valuation_date,valuation_at),settled_bond_coupons=[])
            from pam.accounts.dca_schedule import capture_budget, consumed_accrual_days
            from pam.accounts.financial_state import add_months
            captured_state=policy_manifest['financial_state']
            debts=[] if captured_state is None else captured_state['payload']['liabilities']
            horizon=max([valuation_date]+[date.fromisoformat(d['schedule']['rows'][-1]['date']) if 'schedule' in d
                else add_months(date.fromisoformat(d['first_due']),d['count']-1) for d in debts])
            consumed = consumed_accrual_days(owner_id, events=cashflow['events'], captured_at=valuation_at,
                through=valuation_date) if calculation_closure_enabled else None
            policy_manifest['dca_budget']=capture_budget(owner_id,valuation_date,captured_at=valuation_at,
                events=cashflow['events'],end=horizon,consumed=consumed)
            policy_manifest['bond_presentation_policy']='BOND_PRESENTATION_V1'
        if calculation_closure_enabled:
            from pam.accounts.cashflow import pending_actual_changes
            from .cashflow_archive import ARCHIVED_CASH_POLICY
            from .closure_inputs import CASH_BRIDGE_POLICY, POLICY, cash_bridge
            policy_manifest.update(calculation_closure_policy=POLICY, cashflow=cashflow,
                cash_bridge_policy=CASH_BRIDGE_POLICY, cash_bridge=cash_bridge(
                    cashflow, valuation_date, deductions or {}, policy_manifest.get('dca_budget')))
            selected_revisions = {a['reference']['id'] for a in accounts}
            wanted = {r['actual_revision_id'] for r in policy_manifest['cashflow']['events']
                if r['actual_revision_id']}
            # A later confirmed revision may legitimately supersede the exact
            # revision that settled a simulation. Only a proven ancestor counts.
            represented = wanted & selected_revisions
            for account in accounts:
                model = {'holding_revision': HoldingRevision,
                    'bond_holding_revision': BondHoldingRevision}.get(account['reference']['entity_type'])
                if model is None or not wanted - represented:
                    continue
                previous = account['data'].get('previous_revision_id')
                for _ in range(1024):
                    if not previous:
                        break
                    if previous in wanted:
                        represented.add(previous)
                    previous = model.objects.filter(pk=previous).values_list('previous_revision_id', flat=True).first()
                    previous = str(previous) if previous else None
                else:
                    raise ValueError('CASHFLOW_RECONCILIATION_CHAIN_BOUND')
            if financial_state_enabled:
                from pam.accounts.monthly_expenses import RECURRING_POLICY
                from pam.market.fx_rates import captured_fx_rate
                policy_manifest['expense_budget_policy'] = RECURRING_POLICY
                policy_manifest['fx_rate'] = captured_fx_rate(valuation_date, captured_by=valuation_at)
                from pam.accounts.financial_state import coupon_receipts
                policy_manifest['settled_bond_coupons']=coupon_receipts(policy_manifest['cashflow']['events'],valuation_date,
                    lambda identity: BondHoldingRevision.objects.filter(pk=identity,holding__owner_id=owner_id).values_list('holding__instrument__bond_code',flat=True).first())
            plans = {str(r.pk): {'fund_id': str(r.fund_id), 'module': r.module}
                for r in DCAPlan.objects.filter(owner_id=owner_id,
                    pk__in=[r['plan_id'] for r in policy_manifest['cashflow']['events'] if r['plan_id']])}
            pending_accounts = accounts
            if policy_manifest.get('liability_forecast_policy') == ARCHIVED_CASH_POLICY:
                historical, archived = _archived_cash_ancestry(
                    owner_id, valuation_date, valuation_at, generation, policy_manifest['cashflow'], plans, represented)
                represented.update(historical)
                pending_accounts = [*accounts, *archived]
            policy_manifest['cashflow_actual_revisions'] = sorted(represented)
            revision_cache = {}
            def lookup_cash_revision(identity):
                if identity not in revision_cache:
                    row = HoldingRevision.objects.filter(pk=identity, holding__owner_id=owner_id).values(
                        'previous_revision_id', 'units_scaled', 'total_cost_minor',
                        'confirmation__published_generation').first()
                    revision_cache[identity] = ({
                        'previous_revision_id': str(row['previous_revision_id']) if row['previous_revision_id'] else None,
                        'units_scaled': row['units_scaled'], 'total_cost_minor': row['total_cost_minor'],
                        'published_generation': row['confirmation__published_generation']} if row else None)
                return revision_cache[identity]
            policy_manifest['cashflow_pending_actual_changes'] = pending_actual_changes(
                policy_manifest['cashflow'], plans, pending_accounts, lookup_cash_revision)
        leaves, refs, rows_by_id = [], [], {}
        if yield_benchmark_id is not None:
            from pam.market.yield_models import YieldBenchmarkSnapshot
            benchmark = YieldBenchmarkSnapshot.objects.get(pk=yield_benchmark_id)
            benchmark.clean()
            if benchmark.business_date > valuation_date or benchmark.captured_at > valuation_at:
                raise ValueError('YIELD_CAPTURE_LOOKAHEAD')
            leaves.append(_leaf(benchmark, 'yield_benchmark_snapshot'))
            refs.append(EntityRef('yield_benchmark_observation', benchmark.pk, 1))
        disclosure_groups=[]
        for ids, model, kind in ((observation_ids, Observation, 'observation'),
                (bond_quote_ids, BondQuoteSide, 'bond_quote_side'),
                (bond_revision_ids, BondInstrumentRevision, 'bond_instrument_revision'),
                (constraint_ids, PurchaseConstraintObservation, 'purchase_constraint'),
                (fund_disclosure_ids, FundDisclosure, 'fund_disclosure')):
            rows = list(model.objects.filter(pk__in=ids).order_by('pk'))
            if len(rows) != len(ids):
                raise ValueError('EXACT_MARKET_INPUT_MISSING')
            for row in rows:
                row.clean()
                if kind == 'bond_quote_side':
                    from pam.market.bond_quote_store import accepted_quote
                    row = accepted_quote(row.pk)
                    data = _leaf(row, kind)
                    data['source_id'] = str(row.snapshot.source_id)
                    data['source_identifier'] = row.snapshot.source.identifier
                    data['source_version'] = row.snapshot.source.version
                    data['business_date'] = row.snapshot.quote_date.isoformat()
                    refs.append(EntityRef('bond_quote_observation', row.pk, 1))
                else:
                    data = _leaf(row, kind)
                    if kind == 'observation':
                        rows_by_id[row.pk] = row
                        refs.append(EntityRef(row.kind + '_observation', row.pk, row.schema_version))
                    elif kind == 'purchase_constraint':
                        refs.append(EntityRef('purchase_constraint_observation', row.pk, 1))
                    elif kind == 'fund_disclosure':
                        from pam.market.fund_disclosure_store import MONITOR_PAYLOAD_KIND
                        if (row.kind!='ANNOUNCEMENT' or row.observed_at>valuation_at
                                or row.payload.get('kind')==MONITOR_PAYLOAD_KIND):
                            raise ValueError('FUND_DISCLOSURE_CAPTURE_LOOKAHEAD_OR_KIND')
                        refs.append(EntityRef('fund_disclosure_observation', row.pk, 1))
                        from pam.market.retention import _pin_body
                        group=uuid4()
                        for body in (row.evidence.body_id,row.catalog_evidence.body_id):
                            _pin_body(OWNER,str(identity),body,pin_class='CURRENT_CALCULATION',
                                reason='Exact captured fund notice/catalog originals',durable=False,group=group)
                        disclosure_groups.append(group)
                leaves.append(data)
        fx_rate = policy_manifest.get('fx_rate')
        if fx_rate and UUID(fx_rate['observation_id']) not in rows_by_id:
            row = Observation.objects.get(pk=fx_rate['observation_id'])
            row.clean()
            rows_by_id[row.pk] = row
            refs.append(EntityRef('fx_observation', row.pk, row.schema_version))
            leaves.append(_leaf(row, 'observation'))
        if bond_metric_ids:
            from pam.market.models import BondMetricSnapshot
            from pam.market.retention import _pin_body
            metric_rows=list(BondMetricSnapshot.objects.filter(pk__in=bond_metric_ids).select_related(
                'quote__snapshot__source','quote__snapshot__raw_evidence','reference__evidence'))
            if len(metric_rows)!=len(bond_metric_ids):raise ValueError('EXACT_BOND_METRIC_MISSING')
            held_keys = {holding_quote_key(a['entity']) for a in accounts
                         if a['reference']['entity_type'] == 'bond_holding_revision'}
            metric_groups=[]
            for row in metric_rows:
                row.clean()
                quote_key = row.quote.snapshot.source.identifier, row.quote.instrument_code
                if row.quote_id not in bond_quote_ids or quote_key not in held_keys:
                    raise ValueError('BOND_METRIC_CAPTURE_QUOTE_OR_HOLDING_MISMATCH')
                if row.computed_at>valuation_at:raise ValueError('BOND_METRIC_CAPTURE_LOOKAHEAD')
                data=_leaf(row,'bond_metric_snapshot');data['source_id']=str(row.quote.snapshot.source_id)
                data['business_date']=str(row.quote.snapshot.quote_date);leaves.append(data)
                refs.append(EntityRef('bond_metric_observation',row.pk,1))
                bodies={row.quote.snapshot.raw_evidence.body_id}
                if row.reference_id:bodies.add(row.reference.evidence.body_id)
                group=uuid4()
                for body in bodies:
                    _pin_body(OWNER,str(identity),body,pin_class='CURRENT_CALCULATION',
                        reason='Exact captured bond metric source originals',durable=False,group=group)
                metric_groups.append(group)
        else:metric_groups=[]
        window_payloads, groups = [], []
        groups.extend(metric_groups+disclosure_groups)
        for window in sorted(windows, key=lambda w: (str(w.source_id), w.semantic_key, w.start, w.end)):
            if not window.boundary_ids or window.calculator != 'maximum_drawdown' or window.end > valuation_date:
                raise ValueError('Explicit actual calculator/window boundaries required.')
            selected = list(Observation.objects.filter(source_id=window.source_id, semantic_key=window.semantic_key,
                as_of_date__gte=window.start, as_of_date__lte=window.end).order_by('as_of_date', 'pk')[:1025])
            if len(selected) > 1024 or len(rows_by_id) + len(selected) > 2048:
                raise ValueError('HISTORY_INPUT_BOUND_EXCEEDED')
            boundary = list(Observation.objects.filter(pk__in=window.boundary_ids))
            if len(boundary) != len(set(window.boundary_ids)) or any(
                    r.source_id != window.source_id or r.semantic_key != window.semantic_key for r in boundary):
                raise ValueError('WINDOW_BOUNDARY_MISMATCH')
            for row in (*selected, *boundary):
                row.clean()
                if row.calendar_id != window.calendar:
                    raise ValueError('WINDOW_CALENDAR_MISMATCH')
                if row.pk not in rows_by_id:
                    leaves.append(_leaf(row, 'observation'))
                    refs.append(EntityRef(row.kind + '_observation', row.pk, row.schema_version))
                    rows_by_id[row.pk] = row
            series_id = uuid5(NAMESPACE_URL, json_text([str(window.source_id), window.semantic_key,
                window.start.isoformat(), window.end.isoformat()]))
            refs.append(EntityRef('investment_series', series_id, 1))
            window_payloads.append(dict(source_id=str(window.source_id), semantic_key=window.semantic_key,
                start=window.start.isoformat(), end=window.end.isoformat(), calendar=window.calendar,
                required_complete=window.required_complete, calculator=window.calculator,
                boundary_ids=sorted(str(x) for x in window.boundary_ids),
                sample_ids=[str(r.pk) for r in selected], series_id=str(series_id),
                adjustment_basis=window.adjustment_basis, return_basis=window.return_basis,
                calendar_version=window.calendar_version,
                calendar_dates=[d.isoformat() for d in window.calendar_dates],
                history_complete=bool(window.calendar_version and window.calendar_dates) and
                    {r.as_of_date for r in selected} == set(window.calendar_dates) and
                    len(selected) == len(window.calendar_dates)))
            groups.append(declare_window(OWNER, str(identity), window.source_id, window.semantic_key,
                window.start, window.end, window.calendar, window.boundary_ids, required_complete=window.required_complete))
        if rows_by_id:
            groups.append(pin_inputs(OWNER, str(identity), tuple(rows_by_id), pin_class='CURRENT_CALCULATION',
                reason='Exact WU021 current/in-flight input', durable=False))
        revisions = tuple(RevisionRef.from_dict(a['reference']) for a in accounts)
        if deductions is not None:
            revisions += tuple(RevisionRef('dca_deduction_revision', UUID(row['id']), 1)
                for fund in deductions['funds'].values()
                for row in (fund['pending_ref'], fund['confirmed_ref']) if row is not None)
        if policy_manifest['fund_summary_policy']:
            revisions += tuple(EntityRef('account_confirmation', UUID(item['id']), 1)
                for item in confirmations if item['module'] in ('equity', 'gold'))
        if financial_state_enabled and policy_manifest['financial_state']:
            revisions += (RevisionRef('financial_state_revision',UUID(policy_manifest['financial_state']['id']),1),)
        # WU011 explicitly includes market convention revisions in the revision
        # vector. The separate manifest preserves their true market classification.
        revisions += tuple(RevisionRef('bond_instrument_revision', UUID(l['identity']), 1)
            for l in leaves if l['model'] == 'bond_instrument_revision')
        if calculation_closure_enabled:
            from .closure_inputs import capture_cashflow_evidence
            checkpoint, evidence = capture_cashflow_evidence(policy_manifest['cashflow'], valuation_date,
                                                             MAX_REFERENCES - len(revisions))
            if checkpoint:
                policy_manifest['cashflow_checkpoint'] = checkpoint
            revisions += tuple(RevisionRef('cashflow_event_revision', UUID(row['id']), 1) for row in evidence)
        captured_status = 'CONFLICT' if any(l['conflicted'] for l in leaves) else data_status
        if captured_status == 'CONFLICT' and data_status_reason is not None:
            policy_manifest['data_status_reason'] = 'UNRESOLVED_CONFLICT'
        profile = digest(json_text(dict(market_generation=market_generation,
            data_status=captured_status, execution_policy=sorted([list(p) for p in execution_policy]),
            windows=window_payloads, selected_observation_ids=sorted(str(i) for i in observation_ids),**policy_manifest)))
        context = CalculationContext(strategy.reference, revisions, tuple(refs), TechnicalConventions(),
            valuation_date, valuation_at, CALCULATOR, VERSION + '.' + profile)
        manifest = json_text(dict(owner_id=owner_id, strategy_id=str(strategy.pk), strategy_hash=strategy.content_hash,
            strategy_configuration=config, generation=generation, market_generation=market_generation,
            context_hash=context.input_hash,
            accounts=accounts, confirmations=confirmations,
            market=sorted(leaves, key=lambda l: (l['model'], l['identity'])), windows=window_payloads,
            selected_observation_ids=sorted(str(i) for i in observation_ids),
            data_status=captured_status, execution_policy=sorted([list(p) for p in execution_policy]),**policy_manifest))
        return InputCapture.objects.create(id=identity, owner_id=owner_id, strategy_version=strategy,
            generation=generation, valuation_date=valuation_date, valuation_at=valuation_at,
            context_manifest=context.canonical_manifest, context_hash=context.input_hash,
            manifest=manifest, input_hash=digest(manifest), pin_groups=[str(g) for g in groups])
    return run_short_write(capture)


def release_capture(capture_id, owners, *, reason):
    """Explicit abandonment only. Active current publications may never be closed."""
    def close():
        capture = InputCapture.objects.get(pk=capture_id)
        if CurrentAssessment.objects.filter(assessment__run__capture=capture).exists():
            raise ValueError('CURRENT_CAPTURE_CANNOT_BE_RELEASED')
        CaptureClosure.objects.get_or_create(capture=capture, defaults={'reason': reason})
    run_short_write(close)
    return release_superseded(capture_id, owners)


def release_superseded(capture_id, owners):
    capture = InputCapture.objects.get(pk=capture_id)
    if resolve_owner(str(capture_id)) is not False:
        return False
    for group in capture.pin_groups:
        release_pin_group(UUID(group), OWNER, 'Superseded or explicitly discarded WU021 capture', owners)
    return True


def exact_replay_available(run_id):
    run = ValuationRun.objects.get(pk=run_id)
    evidence = ExactReplayEvidence.objects.filter(run=run)
    released = set(PinRelease.objects.values_list('group', flat=True))
    return any(all(UUID(g) not in released for g in e.pin_groups) for e in evidence)


def pin_exact_replay(run_id, owners, *, authorization_reference):
    if not authorization_reference.strip():
        raise ValueError('Explicit historical evidence reference required.')
    def save():
        register_owners(owners)
        run = ValuationRun.objects.get(pk=run_id)
        manifest = json.loads(run.input_manifest)
        identity = uuid4()
        ids,metric_bodies = [],set()
        for leaf in manifest['market']:
            if leaf['model']=='fund_disclosure':
                row=FundDisclosure.objects.select_related('evidence','catalog_evidence').get(pk=leaf['identity'])
                row.clean()
                if digest(json_text(row_data(row)))!=leaf['leaf_hash']:raise ValueError('EXACT_REPLAY_INPUT_CHANGED')
                metric_bodies.update((row.evidence.body_id,row.catalog_evidence.body_id))
            if leaf['model']=='bond_metric_snapshot':
                from pam.market.models import BondMetricSnapshot
                row=BondMetricSnapshot.objects.select_related('quote__snapshot__raw_evidence','quote__snapshot__source','reference__evidence').get(pk=leaf['identity'])
                row.clean()
                if digest(json_text(row_data(row)))!=leaf['leaf_hash']:raise ValueError('EXACT_REPLAY_INPUT_CHANGED')
                metric_bodies.add(row.quote.snapshot.raw_evidence.body_id)
                if row.reference_id:metric_bodies.add(row.reference.evidence.body_id)
            if leaf['model'] != 'observation':
                continue
            row = Observation.objects.get(pk=leaf['identity'])
            if digest(json_text(row_data(row))) != leaf['leaf_hash']:
                raise ValueError('EXACT_REPLAY_INPUT_CHANGED')
            ids.append(row.pk)
        groups = []
        if ids:
            groups.append(pin_inputs(REPLAY_OWNER, str(identity), tuple(ids), pin_class='EXPLICIT_HISTORICAL_EVIDENCE',
                reason=authorization_reference, durable=True))
        if metric_bodies:
            from pam.market.retention import _pin_body
            group=uuid4()
            for body in metric_bodies:
                _pin_body(REPLAY_OWNER,str(identity),body,pin_class='EXPLICIT_HISTORICAL_EVIDENCE',
                    reason=authorization_reference,durable=True,group=group)
            groups.append(group)
        return ExactReplayEvidence.objects.create(id=identity, run=run,
            authorization_reference=authorization_reference, pin_groups=[str(g) for g in groups])
    return run_short_write(save)
