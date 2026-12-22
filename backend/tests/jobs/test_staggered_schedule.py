from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from pam.jobs import calendar_collection_policy, formal_collection_scope, weekly_fund_policy
from pam.jobs.collection_schedule import SHANGHAI, dispatch_eligible, fund_fee_evidence_eligible, slots
from pam.market import gold_scope
from tests.collector.test_retention_foundation import env, market_template
from tests.jobs.test_formal_account_runtime import managed_users


def instant(value):
    return datetime.fromisoformat(value).replace(tzinfo=SHANGHAI).astimezone(timezone.utc)


def times(lane, day):
    return [slot.astimezone(SHANGHAI).strftime('%H:%M') for slot in slots(lane, date.fromisoformat(day))]


@pytest.fixture
def policy(monkeypatch):
    value = {'effective_from_utc': '2026-11-25T12:00:00+00:00'}
    for module in (calendar_collection_policy, weekly_fund_policy):
        monkeypatch.setattr(module, '_value', value)
    monkeypatch.setattr(gold_scope, 'enabled', lambda: True)
    monkeypatch.setattr(gold_scope, 'active_at', lambda at: True)
    token = formal_collection_scope._policy.set(True)
    try:
        yield
    finally:
        formal_collection_scope._policy.reset(token)


def test_weekday_grid_and_exact_cutover(policy, monkeypatch):
    from pam.jobs import collection_schedule

    monkeypatch.setattr(collection_schedule, 'evaluate_calendar', lambda *_: SimpleNamespace(status='OPEN'))
    day = '2026-11-27'
    assert times('calendar', day) == [*(f'{hour:02}:15' for hour in range(6)), '08:15', '13:15', '20:15']
    assert times('abc-bond', day) == [f'{hour:02}:30' for hour in range(9, 18)]
    assert times('yield-curve', day) == ['18:00', '18:30']
    assert times('gold-nav', day) == ['09:05', '18:00', '22:00', '23:30']
    assert times('dividend-nav', day) == ['09:05', '19:00', '20:00', '21:00', '23:30']
    assert times('fund-nav', day) == ['09:05', '19:15', '20:15', '21:15', '22:15', '23:30']
    assert times('fund-announcements', day) == ['18:20', '20:20', '22:20']
    for lane, when in [('fund-returns', '10:10'), ('gold-returns', '14:10'), ('dividend-returns', '16:10')]:
        assert times(lane, '2027-01-20') == [when]
        assert times(lane, day) == []


def test_weekend_spread_and_fee_evidence(policy):
    saturday, sunday = '2026-11-28', '2026-11-29'
    for lane, sat, sun in [
        ('fund-metadata', ['09:00'], []), ('dividend-metadata', ['11:00'], []),
        ('gold-metadata', ['15:00'], []), ('fund-fees', ['18:00'], ['18:00']),
        ('dividend-fees', ['14:00'], ['15:00']), ('gold-fees', ['16:00'], ['15:00']),
        ('fund-returns', [], ['09:00', '16:00']), ('gold-returns', [], ['10:00', '16:00']),
        ('dividend-returns', [], ['11:00', '14:00', '16:00']),
    ]:
        assert times(lane, saturday) == sat
        assert times(lane, sunday) == sun
    for lane in ('fund-nav', 'dividend-nav', 'gold-nav'):
        assert times(lane, saturday) == times(lane, sunday) == ['19:00', '21:00']
    for day, removed in [(saturday, '10:00'), (sunday, '15:00')]:
        slot = instant(day + 'T18:00')
        assert dispatch_eligible('fund-fees', slot, slot + timedelta(minutes=1))
        assert not dispatch_eligible('fund-fees', slot, slot + timedelta(minutes=15))
        assert fund_fee_evidence_eligible(slot, slot + timedelta(minutes=1))
        assert not fund_fee_evidence_eligible(slot, slot + timedelta(minutes=15))
        assert weekly_fund_policy.weekend_fee_slot(slot, 'fund-fees')
        invalid = instant(f'{day}T{removed}')
        assert not dispatch_eligible('fund-fees', invalid, invalid)
        assert not fund_fee_evidence_eligible(invalid, invalid)


def test_historical_slots_and_fee_evidence(policy):
    day = '2026-11-26'
    assert times('calendar', day) == [f'{hour:02}:15' for hour in range(24)]
    for lane in ('fund-nav', 'dividend-nav', 'gold-nav', 'fund-announcements', 'fund-fees'):
        assert times(lane, day) == [f'{hour:02}:00' for hour in range(18, 23)]
    historical = instant(day + 'T18:00')
    assert dispatch_eligible('fund-fees', historical, historical)
    assert fund_fee_evidence_eligible(historical, historical)
    invalid = instant(day + 'T10:00')
    assert not fund_fee_evidence_eligible(invalid, invalid)


def test_sealed_fee_storage_guard_accepts_both_weekend_evening_slots(env, policy):
    from django.db import connection
    from pam.core.transactions import run_short_write
    from pam.market.fund_fee_contracts import fee_codes
    from pam.market.fund_product_summary_models import FundProductSummaryAttempt

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM sqlite_master WHERE type = 'trigger' AND name = 'product_summary_slot_binding'")
        assert cursor.fetchone() == (1,)

    code = fee_codes()[0]
    expected = [instant(f'2026-11-{day}T18:00') for day in (26, 28, 29)]
    for slot in expected:
        run_short_write(lambda: FundProductSummaryAttempt.objects.create(
            code=code, local_date=slot.astimezone(SHANGHAI).date(),
            claimed_at=slot + timedelta(minutes=14), slot_at=slot))
    assert list(FundProductSummaryAttempt.objects.filter(code=code).order_by('slot_at').values_list(
        'slot_at', flat=True)) == expected


def test_policy_disabled_keeps_original_cadence():
    assert len(times('calendar', '2026-11-27')) == 24
    assert times('fund-nav', '2026-11-28') == [f'{hour:02}:00' for hour in range(18, 23)]


def test_scheduler_reconciles_persisted_calendar_cursor_at_cutover(env, policy, monkeypatch):
    from uuid import uuid4

    from pam.jobs.collection_worker import IndependentSchedulerRuntime
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market import calendar_runtime, calendar_scope

    monkeypatch.setattr(calendar_scope, 'enabled', lambda: True)
    monkeypatch.setattr(calendar_runtime, 'epoch', lambda: 'same-source-calendars')
    old_slot = instant('2026-11-27T06:15')
    job = JobDefinition.objects.create(job_key='calendar-refresh', handler_key='calendar-refresh',
        start_at=instant('2026-11-26T00:15'), next_slot=old_slot, interval_seconds=3600)
    runtime = IndependentSchedulerRuntime(None, handlers={'calendar-refresh': lambda _: None})
    runtime.token = acquire(uuid4().hex)
    try:
        runtime._refresh_calendar_due(instant('2026-11-27T05:59'))
        job.refresh_from_db()
        assert job.next_slot == old_slot
        runtime._refresh_calendar_due(instant('2026-11-27T06:00'))
        job.refresh_from_db()
        assert job.next_slot == instant('2026-11-27T08:15')
        assert runtime.due[job.job_key] == job.next_slot
        assert not JobRun.objects.filter(definition=job).exists()
    finally:
        runtime.close()


def test_staggered_worker_validators_and_serial_gap(policy):
    from pam.jobs.collection_resources import can_start
    from pam.jobs.collection_schedule import uses_gap_window
    from pam.jobs.report_collection_schedule import report_check_due
    from pam.market import dividend_live_scope
    from pam.market.dividend_benchmark_collection import _slot
    from pam.market.dividend_fee_collection import _fee_slot_valid
    from pam.market.dividend_return_collection import selected_periods

    late = instant('2026-11-27T23:30')
    assert gold_scope.slot_parents(late)
    assert dividend_live_scope.slot_parents(late)
    assert dividend_live_scope.slot_parents(instant('2026-11-28T11:00'), lane='dividend-metadata')
    assert _fee_slot_valid(instant('2026-11-28T14:00'))
    weekday_report = instant('2027-01-20T16:10')
    assert selected_periods(weekday_report) == ('2026Q4',)
    _slot(weekday_report)
    gap = instant('2026-11-29T16:00')
    assert not report_check_due(gap, report_kind='QUARTERLY', period_complete=True)
    assert report_check_due(gap, report_kind='QUARTERLY', period_complete=False)
    assert not can_start('gold-returns', gap, {'fund-returns': gap})
    assert can_start('gold-returns', gap, {})
    fees = instant('2026-11-29T15:00')
    assert uses_gap_window('dividend-fees', fees)
    assert uses_gap_window('gold-fees', fees)
    assert not uses_gap_window('fund-fees', fees + timedelta(hours=3))


def test_all_six_fund_nav_claims_fit_budget(env, policy):
    from pam.jobs.collection_context import worker_context
    from pam.market.collection_reports import claim_collection_batch

    for index, slot in enumerate(slots('fund-nav', date(2026, 11, 27))):
        with worker_context('fund-nav', slot, slot + timedelta(minutes=15), lambda: None):
            claim_collection_batch(None, 'SOURCE01', f'nav-{index}', slot)
    saturday = instant('2026-11-28T19:00')
    with worker_context('fund-nav', saturday, saturday + timedelta(minutes=15), lambda: None):
        claim_collection_batch(None, 'SOURCE01', 'nav-saturday', saturday)


def test_catchup_keeps_only_missing_exact_shares(env, policy, monkeypatch):
    from pam.market import calendar_runtime, dividend_live_nav, fund_live_nav, gold_nav, registry
    from pam.market.nav_collection_scope import catchup_nav_codes

    captured = instant('2026-11-28T18:00')
    monkeypatch.setattr(calendar_runtime, 'enabled', lambda: False)
    monkeypatch.setattr(env['m'].Observation._meta.get_field('created_at'), 'get_default', lambda: captured)
    for lane, contracts in [
        ('fund-nav', fund_live_nav.nav_targets()[:2]),
        ('dividend-nav', tuple(map(dividend_live_nav.resolve_contract, dividend_live_nav.new_codes()[:2]))),
        ('gold-nav', tuple(map(gold_nav.resolve_contract, gold_nav.new_codes()[:2]))),
    ]:
        current, missing = contracts
        source = registry.register_source(current.spec)
        nav_day = date(2026, 11, 27)
        raw = env['e'].archive(source, env['store'], f'{lane}-fixture'.encode(),
                               fetched_at=captured, as_of_date=nav_day,
                               mime_type=source.spec['mime_types'][0], request_path=source.spec['paths'][0],
                               parser_version=current.parser)
        env['o'].accept(source, raw, env['c'].NAV(current.code, current.share_class, current.currency,
                                                 nav_day, Decimal('1.24')), observed_on=nav_day)
        codes = {current.code, missing.code}
        assert catchup_nav_codes(lane, codes, instant('2026-11-28T19:00')) == {missing.code}
        assert catchup_nav_codes(lane, {current.code}, instant('2026-11-29T21:00')) == set()


def test_formal_idle_tick_skips_writes_but_new_input_wakes_it(managed_users, monkeypatch):
    from django.utils import timezone as django_timezone
    from pam.core.transactions import bump_generation, run_short_write
    from pam.jobs import formal_runtime
    from pam.jobs.models import JobDefinition, JobRun

    managed_users('idle-investor')
    runtime = formal_runtime.FormalSchedulerRuntime()
    try:
        runtime.prepare()
        definition = JobDefinition.objects.get(job_key=formal_runtime.JOB_KEY)
        runtime._execute_pending(definition.pk, startup=True)
        previous = JobRun.objects.get(definition=definition, status='SUCCEEDED')
        at = django_timezone.now() + timedelta(minutes=1)
        monkeypatch.setattr(formal_runtime, 'timezone', SimpleNamespace(now=lambda: at))
        ticks = []
        monkeypatch.setattr(formal_runtime.SchedulerRuntime, '_tick', lambda self, pk: ticks.append(pk))
        runtime._tick(definition.pk)
        assert ticks == []
        assert JobRun.objects.filter(definition=definition).count() == 1
        assert formal_runtime._refresh_due(definition.pk, previous.scheduled_slot + timedelta(minutes=5))
        run_short_write(bump_generation)
        runtime._tick(definition.pk)
        assert ticks == [definition.pk]
    finally:
        runtime.close()

def test_formal_announcement_split_keeps_legacy_grid_before_activation(policy, monkeypatch, tmp_path):
    from pam.jobs.collection_resources import limits
    from pam.jobs.collection_scope import active_lanes

    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    start = instant('2026-12-01T00:00')
    profile = formal_collection_scope.FormalMarketProfile(
        instant('2026-11-26T20:00'), tmp_path, announcement_split_from=start)
    assert not set(active_lanes()) & {
        'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh',
    }
    with profile.policy_context():
        assert times('fund-announcements', '2026-11-30') == ['18:20', '20:20', '22:20']
        assert times('fund-announcements-sp500', '2026-11-30') == []
        assert times('fund-announcements-nasdaq100', '2026-11-30') == []
        assert times('fund-announcements-nasdaq100', '2026-12-01') == ['18:20', '20:20']
        assert times('fund-announcements-sp500', '2026-12-01') == ['19:20', '21:20']
        assert times('fund-announcements', '2026-12-01') == ['22:20']
        for lane in ('fund-announcements', 'fund-announcements-sp500', 'fund-announcements-nasdaq100'):
            assert times(lane, '2026-12-05') == []
        at = instant('2026-12-01T18:20')
        assert dispatch_eligible('fund-announcements-nasdaq100', at, at)
        assert not dispatch_eligible('fund-announcements-nasdaq100', at, at + timedelta(minutes=15))
        assert limits('fund-announcements-nasdaq100', at)['memory_mib'] == 384
    assert times('fund-announcements', '2026-12-01') == ['18:20', '20:20', '22:20']
    assert times('fund-announcements-sp500', '2026-12-01') == []


def test_split_rolling_worker_admits_only_post_activation_slots(policy, monkeypatch, tmp_path):
    from pam.jobs import collection_context, scheduler

    legacy_slot = instant('2026-12-01T18:20')
    cutoff = instant('2026-12-01T18:25')
    now = instant('2026-12-01T18:26')
    profile = formal_collection_scope.FormalMarketProfile(
        instant('2026-11-26T20:00'), tmp_path, announcement_split_from=cutoff)
    job = SimpleNamespace(job_key='purchase-constraint-refresh')
    run = SimpleNamespace(definition=job, scheduled_slot=legacy_slot)
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    monkeypatch.setattr(formal_collection_scope, 'utc_now', lambda: now)
    monkeypatch.setattr(formal_collection_scope, 'require_collection', lambda _: profile)
    monkeypatch.setattr(scheduler, 'check_context_readonly', lambda _: run)
    monkeypatch.setattr(collection_context, 'current',
                        lambda: ('fund-announcements', legacy_slot, legacy_slot + timedelta(minutes=15)))
    with profile.policy_context():
        assert dispatch_eligible('fund-announcements', legacy_slot, now)
        with pytest.raises(ValueError, match='FORMAL_COLLECTION_CALLBACK_WINDOW'):
            profile.check_job_scope(object(), 'callback')


def test_formal_rolling_announcement_windows_preserve_existing_grid(policy, monkeypatch, tmp_path):
    from pam.jobs import collection_scope
    from pam.jobs.collection_schedule import deadline
    from pam.jobs.collection_resources import can_start

    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    monkeypatch.setattr(collection_scope, 'expected_fields', lambda: {
        key: {'handler_key': key, 'version_bindings': {}} for key in formal_collection_scope.JOBS
    })
    profile = formal_collection_scope.FormalMarketProfile(
        instant('2026-11-26T20:00'), tmp_path,
        announcement_split_from=instant('2026-12-01T00:00'),
        rolling_announcement_from=instant('2026-12-02T00:00'))
    with profile.policy_context():
        assert times('dividend-announcements', '2026-12-01') == []
        assert times('dividend-announcements', '2026-12-02') == [
            '08:38', '12:08', '15:08', '17:08', '19:40', '21:40', '22:40']
        assert times('gold-announcements', '2026-12-02') == ['11:08', '20:40', '23:08']
        assert times('gold-announcements', '2026-12-05') == []
        assert times('fund-announcements', '2026-12-02') == ['22:20']
        assert times('fund-announcements-nasdaq100', '2026-12-02') == ['18:20', '20:20']
        assert times('fund-announcements-sp500', '2026-12-02') == ['19:20', '21:20']
        slot = instant('2026-12-02T23:08')
        assert deadline('gold-announcements', slot, slot + timedelta(days=1)) == slot + timedelta(minutes=15)
        assert not can_start('gold-announcements', slot, {'gold-returns': slot - timedelta(minutes=10)})
        assert can_start('gold-announcements', slot, {})
        from pam.jobs.collection_schedule import ROLLING_ANNOUNCEMENT_JOBS
        from pam.jobs.formal_collection_scope import definition_fields

        fields = definition_fields(profile.active_from, announcement_split_from=profile.announcement_split_from,
                                   rolling_announcement_from=profile.rolling_announcement_from)
        assert set(fields) == profile.job_keys
        for key, group in ROLLING_ANNOUNCEMENT_JOBS.items():
            assert fields[key]['config'] == {'group': group}
            assert fields[key]['start_at'] == profile.rolling_announcement_from


def test_rolling_source_claims_do_not_spend_us_announcement_slots(env, policy, monkeypatch, tmp_path):
    from pam.jobs.collection_context import worker_context
    from pam.jobs.collection_schedule import slots
    from pam.jobs.models import SystemSetting
    from pam.market.collection_reports import claim_collection_batch

    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    start = instant('2026-12-02T00:00')
    profile = formal_collection_scope.FormalMarketProfile(
        instant('2026-11-26T20:00'), tmp_path, announcement_split_from=start, rolling_announcement_from=start)
    with profile.policy_context():
        lanes = ('dividend-announcements', 'gold-announcements', 'fund-announcements-sp500',
                 'fund-announcements-nasdaq100', 'fund-announcements')
        scheduled = sorted((slot, lane) for lane in lanes for slot in slots(lane, date(2026, 12, 2)))
        for index, (slot, lane) in enumerate(scheduled):
            with worker_context(lane, slot, slot + timedelta(minutes=15), lambda: None):
                claim_collection_batch(None, 'SOURCE04', f'announcement-{index}', slot)
    budget = 'source-collection-budget:SOURCE04'
    assert len(SystemSetting.objects.get(pk=budget).value['hours']) == 5
    assert len(SystemSetting.objects.get(pk=budget + ':dividend-announcements').value['hours']) == 7
    assert len(SystemSetting.objects.get(pk=budget + ':gold-announcements').value['hours']) == 3


@pytest.mark.parametrize('group,previous,last,now,expected', [
    ('nasdaq100', '18:20', '21T20:20', '09:00', '10:20'),
    ('sp500', '19:20', '21T21:20', '11:21', '11:20'),
    ('nasdaq100', '18:20', '21T20:20', '13:00', '14:20'),
    ('sp500', '19:20', '21T21:20', '13:00', '15:20'),
    ('gold', '20:40', '22T11:08', '14:39', '14:38'),
    ('nasdaq100', '18:20', '22T10:20', '10:21', '14:20'),
    ('nasdaq100', '18:20', '21T20:20', '10:35', '14:20'),
])
def test_announcement_startup_cursor(env, policy, monkeypatch, tmp_path, group, previous, last, now, expected):
    from uuid import uuid4
    from pam.jobs.collection_schedule import JOB_LANES
    from pam.jobs.formal_collection_runtime import FormalMarketRuntime
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition, JobRun

    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    start = instant('2026-12-02T00:00')
    profile = formal_collection_scope.FormalMarketProfile(
        instant('2026-11-26T20:00'), tmp_path, announcement_split_from=start, rolling_announcement_from=start)
    key = f'purchase-constraint-{group}-refresh'
    job = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=start,
        next_slot=instant('2026-12-22T' + previous), interval_seconds=3600)
    run = JobRun.objects.create(definition=job, scheduled_slot=instant('2026-12-' + last),
                                config_version=job.config_version, status='SKIPPED')
    (profile.data_root / 'raw-bodies').mkdir(parents=True)
    runtime = FormalMarketRuntime(profile)
    runtime.token = acquire(uuid4().hex)
    try:
        with profile.policy_context():
            at = instant('2026-12-22T' + now)
            slot = instant('2026-12-22T' + expected)
            assert dispatch_eligible(JOB_LANES[key], slot, at) == (slot <= at)
            runtime._prime_due([job], at)
            job.refresh_from_db()
            assert job.next_slot == runtime.due[key] == slot
            assert list(JobRun.objects.filter(definition=job)) == [run]
    finally:
        runtime.close()


def test_announcement_rewind_rejects_stale_cursor(env, policy, monkeypatch):
    from uuid import uuid4
    from pam.jobs.collection_worker import IndependentSchedulerRuntime
    from pam.jobs.lease import acquire
    from pam.jobs.models import JobDefinition

    start = instant('2026-12-02T00:00')
    monkeypatch.setattr(formal_collection_scope, 'announcement_split_activation', lambda: start)
    key = 'purchase-constraint-nasdaq100-refresh'
    job = JobDefinition.objects.create(job_key=key, handler_key=key, start_at=start,
        next_slot=instant('2026-12-22T18:20'), interval_seconds=3600)
    runtime = IndependentSchedulerRuntime(None, handlers={key: lambda _: None})
    runtime.token = acquire(uuid4().hex)
    try:
        moved = instant('2026-12-22T20:20')
        JobDefinition.objects.filter(pk=job.pk).update(next_slot=moved)
        with pytest.raises(ValueError, match='COLLECTION_DEFINITION_MOVED'):
            runtime._prime_due([job], instant('2026-12-22T13:00'))
        job.refresh_from_db()
        assert job.next_slot == moved
        assert key not in runtime.due
    finally:
        runtime.close()


def test_expanded_announcement_grid_and_source04_buckets(env, policy, monkeypatch, tmp_path):
    from pam.jobs.collection_context import worker_context
    from pam.jobs.models import SystemSetting
    from pam.market.collection_reports import BudgetUnavailable, claim_collection_batch

    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda _: None)
    start = instant('2026-12-02T00:00')
    profile = formal_collection_scope.FormalMarketProfile(
        instant('2026-11-26T20:00'), tmp_path, announcement_split_from=start, rolling_announcement_from=start)
    grid = {
        'fund-announcements-nasdaq100': ['10:20', '14:20', '18:20', '20:20'],
        'fund-announcements-sp500': ['11:20', '15:20', '19:20', '21:20'],
        'fund-announcements': ['22:20'],
        'gold-announcements': ['11:08', '14:38', '20:40', '23:08'],
        'dividend-announcements': ['08:38', '12:08', '15:08', '17:08', '19:40', '21:40', '22:40'],
    }
    with profile.policy_context():
        assert times('fund-announcements-nasdaq100', '2026-12-21') == ['18:20', '20:20']
        assert times('fund-announcements-sp500', '2026-12-21') == ['19:20', '21:20']
        assert times('gold-announcements', '2026-12-21') == ['11:08', '20:40', '23:08']
        for lane, expected in grid.items():
            assert times(lane, '2026-12-22') == expected
            assert not times(lane, '2026-12-26')
            for i, slot in enumerate(slots(lane, date(2026, 12, 22))):
                with worker_context(lane, slot, slot + timedelta(minutes=15), lambda: None):
                    claim_collection_batch(None, 'SOURCE04', f'{lane}-{i}', slot)
                    with pytest.raises(BudgetUnavailable):
                        claim_collection_batch(None, 'SOURCE04', f'retry-{i}', slot + timedelta(seconds=1))
            key = 'source-collection-budget:SOURCE04' + ('' if lane == 'fund-announcements' else ':' + lane)
            assert SystemSetting.objects.get(pk=key).value['hours'] == [int(t[:2]) for t in expected]


def test_final_group_reopens_morning_receipts(monkeypatch):
    from pam.market import announcement_checks as checks

    morning = instant('2026-12-22T10:21')
    items = {'sample': dict(checked_at=morning, result='PUBLISHED')}
    monkeypatch.setattr(checks, 'share_scope', lambda group: {'sample': {'parent_code': 'parent'}})
    monkeypatch.setattr(checks, 'latest', lambda at, group: items)
    assert not checks.due_parents('NASDAQ100', instant('2026-12-22T14:20'))
    assert checks.due_parents('NASDAQ100', instant('2026-12-22T20:20')) == {'parent'}
    items['sample']['checked_at'] = instant('2026-12-22T20:21')
    assert not checks.due_parents('NASDAQ100', instant('2026-12-22T20:22'))


def test_final_gold_pass_reopens_active_catalogue(monkeypatch, settings):
    from pam.jobs.collection_context import worker_context
    from pam.market import purchase_monitor_collection as monitor

    at = instant('2026-12-22T23:08')
    settings.ENVIRONMENT = 'formal'
    monkeypatch.setattr('pam.jobs.collection_context.utc_now', lambda: at)
    monkeypatch.setattr('pam.authentication.owner.get_owner', lambda: SimpleNamespace(pk=1))
    monkeypatch.setattr('pam.market.nav_collection_scope.collection_nav_codes', lambda **kwargs: {'000307'})
    monkeypatch.setattr(monitor, 'universe', lambda: {'parent': dict(pool='GOLD', shares={'000307': 'A'})})
    monkeypatch.setattr(monitor, 'checks_state', lambda: {
        'parent': dict(status='CHECKED', reviewed_on='2026-12-22', pending_documents={})})
    monkeypatch.setattr(monitor, 'latest_overrides', lambda parents: {})
    monkeypatch.setattr(monitor, 'commit_batch', lambda *args: None)
    monkeypatch.setattr(monitor, '_collect_page', lambda *args: dict(status='CHECKED', checked_at=at.isoformat()))
    saved = []
    monkeypatch.setattr(monitor, '_save_check', lambda context, parent, previous, current: saved.append(current))
    collector = SimpleNamespace(clock=lambda: at, client=SimpleNamespace(blocked=False), scope_checker=lambda *args: None)
    with worker_context('gold-announcements', at, at + timedelta(minutes=15), lambda: None):
        monitor.run_monitor(collector, None, group='GOLD', begin=lambda: at)
    assert [item['checked_at'] for item in saved] == [at.isoformat()]
