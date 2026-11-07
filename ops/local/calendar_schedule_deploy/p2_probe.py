"""Pure P2 UNKNOWN regressions under native read-only loading with physical read-only SQLite."""
from datetime import datetime,timezone
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
HOME=Path(__file__).resolve().parent;ROOT=Path('/home/pamtest/pam-wu040')
def require(value,code):
    if not value:raise RuntimeError(code)
def checked(path):
    require(not any(p.is_symlink()for p in(path,*path.parents)),'PROBE_LINK')
    import stat
    info=path.stat();require(stat.S_ISREG(info.st_mode)and info.st_uid==1006 and info.st_nlink==1 and not info.st_mode&0o077,'PROBE_PRIVATE')
    return path.read_bytes()

def bootstrap():
    """Read and seal the helper before executing any of its code."""
    import importlib.util
    require(len(sys.argv) in (3, 4, 5) and os.getuid() == 1006, 'CONTROL_ARGV_UID')
    raw = checked(HOME/'plan.json')
    require(sha256(raw).hexdigest() == sys.argv[1], 'PLAN_SHA')
    plan = json.loads(raw)
    review_raw = checked(HOME/'review.json')
    require(sha256(review_raw).hexdigest() == sys.argv[2], 'REVIEW_SHA')
    review = json.loads(review_raw)
    require(plan.get('operation') == 'CALENDAR_BOUND_SCHEDULE_CAPACITY_V1'
        and review.get('decision') == 'APPROVED_EXACT_CALENDAR_SCHEDULE'
        and review.get('plan_sha256') == sys.argv[1]
        and review.get('controls') == plan['controls'], 'CALENDAR_REVIEW_BINDING')
    require(plan['predecessor_source_commit'] == 'ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99'
        and plan['predecessor_manifest_sha256'] == '2b40c437dfc23c60fc94cf94b9bf82f327e2770b1e763be0c0f6555efb0fc46a'
        and plan['source_commit'] == '@@SOURCE@@'
        and plan['manifest_sha256'] == '@@MANIFEST@@', 'PREDECESSOR_BINDING')
    path = HOME/'control_common.py'
    require(sha256(checked(path)).hexdigest() == plan['controls']['control_common.py'], 'COMMON_HELPER_SHA')
    spec = importlib.util.spec_from_file_location('_calendar_switch_common', path)
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    common.window(plan, HOME)
    common.contract = common.load("_schedule_contract", HOME/"deploy_contract.py")
    return common, plan



def main():
    C,plan=bootstrap();connections=C.readonly_boundary()
    C.install_native(plan,calendar_required=True,readonly=True)
    from dataclasses import replace
    from datetime import date,datetime,timezone
    from pam.market import trading_calendars
    from pam.calculation.closure_inputs import closing_reference_current
    from pam.jobs.trial_runtime import _configured_freshness
    original=trading_calendars.get_calendar
    base=trading_calendars.CALENDARS['cn_sse']
    parameters={'freshness.equity_market.basis':{'value':'TRADING_DAYS'},
        'freshness.equity_market.max_age':{'value':10},'freshness.equity_market.calendar':{'value':'cn_sse'}}
    checks=0
    try:
        for changes,want in(({'uncertain_from':date(2026,11,3)},False),
            ({'coverage_periods':((date(2026,1,1),date(2026,11,2)),(date(2026,11,4),date(2026,12,31)))},False),
            ({'uncertain_from':date(2026,11,5)},True)):
            calendar=replace(base,trading_dates=frozenset({date(2026,11,2),date(2026,11,4)}),**changes)
            trading_calendars.get_calendar=lambda *args,**kwargs:calendar
            require(closing_reference_current(date(2026,11,2),datetime(2026,11,4,9,10,tzinfo=timezone.utc))is want,'P2_CLOSING_REFERENCE_UNKNOWN')
            result=_configured_freshness(date(2026,11,2),datetime(2026,11,4,4,tzinfo=timezone.utc),parameters,'equity_market')
            require((result.status,result.reason)==(('FRESH','WITHIN_CONFIGURED_AGE')if want else('STALE','CALENDAR_UNKNOWN')),'P2_TRADING_FRESHNESS_UNKNOWN')
            checks+=2
    finally:trading_calendars.get_calendar=original
    C.assert_readonly(connections)
    print(json.dumps(dict(passed=True,p2_unknown_rejected=True,checks=checks,source_commit=plan['source_commit'],
        manifest_sha256=plan['manifest_sha256'],source_http=0,live_db_writes=0,filesystem_writes=0,crypto=False),sort_keys=True))


if __name__=='__main__':main()
