from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.db import connection
from pam.jobs import collection_schedule, collection_resources, formal_collection_scope
from pam.jobs.models import SystemSetting
from pam.market import fund_portfolio_collection as job, fund_portfolio_policy as policy
from pam.market import fund_portfolio_scope as scope
from pam.market.models import FundPortfolioDisclosure, FundPortfolioResult
from tests.collector.test_retention_foundation import env, market_template
from tests.market.test_fund_portfolio_store import AT, sample, seed
from tests.market.test_fund_portfolio_transport import Offline


def run(env, client, slot=AT):
    return job.run_refresh(owner_ids=(1,), slot=slot, store=env['store'], guard=lambda: None,
                           write_guard=lambda: None, client=client)


def test_seal_and_resource_exclusion(env):
    manifest = {'active_from': AT.isoformat()}
    assert policy.JOB not in formal_collection_scope.JOBS
    assert not collection_schedule.slots(policy.LANE, AT.date())
    assert policy.admission(manifest) is None
    SystemSetting.objects.create(key=policy.KEY, value=policy.expected_manifest(manifest))
    token = policy.binding.set(policy.admission(manifest))
    try:
        slots = collection_schedule.slots(policy.LANE, AT.date())
        assert len(slots) == 48 and slots[1]-slots[0] == timedelta(minutes=30)
        assert policy.LANE in collection_resources.HEAVY
        for lane in ('fund-nav', 'gold-returns'):
            assert not collection_resources.can_start(lane, AT, {policy.LANE: AT})
            assert not collection_resources.can_start(policy.LANE, AT, {lane: AT})
        with pytest.raises(ValueError):
            policy.admission({'changed': True})
    finally:
        policy.binding.reset(token)


def test_idle_and_new_holding(env, monkeypatch):
    held = []
    monkeypatch.setattr(scope, 'held_equity_share_codes', lambda **kw: held)
    SystemSetting.objects.create(key=policy.KEY, value=policy.expected_manifest({}))
    policy.wakeup()
    wake_row = SystemSetting.objects.get(pk=policy.WAKE)
    assert wake_row.value is True
    client = Offline('016452')
    assert run(env, client, wake_row.updated_at) == {'failed': 0}
    assert SystemSetting.objects.get(pk=policy.WAKE).value is False
    assert not client.calls
    held.append('016453')
    def parse(body, *, share_code, parent_code):
        assert not connection.in_atomic_block
        return sample(parent_code, parent_code != '159525')
    monkeypatch.setattr(job, 'parse_report', parse)
    assert run(env, client) == {'failed': 0}
    assert client.calls and FundPortfolioDisclosure.objects.count() == 2
    assert FundPortfolioResult.objects.filter(status='SUCCEEDED').count() == 2
    now = FundPortfolioResult.objects.latest('completed_at').completed_at
    assert job.telemetry(owner_ids=(1,), at=now)['covered_count'] == 1
    client.calls.clear()
    monkeypatch.setattr('pam.jobs.report_collection_schedule.portfolio_periods', lambda at: ())
    assert run(env, client, now) == {'failed': 0}
    assert not client.calls


def test_missing_target_fails_without_replacing_root(env, monkeypatch):
    root = seed(env)
    monkeypatch.setattr(scope, 'held_equity_share_codes', lambda **kw: ['016453'])
    client = Mock()
    client.get.side_effect = ValueError('sensitive information')
    assert run(env, client, AT+timedelta(minutes=30)) == {'failed': 1}
    assert client.get.call_args.args[0].code == '159525'
    assert FundPortfolioDisclosure.objects.get() == root
    assert FundPortfolioResult.objects.get().reason == 'PORTFOLIO_SOURCE_FAILED'
    failure = FundPortfolioResult.objects.get()
    stats = job.telemetry(owner_ids=(1,), at=failure.completed_at)
    assert stats['earliest_retry_at'] == failure.retry_at.isoformat()
    assert stats['failure_reasons'] == {failure.reason: 1}


def test_only_latest_unresolved_failures_contribute(env, monkeypatch):
    from pam.market.models import FundPortfolioAttempt
    root = seed(env)
    held = ['016453', '016454', '016455']
    monkeypatch.setattr(job, 'coverage', lambda *_: (held, {}, {}, set(held[:2]), {}))
    for i, (code, status) in enumerate([(0, 'FAILED'), (1, 'FAILED'), (2, 'FAILED'),
                                         (0, 'SUCCEEDED'), (1, 'FAILED')]):
        when = root.observed_at + timedelta(minutes=i)
        attempt = FundPortfolioAttempt.objects.create(request_key=held[code]+'/LATEST', slot_at=when, claimed_at=when)
        fields = (dict(disclosure=root, evidence=root.evidence) if status == 'SUCCEEDED'
                  else dict(reason='PORTFOLIO_SOURCE_FAILED', retry_at=when+timedelta(minutes=30)))
        FundPortfolioResult.objects.create(attempt=attempt, status=status, completed_at=when, **fields)
    period = FundPortfolioAttempt.objects.create(request_key='016454/FB030/20260930', slot_at=when, claimed_at=when)
    FundPortfolioResult.objects.create(attempt=period, status='FAILED', reason='PORTFOLIO_REPORT_FAILED',
                                       completed_at=when, retry_at=when+timedelta(minutes=15))
    stats = job.telemetry(owner_ids=(1,), at=when)
    assert stats['failure_reasons'] == {'PORTFOLIO_SOURCE_FAILED': 1, 'PORTFOLIO_REPORT_FAILED': 1}
    first = when + timedelta(minutes=15)
    assert stats['earliest_retry_at'] == first.isoformat()
    expiry = when + timedelta(minutes=30)
    assert job.telemetry(owner_ids=(1,), at=first)['earliest_retry_at'] == expiry.isoformat()
    assert job.telemetry(owner_ids=(1,), at=expiry)['earliest_retry_at'] is None


def test_real_confirmation_wakes_after_commit_only(strategy_browser, strategy_owner, monkeypatch):
    from tests.market.test_fund_portfolio_scope import candidate
    from tests.account_fixtures import accept, commit_body, post
    from tests.api.test_investment_settlement import baseline
    from pam.market.fund_portfolio_transport import PortfolioHTTP

    baseline(strategy_owner)
    SystemSetting.objects.create(pk=policy.KEY, value=policy.expected_manifest({}))
    calls = []
    original = policy.wakeup

    def observe():
        calls.append(connection.in_atomic_block)
        original()

    monkeypatch.setattr(policy, 'wakeup', observe)
    monkeypatch.setattr(PortfolioHTTP, 'get', lambda *args: pytest.fail('network in confirmation'))
    _, binding = accept(strategy_browser, candidate(code='016453', dca=False), key='portfolio')
    assert calls == [False]
    assert SystemSetting.objects.get(pk=policy.WAKE).value is True
    post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'portfolio')
    assert calls == [False]


def test_report_periods(monkeypatch):
    from datetime import date, datetime, timezone
    from pam.jobs.report_collection_schedule import portfolio_periods
    monkeypatch.setattr('pam.jobs.weekly_fund_policy.staggered_active_at', lambda slot: True)
    for month, kind, end in [(10, 'FB030', date(2026, 9, 30)), (3, 'FB010', date(2025, 12, 31)),
                             (8, 'FB010', date(2026, 6, 30))]:
        day = {10: 21, 3: 25, 8: 24}[month]
        slot = datetime(2026, month, day, 2, 30, tzinfo=timezone.utc)
        assert (kind, end) in portfolio_periods(slot)
        assert not portfolio_periods(slot + timedelta(minutes=30))


def test_formal_job_definition_is_bound(monkeypatch, tmp_path):
    from pam.jobs import collection_scope, formal_market_handlers
    profile = formal_collection_scope.FormalMarketProfile(AT, tmp_path, portfolio_binding='a'*64)
    (profile.data_root / 'raw-bodies').mkdir(parents=True)
    monkeypatch.setattr(formal_collection_scope, 'verify_policy_bindings', lambda root: None)
    monkeypatch.setattr(collection_scope, 'expected_fields',
                        lambda: {k: {'version_bindings': {}} for k in formal_collection_scope.JOBS})
    with profile.policy_context():
        fields = formal_collection_scope.definition_fields(AT)
        assert fields.keys() == profile.job_keys
        assert fields[policy.JOB]['version_bindings'][policy.KEY] == 1
        handlers = formal_market_handlers.build_formal_market_handlers(profile)
        assert handlers.keys() == profile.job_keys
    assert not policy.enabled()


def test_independent_dca_wakeup(strategy_browser, monkeypatch):
    from uuid import uuid4
    from tests.account_fixtures import accept, candidate

    plan = candidate(code='021707')
    plan['changes'] = []
    change = plan['dca_changes'][0]
    del change['holding_id']
    change.update(plan_id=str(uuid4()), fund_code='021707')
    observed = []
    monkeypatch.setattr(policy, 'wakeup', lambda: observed.append(connection.in_atomic_block))
    accept(strategy_browser, plan, key='portfolio-plan')
    assert observed == [False]


def test_transaction_prevents_http(env):
    from django.db import transaction
    from pam.market.fund_portfolio_transport import ProfileRequest
    client = Mock()
    wire = job.ArchivingClient(client, env['store'], lambda: None, lambda: None)
    with transaction.atomic(), pytest.raises(ValueError, match='PORTFOLIO_TRANSACTION'):
        wire.get(ProfileRequest('016453'))
    client.get.assert_not_called()


def test_report_check_binds_kind_and_end(env, monkeypatch):
    from datetime import date
    from tests.market.test_fund_portfolio_store import END
    monkeypatch.setattr(scope, 'held_equity_share_codes', lambda **kw: ['016452'])
    seed(env)
    monkeypatch.setattr(job, 'parse_report', lambda *args, **kwargs: sample('159525', False))
    client = Offline('016452')
    monkeypatch.setattr('pam.jobs.report_collection_schedule.portfolio_periods',
                        lambda at: (('FB030', END), ('FB010', date(2026, 6, 30))))
    assert run(env, client, AT+timedelta(minutes=30)) == {'failed': 1}
    failed = FundPortfolioResult.objects.get(status='FAILED')
    assert failed.attempt.request_key == '016452/FB010/20260630'
    assert failed.reason == 'PORTFOLIO_REPORT_MISSING'
    assert failed.retry_at == failed.completed_at+timedelta(minutes=30)
    assert FundPortfolioDisclosure.objects.count() == 2
