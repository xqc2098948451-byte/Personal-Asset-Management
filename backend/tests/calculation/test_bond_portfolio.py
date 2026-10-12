"""Independent portfolio arithmetic; synthetic single metrics are not a library oracle."""
from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext
from uuid import UUID

import pytest

from pam.calculation.context import CalculationContext, TechnicalConventions
from pam.calculation.valuation import FXReference
from pam.calculation.bonds.contracts import (
    BondCalculationInput, BondConventions, BondTerms, BondQuote, BondMetric,
    SingleBondMetrics, CouponType, DayCountConvention, YieldCompounding,
    YieldFrequency, PaymentCalendar, BusinessDayConvention, QuoteSide, PriceBasis,
    BondMetricReason, PRICE_UNIT_PER_100,
)
from pam.calculation.bonds.portfolio import (
    BondPosition, BondPortfolioInput, StrategyParameters, MedianConfiguration,
    MedianSample, LiquidityEvidence, LiquidityConfiguration, YieldReconciliation,
    calculate_bond_portfolio,
)
from pam.calculation.bonds.single import calculate_single_bond
from pam.core.references import EntityRef, RevisionRef, SourceRef
from pam.risk.rules import DataStatus, InvestmentRiskStatus, IntervalTarget, YTMMode

D = Decimal
DAY = date(2026, 1, 1)
STRATEGY = EntityRef('strategy_version', UUID(int=1), 1)
SOURCE = SourceRef('market_source', UUID(int=2), 1)


def ref(kind, identity, version=1):
    return RevisionRef(kind, UUID(int=identity), version)


def position(identity, *, face='200', value='200', ytm='0.05', duration='2', dv01='0.04',
             maturity=date(2027, 1, 1), currency='CNY', status=DataStatus.FRESH,
             official=None, schedule=True, bond_type='GOVERNMENT'):
    contract = ref('bond_instrument_revision', 100 + identity)
    calculation = BondCalculationInput(D(face), BondTerms(currency, DAY, DAY, maturity,
        CouponType.FIXED, D('0'), (DAY, maturity) if schedule else None),
        BondConventions(DayCountConvention.ACTUAL_365_FIXED, YieldCompounding.COMPOUNDED,
            YieldFrequency.ANNUAL, PaymentCalendar.NULL, BusinessDayConvention.UNADJUSTED, 0, False),
        BondQuote(QuoteSide.CLIENT_SELL, PriceBasis.DIRTY, D('100'), PRICE_UNIT_PER_100,
            None if official is None else D(official), DAY), DAY, DAY, contract)
    def metric(number, unit):
        return BondMetric(None if number is None else D(number), unit, DAY,
            BondMetricReason.SCHEDULE_MISSING if number is None else None)
    price = metric('100', PRICE_UNIT_PER_100)
    metrics = SingleBondMetrics(price, metric(official, 'DECIMAL_RATE'), price,
        metric('0', PRICE_UNIT_PER_100), price, metric(value, currency),
        metric(ytm, 'DECIMAL_RATE'), metric(duration, 'YEARS'), metric(dv01, f'{currency}_PER_1BP'),
        'quantlib-fixed-rate-bond-adapter', 'synthetic-independent-vector',
        calculation.canonical_manifest, calculation.input_hash)
    return BondPosition(ref('bond_position_revision', 10 + identity), DAY, bond_type,
        calculation, metrics, EntityRef('bond_quote_observation', UUID(int=200 + identity), 1),
        SOURCE, status, True, None, None, None)


def config(*, mode=YTMMode.FIXED_RANGE, median=None, liquidity=None):
    return StrategyParameters(STRATEGY,
        IntervalTarget(D('2'), D('3'), D('0.1'), D('0.1'), 'YEARS'), mode,
        IntervalTarget(D('0.04'), D('0.09'), D('0.005'), D('0.005'), 'DECIMAL_RATE')
            if mode == YTMMode.FIXED_RANGE else None,
        median, (365, 730), liquidity)


def request(positions, *, controls=None, samples=(), coverage_complete=True):
    accounts = tuple(p.revision_ref for p in positions) + tuple(p.calculation.conventions_revision_ref for p in positions)
    markets = tuple(p.quote_ref for p in positions) + tuple(s.observation_ref for s in samples) + tuple(
        p.fx.observation_ref for p in positions if p.fx is not None and p.fx.observation_ref is not None)
    context = CalculationContext(STRATEGY, accounts, markets, TechnicalConventions(), DAY,
        None, 'bond-portfolio', 'wu-011.v1')
    return BondPortfolioInput(context, positions, controls or config(), samples, coverage_complete)


def two():
    return (position(1), position(2, face='300', value='300', ytm='0.10', duration='4',
        dv01='0.12', maturity=date(2028, 1, 1), bond_type='LOCAL_GOVERNMENT'))


def test_two_bond_hand_calculated_weights_contributions_and_units():
    result = calculate_bond_portfolio(request(two()))
    assert result.market_value.value == D('500')
    assert result.weighted_ytm.value == D('0.08')  # (200*.05+300*.10)/500
    assert result.modified_duration.value == D('3.2')  # (200*2+300*4)/500
    assert result.dv01.value == D('0.16')
    assert result.dv01.unit == 'CNY_PER_1BP'
    assert [x.market_weight.value for x in result.contributions] == [D('.4'), D('.6')]
    assert [x.duration_contribution.value for x in result.contributions] == [D('.8'), D('2.4')]
    assert [x.duration_percentage.value for x in result.contributions] == [D('.25'), D('.75')]
    assert [x.dv01_percentage.value for x in result.contributions] == [D('.25'), D('.75')]
    assert result.duration_control.status == InvestmentRiskStatus.RED
    assert result.ytm_control.status == InvestmentRiskStatus.GREEN
    assert result.rebalance_inputs.check_order == ('NEW_FUNDS', 'COUPON_AND_MATURITY', 'EXISTING_ASSETS')
    assert result.rebalance_inputs.forced_transaction is False
    assert result.coverage.total_positions == 2
    assert result.coverage.total_face.value == D('500')


def test_zero_market_value_and_duration_denominators_are_null_not_zero():
    zero = calculate_bond_portfolio(request((position(1, value='0', dv01='0'),)))
    assert zero.weighted_ytm.value is None
    assert zero.modified_duration.value is None
    assert zero.dv01.value == D('0')
    assert zero.contributions[0].market_weight.value is None
    assert zero.contributions[0].dv01_percentage.value is None
    duration = calculate_bond_portfolio(request((position(1, duration='0'),)))
    assert duration.modified_duration.value == D('0')
    assert duration.contributions[0].duration_percentage.value is None


@pytest.mark.parametrize('field', ['market_value', 'calculated_ytm', 'modified_duration', 'dv01'])
def test_missing_applicable_input_does_not_renormalize_subset_as_full(field):
    positions = two()
    old = getattr(positions[1].metrics, field)
    incomplete = replace(positions[1], metrics=replace(positions[1].metrics,
        **{field: BondMetric(None, old.unit, DAY, BondMetricReason.SCHEDULE_MISSING)}))
    result = calculate_bond_portfolio(request((positions[0], incomplete)))
    output = {'market_value': 'market_value', 'calculated_ytm': 'weighted_ytm',
        'modified_duration': 'modified_duration', 'dv01': 'dv01'}[field]
    assert getattr(result, output).value is None
    assert len(result.contributions) == 2
    assert result.coverage.total_positions == 2
    assert any(x.revision_ref == incomplete.revision_ref and x.reasons for x in result.coverage.positions)
    if field == 'calculated_ytm':
        assert result.ytm_control.status == InvestmentRiskStatus.NOT_EVALUATED
        assert result.modified_duration.value == D('3.2')


def test_unknown_account_coverage_makes_all_full_metrics_unavailable():
    result = calculate_bond_portfolio(request(two(), coverage_complete=False))
    assert all(m.value is None for m in (result.market_value, result.weighted_ytm,
        result.modified_duration, result.dv01))
    assert result.coverage.known_market_value.value == D('500')
    assert not result.coverage.complete


def test_five_bond_types_survive_unknown_contract_and_quote():
    types = ('GOVERNMENT', 'LOCAL_GOVERNMENT', 'CHINA_DEVELOPMENT_BANK',
        'AGRICULTURAL_DEVELOPMENT_BANK', 'EXPORT_IMPORT_BANK')
    positions = tuple(position(i+1, ytm=None, duration=None, dv01=None, schedule=False,
        value=None, bond_type=kind, status=DataStatus.MISSING) for i, kind in enumerate(types))
    result = calculate_bond_portfolio(request(positions))
    assert tuple(x.bond_type for x in result.coverage.positions) == types
    assert result.maturity_structure.complete
    assert sum(x.face_amount for x in result.maturity_structure.buckets) == D('1000')
    assert not result.contract_cashflows.complete
    assert result.liquidity.status == InvestmentRiskStatus.NOT_EVALUATED
    assert result.market_value.value is None


def test_contract_cashflows_keep_currency_sources_and_do_not_mean_received_cash():
    result = calculate_bond_portfolio(request(two()))
    flows = result.contract_cashflows
    assert flows.complete
    assert [(f.payment_date, f.coupon, f.principal, f.currency) for f in flows.items] == [
        (date(2027, 1, 1), D('0'), D('200'), 'CNY'),
        (date(2028, 1, 1), D('0'), D('300'), 'CNY')]
    assert all(f.received is False and f.provenance for f in flows.items)
    assert result.maturity_structure.boundaries_calendar_days == (365, 730)


def test_disabled_ytm_does_not_disable_duration_or_liquidity():
    result = calculate_bond_portfolio(request(two(), controls=config(mode=YTMMode.DISABLED)))
    assert result.ytm_control.status is None and not result.ytm_control.applicable
    assert result.duration_control.status == InvestmentRiskStatus.RED
    assert result.liquidity.status == InvestmentRiskStatus.NOT_EVALUATED


def sample(identity, value, *, currency='CNY', kind='GOVERNMENT', maturity=date(2027, 1, 1), reliable=True):
    return MedianSample(EntityRef('bond_quote_observation', UUID(int=300+identity), 1),
        SOURCE, currency, kind, maturity, D(value), DAY, DataStatus.FRESH, reliable)


def test_market_median_uses_configured_comparable_valid_samples_and_never_switches_mode():
    median = MedianConfiguration('CNY', ('GOVERNMENT',), D('0.5'), D('2'), 3,
        D('0.01'), D('0.02'))
    samples = (sample(1, '.05'), sample(2, '.07'), sample(3, '.09'),
        sample(4, '.99', currency='USD'), sample(5, '.99', kind='LOCAL_GOVERNMENT'),
        sample(6, '.99', reliable=False))
    original = two()
    cohort_positions = (original[0], replace(original[1], bond_type='GOVERNMENT'))
    good = calculate_bond_portfolio(request(cohort_positions, controls=config(mode=YTMMode.MARKET_MEDIAN,
        median=median), samples=samples))
    assert good.ytm_reference.value == D('.07')
    assert good.ytm_control.ytm_mode == YTMMode.MARKET_MEDIAN
    short = calculate_bond_portfolio(request(cohort_positions, controls=config(mode=YTMMode.MARKET_MEDIAN,
        median=median), samples=samples[1:]))
    assert short.ytm_reference.value is None
    assert short.ytm_control.status == InvestmentRiskStatus.NOT_EVALUATED
    assert short.ytm_control.ytm_mode == YTMMode.MARKET_MEDIAN


def test_missing_quote_liquidity_is_unknown_not_red_and_verified_spread_is_explicit():
    threshold = LiquidityConfiguration(D('.02'), D('1'))
    missing = calculate_bond_portfolio(request(two(), controls=config(liquidity=threshold)))
    assert missing.liquidity.status == InvestmentRiskStatus.NOT_EVALUATED
    evidence = LiquidityEvidence(D('100'), D('101'), PRICE_UNIT_PER_100, PriceBasis.DIRTY,
        DAY, True, D('1'))
    positions = tuple(replace(p, liquidity=evidence) for p in two())
    good = calculate_bond_portfolio(request(positions, controls=config(liquidity=threshold)))
    assert good.liquidity.status == InvestmentRiskStatus.GREEN
    wide = replace(positions[1], liquidity=replace(evidence, client_buy=D('105')))
    warning = calculate_bond_portfolio(request((positions[0], wide), controls=config(liquidity=threshold)))
    assert warning.liquidity.status == InvestmentRiskStatus.RED
    assert warning.liquidity.guaranteed_execution is False


def test_unexplained_official_calculated_yield_discrepancy_is_conflict_preserving_originals():
    p = position(1, official='.08', ytm='.05')
    check = YieldReconciliation(D('.00001'), None, SourceRef('calculation_source', UUID(int=9), 1))
    result = calculate_bond_portfolio(request((replace(p, reconciliation=check),)))
    assert result.yield_comparisons[0].official == D('.08')
    assert result.yield_comparisons[0].calculated == D('.05')
    assert result.yield_comparisons[0].data_status == DataStatus.CONFLICT
    assert result.weighted_ytm.value is None
    assert result.ytm_control.status == InvestmentRiskStatus.NOT_EVALUATED
    assert p.calculation.quote.official_ytm == D('.08')


def test_different_context_basis_future_dates_and_wrong_metric_units_are_rejected():
    p = position(1)
    with pytest.raises(ValueError):
        calculate_bond_portfolio(replace(request((p,)), context=replace(request((p,)).context,
            valuation_date=date(2026, 1, 2))))
    with pytest.raises(ValueError):
        replace(p, metrics=replace(p.metrics, dv01=replace(p.metrics.dv01, unit='CNY')))
    with pytest.raises(ValueError):
        calculate_bond_portfolio(replace(request((p,)), controls=replace(config(),
            strategy_version_ref=EntityRef('strategy_version', UUID(int=1), 2))))


def test_fixed_decimal_context_and_manifest_bind_actual_versions():
    incoming = request(two())
    ordinary = calculate_bond_portfolio(incoming)
    with localcontext() as context:
        context.prec = 3
        altered = calculate_bond_portfolio(incoming)
    assert ordinary.weighted_ytm == altered.weighted_ytm
    assert ordinary.input_hash == altered.input_hash
    assert incoming.positions[0].revision_ref in ordinary.weighted_ytm.provenance
    changed = replace(incoming.positions[0], revision_ref=replace(incoming.positions[0].revision_ref, version=2))
    assert calculate_bond_portfolio(request((changed, incoming.positions[1]))).input_hash != ordinary.input_hash


def test_foreign_currency_dv01_requires_explicit_reliable_cny_fx_and_keeps_nominal_cashflows():
    p = position(1, currency='USD')
    missing = calculate_bond_portfolio(request((p,)))
    assert missing.market_value.value is None and missing.dv01.value is None
    fx = FXReference('USD', 'CNY', D('700'), D('100'), 'COUNTER_PER_BASE_UNITS', DAY,
        EntityRef('fx_observation', UUID(int=500), 1), SOURCE, True)
    converted = calculate_bond_portfolio(request((replace(p, fx=fx),)))
    assert converted.market_value.value == D('1400')
    assert converted.dv01.value == D('.28')
    assert converted.dv01.unit == 'CNY_PER_1BP'
    assert converted.contract_cashflows.items[0].principal == D('200')
    assert converted.contract_cashflows.items[0].currency == 'USD'
    assert fx.observation_ref in converted.dv01.provenance
    bad = calculate_bond_portfolio(request((replace(p, fx=replace(fx, counter_currency='EUR')),)))
    assert bad.dv01.value is None


def test_market_median_control_retains_exact_sample_dependencies_and_dates():
    median = MedianConfiguration('CNY', ('GOVERNMENT',), D('.5'), D('2'), 1, D('.01'), D('.01'))
    s = sample(1, '.05')
    result = calculate_bond_portfolio(request((position(1),),
        controls=config(mode=YTMMode.MARKET_MEDIAN, median=median), samples=(s,)))
    assert s.observation_ref in result.ytm_control.provenance
    assert any(item.reference == s.observation_ref for item in result.ytm_control.input_dates)
    assert result.ytm_control.status == InvestmentRiskStatus.GREEN


@pytest.mark.parametrize('mismatch', ['date', 'price', 'basis'])
def test_liquidity_evidence_must_bind_actual_quote_identity_and_basis(mismatch):
    p = position(1)
    evidence = LiquidityEvidence(D('100'), D('101'), PRICE_UNIT_PER_100, PriceBasis.DIRTY,
        DAY, True, D('1'))
    changes = {'date': {'as_of_date': date(2025, 12, 31)},
        'price': {'client_sell': D('90')}, 'basis': {'price_basis': PriceBasis.CLEAN}}
    result = calculate_bond_portfolio(request((replace(p, liquidity=replace(evidence, **changes[mismatch])),),
        controls=config(liquidity=LiquidityConfiguration(D('.02'), D('1')))))
    assert result.liquidity.status == InvestmentRiskStatus.NOT_EVALUATED


def test_median_sample_minimum_can_exceed_technical_sample_batch_without_fallback():
    median = MedianConfiguration('CNY', ('GOVERNMENT',), D('.5'), D('2'), 100000, D('.01'), D('.01'))
    result = calculate_bond_portfolio(request((position(1),),
        controls=config(mode=YTMMode.MARKET_MEDIAN, median=median), samples=(sample(1, '.05'),)))
    assert result.ytm_control.status == InvestmentRiskStatus.NOT_EVALUATED


def test_future_fx_does_not_erase_confirmed_face_amount_or_contract_schedule():
    p = position(1, currency='USD')
    fx = FXReference('USD', 'CNY', D('7'), D('1'), 'COUNTER_PER_BASE_UNITS', date(2026, 1, 2),
        EntityRef('fx_observation', UUID(int=500), 1), SOURCE, True)
    result = calculate_bond_portfolio(request((replace(p, fx=fx),)))
    assert result.market_value.value is None
    assert result.coverage.total_face.value == D('200')
    assert result.coverage.total_face.unit == 'USD_FACE'
    assert result.contract_cashflows.complete


def test_empty_exposure_and_invalid_config_do_not_produce_green():
    result = calculate_bond_portfolio(request(()))
    assert result.duration_control.status is None and not result.duration_control.applicable
    assert result.ytm_control.status is None and not result.ytm_control.applicable
    assert result.liquidity.status == InvestmentRiskStatus.NOT_EVALUATED
    assert result.market_value.value is None
    with pytest.raises(ValueError):
        replace(config(), maturity_boundaries_calendar_days=(730, 365))
    with pytest.raises(ValueError):
        request((position(1), position(1)))


@pytest.mark.parametrize('change', [{'basis': None}, {'price_unit': None}, {'price_per_100': None}])
def test_rebound_unknown_quote_cannot_claim_known_source_metrics(change):
    p = position(1, duration='2.5')
    c = replace(p.calculation, quote=replace(p.calculation.quote, **change))
    forged = replace(p.metrics, input_manifest=c.canonical_manifest, input_hash=c.input_hash)
    assert calculate_single_bond(c).market_value.value is None
    with pytest.raises(ValueError, match='source quote'):
        replace(p, calculation=c, metrics=forged)
    truthful = replace(p, calculation=c, metrics=calculate_single_bond(c))
    result = calculate_bond_portfolio(request((truthful,)))
    assert result.market_value.value is None and result.weighted_ytm.value is None
    assert result.coverage.total_face.value == D('200')


@pytest.mark.parametrize('field,value', [
    ('frequency', YieldFrequency.SEMIANNUAL),
    ('compounding', YieldCompounding.CONTINUOUS),
    ('day_count', DayCountConvention.ACTUAL_360),
    ('include_settlement_date_flows', True),
])
def test_incompatible_real_yield_bases_fail_closed_without_conversion(field, value):
    a, b = two()
    ca = replace(a.calculation, quote=replace(a.calculation.quote, price_per_100=D('98')))
    cb = replace(b.calculation, quote=replace(b.calculation.quote, price_per_100=D('98')),
        conventions=replace(b.calculation.conventions, **{field: value}))
    a = replace(a, calculation=ca, metrics=calculate_single_bond(ca))
    b = replace(b, calculation=cb, metrics=calculate_single_bond(cb))
    result = calculate_bond_portfolio(request((a, b)))
    assert result.market_value.value == D('490')
    assert result.weighted_ytm.value is None and result.modified_duration.value is None
    assert result.dv01.value is None
    assert result.ytm_control.status == InvestmentRiskStatus.NOT_EVALUATED
    assert result.duration_control.status == InvestmentRiskStatus.NOT_EVALUATED
    assert not result.coverage.complete
    assert all('INCOMPATIBLE_YIELD_BASIS' in row.reasons for row in result.coverage.positions)
    assert result.yield_comparisons[0].calculated == a.metrics.calculated_ytm.value


@pytest.mark.parametrize('mismatch', ['currency', 'type', 'term'])
def test_reference_cohort_must_cover_portfolio_positions(mismatch):
    p = position(1, maturity=date(2056, 1, 1)) if mismatch == 'term' else position(1)
    c = replace(p.calculation, quote=replace(p.calculation.quote, price_per_100=D('90')))
    p = replace(p, calculation=c, metrics=calculate_single_bond(c))
    median = MedianConfiguration('USD' if mismatch == 'currency' else 'CNY',
        ('LOCAL_GOVERNMENT',) if mismatch == 'type' else ('GOVERNMENT',),
        D('.5'), D('2'), 1, D('.01'), D('.01'))
    s = sample(1, '.05', currency=median.currency, kind=median.bond_types[0])
    s = replace(s, ytm=p.metrics.calculated_ytm.value)
    result = calculate_bond_portfolio(request((p,), controls=config(mode=YTMMode.MARKET_MEDIAN,
        median=median), samples=(s,)))
    assert result.weighted_ytm.value == p.metrics.calculated_ytm.value
    assert result.ytm_reference.value is None
    assert result.ytm_control.status == InvestmentRiskStatus.NOT_EVALUATED
    assert 'PORTFOLIO_REFERENCE_SCOPE_MISMATCH' in result.ytm_control.reason
    assert result.ytm_control.ytm_mode == YTMMode.MARKET_MEDIAN


def test_calculation_source_is_not_a_public_market_median_sample():
    with pytest.raises(ValueError, match='market source'):
        replace(sample(1, '.05'), source_ref=SourceRef('calculation_source', UUID(int=901), 1))


def test_different_actual_settlement_dates_have_no_common_yield_basis():
    a, b = two()
    c = replace(b.calculation, settlement_date=date(2026, 1, 2))
    b = replace(b, calculation=c, metrics=calculate_single_bond(c))
    a = replace(a, metrics=calculate_single_bond(a.calculation))
    result = calculate_bond_portfolio(request((a, b)))
    assert result.market_value.value == D('500')
    assert result.weighted_ytm.value is None and result.modified_duration.value is None
    assert result.dv01.value is None
    assert result.contract_cashflows.complete
