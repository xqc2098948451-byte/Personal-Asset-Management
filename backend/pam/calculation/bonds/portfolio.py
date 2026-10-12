"""Pure portfolio aggregation, explicit coverage and caller-versioned controls.

Prices/yields are supplied WU-010 results, never invented from account cost.
Future contract cashflows are nominal contract facts, not received cash or FX forecasts.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pam.calculation.context import (CalculationContext, CalculatedMetric, InputDate, Reason,
    arithmetic, canonical_json, digest, make_metric, require_bool, require_date,
    require_decimal, ordered_refs)
from pam.calculation.valuation import FXReference, currency
from pam.core.references import EntityRef, RevisionRef, SourceRef
from pam.risk.rules import (Applicability, DataStatus, DependencyInput, IntervalRule,
    IntervalTarget, InvestmentRiskStatus, RiskDomain, RuleDefinition, RuleEvaluation,
    YTMMode, aggregate_data_status, evaluate_interval)
from pam.strategy.schema import BOND_TYPES
from .contracts import (BondCalculationInput, SingleBondMetrics, PriceBasis,
    QuoteSide, PRICE_UNIT_PER_100)
from .quantlib_adapter import normalized_cashflows, redemption_payment_date, QuantLibAdapterError

VERSION = 'wu-011.v1'
ZERO, ONE = Decimal(0), Decimal(1)
MAX_POSITIONS = 256
MAX_SAMPLES = 1024


def _vector(items, kind, maximum):
    if not isinstance(items, tuple) or len(items) > maximum or any(not isinstance(x, kind) for x in items):
        raise ValueError('Bounded immutable typed vector required.')


def _version(ref, kind):
    if not isinstance(ref, EntityRef) or ref.entity_type != kind or ref.version is None:
        raise ValueError('Explicit versioned ' + kind + ' reference required.')


def _nonnegative(value):
    require_decimal(value)
    if value < 0:
        raise ValueError('Nonnegative configuration required.')


@dataclass(frozen=True)
class YieldReconciliation:
    """Explicit technical comparison bound/evidence; not a yield target default."""
    tolerance: Decimal
    explanation: str | None
    reference: SourceRef

    def __post_init__(self):
        _nonnegative(self.tolerance)
        if not isinstance(self.reference, SourceRef) or self.reference.version is None:
            raise ValueError('Versioned reconciliation evidence required.')
        if self.explanation is not None and (not isinstance(self.explanation, str)
                or not self.explanation.strip() or len(self.explanation) > 1024):
            raise ValueError('Bounded explicit discrepancy explanation required.')


@dataclass(frozen=True)
class LiquidityEvidence:
    client_sell: Decimal | None
    client_buy: Decimal | None
    price_unit: str | None
    price_basis: PriceBasis | None
    as_of_date: date | None
    verified: bool
    account_coverage: Decimal | None

    def __post_init__(self):
        require_bool(self.verified)
        for value in (self.client_sell, self.client_buy, self.account_coverage):
            if value is not None:
                _nonnegative(value)
        if self.account_coverage is not None and self.account_coverage > ONE:
            raise ValueError('Coverage must be an explicit fraction.')
        if self.as_of_date is not None:
            require_date(self.as_of_date)
        if self.price_basis is not None and not isinstance(self.price_basis, PriceBasis):
            raise TypeError('Typed liquidity price basis required.')


@dataclass(frozen=True)
class LiquidityConfiguration:
    maximum_spread_fraction: Decimal
    minimum_account_coverage: Decimal

    def __post_init__(self):
        for value in (self.maximum_spread_fraction, self.minimum_account_coverage):
            _nonnegative(value)
        if self.minimum_account_coverage > ONE:
            raise ValueError('Coverage threshold is a fraction.')


@dataclass(frozen=True)
class MedianConfiguration:
    currency: str
    bond_types: tuple[str, ...]
    maturity_lower_years: Decimal
    maturity_upper_years: Decimal
    minimum_sample_size: int
    lower_tolerance: Decimal | None
    upper_tolerance: Decimal | None

    def __post_init__(self):
        currency(self.currency)
        _vector(self.bond_types, str, len(BOND_TYPES))
        if not self.bond_types or len(set(self.bond_types)) != len(self.bond_types) or any(x not in BOND_TYPES for x in self.bond_types):
            raise ValueError('Explicit comparable bond types required.')
        for value in (self.maturity_lower_years, self.maturity_upper_years):
            _nonnegative(value)
        if self.maturity_lower_years > self.maturity_upper_years:
            raise ValueError('Reversed comparable term interval.')
        if type(self.minimum_sample_size) is not int or not 1 <= self.minimum_sample_size <= 100000:
            raise ValueError('Bounded positive minimum sample size required.')
        for value in (self.lower_tolerance, self.upper_tolerance):
            if value is not None:
                _nonnegative(value)


@dataclass(frozen=True)
class MedianSample:
    observation_ref: EntityRef
    source_ref: SourceRef
    currency: str
    bond_type: str
    maturity_date: date
    ytm: Decimal
    as_of_date: date
    data_status: DataStatus
    reliable: bool

    def __post_init__(self):
        _version(self.observation_ref, 'bond_quote_observation')
        if not isinstance(self.source_ref, SourceRef) or self.source_ref.entity_type != 'market_source':
            raise ValueError('Explicit market source required.')
        currency(self.currency)
        if self.bond_type not in BOND_TYPES or not isinstance(self.data_status, DataStatus):
            raise ValueError('Known bond type and typed freshness required.')
        require_date(self.maturity_date)
        require_date(self.as_of_date)
        require_decimal(self.ytm)
        require_bool(self.reliable)


@dataclass(frozen=True)
class StrategyParameters:
    """Pure consumed configuration. Persistence belongs to the strategy/API WUs.

    No missing threshold/bin/reference receives a business default. The caller
    must supply values from the stated immutable configuration and retain its hash.
    """
    strategy_version_ref: EntityRef
    duration_target: IntervalTarget | None
    ytm_mode: YTMMode | None
    ytm_target: IntervalTarget | None
    median: MedianConfiguration | None
    maturity_boundaries_calendar_days: tuple[int, ...] | None
    liquidity: LiquidityConfiguration | None

    def __post_init__(self):
        _version(self.strategy_version_ref, 'strategy_version')
        for target, unit in ((self.duration_target, 'YEARS'), (self.ytm_target, 'DECIMAL_RATE')):
            if target is not None and (not isinstance(target, IntervalTarget) or target.unit != unit):
                raise ValueError('Control target unit mismatch.')
        if self.ytm_mode is not None and not isinstance(self.ytm_mode, YTMMode):
            raise TypeError('Typed YTM mode required.')
        if self.median is not None and not isinstance(self.median, MedianConfiguration):
            raise TypeError('Typed median configuration required.')
        if self.liquidity is not None and not isinstance(self.liquidity, LiquidityConfiguration):
            raise TypeError('Typed liquidity configuration required.')
        if self.ytm_mode != YTMMode.FIXED_RANGE and self.ytm_target is not None:
            raise ValueError('Fixed interval belongs only to FIXED_RANGE mode.')
        if self.ytm_mode != YTMMode.MARKET_MEDIAN and self.median is not None:
            raise ValueError('Comparable sample configuration belongs only to MARKET_MEDIAN.')
        bounds = self.maturity_boundaries_calendar_days
        if bounds is not None and (not isinstance(bounds, tuple) or not 1 <= len(bounds) <= 64
                or any(type(x) is not int or not 0 < x <= 146100 for x in bounds)
                or any(a >= b for a, b in zip(bounds, bounds[1:]))):
            raise ValueError('Strictly increasing explicit calendar-day boundaries required.')


@dataclass(frozen=True)
class BondPosition:
    revision_ref: RevisionRef
    account_as_of_date: date
    bond_type: str
    calculation: BondCalculationInput
    metrics: SingleBondMetrics
    quote_ref: EntityRef
    source_ref: SourceRef
    data_status: DataStatus
    reliable: bool
    fx: FXReference | None
    liquidity: LiquidityEvidence | None
    reconciliation: YieldReconciliation | None

    def __post_init__(self):
        _version(self.revision_ref, 'bond_position_revision')
        _version(self.quote_ref, 'bond_quote_observation')
        if not isinstance(self.source_ref, SourceRef) or self.source_ref.entity_type != 'market_source':
            raise ValueError('Market source provenance required.')
        require_date(self.account_as_of_date)
        require_bool(self.reliable)
        if self.bond_type not in BOND_TYPES or not isinstance(self.data_status, DataStatus):
            raise ValueError('Known bond type and explicit data status required.')
        if not isinstance(self.calculation, BondCalculationInput) or not isinstance(self.metrics, SingleBondMetrics):
            raise TypeError('Typed WU-010 input and metrics required.')
        if (self.metrics.input_hash != self.calculation.input_hash
                or self.metrics.input_manifest != self.calculation.canonical_manifest):
            raise ValueError('Single metrics do not bind the stated conventions/quote input.')
        quote = self.calculation.quote
        if any(getattr(self.metrics, name).value is not None for name in
                ('market_value', 'dirty_price_per_100', 'calculated_ytm', 'modified_duration', 'dv01')) and (
                quote.price_per_100 is None or quote.basis is None
                or quote.price_unit != PRICE_UNIT_PER_100 or quote.side != QuoteSide.CLIENT_SELL):
            raise ValueError('Known derived metrics contradict necessary source quote facts.')
        for field, unit in (('market_value', self.calculation.terms.currency), ('calculated_ytm', 'DECIMAL_RATE'),
                ('official_ytm', 'DECIMAL_RATE'), ('modified_duration', 'YEARS'),
                ('dv01', f'{self.calculation.terms.currency}_PER_1BP')):
            metric = getattr(self.metrics, field)
            if metric.unit != unit or metric.as_of_date != self.calculation.quote.as_of_date:
                raise ValueError('Single metric date/unit mismatch.')
        if self.metrics.official_ytm.value != self.calculation.quote.official_ytm:
            raise ValueError('Official quote must be preserved exactly.')
        if self.metrics.market_value.value is not None and self.metrics.market_value.value < ZERO:
            raise ValueError('Negative dirty market value is unsupported.')
        for value, kind in ((self.fx, FXReference), (self.liquidity, LiquidityEvidence), (self.reconciliation, YieldReconciliation)):
            if value is not None and not isinstance(value, kind):
                raise TypeError('Typed optional bond evidence required.')


@dataclass(frozen=True)
class BondPortfolioInput:
    context: CalculationContext
    positions: tuple[BondPosition, ...]
    controls: StrategyParameters
    median_samples: tuple[MedianSample, ...]
    account_coverage_complete: bool

    def __post_init__(self):
        if not isinstance(self.context, CalculationContext) or not isinstance(self.controls, StrategyParameters):
            raise TypeError('Typed context and controls required.')
        _vector(self.positions, BondPosition, MAX_POSITIONS)
        _vector(self.median_samples, MedianSample, MAX_SAMPLES)
        require_bool(self.account_coverage_complete)
        if self.controls.strategy_version_ref != self.context.strategy_version_ref:
            raise ValueError('Controls must use the same explicit context strategy version.')
        for vector, field in ((self.positions, 'revision_ref'), (self.median_samples, 'observation_ref')):
            identities = [(getattr(x, field).entity_type, getattr(x, field).id) for x in vector]
            if len(set(identities)) != len(identities):
                raise ValueError('Duplicate portfolio input identity.')
        for p in self.positions:
            for ref in (p.revision_ref, p.calculation.conventions_revision_ref, p.quote_ref, p.source_ref):
                self.context.require_ref(ref)
            if p.account_as_of_date > self.context.valuation_date or p.calculation.evaluation_date != self.context.valuation_date:
                raise ValueError('One valuation date/context required; future account facts rejected.')
            if p.calculation.quote.side != QuoteSide.CLIENT_SELL:
                raise ValueError('Portfolio valuation requires the explicit client sell basis.')
            if p.fx is not None:
                for ref in (p.fx.observation_ref, p.fx.source_ref):
                    if ref is not None:
                        self.context.require_ref(ref)
            if p.reconciliation is not None:
                self.context.require_ref(p.reconciliation.reference)
        for sample in self.median_samples:
            self.context.require_ref(sample.observation_ref)
            self.context.require_ref(sample.source_ref)


@dataclass(frozen=True)
class PositionCoverage:
    revision_ref: RevisionRef
    bond_type: str
    currency: str
    face_amount: Decimal
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PortfolioCoverage:
    complete: bool
    total_positions: int
    total_face: CalculatedMetric
    face_by_currency: tuple[tuple[str, Decimal], ...]
    known_market_value: CalculatedMetric
    positions: tuple[PositionCoverage, ...]


@dataclass(frozen=True)
class BondContribution:
    revision_ref: RevisionRef
    market_weight: CalculatedMetric
    duration_contribution: CalculatedMetric
    duration_percentage: CalculatedMetric
    absolute_dv01: CalculatedMetric
    dv01_percentage: CalculatedMetric


@dataclass(frozen=True)
class YieldComparison:
    revision_ref: RevisionRef
    official: Decimal | None
    calculated: Decimal | None
    difference: Decimal | None
    data_status: DataStatus
    reason: str


@dataclass(frozen=True)
class MaturityBucket:
    currency: str
    lower_calendar_days: int | None
    upper_calendar_days: int | None
    face_amount: Decimal
    position_refs: tuple[RevisionRef, ...]


@dataclass(frozen=True)
class MaturityStructure:
    complete: bool
    boundaries_calendar_days: tuple[int, ...] | None
    configuration_ref: EntityRef
    buckets: tuple[MaturityBucket, ...]
    reason: str | None


@dataclass(frozen=True)
class ContractCashflow:
    payment_date: date
    currency: str
    coupon: Decimal
    principal: Decimal
    provenance: tuple[EntityRef, ...]
    received: bool = False


@dataclass(frozen=True)
class ContractCashflows:
    complete: bool
    items: tuple[ContractCashflow, ...]
    unavailable_position_refs: tuple[RevisionRef, ...]


@dataclass(frozen=True)
class LiquidityEvaluation:
    status: InvestmentRiskStatus
    reasons: tuple[str, ...]
    input_dates: tuple[InputDate, ...]
    provenance: tuple[EntityRef, ...]
    configuration: LiquidityConfiguration | None
    guaranteed_execution: bool = False


@dataclass(frozen=True)
class RebalanceInputs:
    duration_control: RuleEvaluation
    ytm_control: RuleEvaluation
    liquidity: LiquidityEvaluation
    contract_cashflows: ContractCashflows
    check_order: tuple[str, ...] = ('NEW_FUNDS', 'COUPON_AND_MATURITY', 'EXISTING_ASSETS')
    forced_transaction: bool = False


@dataclass(frozen=True)
class BondPortfolioMetrics:
    market_value: CalculatedMetric
    weighted_ytm: CalculatedMetric
    modified_duration: CalculatedMetric
    dv01: CalculatedMetric
    contributions: tuple[BondContribution, ...]
    coverage: PortfolioCoverage
    maturity_structure: MaturityStructure
    contract_cashflows: ContractCashflows
    yield_comparisons: tuple[YieldComparison, ...]
    duration_control: RuleEvaluation
    ytm_control: RuleEvaluation
    ytm_reference: CalculatedMetric
    liquidity: LiquidityEvaluation
    rebalance_inputs: RebalanceInputs
    input_manifest: str
    input_hash: str
    calculator_version: str = VERSION


def _position_evidence(p):
    refs = [p.revision_ref, p.calculation.conventions_revision_ref, p.quote_ref, p.source_ref]
    dates = [InputDate('account', p.revision_ref, p.account_as_of_date),
        InputDate('quote', p.quote_ref, p.calculation.quote.as_of_date)]
    if p.fx is not None and p.fx.observation_ref is not None:
        refs.append(p.fx.observation_ref)
        if p.fx.source_ref is not None:
            refs.append(p.fx.source_ref)
        if p.fx.as_of_date is not None:
            dates.append(InputDate('fx', p.fx.observation_ref, p.fx.as_of_date))
    if p.reconciliation is not None:
        refs.append(p.reconciliation.reference)
    return tuple(dates), tuple(refs)


def _conversion(p, valuation_date):
    if p.calculation.terms.currency == 'CNY':
        return ONE, None
    if p.fx is None:
        return None, 'FX_MISSING'
    reason = p.fx.reason_for(p.calculation.terms.currency)
    if reason is not None:
        return None, reason.value
    if p.fx.as_of_date > valuation_date:
        return None, 'FX_AFTER_VALUATION'
    return p.fx.rate / p.fx.quoted_base_units, None


def _compare(p):
    official, calculated = p.metrics.official_ytm.value, p.metrics.calculated_ytm.value
    difference = None if official is None or calculated is None else official - calculated
    status, reason = p.data_status, 'OFFICIAL_OR_CALCULATED_UNAVAILABLE'
    if difference is not None:
        reconciliation = p.reconciliation
        if difference == ZERO:
            reason = 'YTM_IDENTICAL'
        elif reconciliation is None:
            status, reason = DataStatus.CONFLICT, 'YTM_RECONCILIATION_NOT_VERIFIED'
        elif abs(difference) <= reconciliation.tolerance:
            reason = 'WITHIN_EXPLICIT_TECHNICAL_BOUND'
        elif reconciliation.explanation is not None:
            reason = reconciliation.explanation
        else:
            status, reason = DataStatus.CONFLICT, 'UNEXPLAINED_YTM_DISCREPANCY'
    return YieldComparison(p.revision_ref, official, calculated, difference, status, reason)


def _rule(context, name, domain, metric, target, *, mode=None, reliable=True, reason=None,
          data_status=DataStatus.MISSING, reference=None, active=True, configuration_reason=None):
    ids = ('configuration', 'current', 'market_reference') if reference is not None else ('configuration', 'current')
    definition = RuleDefinition(name, VERSION, domain, 'bond_portfolio', True,
        ids, metric.unit, Applicability.APPLICABLE if active else Applicability.NO_EXPOSURE,
        None if active else 'NO_BOND_EXPOSURE')
    rule = IntervalRule(definition, target, 'current', 'configuration')
    dependency = DependencyInput('current', metric, data_status, reliable, reason,
        metric.input_dates, metric.provenance)
    dependencies = (dependency,) if reference is None else (dependency,
        DependencyInput('market_reference', reference, DataStatus.FRESH, True, None,
            reference.input_dates, reference.provenance))
    if configuration_reason is not None:
        dependencies = (*dependencies, DependencyInput('configuration', None, DataStatus.MISSING,
            False, configuration_reason, (), (context.strategy_version_ref,)))
    return evaluate_interval(rule, strategy_version_ref=context.strategy_version_ref,
        dependencies=dependencies, ytm_mode=mode)


def _maturity(incoming):
    bounds = incoming.controls.maturity_boundaries_calendar_days
    if bounds is None:
        return MaturityStructure(False, None, incoming.context.strategy_version_ref, (), 'BOUNDARIES_UNCONFIGURED')
    buckets = {}
    for p in incoming.positions:
        days = (p.calculation.terms.maturity_date - incoming.context.valuation_date).days
        upper = next((bound for bound in bounds if days < bound), None)
        lower = None if days < 0 else max((bound for bound in (0, *bounds) if bound <= days), default=0)
        if days < 0:
            upper = 0
        key = (p.calculation.terms.currency, lower, upper)
        amount, refs = buckets.get(key, (ZERO, ()))
        buckets[key] = (amount + p.calculation.face_amount, (*refs, p.revision_ref))
    return MaturityStructure(incoming.account_coverage_complete, bounds, incoming.context.strategy_version_ref,
        tuple(MaturityBucket(*key, amount, refs) for key, (amount, refs) in sorted(buckets.items(),
            key=lambda item: (item[0][0], item[0][1] if item[0][1] is not None else -1))),
        None if incoming.account_coverage_complete else 'ACCOUNT_COVERAGE_INCOMPLETE')


def _cashflows(incoming):
    totals, unavailable = {}, []
    for p in incoming.positions:
        try:
            flows = normalized_cashflows(p.calculation)
            final = redemption_payment_date(p.calculation)
        except QuantLibAdapterError:
            unavailable.append(p.revision_ref)
            continue
        factor = p.calculation.face_amount / Decimal(100)
        for day, amount in flows:
            principal = p.calculation.terms.redemption_per_100 if day == final else ZERO
            coupon = amount - principal
            if coupon < ZERO:
                raise ValueError('Contract cashflow is inconsistent with its redemption.')
            key = (day, p.calculation.terms.currency)
            c, r, refs = totals.get(key, (ZERO, ZERO, ()))
            totals[key] = (c + coupon * factor, r + principal * factor,
                (*refs, p.revision_ref, p.calculation.conventions_revision_ref))
    return ContractCashflows(incoming.account_coverage_complete and not unavailable,
        tuple(ContractCashflow(day, curr, coupon, principal, ordered_refs(tuple(set(refs))))
            for (day, curr), (coupon, principal, refs) in sorted(totals.items())), tuple(unavailable))


def _liquidity(incoming, dates, refs):
    configuration = incoming.controls.liquidity
    missing, red = [], []
    if configuration is None:
        missing.append('LIQUIDITY_CONFIGURATION_MISSING')
    if not incoming.account_coverage_complete or not incoming.positions:
        missing.append('ACCOUNT_COVERAGE_INCOMPLETE_OR_EMPTY')
    liquidity_dates = list(dates)
    for p in incoming.positions:
        e = p.liquidity
        identity = str(p.revision_ref.id)
        if (e is None or not e.verified or e.client_sell is None or e.client_buy is None
                or e.as_of_date is None or e.account_coverage is None or e.client_sell <= ZERO
                or e.client_buy < e.client_sell or e.price_basis is None
                or e.price_unit != PRICE_UNIT_PER_100 or not p.reliable
                or p.data_status in (DataStatus.MISSING, DataStatus.CONFLICT)
                or e.as_of_date > incoming.context.valuation_date
                or e.as_of_date != p.calculation.quote.as_of_date
                or e.client_sell != p.calculation.quote.price_per_100
                or e.price_basis != p.calculation.quote.basis):
            missing.append(identity + ':LIQUIDITY_EVIDENCE_UNAVAILABLE')
            continue
        liquidity_dates.append(InputDate('liquidity_quote', p.quote_ref, e.as_of_date))
        if configuration is not None and (
                (e.client_buy - e.client_sell) / e.client_sell > configuration.maximum_spread_fraction
                or e.account_coverage < configuration.minimum_account_coverage):
            red.append(identity + ':CONFIGURED_LIQUIDITY_DEVIATION')
    # A known deviation can be retained beside unknown coverage; do not invent a
    # full GREEN for a partial portfolio or mark absence itself RED.
    status = (InvestmentRiskStatus.RED if red else InvestmentRiskStatus.NOT_EVALUATED
        if missing else InvestmentRiskStatus.GREEN)
    return LiquidityEvaluation(status, tuple((*red, *missing)) or ('WITHIN_CONFIGURED_CONDITIONS',),
        tuple(sorted(set(liquidity_dates), key=canonical_json)), ordered_refs(tuple(set(refs))), configuration)


def calculate_bond_portfolio(incoming: BondPortfolioInput) -> BondPortfolioMetrics:
    if not isinstance(incoming, BondPortfolioInput):
        raise TypeError('BondPortfolioInput required.')
    with arithmetic():
        context = incoming.context
        manifest = canonical_json({'calculator_version': VERSION, 'input': incoming})
        input_hash = digest(manifest)
        dates, refs = [], [context.strategy_version_ref]
        for p in incoming.positions:
            p_dates, p_refs = _position_evidence(p)
            dates.extend(p_dates); refs.extend(p_refs)
        dates, refs = tuple(set(dates)), tuple(set(refs))
        def metric(value, unit, field, *, reason=Reason.INPUT_MISSING, actual_dates=dates, actual_refs=refs):
            return make_metric(context, value, unit, actual_dates, actual_refs,
                inputs={'portfolio_input_hash': input_hash, 'field': field}, reason=reason if value is None else None)
        comparisons = tuple(_compare(p) for p in incoming.positions)
        # Contract coupon calendars may differ; the yield discount convention,
        # settlement and flow inclusion policy must be identical for aggregation.
        yield_bases = {(p.calculation.conventions.day_count, p.calculation.conventions.compounding,
            p.calculation.conventions.frequency, p.calculation.settlement_date,
            p.calculation.conventions.include_settlement_date_flows) for p in incoming.positions}
        compatible_yield_basis = len(yield_bases) <= 1
        values, yields, durations, dv01s, rows = [], [], [], [], []
        face = {}
        for p, comparison in zip(incoming.positions, comparisons):
            reasons = []
            valid = p.reliable and p.data_status not in (DataStatus.MISSING, DataStatus.CONFLICT)
            factor, fx_reason = _conversion(p, context.valuation_date)
            def known(field):
                source = getattr(p.metrics, field)
                if not valid or source.value is None:
                    reasons.append(field + ':' + (source.reason.value if source.reason else 'INPUT_UNRELIABLE'))
                    return None
                return source.value
            mv, y, duration, dv = (known(x) for x in ('market_value', 'calculated_ytm', 'modified_duration', 'dv01'))
            if factor is None:
                reasons.append(fx_reason); mv, dv = None, None
            else:
                mv = None if mv is None else mv * factor
                dv = None if dv is None else dv * factor
            if comparison.data_status == DataStatus.CONFLICT:
                reasons.append(comparison.reason); y = None
            if not compatible_yield_basis:
                reasons.append('INCOMPATIBLE_YIELD_BASIS'); y, duration, dv = None, None, None
            values.append(mv); yields.append(y); durations.append(duration); dv01s.append(dv)
            face[p.calculation.terms.currency] = face.get(p.calculation.terms.currency, ZERO) + p.calculation.face_amount
            rows.append(PositionCoverage(p.revision_ref, p.bond_type, p.calculation.terms.currency,
                p.calculation.face_amount, tuple(reasons)))
        full = incoming.account_coverage_complete and bool(incoming.positions)
        total = sum(values, ZERO) if full and all(x is not None for x in values) else None
        weighted_y = sum((v*y for v, y in zip(values, yields)), ZERO) / total if total and all(x is not None for x in yields) else None
        weighted_duration = sum((v*d for v, d in zip(values, durations)), ZERO) / total if total and all(x is not None for x in durations) else None
        total_dv = sum(dv01s, ZERO) if full and all(x is not None for x in dv01s) else None
        mv_metric = metric(total, 'CNY', 'dirty_market_value')
        y_metric = metric(weighted_y, 'DECIMAL_RATE', 'market_value_weighted_ytm')
        duration_metric = metric(weighted_duration, 'YEARS', 'market_value_weighted_modified_duration')
        dv_metric = metric(total_dv, 'CNY_PER_1BP', 'absolute_symmetric_dv01')
        contributions = []
        for p, value, duration, dv in zip(incoming.positions, values, durations, dv01s):
            weight = value / total if total and value is not None else None
            contribution = weight * duration if weight is not None and duration is not None and weighted_duration is not None else None
            contributions.append(BondContribution(p.revision_ref,
                metric(weight, 'FRACTION', 'weight:' + str(p.revision_ref.id)),
                metric(contribution, 'YEARS', 'duration_contribution:' + str(p.revision_ref.id)),
                metric(contribution / weighted_duration if weighted_duration and contribution is not None else None,
                    'FRACTION', 'duration_percentage:' + str(p.revision_ref.id)),
                metric(dv, 'CNY_PER_1BP', 'dv01:' + str(p.revision_ref.id)),
                metric(dv / total_dv if total_dv and dv is not None else None,
                    'FRACTION', 'dv01_percentage:' + str(p.revision_ref.id))))
        face_value = next(iter(face.values())) if full and len(face) == 1 else None
        face_unit = next(iter(face)) + '_FACE' if len(face) == 1 else 'MIXED_CURRENCY_FACE'
        face_dates = tuple(InputDate('account', p.revision_ref, p.account_as_of_date) for p in incoming.positions)
        face_refs = tuple(set(ref for p in incoming.positions for ref in
            (p.revision_ref, p.calculation.conventions_revision_ref)))
        coverage = PortfolioCoverage(full and not any(x.reasons for x in rows), len(rows),
            metric(face_value, face_unit, 'total_face', reason=Reason.UNIT_MISMATCH if len(face) > 1 else Reason.INPUT_MISSING,
                actual_dates=face_dates, actual_refs=face_refs),
            tuple(sorted(face.items())), metric(sum((x for x in values if x is not None), ZERO), 'CNY', 'known_covered_market_value'), tuple(rows))
        target = incoming.controls.ytm_target
        median = incoming.controls.median
        median_dates, median_refs, valid_samples = [], [context.strategy_version_ref], []
        cohort_reason = None
        if incoming.controls.ytm_mode == YTMMode.MARKET_MEDIAN and median is not None:
            for p in incoming.positions:
                years = Decimal((p.calculation.terms.maturity_date - context.valuation_date).days) / Decimal('365.25')
                if (p.calculation.terms.currency != median.currency or p.bond_type not in median.bond_types
                        or not median.maturity_lower_years <= years <= median.maturity_upper_years):
                    cohort_reason = 'PORTFOLIO_REFERENCE_SCOPE_MISMATCH'
                    break
        if incoming.controls.ytm_mode == YTMMode.MARKET_MEDIAN and median is not None:
            for sample in incoming.median_samples:
                years = Decimal((sample.maturity_date - context.valuation_date).days) / Decimal('365.25')
                if (sample.currency == median.currency and sample.bond_type in median.bond_types
                        and median.maturity_lower_years <= years <= median.maturity_upper_years
                        and sample.reliable and sample.data_status == DataStatus.FRESH
                        and sample.as_of_date <= context.valuation_date):
                    valid_samples.append(sample.ytm)
                    median_dates.append(InputDate('median_sample', sample.observation_ref, sample.as_of_date))
                    median_refs.extend((sample.observation_ref, sample.source_ref))
        reference = None
        if median is not None and cohort_reason is None and len(valid_samples) >= median.minimum_sample_size:
            ordered = sorted(valid_samples); middle = len(ordered) // 2
            reference = ordered[middle] if len(ordered) % 2 else (ordered[middle-1] + ordered[middle]) / Decimal(2)
            target = IntervalTarget(reference, reference, median.lower_tolerance, median.upper_tolerance, 'DECIMAL_RATE')
        ytm_reference = metric(reference, 'DECIMAL_RATE', 'configured_comparable_market_median',
            actual_dates=tuple(median_dates), actual_refs=tuple(set(median_refs)))
        data_status = aggregate_data_status(tuple(p.data_status for p in incoming.positions)) if incoming.positions else DataStatus.MISSING
        ytm_status = aggregate_data_status(tuple(c.data_status for c in comparisons)) if comparisons else DataStatus.MISSING
        duration_control = _rule(context, 'bond_duration', RiskDomain.BOND_DURATION, duration_metric,
            incoming.controls.duration_target, data_status=data_status, active=bool(incoming.positions))
        ytm_control = _rule(context, 'bond_ytm', RiskDomain.BOND_YTM, y_metric, target,
            mode=incoming.controls.ytm_mode, data_status=ytm_status,
            reference=ytm_reference if incoming.controls.ytm_mode == YTMMode.MARKET_MEDIAN else None,
            active=bool(incoming.positions), configuration_reason=cohort_reason)
        maturity, cashflows = _maturity(incoming), _cashflows(incoming)
        liquidity = _liquidity(incoming, dates, refs)
        rebalance = RebalanceInputs(duration_control, ytm_control, liquidity, cashflows)
        return BondPortfolioMetrics(mv_metric, y_metric, duration_metric, dv_metric, tuple(contributions),
            coverage, maturity, cashflows, comparisons, duration_control, ytm_control, ytm_reference,
            liquidity, rebalance, manifest, input_hash)
