"""Exact already-migrated calendar hotfix; independent review is mandatory.

Natural drain only. Keeps expiry, historical backup facts and scheduler fencing.
An armed failure leaves STOP and stopped roles; it never attempts blind recovery.
"""
from contextlib import closing
from datetime import datetime,timezone
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import ssl
import stat
import subprocess
import sys
import time


HOME=Path(__file__).resolve().parent;ROOT=Path('/home/pamtest/pam-wu040')
UNITS=Path('/home/pamtest/.config/systemd/user');DB=ROOT/'data/sqlite/pam-test.sqlite3'
CORE=('pam-scheduler.service','pam-web.service','pam-caddy.service')
PAUSE=('pam-storage-guard.timer','pam-trial-monitor.timer','pam-trial-backup-check.timer','pam-intraday-reference.timer')
DRAIN=('pam-storage-guard.service','pam-trial-monitor.service','pam-trial-backup-check.service',
       'pam-trial-restore-check.service','pam-intraday-reference.service')


def require(value,code):
    if not value:raise RuntimeError(code)


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(value):return sha256(canonical(value)).hexdigest()


def checked(path):
    require(not any(p.is_symlink()for p in(path,*path.parents)),'CONTROL_LINK')
    s=path.stat();require(stat.S_ISREG(s.st_mode)and s.st_uid==1006 and s.st_nlink==1 and not s.st_mode&0o077,'CONTROL_PRIVATE')
    return path.read_bytes()


def aware(value):
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    return result if result.tzinfo else result.replace(tzinfo=timezone.utc)


def write(path,body,*,create):
    temporary=path if create else path.with_name(path.name+'.dividend-next')
    descriptor=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'wb')as stream:
        stream.write(body);stream.flush();os.fsync(stream.fileno())
    if not create:os.replace(temporary,path)
    descriptor=os.open(path.parent,os.O_RDONLY)
    try:os.fsync(descriptor)
    finally:os.close(descriptor)


def ctl(*args,timeout=45):
    result=subprocess.run(['systemctl','--user',*args],capture_output=True,text=True,timeout=timeout)
    require(result.returncode==0,'SYSTEMCTL_'+args[0].upper().replace('-','_'))
    return result.stdout


def state(name):
    properties='ActiveState,SubState,MainPID,ControlPID,NeedDaemonReload,DropInPaths,MemoryMax,CPUQuotaPerSecUSec,TasksMax,TimeoutStartUSec,RuntimeMaxUSec'
    return dict(line.split('=',1)for line in ctl('show',name,'-p',properties).splitlines()if'='in line)


def active(name):return state(name)['ActiveState']in('active','activating','deactivating')


def read(sql):
    with closing(sqlite3.connect('file:'+str(DB)+'?mode=ro',uri=True,timeout=3))as db:
        db.execute('PRAGMA query_only=ON');return db.execute(sql).fetchall()


def process_counts():
    maintenance=workers=0
    for directory in Path('/proc').iterdir():
        if not directory.name.isdigit()or int(directory.name)==os.getpid():continue
        try:
            if directory.stat().st_uid!=1006:continue
            command=(directory/'cmdline').read_bytes()
        except(FileNotFoundError,PermissionError,ProcessLookupError):continue
        if any(t in command for t in(b'/backup_runtime.py',b'trial_backup_bridge',b'backup_worker.py',
                                     b'backup_supervisor.py',b'trial_restore_check')):maintenance+=1
        if b'pam-collection-'in command or b'collection_worker.py'in command:workers+=1
    return maintenance,workers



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
    require(len(sys.argv)==3,'CONTROLLER_ARGV')
    require(plan['pause_timers']==list(PAUSE),'TIMER_SCOPE')
    armed=paused=installed=False
    result=dict(manual_initial_executed=False,completed=False,phase='PREFLIGHT',source_commit=plan['source_commit'],
        manifest_sha256=plan['manifest_sha256'],source_http_by_controller=0,crypto=False)
    def interrupted(*args):raise RuntimeError('CONTROLLER_TERMINATED')
    signal.signal(signal.SIGTERM,interrupted);signal.signal(signal.SIGINT,interrupted)
    def guard(new=False,policy_new=False):
        require(not(ROOT/'config/STOP_REQUESTED').exists()and not(ROOT/'config/STOP_REQUESTED').is_symlink(),'STOP_PRESENT')
        require(datetime.now(timezone.utc)<aware(plan['deadline']),'DEPLOY_WINDOW_EXPIRED')
        require(sha256(checked(HOME/'plan.json')).hexdigest()==sys.argv[1]
                and sha256(checked(HOME/'review.json')).hexdigest()==sys.argv[2],'PLAN_OR_REVIEW_CHANGED')
        require(not active('pam-test-expiry.service')and active('pam-test-expiry.timer'),'EXPIRY_MUST_REMAIN_UNTOUCHED')
        disk=os.statvfs(ROOT);require(disk.f_bavail*disk.f_frsize>10*1024**3,'MINIMUM_FREE')
        for name,before_sha in plan['before_units'].items():
            expected=plan['after_units'].get(name,before_sha)if new else before_sha
            require(sha256(checked(UNITS/name)).hexdigest()==expected,'UNIT_BYTES_CHANGED')
            current=state(name)
            require(current['NeedDaemonReload']=='no'and not current['DropInPaths'],'UNIT_EFFECTIVE_OVERRIDES')
            require(all(current.get(k)==v for k,v in (plan['after_effective'] if new else plan['preserved_effective'])[name].items()),'UNIT_PROPERTY_CHANGED')
        require(state('pam-storage-guard.service')['TimeoutStartUSec']=='3min','GUARD_180_SECONDS')
        C.runtime_baseline(plan,new=(new or policy_new))
        life=json.loads(checked(ROOT/'config/test-lifetime.json'))
        require(life['starts_at']==plan['original_S'] and life['expires_at']==plan['original_E'],'ORIGINAL_S_E')
        require(sha256(checked(ROOT/'config/Caddyfile')).hexdigest()==plan['caddy_after'if new else'caddy_before'],'CADDY_BYTES')
        for name,value in plan['fixed_configs'].items():
            require(sha256(checked(ROOT/'config'/name)).hexdigest()==value,'FIXED_CONFIG_CHANGED')
        for name,value in plan['controls'].items():
            require(sha256(checked(HOME/name)).hexdigest()==value,'CONTROL_BYTES_CHANGED')
        rows=read(plan['definitions_sql'])
        require(len(rows)==13 and sum(row[2]for row in rows)==12
            and digest(rows)==plan['definitions_before_sha256'],'EXACT_THIRTEEN_STATIC_DEFINITIONS')
        require(read('SELECT app,name FROM django_migrations ORDER BY app,name')==list(map(tuple,plan['baseline_migrations'])),'EXACT_ALREADY_MIGRATED_SCHEMA35')
        for declaration in plan['new_scopes']:
            body=checked(ROOT/'config'/declaration['filename'])
            require(sha256(body).hexdigest()==declaration['sha256'],'EXISTING_SCOPE_FILE_CHANGED')
            value=read("SELECT version,value FROM jobs_systemsetting WHERE key='official-calendars-v1'")
            require(len(value)==1 and value[0][0]==1 and json.loads(value[0][1])==json.loads(body),'EXISTING_SCOPE_SETTING_CHANGED')
        original=Path(plan['original_control_root'])
        require(sha256(checked(original/'plan.json')).hexdigest()==plan['original_plan_sha256']
            and sha256(checked(original/'result.json')).hexdigest()==plan['installed_predecessor_result_sha256'],'ORIGINAL_DEPLOYMENT_RECEIPT')
        predecessor=json.loads(checked(original/'result.json'))
        require(predecessor['completed']is True and predecessor['source_commit']==plan['predecessor_source_commit']
            and predecessor['manifest_sha256']==plan['predecessor_manifest_sha256']
            and predecessor['migrations_run']==predecessor['scope_writes']==predecessor['caddy_writes']==predecessor['controller_database_writes']==0,'ACTUAL_SUCCESSFUL_PREDECESSOR')
        old_manifest=checked(Path(plan['predecessor_release_root'])/'manifest.json')
        require(sha256(old_manifest).hexdigest()==plan['predecessor_manifest_sha256'],'DEPLOYED_8011_MANIFEST')
        for item in plan['historical_backup_state'].values():
            require(digest(read(item['sql']))==item['rows_sha256'],'INTERRUPTED_BACKUP_FACTS_CHANGED')
        for line in ctl('list-units','--all','--plain','--no-legend','--state=active,activating,deactivating',
                        'pam-*-deploy*','pam-*-hotfix*','pam-calendar-inventory*','pam-*-publish*','pam-*-recover*','pam-*-switch*',
                        'pam-*-graph*','pam-*-stage*','pam-calendar-initial*').splitlines():
            unit=line.split()[0]
            require(unit==plan['controller_unit']or unit.startswith('pam-calendar-child-'+plan['source_commit'][:12]+'-'),'FOREIGN_CONTROLLER')
        for line in ctl('list-jobs','--no-legend','--no-pager').splitlines():
            fields=line.split()
            if len(fields)<4 or not fields[1].startswith('pam-'):continue
            require(fields[1]==plan['controller_unit']
                or fields[1].startswith('pam-calendar-child-'+plan['source_commit'][:12]+'-')
                or(fields[1]in DRAIN and fields[2:4]==['start','running']),'FOREIGN_PENDING_ACTION')
    def pending_expired():
        rows=read("SELECT r.status,r.started_at,r.attempt,r.scheduled_slot,d.misfire_grace_seconds,"
            "(SELECT count(*)FROM jobs_jobbatch b WHERE b.run_id=r.id) FROM jobs_jobrun r "
            "JOIN jobs_jobdefinition d ON d.id=r.definition_id WHERE r.status IN('RUNNING','QUEUED','RETRY_PENDING')")
        now=datetime.now(timezone.utc)
        return all(status=='QUEUED'and started is None and attempt==0 and count==0
                   and(now-aware(slot)).total_seconds()>grace for status,started,attempt,slot,grace,count in rows)
    def idle():
        now=datetime.now(timezone.utc)
        return pending_expired()and all(v is None or(aware(v)-now).total_seconds()>45
            for v, in read('SELECT next_slot FROM jobs_jobdefinition WHERE enabled=1'))
    def wait_drain():
        end=time.monotonic()+240
        while True:
            guard();maintenance,workers=process_counts()
            if idle()and not any(active(name)for name in DRAIN)and not maintenance and not workers:return
            require(time.monotonic()<end,'NATURAL_DRAIN_TIMEOUT');time.sleep(1)
    def child(name,*,label=None):
        label=label or name[:-3].replace('_','-')
        require(re.fullmatch(r'[a-z0-9-]{1,50}',label)is not None,'CHILD_RECEIPT_LABEL')
        seconds=plan['child_limits'][name]
        memory,cpu=('192M','20%')if name=='pdf_probe.py'else(('384M','50%')if name=='policy_install.py'else('512M','50%'))
        argv=['systemd-run','--user','--wait','--pipe','--collect','--service-type=exec',
            '--unit=pam-calendar-child-'+plan['source_commit'][:12]+'-'+label,
            '-p','Slice=pam-trial.slice','-p','MemoryMax='+memory,'-p','CPUQuota='+cpu,
            '-p','TasksMax=24','-p','RuntimeMaxSec='+str(seconds),'-p','TimeoutStopSec=10',
            '-p','KillMode=control-group','-p','NoNewPrivileges=yes','-p','UMask=0077',
            '-p','BindsTo='+plan['controller_unit'],'-p','After='+plan['controller_unit'],
            str(ROOT/'runtime/venv/bin/python'),'-I','-B',str(HOME/name),sys.argv[1],sys.argv[2]]
        value=subprocess.run(argv,capture_output=True,timeout=seconds+25)
        write(HOME/(label+'.stdout'),value.stdout,create=True)
        write(HOME/(label+'.stderr'),value.stderr,create=True)
        require(value.returncode==0,'CHILD_FAILED_'+name.upper().replace('.','_'))
        receipts=[]
        for line in value.stdout.splitlines():
            try:item=json.loads(line)
            except(ValueError,TypeError):continue
            if isinstance(item,dict):receipts.append(item)
        require(bool(receipts),'CHILD_RECEIPT_MISSING');return receipts[-1]
    def https(path,expected=None,api=False):
        end=time.monotonic()+25
        while True:
            try:
                with socket.create_connection(('127.0.0.1',443),timeout=3)as tcp:
                    with ssl.create_default_context().wrap_socket(tcp,server_hostname='110.42.240.113')as tls:
                        connection=http.client.HTTPConnection('110.42.240.113',443,timeout=4)
                        connection.sock=tls;connection.request('GET',path,headers={'Host':'110.42.240.113','Connection':'close'})
                        response=connection.getresponse();body=response.read(4*1024**2+1)
                        require(len(body)<=4*1024**2 and response.status==(403 if api else 200),'LOOPBACK_HTTPS_STATUS')
                        require(expected is None or sha256(body).hexdigest()==expected,'LOOPBACK_HTTPS_SHA')
                        return dict(status=response.status,sha256=sha256(body).hexdigest())
            except(OSError,http.client.HTTPException,RuntimeError):
                require(not(ROOT/'config/STOP_REQUESTED').exists()and not(ROOT/'config/STOP_REQUESTED').is_symlink(),'READINESS_STOP')
                require(datetime.now(timezone.utc)<aware(plan['deadline']),'READINESS_EXPIRED')
                require(time.monotonic()<end,'LOOPBACK_READINESS_TIMEOUT');time.sleep(1)
    try:
        write(HOME/'once.json',canonical({'at':datetime.now(timezone.utc).isoformat()}),create=True)
        guard()
        release=Path(plan['release_root']);manifest_raw=checked(release/'manifest.json')
        require(sha256(manifest_raw).hexdigest()==plan['manifest_sha256'],'NATIVE_MANIFEST')
        native=json.loads(manifest_raw)
        require(native['source_commit']==plan['source_commit'],'NATIVE_SOURCE')
        for name,value in native['files'].items():
            body=checked(release/name)
            require(len(body)==value['size']and sha256(body).hexdigest()==value['sha256'],'NATIVE_BODY')
        for name,value in plan['frontend_files'].items():
            body=checked(Path(plan['ui_root'])/name)
            require(len(body)==value['size']and sha256(body).hexdigest()==value['sha256'],'STATIC_BODY')
        require(all(active(n)for n in CORE+PAUSE),'ORIGINAL_CORE_AND_TIMERS_REQUIRED')
        require(process_counts()[0]==0 and not active('pam-trial-backup-check.service')
                and not active('pam-trial-restore-check.service'),'NO_REAL_MAINTENANCE')
        result['phase']='READONLY_NATIVE_PREFLIGHT_BEFORE_PAUSE'
        result['preflight']=child('role_preflight.py');require(result['preflight'].get('passed')is True,'PREFLIGHT_RECEIPT')
        result['pdf_lock']=child('pdf_probe.py');require(result['pdf_lock'].get('passed')is True,'PDF_LINUX_FLOCK_RECEIPT')
        result['p2']=child('p2_probe.py');require(result['p2'].get('passed')is True and result['p2'].get('p2_unknown_rejected')is True,'P2_UNKNOWN_PROBE_RECEIPT')
        result['api_before']=child('probe_api.py',label='owner-api-before');require(result['api_before'].get('passed')is True,'OWNER_PROBE_BEFORE')
        guard();result['phase']='PAUSE_AND_NATURAL_DRAIN';paused=True;ctl('stop',*PAUSE);wait_drain()
        guard()
        for name in plan['after_units']:
            source=UNITS/name
            write(HOME/('before-'+name),checked(source),create=True)
        armed=True;result['phase']='STOP_CORE';ctl('stop',*CORE)
        require(not any(active(n)or state(n)['MainPID']!='0'or state(n)['ControlPID']!='0'for n in CORE)
                and pending_expired()and process_counts()==(0,0),'CORE_NOT_DRAINED')
        end=time.monotonic()+40
        while any(aware(v)>datetime.now(timezone.utc)for v, in read('SELECT expires_at FROM jobs_schedulerlease WHERE id=1')):
            guard();require(time.monotonic()<end,'NATURAL_LEASE_EXPIRY_TIMEOUT');time.sleep(1)
        guard();result['phase']='INSTALL_EXACT_POLICY_AND_THREE_FUTURE_CURSORS'
        require(datetime.now(timezone.utc)<aware(plan['policy']['effective_from_utc']),'FIXED_ACTIVATION_PASSED')
        preserved={table:digest(read('SELECT * FROM '+table+' ORDER BY id'))for table in
            ('market_calendardocument','market_calendarrevision','market_calendarcheck')}
        result['policy_install']=child('policy_install.py')
        receipt=result['policy_install'];unsigned={k:v for k,v in receipt.items()if k!='result_sha256'}
        require(receipt.get('passed')is True and receipt.get('source_commit')==plan['source_commit']and receipt.get('manifest_sha256')==plan['manifest_sha256']and receipt.get('policy_sha256')==C.contract.digest(plan['policy'])and receipt.get('database_writes')==4 and receipt.get('setting_inserts')==1 and receipt.get('result_sha256')==C.contract.digest(unsigned),'POLICY_CHILD_EXACT_RECEIPT')
        result['cursor_updates']=receipt['cursor_updates']
        guard(policy_new=True)
        result['policy_inserted']=True
        for name in plan['after_units']:write(UNITS/name,checked(HOME/('new-'+name)),create=False)
        ctl('daemon-reload');installed=True;guard(True)
        require(all(digest(read('SELECT * FROM '+table+' ORDER BY id'))==value for table,value in preserved.items()),'CALENDAR_INVENTORY_CHANGED_DURING_PIN_SWITCH')
        result['installed_policy_setting']=dict(key='calendar-bound-collection-v2',version=1,sha256=C.contract.digest(plan['policy']))
        guard(True);result['phase']='START_WEB_CADDY';ctl('start','pam-web.service','pam-caddy.service')
        html_sha=plan['frontend_files']['index.html']['sha256']
        # /login is the SPA route. /auth/login is a POST-only backend route and is never a static probe.
        result['https']={path:https(path,html_sha)for path in('/','/login','/overview','/bonds','/equity','/gold','/cash','/strategy','/settings','/history')}
        for name,value in plan['frontend_files'].items():
            if name!='index.html':result['https']['/'+name]=https('/'+name,value['sha256'])
        for path in('/api/v1/system/health/','/api/v1/calendars/','/api/v1/equity/dividend-research/','/api/v1/equity/dividend-returns/'):
            result['https'][path]=https(path,api=True)
        result['phase']='START_UNIQUE_SCHEDULER'
        rows=read('SELECT generation FROM jobs_schedulerlease WHERE id=1');require(len(rows)==1,'ONE_LEASE_ROW')
        generation=rows[0][0];guard(True);ctl('start','pam-scheduler.service')
        end=time.monotonic()+65;first=None
        while True:
            guard(True);require(active('pam-scheduler.service'),'SCHEDULER_ACTIVE')
            rows=read('SELECT generation,heartbeat_at,expires_at FROM jobs_schedulerlease WHERE id=1')
            require(len(rows)==1,'ONE_ADVANCING_LEASE');row=rows[0]
            if row[0]>generation and aware(row[2])>datetime.now(timezone.utc):
                if first is None:first=row
                elif row[1]!=first[1]:break
            require(time.monotonic()<end,'LEASE_DID_NOT_ADVANCE');time.sleep(1)
        result['lease_generation']=row[0];result['phase']='OWNER_READONLY_API'
        result['api']=child('probe_api.py',label='owner-api-after');require(result['api'].get('passed')is True,'OWNER_PROBE_RECEIPT')
        guard(True);result['phase']='RESUME_ORIGINAL_TIMERS';ctl('start',*PAUSE)
        require(all(active(n)for n in CORE+PAUSE+('pam-test-expiry.timer',)),'FINAL_ROLES')
        require(read('PRAGMA quick_check')[0][0]=='ok'and not read('PRAGMA foreign_key_check'),'FINAL_DATABASE')
        guard(True);result.update(completed=True,phase='COMPLETE',finished_at=datetime.now(timezone.utc).isoformat(),
            controller_database_writes=4,migrations_run=0,scope_writes=1,caddy_writes=0,new_market_rows_by_controller=0,job_definitions=13,enabled_handlers=12,guard_timeout_seconds=180,guard_cpu_percent=20,
            original_interrupted_backup_facts_preserved=True,bootstrap=False,natural_collection_verified=False)
    except BaseException as error:
        message=str(error);code=message if re.fullmatch(r'[A-Z0-9_]{1,100}',message)else'CONTROL_FAILURE'
        result.update(error_type=type(error).__name__,error_code=code,armed=armed,migrations_run=0,
            installed=installed,failed_at=datetime.now(timezone.utc).isoformat())
        if armed or paused:
            stop=ROOT/'config/STOP_REQUESTED'
            try:
                if not stop.exists()and not stop.is_symlink():
                    write(stop,canonical({'reason':'CALENDAR_HOTFIX_FAILURE','at':datetime.now(timezone.utc).isoformat()}),create=True)
            except BaseException as failure:result['stop_record_error']=type(failure).__name__
            try:
                value=subprocess.run(['systemctl','--user','stop',*CORE,*PAUSE],capture_output=True,timeout=45)
                result['failure_stop_exit']=value.returncode
            except BaseException as failure:result['failure_stop_error']=type(failure).__name__
    finally:
        write(HOME/'result.json',canonical(result)+b'\n',create=True)
        print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result['completed']else 1)


if __name__=='__main__':main()
