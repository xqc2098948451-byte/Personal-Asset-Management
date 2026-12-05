"""Independent pre-confirmation fund forecasts and exact reported-value checks."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext

from pam.core.values import INT64_MAX, DecimalValue
from .funds import MONEY, business_date, digest, encoded, exact_keys, number, scaled
from .errors import ConfirmationError
from .dca_confirmation import RULE_VERSION, expected_confirmation, waiting_open_days

POLICY = 'monthly-fund-check-v1'


def normalize_report_and_cost(value):
    exact_keys(value, ('market_value', 'unrealized_pl', 'nav_date'))
    market = number(value['market_value'], MONEY)
    profit = value['unrealized_pl']
    exact_keys(profit, ('value', 'unit', 'scale'))
    if profit['unit'] != 'CNY' or type(profit['scale']) is not int or profit['scale'] != 2:
        raise ConfirmationError('INVALID_REPORTED_FUND_VALUE')
    try:
        parsed = DecimalValue(profit['value'], MONEY)
    except (ValueError, TypeError, ArithmeticError):
        raise ConfirmationError('INVALID_REPORTED_FUND_VALUE') from None
    cost_minor = scaled(market, MONEY) - parsed.to_scaled().integer
    if not 0 <= cost_minor <= INT64_MAX:
        raise ConfirmationError('DERIVED_FUND_COST_OUT_OF_RANGE')
    cost = encoded(cost_minor, MONEY)
    nav_date = business_date(value['nav_date']) if value['nav_date'] is not None else None
    report = dict(market_value=market, unrealized_pl=dict(value=parsed.canonical, unit='CNY', scale=2), nav_date=nav_date)
    return report, cost


def reported_values(value, total_cost):
    report, derived_cost = normalize_report_and_cost(value)
    if number(total_cost, MONEY) != derived_cost:
        raise ConfirmationError('REPORTED_FUND_COST_MISMATCH')
    return report


def fixed(value, places=2):
    return format(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), 'f')


def forecast(*, module, code, bucket, start, end, units, cost, applications, navs, fee, valuation_date):
    """All inputs are captured independently of this month's reported quantities.

    Fee is explicit: None means unknown, {'kind':'NONE'} means confirmed free.
    A RATE value is a fraction, not a percentage. Each purchase rounds its net
    amount and shares separately. No fee/NAV/calendar fallback is permitted.
    """
    result = dict(policy=POLICY, rule_version=RULE_VERSION, basis='ASSUMED_DCA_EXECUTION', start=start.isoformat(), end=end.isoformat(),
        expected={'units': str(units), 'total_cost': fixed(cost), 'market_value': None, 'unrealized_pl': None, 'unrealized_return': None},
        reasons=[], applications=[], valuation_date=valuation_date.isoformat() if valuation_date else None)
    if end < start or (end - start).days > 366:
        result['reasons'].append('BASELINE_WINDOW_UNSUPPORTED')
        result['expected'] = dict.fromkeys(result['expected'])
        return result
    projected_units, projected_cost = Decimal(units), Decimal(cost)
    shares_ready = True
    with localcontext() as context:
        context.prec = 64
        for application in applications:
            day, amount = date.fromisoformat(application['date']), Decimal(application['amount'])
            if not start - timedelta(days=min(366, start.toordinal() - 1)) <= day <= end or amount <= 0:
                raise ValueError('Bounded positive applications around the baseline are required.')
            schedule = expected_confirmation(module, code, bucket, day)
            confirmed = schedule['expected_confirmation_date']
            if confirmed and date.fromisoformat(confirmed) <= start:
                continue  # Already part of the manually confirmed settled baseline.
            row = {**application, 'confirmation': schedule, 'predicted_units': None}
            result['applications'].append(row)
            if confirmed is None:
                result['reasons'].append(schedule['reason']); shares_ready = False
                result['expected']['total_cost'] = None
                continue
            if date.fromisoformat(confirmed) > end:
                continue
            projected_cost += amount
            application_fee = application.get('fee',fee)
            if application_fee is None:
                result['reasons'].append('FEE_UNCONFIRMED'); shares_ready = False
                continue
            if application_fee['kind'] == 'NONE':
                net = amount
            elif application_fee['kind'] == 'RATE':
                rate = Decimal(application_fee['value'])
                if not Decimal(0) <= rate <= Decimal(1):
                    raise ValueError('Invalid explicit fee rate.')
                net = Decimal(fixed(amount / (1 + rate)))
            elif application_fee['kind'] == 'FIXED':
                net = amount - Decimal(application_fee['value'])
                if not 0 <= net <= amount:
                    raise ValueError('Invalid explicit fee amount.')
            else:
                raise ValueError('Unknown fee policy.')
            nav = navs.get(day.isoformat())
            if nav is None:
                result['reasons'].append('APPLICATION_NAV_MISSING'); shares_ready = False
                continue
            if Decimal(nav['value']) <= 0:
                raise ValueError('Positive exact NAV required.')
            row['nav'] = nav
            row['predicted_units'] = fixed(net / Decimal(nav['value']))
            projected_units += Decimal(row['predicted_units'])
        result['expected']['units'] = format(projected_units, 'f') if shares_ready else None
        if result['expected']['total_cost'] is not None:
            result['expected']['total_cost'] = fixed(projected_cost)
        if shares_ready and result['expected']['total_cost'] is not None:
            nav = navs.get(valuation_date.isoformat()) if valuation_date else None
            if nav is None:
                result['reasons'].append('VALUATION_DATE_OR_NAV_MISSING')
            else:
                value = Decimal(fixed(projected_units * Decimal(nav['value'])))
                profit = value - projected_cost
                result['valuation_nav'] = nav
                result['expected'].update(market_value=fixed(value), unrealized_pl=fixed(profit),
                    unrealized_return=fixed(profit / projected_cost, 8) if projected_cost else None)
    result['reasons'] = sorted(set(result['reasons']))
    return result


def compare(prediction, actual):
    differences = {}
    for key, expected in prediction['expected'].items():
        observed = actual.get(key)
        delta = Decimal(observed) - Decimal(expected) if expected is not None and observed is not None else None
        differences[key] = dict(expected=expected, reported=observed, difference=format(delta, 'f') if delta is not None else None,
            status='NOT_EVALUATED' if delta is None else 'MATCH' if delta == 0 else 'DIFFERENCE')
    return differences


def actual_values(revision, report):
    actual = dict(units=str(Decimal(revision.units_scaled) / 10**6), total_cost=fixed(Decimal(revision.total_cost_minor) / 100),
        market_value=report['market_value']['value'] if report else None,
        unrealized_pl=report['unrealized_pl']['value'] if report else None, unrealized_return=None)
    if report and revision.total_cost_minor:
        with localcontext() as context:
            context.prec = 64
            actual['unrealized_return'] = fixed(Decimal(actual['unrealized_pl']) / Decimal(actual['total_cost']), 8)
    return actual


CHECK_FIELDS = ('units', 'total_cost', 'market_value', 'unrealized_pl', 'unrealized_return')


def predict_check(holding, baseline, end, report_date, captured_at, generation):
    from .models import DCAPlanRevision
    if baseline is None or baseline.as_of_date >= end or baseline.pending_kind != 'NONE':
        prediction = dict(policy=POLICY, expected=dict.fromkeys(CHECK_FIELDS), reasons=['BASELINE_MISSING_OR_UNRESOLVED'], applications=[])
    else:
        history = list(DCAPlanRevision.objects.filter(plan__owner=holding.owner, plan__fund=holding.fund,
            plan__module=holding.module, as_of_date__lte=end, confirmation__published_generation__lte=generation)
            .select_related('confirmation').order_by('confirmation__published_generation')[:4097])
        applications, day, unknown_calendar = [], baseline.as_of_date, False
        if len(history) > 4096:
            unknown_calendar = True
        elif history and (end - day).days <= 366:
            from pam.market.trading_calendars import evaluate_dca_subscription
            earliest = min(max(row.as_of_date, row.effective_date) for row in history)
            # Carry applications whose confirmation falls after the baseline,
            # including a Friday application crossing a month-end weekend.
            remaining = waiting_open_days(holding.module, holding.fund.fund_code, holding.bucket) or 0
            for _ in range(366):
                if day < earliest or not remaining:
                    break
                decision = evaluate_dca_subscription(holding.module, holding.fund.fund_code, holding.bucket, day)
                if decision.status == 'UNKNOWN':
                    unknown_calendar = True
                    break
                if decision.status == 'OPEN':
                    remaining -= 1
                if day == date.min:
                    break
                day -= timedelta(days=1)
            if remaining and day >= earliest:
                unknown_calendar = True
            from .dca_schedule import project_schedule, revision_fact
            schedule=project_schedule([revision_fact(row) for row in history],day+timedelta(days=1),end,
                lambda on:evaluate_dca_subscription(holding.module,holding.fund.fund_code,holding.bucket,on).status)
            unknown_calendar=unknown_calendar or schedule['state']=='UNKNOWN'
            for item in schedule['applications']:
                quote=item['quote']
                applications.append(dict(date=item['date'],amount=format(Decimal(item['amount_minor'])/100,'f'),
                    plan_revision_id=item['revision_id'],origins=item['origins'],purchase_terms=item['purchase_terms'],
                    fee=None if quote is None else dict(kind=quote['kind'],value=quote['value'] if quote['kind']=='RATE' else quote['fee'])))
        # Each application keeps its selected revision's fee. Later channel or
        # fee edits never retrospectively price a previous month's applications.
        prediction = forecast(module=holding.module, code=holding.fund.fund_code, bucket=holding.bucket,
            start=baseline.as_of_date, end=end, units=Decimal(baseline.units_scaled) / 10**6,
            cost=Decimal(baseline.total_cost_minor) / 100, applications=applications,
            navs=_captured_navs(holding.fund.fund_code, min([baseline.as_of_date] + [date.fromisoformat(row['date']) for row in applications]),
                end, captured_at),
            fee=None, valuation_date=report_date)
        prediction['baseline_revision_id'] = str(baseline.pk)
        if unknown_calendar:
            prediction['reasons'].append('APPLICATION_CALENDAR_UNKNOWN')
            prediction['expected'] = dict.fromkeys(CHECK_FIELDS)
    return prediction


def capture_check(revision, baseline, report, *, dated=None, funding=None):
    """Only accepted holding revisions can establish a new valuation baseline."""
    from .models import FundCalculationCheck
    holding = revision.holding
    actual = actual_values(revision, report)
    report_date = date.fromisoformat(report['nav_date']) if report and report['nav_date'] else None
    prediction = dated['prediction'] if dated else predict_check(holding, baseline, revision.as_of_date,
        report_date, revision.created_at, revision.confirmation.published_generation - 1)
    if revision.pending_kind != 'NONE' and not dated:
        # Reported totals may include pending cost or unresolved ownership.
        # Preserve them, but never compare them with a settled-only forecast.
        prediction['reasons'].append('REPORTED_PENDING_BASIS_UNRESOLVED')
        prediction['expected'] = dict.fromkeys(actual)
    comparison = compare(prediction, actual)
    payload = dict(schema_version=1, policy=POLICY, rule_version=RULE_VERSION, fund_code=holding.fund.fund_code, module=holding.module,
        as_of_date=revision.as_of_date.isoformat(), period=revision.confirmation.period,
        baseline_revision_id=str(baseline.pk) if baseline else None, holding_revision_id=str(revision.pk),
        reported=report, prediction=prediction, comparison=comparison,
        timing_status='SINGLE_APPLICATION_CONFIRMATION_DATES_REQUIRED')
    if dated:
        payload['date_basis'] = dated['date_basis']
        payload['date_basis_hash'] = digest(dict(**dated['date_basis'], prediction=prediction))
    if funding:
        payload['funding_source'] = funding
    return FundCalculationCheck.objects.create(holding_revision=revision, payload=payload, payload_hash=digest(payload),
        created_at=revision.created_at)


def _captured_navs(code, start, end, captured_at):
    from pam.market import dividend_live_nav, gold_nav
    from pam.market.fund_live_nav import resolve_live_nav_contract
    from pam.market.models import Observation
    try:
        contract = resolve_live_nav_contract(code)
    except ValueError:
        if code in dividend_live_nav.new_codes():
            contract = dividend_live_nav.resolve_contract(code)
        elif code in gold_nav.new_codes():
            contract = gold_nav.resolve_contract(code)
        else:
            return {}
    rows = list(Observation.objects.filter(kind='nav', semantic_key=contract.key,
        source__identifier=contract.spec.identifier, source__version=contract.spec.version,
        as_of_date__gte=start, as_of_date__lte=end, created_at__lte=captured_at)
        .order_by('as_of_date', 'nav_revision', 'created_at', 'id')[:4097])
    if len(rows) > 4096:
        return {}
    groups = {}
    for row in rows:
        groups.setdefault(row.as_of_date.isoformat(), []).append(row)
    result = {}
    for day, items in groups.items():
        superseded = {row.previous_identity for row in items}
        leaves = [row for row in items if row.pk not in superseded]
        if len({row.payload_hash for row in leaves}) != 1:
            continue
        row = leaves[-1]
        result[day] = dict(value=row.payload['unit_nav'], observation_id=str(row.pk), payload_hash=row.payload_hash)
    return result
