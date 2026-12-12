from datetime import date, datetime, timedelta, timezone

import pytest

from tests.history.helpers import (env, market_template, history_env, confirmations, cash,
    historical_run, snapshot, END, CONFIRMED, CAPTURED)


@pytest.mark.parametrize('period,end,earliest', [
    ('2026-09', date(2026, 9, 30), datetime(2026, 10, 5, 16, tzinfo=timezone.utc)),
    ('2024-02', date(2024, 2, 29), datetime(2024, 3, 5, 16, tzinfo=timezone.utc)),
    ('2026-12', date(2026, 12, 31), datetime(2027, 1, 5, 16, tzinfo=timezone.utc)),
])
def test_month_end_and_day_six_shanghai(period, end, earliest):
    from pam.history.snapshots import period_bounds
    assert period_bounds(period) == (end, earliest)


def test_before_day_six_cannot_capture(history_env):
    from pam.history.snapshots import CaptureNotEligible
    from pam.history.models import MonthlySnapshot
    with pytest.raises(CaptureNotEligible):
        snapshot(history_env, clock=lambda: CAPTURED-timedelta(microseconds=1))
    assert not MonthlySnapshot.objects.exists()


def test_window_confirmation_keeps_actual_timestamp(history_env):
    import json
    row = snapshot(history_env).snapshot
    facts = json.loads(row.payload)['confirmations']
    assert len(facts) == 4
    assert all(c['confirmed_at'] == CONFIRMED.isoformat() for c in facts)
    assert all(c['as_of_date'] == END.isoformat() for c in facts)


@pytest.mark.parametrize('late_kind', ['confirmed_after_capture', 'as_of_after_cutoff'])
def test_later_account_fact_does_not_backfill(history_env, late_kind):
    import json
    e = history_env
    when = CAPTURED + timedelta(days=1) if late_kind == 'confirmed_after_capture' else CONFIRMED
    day = END if late_kind == 'confirmed_after_capture' else date(2026, 11, 1)
    late = confirmations(e, day=day, when=when, modules=('cash',))[0]
    rev = cash(e, late)
    row = snapshot(e).snapshot
    assert str(rev.pk) not in row.input_manifest
    assert json.loads(row.payload)['historical_valuation_run'] == 'UNAVAILABLE'


def test_newer_current_run_never_substitutes_for_historical_run(history_env):
    e = history_env
    run = historical_run(e, valuation_date=date(2026, 11, 1))
    row = snapshot(e).snapshot
    assert row.valuation_run_id is None and row.coverage_status == 'INCOMPLETE'
    assert str(run.pk) not in row.payload


@pytest.mark.parametrize('period', ['2026-1', '2026-00', '2026-13', '26-10', '2026-10-01', '', None])
def test_period_must_be_canonical(period):
    from pam.history.snapshots import period_bounds
    with pytest.raises(ValueError):
        period_bounds(period)


def test_previous_month_revision_remains_eligible_after_current_balance_advances(history_env):
    import json
    e = history_env
    old = cash(e)
    run = historical_run(e)
    new_confirmation = confirmations(e, day=date(2026, 11, 1), modules=('cash',))[0]
    newer = cash(e, new_confirmation, old, amount=99000000)
    row = snapshot(e).snapshot
    assert row.valuation_run_id == run.pk
    accounts = json.loads(row.payload)['accounts']
    assert len(accounts) == 1 and accounts[0]['reference']['id'] == str(old.pk)
    assert str(newer.pk) not in row.input_manifest and '99000000' not in row.payload


def test_run_using_post_cutoff_current_account_is_ineligible(history_env):
    e = history_env
    late = confirmations(e, day=date(2026, 11, 1), modules=('cash',))[0]
    cash(e, late, amount=99000000)
    historical_run(e)
    row = snapshot(e).snapshot
    assert row.valuation_run_id is None and '99000000' not in row.payload


def test_run_with_confirmation_after_capture_is_excluded(history_env):
    e = history_env
    confirmations(e, when=CAPTURED+timedelta(seconds=1))
    historical_run(e)
    assert snapshot(e).snapshot.valuation_run_id is None


def test_post_cutoff_market_evidence_excludes_entire_run(history_env):
    from decimal import Decimal
    from hashlib import sha256
    from pam.market.contracts import canonical
    e = history_env
    day = date(2026, 11, 1)
    ev = e['e'].archive(e['source'], e['store'], b'future-synthetic-nav', fetched_at=CONFIRMED,
        mime_type='text/xml', request_path='/fixture', parser_version='fixture-v1', as_of_date=day)
    typed = e['c'].NAV('X', 'A', 'CNY', day, Decimal('900'))
    nav = e['m'].Observation.objects.create(source=e['source'], evidence=ev, kind='nav',
        semantic_key=typed.semantic_key().serialize(), as_of_date=day, created_at=CONFIRMED,
        calendar_id=e['source'].spec['calendar_id'], source_timezone='Asia/Shanghai',
        payload=typed.payload(), payload_hash=sha256(canonical(typed.payload()).encode()).hexdigest())
    historical_run(e, observation_ids=(nav.pk,))
    row = snapshot(e).snapshot
    assert row.valuation_run_id is None and str(nav.pk) not in row.input_manifest


@pytest.mark.parametrize('late_field', ['effective', 'activated'])
def test_post_cutoff_strategy_activation_is_excluded(history_env, late_field):
    from pam.strategy.models import StrategyActivation
    e = history_env
    first = StrategyActivation.objects.first()
    effective = datetime(2026, 11, 1, tzinfo=timezone.utc) if late_field == 'effective' else datetime(2026, 10, 30, tzinfo=timezone.utc)
    StrategyActivation.objects.create(strategy_version=e['strategy'], previous_activation=first,
        effective_at=effective, created_at=datetime(2026, 11, 2, tzinfo=timezone.utc))
    import json
    strategy = json.loads(snapshot(e).snapshot.payload)['strategy']
    assert strategy['activation_id'] == str(first.pk)


def test_missing_module_remains_explicit_and_cannot_be_green(env):
    from django.contrib.auth import get_user_model
    e = dict(env, owner=get_user_model().objects.create(username='missing-confirmations'))
    import json
    row = snapshot(e).snapshot
    payload = json.loads(row.payload)
    assert row.coverage_status == 'INCOMPLETE' and payload['investment_risk_status'] == 'NOT_EVALUATED'
    assert all(module+':MISSING_EXPLICIT_CONFIRMATION' in payload['missing_reasons'] for module in ('bond','cash','equity','gold'))


def test_capture_after_late_fact_includes_it_but_original_is_never_mutated(history_env):
    e = history_env
    first = snapshot(e).snapshot
    old = first.manifest_hash
    confirmations(e, when=CAPTURED+timedelta(days=1))
    # As-of facts after first capture belong to a future amendment.
    assert snapshot(e).status == 'EXISTING'
    assert snapshot(e, clock=lambda: CAPTURED+timedelta(days=2)).status == 'AMENDMENT_REQUIRED'
    first.refresh_from_db()
    assert first.manifest_hash == old


def test_new_strategy_version_and_its_run_cannot_replace_cutoff_strategy(history_env):
    from uuid import uuid4
    from pam.strategy.models import StrategyVersion, StrategyParameter, GoalDefinition, StrategyActivation
    e = history_env
    parent = e['strategy']
    late = datetime(2026, 11, 2, tzinfo=timezone.utc)
    newer = StrategyVersion.objects.create(parent_version=parent, schema_version=parent.schema_version,
        content_hash=parent.content_hash,
        created_at=late, effective_at=late, change_summary={'kind': 'USER_CHANGE', 'changes': []},
        source='USER_CHANGE', created_by=e['owner'], preview_id=uuid4(), idempotency_key=str(uuid4()), request_hash='3'*64)
    for parameter in parent.parameters.all():
        StrategyParameter.objects.create(strategy_version=newer, key=parameter.key, value_type=parameter.value_type,
            unit=parameter.unit, canonical_value=parameter.canonical_value, scaled_value=parameter.scaled_value)
    GoalDefinition.objects.create(strategy_version=newer, enabled=False)
    StrategyActivation.objects.create(strategy_version=newer, effective_at=late, created_at=late,
        previous_activation=StrategyActivation.objects.first())
    historical_run(dict(e, strategy=newer))
    row = snapshot(e).snapshot
    assert row.strategy_version_id == parent.pk and row.valuation_run_id is None
    assert str(newer.pk) not in row.payload
