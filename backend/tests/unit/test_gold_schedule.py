from datetime import date, datetime, timedelta, timezone
import pytest
from pam.market import gold_scope
from pam.jobs import collection_schedule as schedule, calendar_collection_policy as policy, collection_scope
from tests.unit.test_collection_scope import baseline

START='2026-11-08T09:35:00+00:00'

def test_gold_disabled_has_no_phantom_lanes_and_preserves_old_manifest(monkeypatch):
    monkeypatch.setattr(gold_scope, '_value', None)
    assert not any(k.startswith('gold-') for k in collection_scope.active_lanes())
    assert policy.expected_manifest('2026-11-07T10:00:00+00:00')['heavy_lanes'] == ['dividend-fees','dividend-returns','fund-fees','fund-returns']
    assert schedule.slots('gold-nav', date(2026,11,9)) == ()
    from pam.market import fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope,calendar_scope
    for scope in (fund_return_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope,calendar_scope):
        monkeypatch.setattr(scope,'_value',scope.expected_manifest())
    monkeypatch.setattr(collection_scope,'_value',collection_scope.expected_manifest(baseline()))
    assert len(collection_scope.expected_rows())==13
    assert sum(row['enabled']for row in collection_scope.expected_rows())==12
    assert len(collection_scope.active_lanes()) == 12
    assert set(schedule.REFERENCE_LANES).isdisjoint(schedule.LANES)

def test_gold_jobs_attach_to_original_scheduler_and_exact_future_boundary(monkeypatch):
    monkeypatch.setattr(gold_scope,'_value',None)
    monkeypatch.setattr(collection_scope,'_value',collection_scope.expected_manifest(baseline()))
    gold_scope.install_scope(gold_scope.expected_manifest(START))
    gold=[r for r in collection_scope.expected_rows() if r['job_key'].startswith('gold-')]
    assert {r['job_key'] for r in gold} == {'gold-nav-refresh','gold-fee-refresh','gold-return-refresh'}
    assert all(r['start_at']==START and r['max_attempts']==1 for r in gold)
    assert schedule.slots('gold-nav',date(2026,11,7)) == ()
    assert [t.hour for t in schedule.slots('gold-nav',date(2026,11,9))] == [10,11,12,13,14]
    assert schedule.slots('gold-returns',date(2026,11,9)) == ()
    assert [t.hour for t in schedule.slots('gold-returns',date(2026,11,8))] == [12]
    slot=datetime(2026,11,9,14,tzinfo=timezone.utc)
    assert schedule.deadline('gold-fees',slot,policy.TRIAL_END)==slot+timedelta(minutes=50)
    assert schedule.deadline('gold-nav',slot,policy.TRIAL_END)==slot+timedelta(minutes=15)
    assert not schedule.eligible('gold-nav',slot+timedelta(seconds=1),slot+timedelta(seconds=1))
    from pam.jobs.collection_resources import can_start
    monkeypatch.setattr(policy,'_value',policy.expected_manifest('2026-11-07T10:00:00+00:00'))
    assert not can_start('gold-fees',slot,{'fund-fees':slot,'gold-returns':slot})

def test_resource_binding_does_not_depend_on_base_package_loader(tmp_path, monkeypatch):
    from pam.market import gold_catalog
    from shutil import copyfile
    source=gold_catalog.files('pam.market').joinpath('data/gold-otc-scope-v1.json')
    copyfile(str(source),tmp_path/'gold-otc-scope-v1.json')
    monkeypatch.setattr(gold_catalog,'_resource_root',None,raising=False)
    gold_catalog._catalog.cache_clear()
    from pam.market.gold_runtime import install_resources
    install_resources(tmp_path)
    monkeypatch.setattr(gold_catalog,'files',lambda *_: (_ for _ in ()).throw(AssertionError('base package loader')))
    assert len(gold_catalog.catalog()['shares'])==43
    gold_catalog._catalog.cache_clear()


def test_qdii_unknown_subscription_blocks_daily_simulation():
    from pam.jobs.cash_simulation import eligible_plans
    p=dict(plan_id='p',revision_id='r',active=True,module='gold',code='160719',
        frequency_kind='DAILY',effective_date='2026-11-01')
    projection=dict(state='READY',simulation_plans=[dict(plan_id='p',plan_revision_id='r',
        enabled=True,as_of_date='2026-11-01')])
    assert eligible_plans(projection,[p],date(2026,11,9))==[]


def test_initial_budget_is_shared_for_cached_bodies_streams_and_pdfs():
    from pam.market.gold_initial import InitialActivity,Budget,BudgetStop
    at=datetime(2026,11,9,7,17,23,tzinfo=timezone.utc)
    b=Budget(InitialActivity(at,at+timedelta(seconds=3000),('160719',),1,1,7,1,'a'*64))
    b.request();b.request(benchmark=True)
    with pytest.raises(BudgetStop):b.request()
    b.body(b'ab');b.body(b'cd');b.response(b'abcd',0)
    b.cached(b'abcd')
    assert b.bytes==4
    b.cached(b'xyz')
    assert b.bytes==7
    with pytest.raises(BudgetStop):b.cached(b'extra')
    b.pdf()
    with pytest.raises(BudgetStop):b.pdf()
