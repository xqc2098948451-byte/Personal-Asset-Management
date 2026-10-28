"""Bounded stop/recovery acceptance; inject exit 1, never exhaust memory or disk."""
from pathlib import Path
from datetime import datetime, timezone
import importlib.util,json,os,subprocess,time

ROOT=Path('/home/pamtest/pam-wu040');RUN=ROOT/'data/completion-20261028/rollout-r2'
os.umask(0o077)
spec=importlib.util.spec_from_file_location('readonly_existing',ROOT/'config/verify_live.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
before=module.state()
drop=Path('/home/pamtest/.config/systemd/user/pam-storage-guard.service.d')
override=drop/'wu040-completion-failure.conf'
assert not override.exists() and not override.is_symlink()
created=not drop.exists()
drop.mkdir(mode=0o700,exist_ok=True)

def call(*args,check=True):
    p=subprocess.run(['systemctl','--user',*args],capture_output=True,text=True,timeout=70)
    if check:assert p.returncode==0,(args,p.returncode)
    return p

def props(name,*keys):
    return dict(line.split('=',1) for line in call('show',name,*['-p'+k for k in keys]).stdout.splitlines())

handler_before=props('pam-test-expiry.service','ExecMainStartTimestampMonotonic')
assert props('pam-storage-guard.service','OnFailure')['OnFailure']=='pam-test-expiry.service'
failure=None;stopped=None;handler_after=None
try:
    call('stop','pam-storage-guard.timer','pam-storage-guard.service')
    override.write_text('[Service]\nExecStart=\nExecStart=/bin/false\nExecStartPost=\n')
    override.chmod(0o600)
    call('daemon-reload')
    rejected=call('start','pam-storage-guard.service',check=False)
    assert rejected.returncode!=0
    failure=props('pam-storage-guard.service','ActiveState','Result','ExecMainStatus','OnFailure','OOMPolicy')
    assert failure['Result']=='exit-code' and failure['ExecMainStatus']=='1'
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        stopped={name:props(name,'ActiveState')['ActiveState'] for name in ('pam-web.service','pam-caddy.service')}
        if set(stopped.values())=={'inactive'}:break
        time.sleep(0.2)
    assert set(stopped.values())=={'inactive'}
    handler_after=props('pam-test-expiry.service','Result','ExecMainStatus','ExecMainStartTimestampMonotonic')
    assert handler_after['Result']=='success' and handler_after['ExecMainStatus']=='0'
    assert int(handler_after['ExecMainStartTimestampMonotonic'])>int(handler_before['ExecMainStartTimestampMonotonic'])
    assert module.state()==before
finally:
    if override.exists():override.unlink()
    if created:drop.rmdir()
    call('daemon-reload')
    call('reset-failed','pam-storage-guard.service',check=False)
    call('start','pam-web.service','pam-caddy.service')
    call('start','pam-storage-guard.timer','pam-storage-guard.service')

healthy=props('pam-storage-guard.service','Result','ExecMainStatus','OnFailure','OOMPolicy','MemoryMax','CPUQuotaPerSecUSec')
assert healthy['Result']=='success' and healthy['ExecMainStatus']=='0'
assert all(props(n,'ActiveState')['ActiveState']=='active' for n in ('pam-web.service','pam-caddy.service'))
assert module.Browser().request('GET','/alive/')[0]==200
assert module.state()==before
result=dict(recorded_at=datetime.now(timezone.utc).isoformat(),status='PASS',injection='temporary ExecStart=/bin/false, no resource exhaustion',
 failed_guard=failure,stopped_services=stopped,handler=handler_after,restored_guard=healthy,
 temporary_override_removed=not override.exists(),trusted_https_restored=True,all_stable_rows_schema_bodies_unchanged=True,
 actual_oom_or_timeout_injection=False)
(RUN/'guard-failure-recovery.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(status='PASS',guard_failure_stops_entry=True,healthy_restored=True)))
