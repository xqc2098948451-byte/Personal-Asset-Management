"""One bounded native policy/cursor write child. Never a controller/backup driver."""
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
    C,plan=bootstrap()
    require(len(sys.argv)==3,'POLICY_CHILD_ARGV')
    # The parent established stopped/drained roles and natural lease expiry.
    # Recheck the lease physically here before loading any native models.
    rows=C.read('SELECT expires_at FROM jobs_schedulerlease WHERE id=1')
    # SQLite's Django storage contract is naive UTC. Plan timestamps remain
    # strict/aware; normalize only this physically read database value.
    require(len(rows)==1 and C.contract.aware(rows[0][0])<=datetime.now(timezone.utc),'POLICY_CHILD_LEASE_MUST_EXPIRE')
    require(not C.read("SELECT 1 FROM jobs_jobrun WHERE status IN('RUNNING','RETRY_PENDING') LIMIT 1"),'POLICY_CHILD_NO_ACTIVE_RUN')
    for name in C.CORE+('pam-storage-guard.service','pam-trial-monitor.service','pam-trial-backup-check.service','pam-trial-restore-check.service','pam-intraday-reference.service')+C.PAUSE:
        fields=dict(line.split('=',1)for line in C.ctl('show',name,'-p','ActiveState,MainPID,ControlPID').splitlines()if'='in line)
        require(fields.get('ActiveState')=='inactive'and all(fields.get(key,'0')=='0'for key in('MainPID','ControlPID')),'POLICY_CHILD_ALL_ROLES_STOPPED')
    cursors=C.install_policy_and_cursors(plan)
    receipt=dict(passed=True,source_commit=plan['source_commit'],manifest_sha256=plan['manifest_sha256'],
        policy_sha256=C.contract.digest(plan['policy']),setting_key='calendar-bound-collection-v2',setting_version=1,
        database_writes=4,setting_inserts=1,cursor_updates=cursors,migrations_run=0,source_http=0,crypto=False)
    receipt['result_sha256']=C.contract.digest(receipt)
    print(json.dumps(receipt,sort_keys=True))

if __name__=='__main__':main()
