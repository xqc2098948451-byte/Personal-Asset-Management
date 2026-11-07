"""Verify the already staged immutable release; create only new reviewed controls."""
import base64
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path,PurePosixPath
import stat
import subprocess
import sys

SOURCE='@@SOURCE@@'
FROM='ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99'
MANIFEST='@@MANIFEST@@'
FROM_MANIFEST='2b40c437dfc23c60fc94cf94b9bf82f327e2770b1e763be0c0f6555efb0fc46a'
ROOT=Path('/home/pamtest/pam-wu040')
CONTROL=PurePosixPath(ROOT.as_posix())/('config/trial-v2/calendar-schedule-'+SOURCE[:12]+'-v4')
RELEASE=PurePosixPath(ROOT.as_posix())/('releases/calendar-schedule-'+SOURCE)
APPROVED_ROOTS=(RELEASE.as_posix(),CONTROL.as_posix())
MAX_ARCHIVE=8*1024**2
PINNED={'pam-web.service','pam-scheduler.service','pam-storage-guard.service',
    'pam-trial-monitor.service','pam-trial-backup-check.service',
    'pam-trial-restore-check.service','pam-intraday-reference.service'}


def require(value,code):
    if not value:raise ValueError(code)


def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def validate(raw,expected,*,now):
    require(type(raw)is bytes and len(raw)<=MAX_ARCHIVE and sha256(raw).hexdigest()==expected,'HOTFIX_STAGE_PAYLOAD_SHA')
    bundle=json.loads(raw);require(set(bundle)=={'files'}and 2<len(bundle['files'])<=512,'HOTFIX_STAGE_FILE_SET')
    files={}
    for target,entry in bundle['files'].items():
        path=PurePosixPath(target)
        require(path.is_absolute()and str(path)==target and '..'not in path.parts and
            any(path.is_relative_to(PurePosixPath(root))and target!=root for root in APPROVED_ROOTS),'HOTFIX_STAGE_TARGET_SCOPE')
        body=base64.b64decode(entry['body'],validate=True)
        require(len(body)<=4*1024**2 and len(body)==entry['size']and sha256(body).hexdigest()==entry['sha256'],'HOTFIX_STAGE_MEMBER_SEAL')
        files[target]=body
    require(sum(map(len,files.values()))<=5*1024**2,'HOTFIX_STAGE_EXPANDED_BOUND')
    require(all(str(CONTROL/name)in files for name in('plan.json','review.json'))and str(RELEASE/'manifest.json')in files,'HOTFIX_STAGE_REQUIRED_MEMBERS')
    plan_raw=files[str(CONTROL/'plan.json')];plan=json.loads(plan_raw);review=json.loads(files[str(CONTROL/'review.json')])
    require(plan['operation']=='CALENDAR_BOUND_SCHEDULE_CAPACITY_V1'and plan.get('operation_revision')==4 and plan['control_root']==str(CONTROL)
        and plan['release_root']==str(RELEASE)and plan['source_commit']==SOURCE and plan['manifest_sha256']==MANIFEST
        and plan['predecessor_source_commit']==FROM and plan['predecessor_manifest_sha256']==FROM_MANIFEST,'HOTFIX_EXACT_FROM_TO')
    created=datetime.fromisoformat(plan['created_at']);deadline=datetime.fromisoformat(plan['deadline'])
    require(created.tzinfo is not None and deadline.tzinfo is not None and created<=now<deadline
        and 0<(deadline-created).total_seconds()<=3600,'HOTFIX_STAGE_WINDOW')
    require(review.get('decision')=='APPROVED_EXACT_CALENDAR_SCHEDULE'and review.get('plan_sha256')==sha256(plan_raw).hexdigest()
        and review.get('controls')==plan['controls'],'HOTFIX_STAGE_REVIEW')
    require(datetime.fromisoformat(plan['policy']['effective_from_utc'])>now,'FIXED_ACTIVATION_PASSED')
    require(set(plan['after_units'])==PINNED and set(plan['controls'])=={
        'controller.py','control_common.py','deploy_contract.py','role_preflight.py','probe_api.py','p2_probe.py','pdf_probe.py','policy_install.py',
        *('new-'+name for name in PINNED)},'HOTFIX_ONLY_SEVEN_PINS')
    require(plan['new_migrations']==[]and plan['caddy_before']==plan['caddy_after'],'HOTFIX_NO_SCHEMA_OR_CADDY')
    manifest_raw=files[str(RELEASE/'manifest.json')]
    require(sha256(manifest_raw).hexdigest()==MANIFEST,'HOTFIX_MANIFEST_SEAL')
    manifest=json.loads(manifest_raw);require(manifest.get('kind')=='PAMCalendarBoundScheduleV16'and manifest.get('calendar_collection_policy')==plan['policy']and manifest['source_commit']==SOURCE
        and json.loads(plan['candidate_manifest_json'])==manifest,'HOTFIX_MANIFEST_SOURCE')
    exact={str(RELEASE/name)for name in manifest['files']}|{str(RELEASE/'manifest.json')}|{
        str(CONTROL/name)for name in(*plan['controls'],'plan.json','review.json')}
    require(set(files)==exact,'HOTFIX_STAGE_EXACT_MEMBERS')
    for name,expected in manifest['files'].items():
        body=files[str(RELEASE/name)];require(len(body)==expected['size']and sha256(body).hexdigest()==expected['sha256'],'HOTFIX_NATIVE_FILE_SEAL')
    for name,expected in plan['controls'].items():require(sha256(files[str(CONTROL/name)]).hexdigest()==expected,'HOTFIX_CONTROL_SEAL')
    return plan,[(PurePosixPath(target),body)for target,body in sorted(files.items())]


def checked(path):
    require(not any(p.is_symlink()for p in(path,*path.parents)),'HOTFIX_READ_LINK')
    info=path.stat();require(stat.S_ISREG(info.st_mode)and info.st_uid==1006 and info.st_nlink==1 and not info.st_mode&0o077,'HOTFIX_READ_PRIVATE')
    return path.read_bytes()


def check_live(plan):
    import sqlite3
    require(os.getuid()==1006,'HOTFIX_STAGE_UID')
    stop=ROOT/'config/STOP_REQUESTED';require(not stop.exists()and not stop.is_symlink(),'HOTFIX_STOP_PRESENT')
    require(sha256(checked(Path(plan['original_control_root'])/'plan.json')).hexdigest()==plan['original_plan_sha256']
        and sha256(checked(Path(plan['original_control_root'])/'result.json')).hexdigest()==plan['installed_predecessor_result_sha256'],'HOTFIX_ORIGINAL_RECEIPT')
    units=Path('/home/pamtest/.config/systemd/user')
    for name,expected in plan['before_units'].items():
        require(sha256(checked(units/name)).hexdigest()==expected,'HOTFIX_CURRENT_UNIT_DRIFT')
        result=subprocess.run(['systemctl','--user','show',name,'-p',','.join((*plan['preserved_effective'][name],'NeedDaemonReload','DropInPaths'))],capture_output=True,text=True,timeout=10)
        require(result.returncode==0,'HOTFIX_UNIT_SHOW')
        state=dict(line.split('=',1)for line in result.stdout.splitlines()if'='in line)
        require(state.get('NeedDaemonReload')=='no'and not state.get('DropInPaths')and all(state.get(k)==v for k,v in plan['preserved_effective'][name].items()),'HOTFIX_EFFECTIVE_DRIFT')
    require(sha256(checked(ROOT/'config/Caddyfile')).hexdigest()==plan['caddy_before'],'HOTFIX_CURRENT_CADDY')
    for name,value in plan['fixed_configs'].items():require(sha256(checked(ROOT/'config'/name)).hexdigest()==value,'HOTFIX_FIXED_CONFIG')
    for declaration in plan['new_scopes']:require(sha256(checked(ROOT/'config'/declaration['filename'])).hexdigest()==declaration['sha256'],'HOTFIX_SCOPE_FILE')
    old=json.loads(checked(Path(plan['predecessor_release_root'])/'manifest.json'))
    require(sha256(checked(Path(plan['predecessor_release_root'])/'manifest.json')).hexdigest()==FROM_MANIFEST,'HOTFIX_CURRENT_MANIFEST')
    new=json.loads(plan['candidate_manifest_json'])
    require({k:v for k,v in old.items()if k not in('kind','source_commit','files','calendar_collection_policy')}=={k:v for k,v in new.items()if k not in('kind','source_commit','files','calendar_collection_policy')}
        and set(old['files'])<=set(new['files'])and {k for k in new['files']if old['files'].get(k)!=new['files'][k]}==set(plan['native_delta']),'HOTFIX_ONLY_TWO_NATIVE_FILES')
    life=json.loads(checked(ROOT/'config/test-lifetime.json'))
    require(life['starts_at']==plan['original_S']and life['expires_at']==plan['original_E']and datetime.now(timezone.utc)<datetime.fromisoformat(plan['original_E']),'HOTFIX_ORIGINAL_LIFETIME')
    with sqlite3.connect('file:'+str(ROOT/'data/sqlite/pam-test.sqlite3')+'?mode=ro',uri=True,timeout=3)as db:
        db.execute('PRAGMA query_only=ON')
        policy=ROOT/'config/calendar-bound-collection-v2.json'
        require(not policy.exists()and not policy.is_symlink()and db.execute("SELECT 1 FROM jobs_systemsetting WHERE key='calendar-bound-collection-v2'").fetchone()is None,'NEW_POLICY_MUST_BE_ABSENT')
        require(datetime.now(timezone.utc)<datetime.fromisoformat(plan['policy']['effective_from_utc']),'FIXED_ACTIVATION_PASSED')
        for key,expected in plan['scope_settings'].items():
            row=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(key,)).fetchone()
            require(row is not None and row[0]==expected['version']and sha256(row[1].encode()).hexdigest()==expected['sha256'],'STATIC_SCOPE_SETTING_CHANGED')
        require([list(row)for row in db.execute('SELECT app,name FROM django_migrations ORDER BY app,name')]==plan['baseline_migrations'],'HOTFIX_ALREADY_SCHEMA35')
        require(digest(db.execute(plan['definitions_sql']).fetchall())==plan['definitions_before_sha256'],'HOTFIX_THIRTEEN_STATIC_DEFINITIONS')
        for item in plan['historical_backup_state'].values():require(digest(db.execute(item['sql']).fetchall())==item['rows_sha256'],'HOTFIX_BACKUP_HISTORY')
    for root in map(Path,APPROVED_ROOTS):
        require(not root.is_symlink()and not any(p.is_symlink()for p in root.parents),'HOTFIX_ROOT_LINK')
        if root.as_posix()==RELEASE.as_posix():
            info=root.stat()
            require(stat.S_ISDIR(info.st_mode)and info.st_uid==1006 and not info.st_mode&0o077,'HOTFIX_REUSED_RELEASE_PRIVATE')
        else:require(not root.exists(),'HOTFIX_CREATE_ONLY_CONTROL_ROOT')
        info=root.parent.stat();require(stat.S_ISDIR(info.st_mode)and info.st_uid==1006 and not info.st_mode&0o022,'HOTFIX_ROOT_PARENT')
    capacity=os.statvfs(ROOT);require(capacity.f_bavail*capacity.f_frsize>10*1024**3+5*1024**2,'HOTFIX_FREE_RESERVE')


def release_inventory():
    actual=set();nodes=0
    def walk_error(error):raise ValueError('HOTFIX_REUSED_NATIVE_WALK_ERROR')from error
    for current,directories,names in os.walk(str(RELEASE),followlinks=False,onerror=walk_error):
        here=Path(current)
        require(len(here.relative_to(Path(str(RELEASE))).parts)<=8,'HOTFIX_REUSED_NATIVE_DEPTH')
        for path,is_directory in [(here,True),*((here/name,True)for name in directories),*((here/name,False)for name in names)]:
            nodes+=1;require(nodes<=1024,'HOTFIX_REUSED_NATIVE_NODES')
            info=path.lstat()
            require(not stat.S_ISLNK(info.st_mode)and info.st_uid==1006 and not info.st_mode&0o077
                and(stat.S_ISDIR(info.st_mode)if is_directory else stat.S_ISREG(info.st_mode)and info.st_nlink==1),
                'HOTFIX_REUSED_NATIVE_NODE')
            if not is_directory:actual.add(PurePosixPath(path.as_posix()))
    return actual


def verify_reused_release(files,*,reader=checked,inventory=release_inventory):
    native=[(target,body)for target,body in files if target.is_relative_to(RELEASE)]
    require(bool(native),'HOTFIX_REUSED_NATIVE_EMPTY')
    require(inventory()=={target for target,body in native},'HOTFIX_REUSED_NATIVE_FILE_SET')
    for target,body in native:require(reader(Path(str(target)))==body,'HOTFIX_REUSED_NATIVE_BYTES')
    return len(native)


def control_members(files):
    return [(target,body)for target,body in files if target.is_relative_to(CONTROL)]


def create_files(files,*,deadline):
    files=control_members(files)
    require(bool(files),'HOTFIX_CONTROL_MEMBERS_EMPTY')
    roots={}
    def unexpired():require(datetime.now(timezone.utc)<deadline,'HOTFIX_STAGE_EXPIRED')
    try:
        for root in (Path(str(CONTROL)),):
            unexpired();root.mkdir(mode=0o700)
            roots[str(root)]=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        for target,body in files:
            unexpired();root=next(root for root in APPROVED_ROOTS if target.is_relative_to(PurePosixPath(root)))
            parts=target.relative_to(PurePosixPath(root)).parts;current=os.dup(roots[root])
            try:
                for part in parts[:-1]:
                    unexpired()
                    try:os.mkdir(part,mode=0o700,dir_fd=current)
                    except FileExistsError:pass
                    following=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=current)
                    os.close(current);current=following
                unexpired();fd=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=current)
                with os.fdopen(fd,'wb')as stream:stream.write(body);stream.flush();os.fsync(stream.fileno())
                os.fsync(current)
            finally:os.close(current)
        for target,body in files:require(checked(Path(str(target)))==body,'HOTFIX_STAGE_READBACK')
    finally:
        for descriptor in roots.values():os.fsync(descriptor);os.close(descriptor)


def main():
    require(os.name=='posix'and len(sys.argv)==2,'HOTFIX_STAGE_ARGS');os.umask(0o077)
    raw=sys.stdin.buffer.read(MAX_ARCHIVE+1);plan,files=validate(raw,sys.argv[1],now=datetime.now(timezone.utc))
    check_live(plan);reused=verify_reused_release(files)
    create_files(files,deadline=datetime.fromisoformat(plan['deadline']))
    print(json.dumps(dict(hotfix_staged=True,files=len(files),payload_sha256=sha256(raw).hexdigest(),
        plan_sha256=next(sha256(body).hexdigest()for target,body in files if str(target)==str(CONTROL/'plan.json')),
        source_commit=SOURCE,manifest_sha256=MANIFEST,active_configuration_changes=0,live_db_writes=0,source_http=0,
        native_reused_readonly=reused,created_control_files=len(control_members(files))),sort_keys=True))


if __name__=='__main__':main()
