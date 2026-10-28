"""Observed private operator artifacts; no public API and no secret contents."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,importlib.metadata,json,os,re,sqlite3,subprocess,sys

ROOT=Path('/home/pamtest/pam-wu040');RUN=ROOT/'data/completion-20261028/rollout-r2'
CONFIG=ROOT/'config';SOURCE=json.loads((RUN.parent/'source-binding.json').read_text())
RELEASE=ROOT/'releases'/SOURCE['backend_commit']
os.umask(0o077)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def hashes(base,paths):return {str(p.relative_to(base)):sha(p) for p in sorted(paths) if p.is_file()}
env=dict(line.split('=',1) for line in (CONFIG/'web.env').read_text().splitlines() if line)
assert env['PAM_RELEASE_ROOT']==str(RELEASE)
manifest=json.loads((RUN.parent/'release-7465882-manifest.json').read_text())
for row in manifest['files']:assert sha(RELEASE/row['path'])==row['sha256']
static=Path(re.search(r'root \* "([^\"]+)"',(CONFIG/'Caddyfile').read_text()).group(1))
assert static==ROOT/'releases'/SOURCE['frontend_commit']/'frontend/dist'
unitroot=Path('/home/pamtest/.config/systemd/user')
names={'web':'pam-web.service','caddy':'pam-caddy.service','storage_guard_timer':'pam-storage-guard.timer','expiry_timer':'pam-test-expiry.timer','scheduler':'pam-scheduler.service'}
units={k:subprocess.run(['systemctl','--user','is-active',n],capture_output=True,text=True).stdout.strip() for k,n in names.items()}
assert all(v=='active' for k,v in units.items() if k!='scheduler') and units['scheduler']=='inactive'
caps={}
for name in ('pam-web.service','pam-caddy.service','pam-storage-guard.service','pam-test-expiry.service'):
 caps[name]=dict(line.split('=',1) for line in subprocess.check_output(['systemctl','--user','show',name,'-p','MemoryMax','-p','CPUQuotaPerSecUSec'],text=True).splitlines())
memory=sum(int(p['MemoryMax']) for p in caps.values())//1024**2
cpu=sum(float(p['CPUQuotaPerSecUSec'].removesuffix('ms'))/10 for p in caps.values())
assert memory==1008 and cpu==100
previous=json.loads((RUN/'before-ssh-disconnect.json').read_text())
assert not Path('/proc',str(previous['ssh_launcher_pid'])).exists()
assert not Path('/proc',str(previous['ssh_launcher_ppid'])).exists()
for name,props in previous['units'].items():
 assert props['MainPID']==subprocess.check_output(['systemctl','--user','show',name,'-p','MainPID','--value'],text=True).strip()
 assert '/user.slice/user-1006.slice/user@1006.service/' in props['ControlGroup']
assert subprocess.check_output(['loginctl','show-user','pamtest','-p','Linger'],text=True).strip()=='Linger=yes'
live=json.loads((RUN/'live-check-after-disconnect.json').read_text())
assert live['all_business_tables_and_bodies_match_pretest_baseline'] and live['integrity']=='ok'
assert all(v==0 for v in live['negative_activity'].values())
assert all(v['status']==200 for v in live['authenticated_get_routes'].values())
with sqlite3.connect('file:'+str(ROOT/'data/sqlite/pam-test.sqlite3')+'?mode=ro',uri=True) as conn:
 assert conn.execute('SELECT count(*) FROM jobs_schedulerlease').fetchone()[0]==0
logs=[ROOT/'data/logs'/n for n in ('web.log','caddy.log')]
for p in logs:assert p.is_file() and not p.is_symlink() and p.stat().st_mode&0o077==0 and p.stat().st_size>0
assert (ROOT/'data/logs').stat().st_mode&0o077==0
now=datetime.now(timezone.utc).isoformat()
lifetime=json.loads((CONFIG/'test-lifetime.json').read_text())
source={**SOURCE,'backend_lock_sha256':sha(RELEASE/'backend/requirements.lock'),
 'migration_files_sha256':hashes(RELEASE,list((RELEASE/'backend/pam').glob('*/migrations/*.py'))),
 'calculator_files_sha256':hashes(RELEASE,list((RELEASE/'backend/pam/calculation').rglob('*.py'))),
 'adapter_files_sha256':hashes(RELEASE,list((RELEASE/'backend/pam/market/adapters').glob('*.py'))),
 'dist_files_sha256':hashes(static,list(static.rglob('*'))),
 'operational_templates_sha256':hashes(RELEASE,list((RELEASE/'ops/server').glob('*')))}
configs={str(p):sha(p) for p in [CONFIG/'web.env',CONFIG/'Caddyfile',CONFIG/'test-lifetime.json',CONFIG/'logrotate.conf',*[unitroot/n for n in ('pam-web.service','pam-caddy.service','pam-storage-guard.service','pam-test-expiry.service')]]}
rc=dict(schema_version=1,kind='ReleaseCandidateManifest',environment='isolated_linux_test',recorded_at=now,source=source,
 runtime=dict(python=sys.version.split()[0],sqlite=sqlite3.sqlite_version,django=importlib.metadata.version('Django'),drf=importlib.metadata.version('djangorestframework'),waitress=importlib.metadata.version('waitress'),caddy='2.11.7',caddy_binary_sha256=sha(ROOT/'runtime/caddy-2.11.7/caddy')),
 bindings=dict(backend_root=str(RELEASE/'backend'),frontend_root=str(static),data_root=str(ROOT/'data'),config_root=str(CONFIG),origin='https://110.42.240.113',api_listener='127.0.0.1:18000',tls_listeners=['10.0.0.11:443','127.0.0.1:443'],rendered_config_sha256=configs),
 lifetime={k:lifetime[k] for k in ('starts_at','expires_at')},
 acceptance=dict(wu039_phase1_predecessor='SATISFIED',wu040_complete=False,formal_gate1='NOT_CLAIMED',gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False))
body=json.dumps(rc,indent=2)+'\n';(RUN/'ReleaseCandidateManifest.json').write_text(body)
status=dict(schema_version=1,kind='LinuxTestRuntimeStatus',recorded_at=now,release_manifest_sha256=sha(RUN/'ReleaseCandidateManifest.json'),environment='isolated_linux_test',units=units,
 health=dict(liveness='PASS',database_integrity='PASS',https_auth_api='PASS',scheduler='NO_LEASE',source_validation='UNCHANGED_NOT_ACTIVATED'),
 resource_caps=dict(memory_total_mib=memory,cpu_total_percent=int(cpu),code_budget_gib=4,private_budget_gib=2,minimum_free_gib=10),
 operational_logs=dict(paths=list(map(str,logs)),rotation='size_1MiB_rotate_3_copytruncate_compress_delaycompress',http_access_log_enabled=False),
 independence=dict(user_systemd_linger=True,ssh_disconnected_probe='PASS',literal_codex_desktop_close='NOT_PERFORMED'),
 activity=dict(enabled_jobs=0,source_attempts=0,live_job_runs=0),wu040_complete=False,gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False)
(RUN/'LinuxTestRuntimeStatus.json').write_text(json.dumps(status,indent=2)+'\n')
for name in ('ReleaseCandidateManifest.json','LinuxTestRuntimeStatus.json'):
 (CONFIG/name).write_bytes((RUN/name).read_bytes());(CONFIG/name).chmod(0o600)
(RUN/'observed-resource-caps.json').write_text(json.dumps(caps,indent=2)+'\n')
print(json.dumps(dict(status='PASS',private_contracts_generated=2,stable_processes_after_ssh_disconnect=True,memory_total_mib=memory,cpu_total_percent=cpu,wu040_complete=False)))
