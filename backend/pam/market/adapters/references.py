"""Optional references and explicit dated FX/history inputs, without active feeds.

These consumers operate on WU-012 accepted typed observations. They neither
admit a business source nor fetch/publish data. A future live feed still needs
its own exact source contract and independent SOURCE-03 admission.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from decimal import Decimal, DecimalException, Inexact, localcontext
from uuid import uuid4
from zoneinfo import ZoneInfo

from pam.core.transactions import run_short_write
from pam.core.values import require_utc
from pam.market.contracts import SemanticKey, currency, decimal_text, from_payload
from pam.market.freshness import Calendar, evaluate
from pam.market.models import MarketSource, Observation, RetentionPin
from pam.market.retention import _pin_rows

# Exact identifier/version bindings may be added only after source admission.
# Optional-unavailability closure does not admit any live reference or NAV feed.
ADMITTED_INPUT_SOURCES = frozenset()


@dataclass(frozen=True)
class ReferenceResult:
    status: str
    reason: str
    evaluation_status: str = 'NOT_EVALUATED'
    value: Decimal | None = None
    as_of_date: date | None = None
    rows: tuple = ()
    pin_group: object | None = None


@dataclass(frozen=True)
class FXRequirement:
    status: str
    currencies: tuple[str, ...]


def unavailable_reference(identifier):
    if not isinstance(identifier, str) or not identifier or len(identifier) > 128:
        raise ValueError('An explicit reference identity is required.')
    return ReferenceResult('MISSING', 'UNAVAILABLE_AS_ALLOWED')


def fx_requirements(actual_currencies):
    """Only a verified actual-exposure inventory may yield NOT_APPLICABLE."""
    if actual_currencies is None:
        return FXRequirement('UNKNOWN', ())
    if not isinstance(actual_currencies, (tuple, list)):
        raise ValueError('Actual currencies must be an explicit inventory.')
    for item in actual_currencies:
        currency(item)
    foreign = tuple(sorted(set(actual_currencies) - {'CNY'}))
    return FXRequirement('REQUIRED' if foreign else 'NOT_APPLICABLE', foreign)


def _current(rows):
    superseded = {row.previous_identity for row in rows if row.previous_identity}
    return tuple(row for row in rows if row.pk not in superseded)


def _calendar_matches(calendar, source, start, end):
    if not isinstance(calendar, Calendar):
        return False
    if (not calendar.version or calendar.identifier != source.spec['calendar_id']
            or calendar.timezone != source.spec['timezone']
            or type(calendar.coverage_start) is not date or type(calendar.coverage_end) is not date
            or not calendar.coverage_start <= start <= end <= calendar.coverage_end
            or not isinstance(calendar.trading_dates, frozenset) or type(calendar.disclosure_time) is not time):
        return False
    return all(type(day) is date and calendar.coverage_start <= day <= calendar.coverage_end
               for day in calendar.trading_dates)


def capture_fx(source_id, semantic_key, valuation_on, *, owner, reference,
               now=None, calendar=None, max_trading_age=0,
               pin_class='CURRENT_CALCULATION', require_body=False):
    """Select and pin the exact dated FX floor atomically; never borrow a pair."""
    key = SemanticKey.deserialize(semantic_key)
    if key.kind != 'fx' or type(valuation_on) is not date:
        raise ValueError('An exact FX key and valuation business date are required.')
    if now is not None:
        require_utc(now)
        if valuation_on > now.astimezone(ZoneInfo('Asia/Shanghai')).date():
            raise ValueError('Future valuation date is unsupported.')
    if type(require_body) is not bool or type(max_trading_age) is not int or max_trading_age < 0:
        raise ValueError('Explicit body requirement and freshness threshold are required.')

    def capture():
        source = MarketSource.objects.get(pk=source_id)
        if (source.identifier, source.version) not in ADMITTED_INPUT_SOURCES:
            return ReferenceResult('MISSING', 'SOURCE_NOT_ADMITTED')
        rows = list(Observation.objects.filter(source_id=source_id, semantic_key=semantic_key,
                    as_of_date__lte=valuation_on).order_by('-as_of_date', 'id'))
        if not rows:
            return ReferenceResult('MISSING', 'NO_DATED_FX_FLOOR')
        current = _current([row for row in rows if row.as_of_date == rows[0].as_of_date])
        group = uuid4()
        _pin_rows(owner, reference, [row.pk for row in current], pin_class,
                  'Exact FX as-of floor and conflict inputs', pin_class == 'SOURCE_VALIDATION',
                  require_body, None, group)
        if len(current) != 1:
            return ReferenceResult('CONFLICT', 'UNRESOLVED_FX_FLOOR', rows=current,
                                   as_of_date=rows[0].as_of_date, pin_group=group)
        row = current[0]
        typed = from_payload('fx', row.payload)
        typed.validate(valuation_on)
        state, reason = 'STALE', 'CALENDAR_UNKNOWN'
        if now is not None:
            end = now.astimezone(ZoneInfo(source.spec['timezone'])).date()
            if _calendar_matches(calendar, source, row.as_of_date, end) and row.as_of_date in calendar.trading_dates:
                freshness = evaluate(row.as_of_date, now, calendar, max_trading_age)
                state, reason = freshness.status, freshness.reason
        return ReferenceResult(state, reason, 'EVALUATED', typed.rate, row.as_of_date, current, group)
    return run_short_write(capture)


def convert_amount(amount, base, counter, fx):
    """Counter units per quoted base unit; no inversion, FX default or date guess."""
    currency(base)
    currency(counter)
    decimal_text(amount)
    if base == counter:
        return ReferenceResult('NOT_APPLICABLE', 'SAME_CURRENCY_IDENTITY', 'EVALUATED', amount)
    if fx is None or fx.evaluation_status != 'EVALUATED' or len(fx.rows) != 1:
        return ReferenceResult(fx.status if fx else 'MISSING', 'RELIABLE_FX_REQUIRED')
    typed = from_payload('fx', fx.rows[0].payload)
    if (typed.base, typed.counter) != (base, counter):
        raise ValueError('FX pair does not match actual valuation currency.')
    typed.validate(fx.as_of_date)
    try:
        with localcontext() as context:
            context.prec = 80
            context.traps[Inexact] = True
            converted = amount * typed.rate / typed.quoted_unit
        decimal_text(converted)
    except (DecimalException, ValueError):
        return replace(fx, value=None, evaluation_status='NOT_EVALUATED', reason='NUMERIC_BOUNDARY')
    return replace(fx, value=converted)


def capture_history(source_id, semantic_key, start, end, *, calendar, owner, reference,
                    require_predecessor=False, require_body=False):
    """Capture a calendar-complete exact NAV/index window and boundary in one write."""
    key = SemanticKey.deserialize(semantic_key)
    if (key.kind not in {'nav', 'index'} or type(start) is not date or type(end) is not date or start > end
            or type(require_predecessor) is not bool or type(require_body) is not bool):
        raise ValueError('An exact NAV/index window and protection requirements are required.')

    def capture():
        source = MarketSource.objects.get(pk=source_id)
        if (source.identifier, source.version) not in ADMITTED_INPUT_SOURCES:
            return ReferenceResult('MISSING', 'SOURCE_NOT_ADMITTED')
        if not _calendar_matches(calendar, source, start, end):
            return ReferenceResult('MISSING', 'CALENDAR_UNKNOWN')
        expected = sorted(day for day in calendar.trading_dates if start <= day <= end)
        if not expected:
            return ReferenceResult('MISSING', 'NO_TRADING_DATES_IN_WINDOW')
        rows = list(Observation.objects.filter(source_id=source_id, semantic_key=semantic_key,
                    as_of_date__gte=start, as_of_date__lte=end).order_by('as_of_date', 'id'))
        if set(row.as_of_date for row in rows) != set(expected):
            return ReferenceResult('MISSING', 'HISTORY_COVERAGE_INCOMPLETE', rows=tuple(rows))
        selected = []
        for day in expected:
            current = _current([row for row in rows if row.as_of_date == day])
            if len(current) != 1:
                return ReferenceResult('CONFLICT', 'HISTORY_CONFLICT', rows=tuple(rows))
            selected.extend(current)
        if require_predecessor:
            previous = list(Observation.objects.filter(source_id=source_id, semantic_key=semantic_key,
                            as_of_date__lt=start).order_by('-as_of_date', 'id'))
            if not previous:
                return ReferenceResult('MISSING', 'PREDECESSOR_MISSING')
            current = _current([row for row in previous if row.as_of_date == previous[0].as_of_date])
            if len(current) != 1:
                return ReferenceResult('CONFLICT', 'PREDECESSOR_CONFLICT', rows=current)
            if current[0].as_of_date not in calendar.trading_dates:
                return ReferenceResult('MISSING', 'PREDECESSOR_CALENDAR_UNKNOWN')
            selected = [*current, *selected]
        for row in selected:
            from_payload(key.kind, row.payload).validate(end)
        group = uuid4()
        protected = _pin_rows(owner, reference, [row.pk for row in selected], 'REQUIRED_HISTORY_WINDOW',
                              'Explicit reference history and predecessor', False, require_body, None, group)
        exemplar = RetentionPin.objects.filter(group=group).first()
        RetentionPin.objects.create(group=group, owner_id=owner, reference=reference,
            pin_class='REQUIRED_HISTORY_WINDOW', reason='Exact declared reference history window',
            target_kind='window', target_identity=str(source_id),
            scope=dict(semantic_key=semantic_key, start=start.isoformat(), end=end.isoformat(),
                       calendar_id=calendar.identifier, required_complete=True), durable=False,
            policy_version=exemplar.policy_version, protection_version=exemplar.protection_version)
        # _pin_rows returns DB order; the business series is explicitly chronological.
        by_id = {row.pk: row for row in protected}
        return ReferenceResult('COMPLETE', 'CALENDAR_COMPLETE_WINDOW', 'EVALUATED',
                               rows=tuple(by_id[row.pk] for row in selected), pin_group=group)
    return run_short_write(capture)
