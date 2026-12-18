from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import StringIO
import json
from types import SimpleNamespace

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
import pytest

from tests.jobs.test_formal_account_runtime import _holding, managed_users  # noqa: F401


def test_legacy_cadence_upgrades_and_account_change_publishes_on_next_tick(managed_users, monkeypatch):
    from pam.api.display_snapshot_registry import get_spec
    from pam.api.display_snapshots import read_snapshot
    from pam.calculation.models import CurrentAssessment
    from pam.jobs import formal_runtime as formal
    from pam.jobs.models import JobDefinition, JobRun

    owner = managed_users('active-investor')
    now = timezone.now()
    definition = JobDefinition.objects.create(job_key=formal.JOB_KEY, start_at=now,
        next_slot=now + timedelta(seconds=60), **(formal.DEFINITION | {'interval_seconds': 60, 'config_version': 1}))
    monkeypatch.setattr(timezone, 'now', lambda: now)
    runtime = formal.FormalSchedulerRuntime()
    try:
        runtime.prepare()
        definition.refresh_from_db()
        assert definition.interval_seconds == runtime.scheduler.get_job(formal.JOB_KEY).trigger.interval.total_seconds() == 3
        assert definition.config_version == 2
        runtime._execute_pending(definition.pk, startup=True)
        old = CurrentAssessment.objects.get(owner=owner).assessment_id

        now += timedelta(seconds=3)
        with monkeypatch.context() as patch:
            patch.setattr(formal, 'managed_input_config', lambda *a, **k: pytest.fail('Idle valuation input scan'))
            with CaptureQueriesContext(connection) as queries:
                assert not formal._refresh_due(definition.pk, now)
            assert len(queries) == 1
            runtime._tick(definition.pk)
        assert JobRun.objects.filter(definition=definition).count() == 1
        assert formal._refresh_due(definition.pk, now + timedelta(minutes=5, seconds=-3))

        _holding(owner, '017641')
        runtime._tick(definition.pk)
        assert CurrentAssessment.objects.get(owner=owner).assessment_id != old
        equity = read_snapshot(get_spec('/api/v1/equity/'), owner.pk, {})
        assert equity.metadata['state'] == 'CURRENT'
        assert '017641' in json.dumps(equity.payload)
        assert JobRun.objects.filter(definition=definition, status='SUCCEEDED').count() == 2
    finally:
        runtime.close()


@pytest.mark.parametrize(('opening', 'month', 'reports'), [
    ('2027-07-01T16:00:00+00:00', '2027-06', {('SEMIANNUAL', '2027-01')}),
    ('2027-01-01T16:00:00+00:00', '2026-12', {('SEMIANNUAL', '2026-07'), ('ANNUAL', '2026-01')}),
])
def test_formal_reports_wait_for_beijing_day_two_and_are_idempotent(managed_users, monkeypatch, opening, month, reports):
    from pam.history.models import HistoricalReport, MonthlySnapshot
    from pam.history.reports import validate_report_integrity
    from pam.history.snapshots import validate_snapshot_integrity
    from pam.jobs import formal_runtime as formal
    from pam.jobs.models import JobDefinition
    from pam.jobs.scheduler import begin_run, finish_run

    day_two = datetime.fromisoformat(opening)
    now = day_two - timedelta(seconds=1)
    monkeypatch.setattr(timezone, 'now', lambda: now)
    first, second = managed_users('first'), managed_users('second')
    managed_users('admin', role='ACCOUNT_ADMIN')
    managed_users('disabled', state='DISABLED')
    runtime = formal.FormalSchedulerRuntime()
    try:
        runtime.prepare()
        definition = JobDefinition.objects.get(job_key=formal.JOB_KEY)
        runtime._execute_pending(definition.pk, startup=True)
        assert not MonthlySnapshot.objects.exists()
        for now in (day_two, day_two + timedelta(seconds=3)):
            context = begin_run(definition.pk, now, runtime.token)
            handler = runtime.handlers[formal.JOB_KEY]
            assert handler(context).complete and handler(context).complete
            finish_run(context, succeeded=True)

        snapshots = MonthlySnapshot.objects.filter(period=month)
        assert set(snapshots.values_list('owner_id', flat=True)) == {first.pk, second.pk}
        for snapshot in snapshots:
            assert snapshot.captured_at == day_two
            assert validate_snapshot_integrity(snapshot, owner_id=snapshot.owner_id)
            originals = HistoricalReport.objects.filter(owner_id=snapshot.owner_id, report_end_period=month)
            assert set(originals.values_list('report_kind', 'report_start_period')) == reports
            for report in originals:
                assert report.items.get().snapshot_id == snapshot.pk
                assert report.coverage_status == 'INCOMPLETE'
                assert validate_report_integrity(report, owner_id=snapshot.owner_id)
    finally:
        runtime.close()


def test_formal_backfill_command_is_idempotent(managed_users, monkeypatch):
    from pam.history.models import MonthlySnapshot
    from pam.jobs.management.commands import generate_formal_reports as command

    with pytest.raises(CommandError, match='FORMAL_ACCOUNT_MODE_REQUIRED'):
        call_command('generate_formal_reports', '--period', '2026-11')

    monkeypatch.setattr(command, 'settings', SimpleNamespace(SETTINGS_MODULE='pam.config.formal',
        PAM_MANAGED_RESTORE_DATABASE=None))
    monkeypatch.setattr(command, 'connection', SimpleNamespace(vendor='postgresql',
        settings_dict={'NAME': 'pam_formal_test'}))
    monkeypatch.setattr(command, 'verify_local_database', lambda **_: None)
    now = datetime(2026, 12, 1, 16, tzinfo=UTC)
    monkeypatch.setattr(timezone, 'now', lambda: now)
    owner = managed_users('investor')
    managed_users('disabled', state='DISABLED')
    with pytest.raises(CommandError, match='day 2'):
        call_command('generate_formal_reports', '--period', '2026-12')
    for status in ('CREATED', 'EXISTING'):
        output = StringIO()
        call_command('generate_formal_reports', '--period', '2026-11', stdout=output)
        assert json.loads(output.getvalue()) == {'period': '2026-11', 'reports': {'2026-11': {status: 1}}}
    assert MonthlySnapshot.objects.get().owner_id == owner.pk


@pytest.mark.parametrize('protection_complete', [True, False])
def test_formal_retention_beijing_window_and_monitor_receipt(managed_users, monkeypatch, tmp_path, protection_complete):
    from pam.api.system_retention import retention_health
    from pam.core.transactions import run_short_write
    from pam.jobs import formal_collection_runtime, formal_retention as formal
    from pam.jobs.formal_collection_scope import FormalMarketProfile, SETTING_KEY
    from pam.jobs.health import configure_logging
    from pam.jobs.lease import acquire, assert_fence
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import set_setting
    from pam.market.contracts import NAV
    from pam.market.evidence import BodyStore, archive
    from pam.market.models import MarketState
    from pam.market.observations import accept
    from pam.market.registry import SourceSpec, register_source
    from pam.market.retention import Policy, configure_policy

    slot = datetime(2026, 12, 1, 21, 30, tzinfo=UTC)
    now = slot - timedelta(seconds=1)
    monkeypatch.setattr(timezone, 'now', lambda: now)
    profile = FormalMarketProfile(slot - timedelta(days=1), tmp_path)
    (profile.data_root / 'raw-bodies').mkdir(parents=True)
    monkeypatch.setattr(formal, 'require_collection', lambda _: profile)
    monkeypatch.setattr(formal_collection_runtime, 'verify_live_host', lambda _: None)
    configure_policy(Policy(version=formal.POLICY_VERSION))
    MarketState.objects.filter(pk=1).update(protection_complete=protection_complete)
    source = register_source(SourceSpec('formal-fixture', 'v1', 'www.ecb.europa.eu', ('/fixture',),
        ('text/xml',), 4096, 'FIXTURE_ONLY', 1, 'calendar-v1', 'Asia/Shanghai'))
    day = date(2020, 1, 2)
    raw = archive(source, BodyStore(profile.data_root / 'raw-bodies'), b'retention fixture',
        fetched_at=now, as_of_date=day, mime_type='text/xml', request_path='/fixture', parser_version='fixture-v1')
    accept(source, raw, NAV('X', 'A', 'CNY', day, Decimal('1')), observed_on=now.date())
    set_setting(SETTING_KEY, {'admitted': True})
    token = acquire('retention-fixture', ttl_seconds=300)

    def prepare():
        assert_fence(token)
        return formal.prepare_retention(profile)

    definition = run_short_write(prepare)
    runtime = formal.FormalRetention(profile, token, definition, configure_logging())
    runtime.tick(now)
    assert retention_health()['last_run'] is None
    now = slot
    runtime.tick(now)
    last = retention_health()['last_run']
    assert last['started_at'] == last['scheduled_slot'] == slot
    if protection_complete:
        assert last['status'] == 'SUCCEEDED' and last['policy_version'] == formal.POLICY_VERSION
        assert last['phase'] == 'complete' and last['run_started_at'] == slot.isoformat()
        assert last['deleted_observations'] == 1
        # A fresh runtime uses the persisted slot to skip a completed day.
        now = slot + timedelta(seconds=60)
        formal.FormalRetention(profile, token, definition, configure_logging()).tick(now)
    else:
        assert last['status'] == 'FAILED'
        assert last['error_category'] == 'RETENTION_PROTECTION_INCOMPLETE'
        assert last['deleted_observations'] is None
    now = slot + timedelta(minutes=35)
    runtime.tick(now)
    assert JobRun.objects.get(definition=definition).attempt == 1


def test_fingerprint_ignores_only_poll_metadata():
    from pam.jobs.formal_runtime import _fingerprint

    signal = dict(date='2026-12-01', data_date='2026-12-01', drawdown='-0.1',
                  freshness='STALE', reason='BEFORE_MARKET_CLOSE', fetched_at='first')
    fmsa = dict(fetched_at='first', signals={'a': signal.copy(), 'b': signal.copy()},
                valuation={'PE': 20, 'fetched_at': 'source'})
    facts = dict(fmsa_id=1, capital=dict(fmsa=fmsa), fetched_at='other')
    original = json.loads(json.dumps(facts))
    expected = _fingerprint({}, facts)
    assert facts == original
    facts['fmsa_id'] = 2
    fmsa['fetched_at'] = 'second'
    for item in fmsa['signals'].values():
        item['fetched_at'] = 'second'
    assert _fingerprint({}, facts) == expected
    for mapping, changes in [
        (fmsa['signals']['b'], dict(date='2026-11-30', data_date='2026-11-30', drawdown='-0.2',
                                   freshness='FRESH', reason='OTHER')),
        (fmsa['valuation'], dict(PE=21, fetched_at='updated')),
        (facts, dict(fetched_at='updated')),
    ]:
        for key, value in changes.items():
            previous = mapping[key]
            mapping[key] = value
            assert _fingerprint({}, facts) != expected, key
            mapping[key] = previous


def test_formal_refresh_skips_repeat_fmsa_polls_and_publishes_changes(managed_users, monkeypatch, settings):
    from uuid import uuid4
    from pam.calculation.models import InputCapture, ValuationRun
    from pam.core.transactions import read_generation
    from pam.jobs import formal_runtime as formal
    from pam.jobs.models import JobBatch, JobDefinition
    from pam.jobs.scheduler import begin_run, finish_run
    from pam.strategy.models import FmsaSnapshot
    from pam.strategy.presets import preset
    from pam.strategy.service import create_version, current_activation, preview

    now = datetime(2026, 12, 1, 9, tzinfo=UTC)
    monkeypatch.setattr(timezone, 'now', lambda: now)
    owner = managed_users('fmsa-investor')
    settings.PAM_AUTH_KEY_CONFIGURED = True
    auth = dict(actor=owner, session_key=uuid4().hex)
    binding = preview(candidate=preset(), base_generation=read_generation(),
                      base_version=str(current_activation(owner.pk).strategy_version_id), **auth)
    create_version(**{k: v for k, v in binding.items() if k not in ('expires_at', 'change_summary')},
                   idempotency_key=uuid4().hex, **auth)
    runtime = formal.FormalSchedulerRuntime()
    try:
        runtime.prepare()
        definition = JobDefinition.objects.get(job_key=formal.JOB_KEY)
        expected_runs = 0
        # Shanghai close at 07:00 UTC changes freshness even with identical prices.
        for minute, day, loss, pe, freshness, status in [
            (0, '2026-12-01', '-0.1', 20, 'STALE', 'SUCCEEDED'),
            (15, '2026-12-01', '-0.1', 20, 'STALE', 'UNCHANGED'),
            (30, '2026-12-01', '-0.1', 20, 'FRESH', 'SUCCEEDED'),
            (45, '2026-12-01', '-0.2', 20, 'FRESH', 'SUCCEEDED'),
            (60, '2026-11-30', '-0.2', 20, 'STALE', 'SUCCEEDED'),
            (75, '2026-11-30', '-0.2', 21, 'STALE', 'SUCCEEDED'),
        ]:
            now += timedelta(seconds=3)
            fetched = datetime(2026, 12, 1, 6, 30, tzinfo=UTC) + timedelta(minutes=minute)
            FmsaSnapshot.objects.create(fetched_at=fetched, valuation={'PE': pe},
                signals={'csi_div_lowvol': dict(date=day, drawdown=loss)})
            _, facts = formal.managed_input_config(owner.pk, at=now, with_business_inputs=True)
            assert facts['capital']['fmsa']['signals']['csi_div_lowvol']['freshness'] == freshness
            context = begin_run(definition.pk, now, runtime.token)
            assert runtime.handlers[formal.JOB_KEY](context).complete
            finish_run(context, succeeded=True)
            receipt = JobBatch.objects.get(run_id=context.ref.run_id, batch_key=f'account:{owner.pk}').checkpoint
            assert receipt['valuation'] == status, receipt
            expected_runs += int(status == 'SUCCEEDED')
            assert ValuationRun.objects.filter(owner=owner).count() == expected_runs
            assert InputCapture.objects.filter(owner=owner).count() == expected_runs
    finally:
        runtime.close()
