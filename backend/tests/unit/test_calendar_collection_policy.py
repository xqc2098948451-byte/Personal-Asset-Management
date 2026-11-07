from datetime import date, datetime, timedelta, timezone
import importlib.util

import pytest


def module():
    assert importlib.util.find_spec('pam.jobs.calendar_collection_policy'), 'forward calendar policy is not implemented'
    from pam.jobs import calendar_collection_policy
    return calendar_collection_policy


def utc(value):
    return datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(timezone.utc)


def test_policy_module_is_available():
    assert module().KEY=='calendar-bound-collection-v2'


@pytest.fixture
def policy(monkeypatch):
    result=module()
    monkeypatch.setattr(result,'_value',None)
    monkeypatch.setattr(result,'_binding',None)
    return result


def activate(policy):
    policy.install_policy(policy.expected_manifest('2026-11-08T00:00:00+00:00'))


def test_disabled_policy_preserves_original_window(policy):
    at=utc('2026-11-09T10:00:00Z')
    assert not policy.enabled()
    assert policy.effective_deadline('fund-fees',at)==at+timedelta(minutes=15)


@pytest.mark.parametrize('lane',['fund-fees','dividend-fees','fund-returns','dividend-returns'])
def test_only_forward_heavy_slots_get_fifty_minutes(policy,lane):
    activate(policy)
    old=utc('2026-11-07T10:00:00Z');new=utc('2026-11-09T10:00:00Z')
    assert policy.effective_deadline(lane,old)==old+timedelta(minutes=15)
    assert policy.effective_deadline(lane,new)==new+timedelta(minutes=50)


@pytest.mark.parametrize('lane,seconds',[('fund-nav',900),('abc-bond',900),('calendar',900),
    ('SP500',180),('NASDAQ100',180),('SGE_AU9999',180),('XAU_CFD',180),('valuation',120)])
def test_unrelated_windows_never_expand(policy,lane,seconds):
    activate(policy);at=utc('2026-11-09T10:00:00Z')
    assert policy.effective_deadline(lane,at)==at+timedelta(seconds=seconds)


def test_original_lifetime_always_clamps_new_window(policy):
    activate(policy);at=policy.TRIAL_END-timedelta(seconds=11)
    assert policy.effective_deadline('fund-fees',at)==policy.TRIAL_END
    assert policy.effective_deadline('fund-fees',at,end=at+timedelta(seconds=3))==at+timedelta(seconds=3)


def test_policy_shape_and_late_activation_are_explicit(policy):
    value=policy.expected_manifest('2026-11-08T00:00:00+00:00');value['extra']=True
    with pytest.raises(ValueError):policy.install_policy(value)
    with pytest.raises(ValueError):policy.expected_manifest('2026-10-01T00:00:00+00:00')
    with pytest.raises(ValueError):policy.effective_deadline('unknown',utc('2026-11-09T10:00:00Z'))


def test_nontrading_or_unknown_day_is_monitor_until_change(policy,monkeypatch):
    activate(policy)
    from pam.market import trading_calendars
    monkeypatch.setattr(trading_calendars,'evaluate_calendar',lambda *a,**k:type('Decision',(),{'status':'UNKNOWN'})())
    assert policy.domestic_state(date(2027,1,1))=='UNKNOWN'
    assert not policy.full_collection_allowed(date(2027,1,1))
    assert policy.full_collection_allowed(date(2027,1,1),changed=True)


def test_schedule_honors_heavy_deadline_and_rest_day_monitor(policy):
    activate(policy)
    from pam.jobs.collection_schedule import deadline,eligible,slots
    at=utc('2026-11-09T10:00:00Z')
    assert deadline('fund-fees',at,policy.TRIAL_END)==at+timedelta(minutes=50)
    assert eligible('fund-fees',at,at+timedelta(minutes=49))
    assert not eligible('fund-fees',at,at+timedelta(minutes=50))
    assert len(slots('dividend-nav',date(2026,11,14)))==5
    assert len(slots('dividend-fees',date(2026,11,14)))==5


def test_qdii_dca_reuses_confirmed_index_market_calendar(policy):
    activate(policy)
    from pam.market.trading_calendars import evaluate_dca_subscription
    assert evaluate_dca_subscription('equity','016452','sp500',date(2026,11,10)).status=='OPEN'
    assert evaluate_dca_subscription('equity','016452','sp500',date(2026,11,26)).status=='CLOSED'
    assert evaluate_dca_subscription('equity','016452','sp500',date(2027,1,4)).status=='UNKNOWN'
    assert evaluate_dca_subscription('equity','999999','sp500',date(2026,11,10)).status=='UNKNOWN'


def test_unknown_market_mapping_cannot_bypass_suspension(policy):
    activate(policy)
    from pam.market.trading_calendars import evaluate_group
    result=evaluate_group('us_index_funds',date(2026,11,10),purpose='SUBSCRIPTION',
                          fund_code='016452',suspended=True)
    assert (result.status,result.reason)==('CLOSED','FUND_SUSPENDED')


def test_existing_native_collection_loader_loads_optional_policy(policy,monkeypatch,tmp_path):
    from pam.jobs import collection_scope
    (tmp_path/(collection_scope.KEY+'.json')).write_text('{}',encoding='utf-8')
    monkeypatch.setattr(collection_scope,'_binding',None)
    monkeypatch.setattr(collection_scope,'install_scope',lambda value:None)
    loaded=[]
    monkeypatch.setattr(policy,'load_from_config',lambda root:loaded.append(root))
    collection_scope.load_from_config(tmp_path)
    assert loaded==[tmp_path]


@pytest.mark.parametrize('day',['2026-11-09','2026-11-08'])
def test_midday_activation_never_rewrites_earlier_slots(policy,day):
    from pam.jobs.collection_schedule import slots
    local_day=date.fromisoformat(day)
    before={lane:slots(lane,local_day) for lane in ('dividend-returns','dividend-nav','dividend-fees')}
    cutoff=utc(day+'T13:00:00Z')  # 21:00 Shanghai
    policy.install_policy(policy.expected_manifest(cutoff.isoformat()))
    for lane,original in before.items():
        assert tuple(at for at in slots(lane,local_day) if at<cutoff)==tuple(at for at in original if at<cutoff)


def test_forward_dividend_report_due_day_retains_all_five_rounds(policy):
    activate(policy)
    from pam.jobs.collection_schedule import slots
    assert len(slots('dividend-returns',date(2026,11,8)))==5


@pytest.mark.parametrize('effective,slot',[('2026-11-08T13:00:00Z','2026-11-08T13:00:00Z'),
    ('2026-11-09T10:05:00Z','2026-11-09T10:00:00Z')])
def test_report_consumer_uses_same_actual_slot_policy(policy,effective,slot):
    policy.install_policy(policy.expected_manifest(utc(effective).isoformat()))
    from pam.market.dividend_return_collection import selected_periods
    assert selected_periods(utc(slot))
