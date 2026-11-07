"""Owner-only public metadata probe with physical read-only SQLite."""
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
    runtime,manifest=C.install_native(plan,calendar_required=True,readonly=True)
    from django.test import RequestFactory
    from django.urls import resolve
    from pam.authentication.owner import get_owner
    owner=get_owner();require(owner is not None and owner.is_active,'OWNER_REQUIRED')
    statuses={};hashes={}
    def get(path):
        request=RequestFactory().get(path,HTTP_HOST='110.42.240.113',secure=True)
        request.user=owner;request.request_id='calendar-hotfix-readonly'
        response=resolve(request.path).func(request)
        require(response.status_code==200,'OWNER_GET_STATUS')
        statuses[path]=200;hashes[path]=sha256(response.content).hexdigest()
        return json.loads(response.content)
    health=get('/api/v1/system/health/')['data']
    lanes=health['collectors']['lanes']
    require(len(lanes)==16 and len({row['lane']for row in lanes})==16 and 'calendar'in{row['lane']for row in lanes},'SIXTEEN_REAL_LANES')
    calendars=get('/api/v1/calendars/')
    require(calendars['schema_version']=='trading-calendars-read-v1','CALENDAR_DTO_SCHEMA')
    data=calendars['data'];require(data['updates']['runtime']['enabled']is True,'CALENDAR_AUTO_ENABLED')
    rows=[row for group in data['groups']for row in group['calendars']]
    require(len(rows)==11 and all(row['today']['status']in('OPEN','CLOSED','UNKNOWN')for row in rows),'ELEVEN_CALENDAR_DECISIONS')
    from pam.jobs.models import JobDefinition
    require(JobDefinition.objects.count()==13 and JobDefinition.objects.filter(enabled=True).count()==12,'EXACT_DEFINITIONS')
    C.assert_readonly(connections)
    print(json.dumps(dict(passed=True,source_commit=plan['source_commit'],manifest_sha256=plan['manifest_sha256'],
        api_statuses=statuses,response_sha256=hashes,calendar_public_rows=11,job_definitions=13,enabled_handlers=12,
        collection_lanes=16,calendar_update_status=data['updates']['status'],
        source_http=0,live_db_writes=0,filesystem_writes=0,crypto=False),sort_keys=True))


if __name__=='__main__':main()
