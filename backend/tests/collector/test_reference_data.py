"""WU-015 synthetic typed reference vectors; never live-source admission."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from dataclasses import replace
import importlib.util

import pytest

from tests.collector.test_retention_foundation import env, market_template

NOW = datetime(2026, 10, 12, 12, tzinfo=timezone.utc)


def api():
    assert importlib.util.find_spec('pam.market.adapters.references') is not None, 'WU-015 reference boundary missing'
    from pam.market.adapters import references
    return references


@pytest.fixture(autouse=True)
def synthetic_source_admission(monkeypatch):
    # Only tests admit the known WU-012 synthetic source; production has no feeds.
    references = api()
    monkeypatch.setattr(references, 'ADMITTED_INPUT_SOURCES', frozenset({('fixture', 'v1')}))
    monkeypatch.setattr(references, 'ADMITTED_CALENDARS', frozenset())


def calendar(env, dates, start=date(2020, 1, 1), end=date(2026, 10, 14)):
    from pam.market.freshness import Calendar
    result = Calendar('calendar-v1', 'explicit-fixture-v1', 'Asia/Shanghai', frozenset(dates), start, end, time(16))
    api().ADMITTED_CALENDARS = api().ADMITTED_CALENDARS | {api().calendar_digest(result)}
    return result


def add(env, typed, body=None, correction=None, fetched_at=NOW):
    body = body or str(typed.payload()).encode()
    evidence = env['e'].archive(env['source'], env['store'], body, fetched_at=fetched_at,
        mime_type='text/xml', request_path='/fixture', parser_version='references-fixture-v1', as_of_date=typed.as_of_date)
    return env['o'].accept(env['source'], evidence, typed, observed_on=NOW.date(), correction_of=correction)


def fx(env, when, rate='7', unit='1', base='USD', counter='CNY', reference='CENTRAL_PARITY', correction=None):
    return add(env, env['c'].FX(base, counter, when, Decimal(rate), Decimal(unit), reference), correction=correction)


def test_reference_implementation_exists():
    assert api() is not None


@pytest.mark.parametrize('identifier', ['SP500', 'NASDAQ100', 'HELD_FUND_BENCHMARK', 'OPTIONAL_GOLD'])
def test_unavailable_optional_reference_never_fabricates_value_or_date(identifier):
    result = api().unavailable_reference(identifier)
    assert result.status == 'MISSING' and result.evaluation_status == 'NOT_EVALUATED'
    assert result.reason == 'UNAVAILABLE_AS_ALLOWED' and result.value is None and result.as_of_date is None


@pytest.mark.parametrize('currencies,status,required', [(None, 'UNKNOWN', ()), ((), 'NOT_APPLICABLE', ()),
    (('CNY',), 'NOT_APPLICABLE', ()), (('CNY', 'USD', 'USD', 'EUR'), 'REQUIRED', ('EUR', 'USD'))])
def test_fx_activation_uses_explicit_actual_exposure_only(currencies, status, required):
    result = api().fx_requirements(currencies)
    assert (result.status, result.currencies) == (status, required)


@pytest.mark.parametrize('currencies', [('usd',), ('',), ('USD_SPOT',), 'USD'])
def test_malformed_exposure_inventory_is_rejected(currencies):
    with pytest.raises(ValueError):
        api().fx_requirements(currencies)


def test_non_cny_without_dated_fx_is_not_evaluated_but_same_currency_needs_no_fx():
    missing = api().convert_amount(Decimal('20'), 'USD', 'CNY', None)
    assert missing.value is None and missing.evaluation_status == 'NOT_EVALUATED'
    same = api().convert_amount(Decimal('20'), 'CNY', 'CNY', None)
    assert same.value == Decimal('20') and same.reason == 'SAME_CURRENCY_IDENTITY' and not same.rows


def test_fx_quoted_unit_conversion_and_date_are_preserved(env):
    row = fx(env, date(2026, 10, 9), rate='713.25', unit='100')
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2026, 10, 10),
        owner='test-owner', reference='valuation-1')
    value = api().convert_amount(Decimal('200'), 'USD', 'CNY', result)
    assert value.value == Decimal('1426.50') and value.as_of_date == date(2026, 10, 9)
    assert value.status == 'STALE' and value.rows[0].pk == row.pk
    assert not env['service'].candidate(row.pk, NOW).eligible
    assert env['m'].RetentionPin.objects.filter(group=result.pin_group, target_identity=str(row.pk)).exists()


def test_fx_floor_excludes_future_observations_and_other_units_references_pairs(env):
    wanted = fx(env, date(2020, 1, 2), rate='7')
    fx(env, date(2020, 1, 4), rate='9')
    fx(env, date(2020, 1, 3), rate='800', unit='100')
    fx(env, date(2020, 1, 3), rate='8', reference='SPOT')
    fx(env, date(2020, 1, 3), rate='8', base='EUR')
    result = api().capture_fx(env['source'].pk, wanted.semantic_key, date(2020, 1, 3),
        owner='test-owner', reference='historical-valuation')
    assert result.value == Decimal('7') and result.rows[0].pk == wanted.pk
    assert result.as_of_date == date(2020, 1, 2)
    assert env['service'].candidate(wanted.pk, NOW).reason == 'CURRENT_CALCULATION'


def test_conflicted_fx_floor_does_not_choose_convenient_older_value(env):
    old = fx(env, date(2020, 1, 1))
    first = fx(env, date(2020, 1, 2), rate='7')
    second = fx(env, date(2020, 1, 2), rate='8')
    result = api().capture_fx(env['source'].pk, first.semantic_key, date(2020, 1, 3),
        owner='test-owner', reference='conflicted-valuation')
    assert result.status == 'CONFLICT' and result.value is None
    assert {r.pk for r in result.rows} == {first.pk, second.pk} and old.pk not in {r.pk for r in result.rows}
    assert api().convert_amount(Decimal('10'), 'USD', 'CNY', result).value is None


def test_explicit_same_date_fx_correction_is_selected_and_lineage_retained(env):
    old = fx(env, date(2020, 1, 2))
    corrected = fx(env, date(2020, 1, 2), rate='8', correction=old.pk)
    result = api().capture_fx(env['source'].pk, old.semantic_key, date(2020, 1, 3),
        owner='test-owner', reference='corrected-valuation')
    assert result.value == Decimal('8') and result.rows[0].pk == corrected.pk
    assert result.rows[0].previous_identity == old.pk and env['m'].Observation.objects.filter(pk=old.pk).exists()


def test_conversion_refuses_pair_mismatch(env):
    row = fx(env, date(2026, 10, 9), base='EUR')
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2026, 10, 10), owner='test-owner', reference='v')
    with pytest.raises(ValueError):
        api().convert_amount(Decimal('2'), 'USD', 'CNY', result)


def test_freshness_requires_matching_versioned_calendar_and_preserves_stale_date(env):
    row = fx(env, date(2026, 10, 9))
    cal = calendar(env, [date(2026, 10, 9), date(2026, 10, 12)])
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2026, 10, 12), owner='test-owner', reference='v',
        now=NOW, calendar=cal, max_trading_age=0)
    assert result.status == 'STALE' and result.as_of_date == date(2026, 10, 9)
    assert env['o'].select_latest(env['source'].pk, row.semantic_key).rows[0].as_of_date == row.as_of_date


def test_complete_index_window_pins_explicit_predecessor_and_preserves_variant(env):
    c = env['c']
    predecessor = add(env, c.Index('SP500', 'PRICE', 'USD', date(2020, 1, 1), Decimal('100')))
    a = add(env, c.Index('SP500', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')))
    b = add(env, c.Index('SP500', 'PRICE', 'USD', date(2020, 1, 3), Decimal('102')))
    add(env, c.Index('SP500', 'TOTAL_RETURN', 'USD', date(2020, 1, 3), Decimal('500')))
    result = api().capture_history(env['source'].pk, a.semantic_key, date(2020, 1, 2), date(2020, 1, 3),
        calendar=calendar(env, [date(2020, 1, 1), date(2020, 1, 2), date(2020, 1, 3)]),
        owner='test-owner', reference='drawdown-window', require_predecessor=True)
    assert result.status == 'COMPLETE' and tuple(r.pk for r in result.rows) == (predecessor.pk, a.pk, b.pk)
    assert not env['service'].candidate(predecessor.pk, NOW).eligible
    assert not env['service'].candidate(a.pk, NOW).eligible
    assert env['m'].RetentionPin.objects.filter(group=result.pin_group, target_kind='window').count() == 1


def test_missing_history_day_is_not_complete_and_does_not_borrow_other_variant(env):
    a = add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')))
    add(env, env['c'].Index('SP500', 'TOTAL_RETURN', 'USD', date(2020, 1, 3), Decimal('500')))
    result = api().capture_history(env['source'].pk, a.semantic_key, date(2020, 1, 2), date(2020, 1, 3),
        calendar=calendar(env, [date(2020, 1, 2), date(2020, 1, 3)]), owner='test-owner', reference='window')
    assert result.status == 'MISSING' and result.evaluation_status == 'NOT_EVALUATED'
    assert not env['m'].RetentionPin.objects.filter(reference='window').exists()


def test_history_needs_explicit_calendar_coverage_and_predecessor(env):
    a = add(env, env['c'].NAV('HELD', 'A', 'CNY', date(2020, 1, 2), Decimal('1')))
    absent = api().capture_history(env['source'].pk, a.semantic_key, date(2020, 1, 2), date(2020, 1, 2),
        calendar=None, owner='test-owner', reference='unknown-calendar')
    assert absent.status == 'MISSING' and absent.reason == 'CALENDAR_UNKNOWN'
    missing = api().capture_history(env['source'].pk, a.semantic_key, date(2020, 1, 2), date(2020, 1, 2),
        calendar=calendar(env, [date(2020, 1, 2)]), owner='test-owner', reference='no-boundary', require_predecessor=True)
    assert missing.status == 'MISSING' and missing.reason == 'PREDECESSOR_MISSING'


def test_required_body_refusal_rolls_back_entire_history_pin(env):
    row = add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')))
    assert env['service'].delete_observation(env['service'].candidate(row.pk, NOW))
    # A history capture after concurrent GC cannot fabricate the deleted sample or a usable pin.
    result = api().capture_history(env['source'].pk, row.semantic_key, row.as_of_date, row.as_of_date,
        calendar=calendar(env, [row.as_of_date]), owner='test-owner', reference='deleted-history', require_body=True)
    assert result.status == 'MISSING' and not env['m'].RetentionPin.objects.filter(reference='deleted-history').exists()


def test_source_validation_pin_does_not_expire_with_body_ttl(env):
    row = fx(env, date(2020, 1, 2))
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='source-validation',
        pin_class='SOURCE_VALIDATION', require_body=True)
    assert env['m'].RetentionPin.objects.filter(group=result.pin_group, target_kind='body').exists()
    assert not env['service'].candidate(row.pk, NOW).eligible
    assert not env['service'].body_candidate(row.evidence.body_id, NOW).eligible


def test_unadmitted_source_cannot_supply_fx_or_history_even_with_typed_rows(env, monkeypatch):
    row = fx(env, date(2020, 1, 2))
    monkeypatch.setattr(api(), 'ADMITTED_INPUT_SOURCES', frozenset())
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='unadmitted')
    assert result.reason == 'SOURCE_NOT_ADMITTED' and result.value is None and not result.rows
    nav = add(env, env['c'].NAV('HELD', 'A', 'CNY', date(2020, 1, 2), Decimal('1')))
    result = api().capture_history(env['source'].pk, nav.semantic_key, nav.as_of_date, nav.as_of_date,
        calendar=calendar(env, [nav.as_of_date]), owner='test-owner', reference='unadmitted')
    assert result.reason == 'SOURCE_NOT_ADMITTED' and not env['m'].RetentionPin.objects.filter(reference='unadmitted').exists()


def test_normalized_fx_remains_traceable_after_legal_body_pruning(env):
    typed = env['c'].FX('USD', 'CNY', date(2020, 1, 2), Decimal('7'), Decimal('1'), 'CENTRAL_PARITY')
    row = add(env, typed, fetched_at=NOW-timedelta(days=600))
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='normalized-only')
    decision = env['service'].body_candidate(row.evidence.body_id, NOW)
    assert decision.eligible and env['service'].prune_body(decision)
    value = api().convert_amount(Decimal('3'), 'USD', 'CNY', result)
    assert value.value == Decimal('21') and value.rows[0].evidence.content_hash == row.evidence.content_hash
    with pytest.raises(ValueError):
        api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='requires-pruned-body', require_body=True)
    assert not env['m'].RetentionPin.objects.filter(reference='requires-pruned-body').exists()


def test_real_disk_pin_failure_rolls_back_window_and_observation_protection(env):
    row = add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')), fetched_at=NOW-timedelta(days=600))
    assert env['service'].prune_body(env['service'].body_candidate(row.evidence.body_id, NOW))
    with pytest.raises(ValueError):
        api().capture_history(env['source'].pk, row.semantic_key, row.as_of_date, row.as_of_date,
            calendar=calendar(env, [row.as_of_date]), owner='test-owner', reference='atomic-window', require_body=True)
    assert not env['m'].RetentionPin.objects.filter(reference='atomic-window').exists()


def test_numeric_boundary_cannot_round_a_nonterminating_fx_unit(env):
    row = fx(env, date(2020, 1, 2), rate='1', unit='3')
    result = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='nonterminating')
    converted = api().convert_amount(Decimal('1'), 'USD', 'CNY', result)
    assert converted.evaluation_status == 'NOT_EVALUATED' and converted.value is None


def test_source_and_currency_keys_do_not_borrow_another_calendar_or_index(env):
    row = add(env, env['c'].Index('NASDAQ100', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')))
    from pam.market.freshness import Calendar
    wrong = Calendar('other-calendar', 'v1', 'Asia/Shanghai', frozenset([row.as_of_date]), row.as_of_date, row.as_of_date, time(16))
    result = api().capture_history(env['source'].pk, row.semantic_key, row.as_of_date, row.as_of_date,
        calendar=wrong, owner='test-owner', reference='wrong-calendar')
    assert result.reason == 'CALENDAR_UNKNOWN'
    result = api().capture_history(env['source'].pk, env['c'].SemanticKey('index', ('NASDAQ100', 'PRICE', 'CNY')).serialize(), row.as_of_date, row.as_of_date,
        calendar=calendar(env, [row.as_of_date]), owner='test-owner', reference='wrong-currency')
    assert result.status == 'MISSING'


def test_forged_unprotected_fx_result_cannot_convert(env, monkeypatch):
    row = fx(env, date(2020, 1, 2))
    forged = api().ReferenceResult('STALE', 'CALENDAR_UNKNOWN', 'EVALUATED', Decimal('7'), row.as_of_date, (row,), None)
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', forged)
    assert result.evaluation_status == 'NOT_EVALUATED' and result.value is None


@pytest.mark.parametrize('changes', [{'as_of_date': date(2026, 10, 12)}, {'status': 'FRESH'}, {'value': Decimal('99')}])
def test_caller_cannot_relabel_captured_fx_business_fact(env, changes):
    row = fx(env, date(2020, 1, 2))
    capture = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='capture')
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', replace(capture, **changes))
    assert result.evaluation_status == 'NOT_EVALUATED' and result.value is None


def test_released_fx_capture_cannot_be_consumed_as_protected_input(env):
    row = fx(env, date(2020, 1, 2))
    capture = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3), owner='test-owner', reference='finished-capture')
    env['r'].release_pin_group(capture.pin_group, 'test-owner', 'Calculation completed', env['owners'])
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', capture)
    assert result.evaluation_status == 'NOT_EVALUATED' and result.value is None


def test_unreviewed_sparse_calendar_cannot_claim_complete_history(env):
    row = add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')))
    from pam.market.freshness import Calendar
    invented = Calendar('calendar-v1', 'caller-invented-version', 'Asia/Shanghai',
        frozenset({date(2020, 1, 2)}), date(2020, 1, 1), date(2020, 1, 3), time(16))
    result = api().capture_history(env['source'].pk, row.semantic_key, date(2020, 1, 2), date(2020, 1, 3),
        calendar=invented, owner='test-owner', reference='invented-history')
    assert result.status != 'COMPLETE' and not env['m'].RetentionPin.objects.filter(reference='invented-history').exists()


def test_required_predecessor_must_be_immediately_preceding_calendar_day(env):
    add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 1), Decimal('100')))
    row = add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 3), Decimal('102')))
    result = api().capture_history(env['source'].pk, row.semantic_key, row.as_of_date, row.as_of_date,
        calendar=calendar(env, [date(2020, 1, 1), date(2020, 1, 2), date(2020, 1, 3)]),
        owner='test-owner', reference='missing-immediate-boundary', require_predecessor=True)
    assert result.status == 'MISSING' and result.reason == 'PREDECESSOR_MISSING'


@pytest.mark.parametrize('changes', [
    {'version': 'other-version'}, {'trading_dates': frozenset({date(2020, 1, 2)})},
    {'coverage_start': date(2019, 1, 1)}, {'coverage_end': date(2027, 1, 1)},
    {'disclosure_time': time(23)}, {'timezone': 'UTC'}])
def test_reviewed_calendar_content_cannot_be_changed_under_same_identity(env, changes):
    row = add(env, env['c'].Index('SP500', 'PRICE', 'USD', date(2020, 1, 2), Decimal('101')))
    reviewed = calendar(env, [date(2020, 1, 1), date(2020, 1, 2), date(2020, 1, 3)])
    result = api().capture_history(env['source'].pk, row.semantic_key, row.as_of_date, row.as_of_date,
        calendar=replace(reviewed, **changes), owner='test-owner', reference='altered-calendar')
    assert result.reason == 'CALENDAR_UNKNOWN'
    assert not env['m'].RetentionPin.objects.filter(reference='altered-calendar').exists()


def test_withdrawn_source_admission_invalidates_previous_fx_capture(env, monkeypatch):
    row = fx(env, date(2020, 1, 2))
    capture = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3),
        owner='test-owner', reference='capture-before-withdrawal')
    monkeypatch.setattr(api(), 'ADMITTED_INPUT_SOURCES', frozenset())
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', capture)
    assert result.value is None and result.evaluation_status == 'NOT_EVALUATED'


def test_caller_mutated_orm_payload_cannot_change_persisted_fx_rate(env):
    row = fx(env, date(2020, 1, 2))
    capture = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3),
        owner='test-owner', reference='safe-db-input')
    capture.rows[0].payload['rate'] = '99'
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', capture)
    assert result.value == Decimal('21') and result.rows[0].payload['rate'] == '7'


def test_ordinary_observation_pin_cannot_forge_fx_capture_binding(env):
    row = fx(env, date(2020, 1, 2))
    group = env['r'].pin_inputs('test-owner', 'ordinary-pin', [row.pk],
        pin_class='CURRENT_CALCULATION', reason='Not an FX capture', durable=False)
    forged = api().ReferenceResult('STALE', 'CALENDAR_UNKNOWN', 'EVALUATED', Decimal('7'), row.as_of_date, (row,), group)
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', forged)
    assert result.value is None and result.evaluation_status == 'NOT_EVALUATED'


@pytest.mark.parametrize('changes', [{'rows': None}, {'pin_group': 'invalid'}, {'value': Decimal('NaN')}])
def test_malformed_captured_fx_metadata_degrades_safely(env, changes):
    row = fx(env, date(2020, 1, 2))
    capture = api().capture_fx(env['source'].pk, row.semantic_key, date(2020, 1, 3),
        owner='test-owner', reference='capture')
    result = api().convert_amount(Decimal('3'), 'USD', 'CNY', replace(capture, **changes))
    assert result.value is None and result.evaluation_status == 'NOT_EVALUATED'
