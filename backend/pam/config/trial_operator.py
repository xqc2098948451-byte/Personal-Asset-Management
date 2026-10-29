"""Fixed-scope operator entry. Inspection is read-only and never imports Django."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from decimal import Decimal
import re
import shlex
import stat
import subprocess
import sys

from .trial_profile import (APPROVED_ROOT, load_trial_profile, private_bytes, strict_json,
                            closed, digest, assert_trial_operation_allowed)
from .trial_lifecycle import (_acceptance_hash, atomic_private_bytes, atomic_private_json,
                              commit_trial_start, request_trial_stop)

UNIT_ROOT = Path('/home/pamtest/.config/systemd/user')
BUSINESS_UNITS = ('pam-web.service', 'pam-caddy.service', 'pam-scheduler.service',
    'pam-storage-guard.timer', 'pam-trial-monitor.timer', 'pam-test-expiry.timer')
PRE_START_STOP = ('pam-scheduler.service', 'pam-storage-guard.timer', 'pam-storage-guard.service',
    'pam-trial-monitor.timer', 'pam-trial-monitor.service', 'pam-trial-backup-check.service',
    'pam-test-expiry.timer', 'pam-caddy.service', 'pam-web.service')
STOP_UNITS = PRE_START_STOP
TIMER_SERVICES = {name:name.replace('.timer','.service') for name in STOP_UNITS if name.endswith('.timer')}
BOUND_UNITS = frozenset((*BUSINESS_UNITS, *PRE_START_STOP, 'pam-test-expiry.service',
    'pam-trial-backup-check.service', 'pam-trial.slice')) - {'pam-test-expiry.timer'}
BOUND_CONFIG = frozenset(('web.env', 'Caddyfile', 'logrotate.conf'))


def _business_units(profile):
    return BUSINESS_UNITS + (('pam-trial-backup-check.timer',) if getattr(profile, 'schema_version', 1) == 2 else ())


def _bound_units(profile):
    return BOUND_UNITS | ({'pam-trial-backup-check.timer', 'pam-trial-restore-check.service'} if getattr(profile, 'schema_version', 1) == 2 else set())


def _stop_units(profile):
    return PRE_START_STOP + (('pam-trial-backup-check.timer', 'pam-trial-restore-check.service') if getattr(profile, 'schema_version', 1) == 2 else ())


def backup_service_template(profile, unit):
    if unit == 'pam-trial-backup-check.service':
        return 'pam-trial-backup-check.v2.service.in' if getattr(profile, 'schema_version', 1) == 2 else 'pam-trial-backup-check.service.in'
    if unit == 'pam-trial-restore-check.service' and getattr(profile, 'schema_version', 1) == 2:
        return 'pam-trial-restore-check.service.in'
    raise ValueError('Fixed backup service template required.')


def render_backup_service(profile, unit):
    raw = (profile.release_root / 'ops/server' / backup_service_template(profile, unit)).read_bytes()
    for name, value in dict(RELEASE_ROOT=profile.release_root, CONFIG_ROOT=profile.config_root,
        DATA_ROOT=profile.data_root, TEST_ROOT=profile.test_root, VENV_ROOT=profile.test_root / 'runtime/venv').items():
        raw = raw.replace(('@' + name + '@').encode(), str(value).encode())
    if b'@' in raw:
        raise ValueError('Incomplete fixed backup template substitution.')
    return raw


def _systemctl(*args):
    return subprocess.run(['systemctl', '--user', *args], check=True, timeout=60,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _unit_state(unit):
    if unit not in BOUND_UNITS | {'pam-test-expiry.timer', 'pam-trial-backup-check.timer', 'pam-trial-restore-check.service'}:
        raise ValueError('Unknown operator unit.')
    result = subprocess.run(['systemctl','--user','show',unit,
        '--property=Id,LoadState,ActiveState,MainPID,ControlPID,Unit,FragmentPath,DropInPaths,ExecStart,WorkingDirectory,EnvironmentFiles,Environment,Slice,ControlGroup,MemoryMax,CPUQuotaPerSecUSec,NoNewPrivileges,KillMode'],
        check=True,timeout=5,stdin=subprocess.DEVNULL,capture_output=True,text=True)
    if len(result.stdout)>16384:
        raise ValueError('Unit observation exceeded bound.')
    fields={}
    for line in result.stdout.splitlines():
        key,sep,value=line.partition('=')
        if not sep or key in fields:
            raise ValueError('Malformed unit observation.')
        fields[key]=value
    if fields.get('Id') != unit or fields.get('LoadState') != 'loaded':
        raise ValueError('Required loaded unit is unavailable.')
    return fields


def _inactive_units(units):
    # Timer units have no Service PID interface; their fixed associated service
    # is checked separately, including the external emergency actor at report.
    expanded=tuple(dict.fromkeys((*units,*(TIMER_SERVICES[u] for u in units if u in TIMER_SERVICES))))
    for unit in expanded:
        state=_unit_state(unit)
        if state.get('ActiveState') != 'inactive':
            raise ValueError('A required unit is not exactly inactive.')
        if unit.endswith('.service'):
            if state.get('MainPID') != '0' or state.get('ControlPID') != '0':
                raise ValueError('A stopped service retains a process.')
        elif unit in TIMER_SERVICES or unit == 'pam-trial-backup-check.timer':
            if state.get('Unit') != unit.replace('.timer', '.service') or any(state.get(k,'0') != '0' for k in ('MainPID','ControlPID')):
                raise ValueError('Timer association or process state rejected.')


def _emergency_stop(config_root):
    # Exact root/action were validated by main. Never make stopping depend on
    # potentially damaged profile, RC, database or provenance files.
    written=False
    try:
        atomic_private_json(config_root/'STOP_REQUESTED',dict(reason='OPERATOR_STOP',
            observed_at=datetime.now(timezone.utc).isoformat(),scope_sha256=None,scope_state='UNKNOWN'))
        written=True
    except (OSError,ValueError,TypeError):
        pass
    _systemctl('--no-block','start','pam-test-expiry.service')
    return dict(status='STOP_QUEUED',scope_sha256=None,scope_state='UNKNOWN',marker_written=written,production_authorized=False)


PROCESS_CAPS={'pam-web.service':(512,45),'pam-caddy.service':(160,15),'pam-scheduler.service':(256,32)}
ENV_KEYS=frozenset(('PAM_RELEASE_ROOT','PAM_CONFIG_ROOT','PAM_DATA_ROOT','PAM_DB_PATH','PAM_ENVIRONMENT',
    'DJANGO_SETTINGS_MODULE','PAM_TEST_ORIGIN','TMPDIR','XDG_DATA_HOME','XDG_CONFIG_HOME','PYTHONDONTWRITEBYTECODE'))


def _reviewed_service(profile,unit):
    # Read the exact already-hash-verified unit; preserve repeated Environment
    # assignments instead of silently taking only the last one.
    section=None; fields={}; environment={}
    for raw in private_bytes(UNIT_ROOT/unit).decode('utf-8').splitlines():
        line=raw.strip()
        if not line or line.startswith(('#',';')):continue
        if line.startswith('['):section=line;continue
        if section != '[Service]':continue
        key,sep,value=line.partition('=')
        if not sep or value.endswith('\\'):
            raise ValueError('Unsupported reviewed service syntax.')
        if key=='Environment':
            for assignment in shlex.split(value):
                name,separator,content=assignment.partition('=')
                if separator and name in ENV_KEYS:environment[name]=content
        elif key in ('ExecStart','WorkingDirectory','EnvironmentFile','MemoryMax','CPUQuota','Slice','NoNewPrivileges','KillMode','Type'):
            if key in fields:raise ValueError('Ambiguous reviewed service directive.')
            fields[key]=value
    bridge = getattr(profile, 'schema_version', 1) == 2 and unit in ('pam-trial-backup-check.service', 'pam-trial-restore-check.service')
    memory,cpu=(32,2) if bridge else PROCESS_CAPS[unit]
    nnp='no' if unit=='pam-caddy.service' else 'yes'
    if any(fields.get(k)!=v for k,v in dict(MemoryMax=str(memory)+'M',CPUQuota=str(cpu)+'%',
        Slice='pam-trial.slice',NoNewPrivileges=nnp,KillMode='control-group').items()):
        raise ValueError('Reviewed service violates fixed trial budget or isolation.')
    command=shlex.split(fields.get('ExecStart',''))
    if not command or not Path(command[0]).is_absolute() or Path(fields.get('WorkingDirectory','')) != profile.release_root/'backend':
        raise ValueError('Reviewed service execution binding rejected.')
    envfile=fields.get('EnvironmentFile')
    if bridge:
        if envfile is not None or fields.get('Type') != 'exec' or private_bytes(UNIT_ROOT / unit) != render_backup_service(profile, unit):
            raise ValueError('Fixed V2 host supervisor contract rejected.')
    elif unit != 'pam-caddy.service':
        if envfile is None or Path(envfile) != profile.config_root/'web.env':
            raise ValueError('Reviewed environment file binding rejected.')
        for line in private_bytes(profile.config_root/'web.env').decode('utf-8').splitlines():
            key,sep,value=line.partition('=')
            if sep and key in ENV_KEYS:
                words=shlex.split(value)
                if len(words)!=1:raise ValueError('Ambiguous non-secret environment binding.')
                environment[key]=words[0]
        expected=dict(PAM_RELEASE_ROOT=profile.release_root,PAM_CONFIG_ROOT=profile.config_root,
            PAM_DATA_ROOT=profile.data_root,PAM_DB_PATH=profile.db_path)
        if any(Path(environment.get(k,''))!=v for k,v in expected.items()) or any(environment.get(k)!=v for k,v in
            dict(PAM_ENVIRONMENT='isolated_linux_test',DJANGO_SETTINGS_MODULE='pam.config.production',PAM_TEST_ORIGIN=profile.https_origin).items()):
            raise ValueError('Reviewed non-secret environment scope rejected.')
    elif envfile is not None:
        raise ValueError('Unexpected Caddy environment file.')
    return fields,command,environment


def _small_file(path):
    with path.open('rb') as stream:data=stream.read(65537)
    if len(data)>65536:raise ValueError('Process observation exceeded bound.')
    return data


def _process_observation(pid):
    if type(pid) is not int or pid<=0:raise ValueError('Positive process identity required.')
    root=Path('/proc')/str(pid)
    groups=_small_file(root/'cgroup').decode().splitlines()
    unified=[line[3:] for line in groups if line.startswith('0::')]
    if len(unified)!=1:raise ValueError('Unified process cgroup required.')
    environment={}
    for entry in _small_file(root/'environ').split(b'\0'):
        key,sep,value=entry.partition(b'=')
        if sep and key.decode('ascii',errors='ignore') in ENV_KEYS:
            environment[key.decode('ascii')]=value.decode('utf-8')
    return dict(exe=str((root/'exe').readlink()),cwd=str((root/'cwd').readlink()),cgroup=unified[0],
        argv=[item.decode('utf-8') for item in _small_file(root/'cmdline').split(b'\0') if item],environment=environment)


def _capability_process_observation(pid):
    root=Path('/proc')/str(pid)
    fields={key:value.strip() for key,separator,value in
        (line.partition(':') for line in _small_file(root/'status').decode().splitlines()) if separator}
    groups=[line[3:] for line in _small_file(root/'cgroup').decode().splitlines() if line.startswith('0::')]
    if len(groups)!=1:raise ValueError('Capability process unified cgroup required.')
    return dict(argv=[value.decode() for value in _small_file(root/'cmdline').split(b'\0') if value],
        cgroup=groups[0],uids=[int(value) for value in fields['Uid'].split()],
        cap_eff=int(fields['CapEff'],16),cap_prm=int(fields['CapPrm'],16),no_new_privs=int(fields['NoNewPrivs']))


def _caddy_binary_metadata(binary):
    path=Path(binary)
    info=path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):raise ValueError('Regular reviewed Caddy binary required.')
    hasher=sha256()
    with path.open('rb') as source:
        for block in iter(lambda:source.read(65536),b''):hasher.update(block)
    result=subprocess.run(['/usr/sbin/getcap','-n',str(path)],check=True,timeout=5,
        stdin=subprocess.DEVNULL,capture_output=True,text=True)
    prefix=str(path)+' '
    output=result.stdout.strip()
    capability=output[len(prefix):] if output.startswith(prefix) and len(output)<4096 else ''
    return dict(owner=info.st_uid,mode=stat.S_IMODE(info.st_mode),sha256=hasher.hexdigest(),capabilities=capability)


def _verify_caddy_binary(profile,binary):
    components=strict_json(_small_file(profile.release_root/'ops/server/runtime-components.json'))
    expected=components['caddy_linux_amd64_binary_sha256']
    digest(expected)
    metadata=_caddy_binary_metadata(binary)
    if metadata != dict(owner=0,mode=0o755,capabilities='cap_net_bind_service=ep',sha256=expected):
        raise ValueError('Reviewed Caddy binary ownership, capability or hash rejected.')


def _cgroup_limits(group):
    if type(group) is not str or not group.startswith('/') or '..' in group.split('/') or '\\' in group:
        raise ValueError('Cgroup path rejected.')
    root=Path('/sys/fs/cgroup')/group.lstrip('/')
    memory=_small_file(root/'memory.max').decode().strip()
    cpu=_small_file(root/'cpu.max').decode().split()
    if not memory.isdigit() or len(cpu)!=2 or not all(v.isdigit() for v in cpu):
        raise ValueError('Finite kernel resource caps required.')
    return int(memory),int(cpu[0]),int(cpu[1])


def _quota_us(value):
    match=re.fullmatch(r'(\d+(?:\.\d+)?)(us|ms|s)',value or '')
    if not match:raise ValueError('Finite effective CPU quota required.')
    return Decimal(match[1])*{'us':1,'ms':1000,'s':1000000}[match[2]]


def _verify_effective_units(profile):
    verification={}
    business_slice=_unit_state('pam-trial.slice')
    group=business_slice.get('ControlGroup','')
    if (business_slice.get('ActiveState')!='active' or not group.endswith('/pam-trial.slice')
        or business_slice.get('MemoryMax')!=str(992*1024**2) or _quota_us(business_slice.get('CPUQuotaPerSecUSec'))!=990000):
        raise ValueError('Effective business slice rejected.')
    memory,quota,period=_cgroup_limits(group)
    if memory!=992*1024**2 or period<=0 or quota*100!=99*period:
        raise ValueError('Kernel business slice cap rejected.')
    for unit in _business_units(profile):
        state=_unit_state(unit)
        if (state.get('ActiveState')!='active' or Path(state.get('FragmentPath',''))!=UNIT_ROOT/unit
            or state.get('DropInPaths')!=''):
            raise ValueError('Effective unit origin or state rejected.')
        if unit in TIMER_SERVICES or unit == 'pam-trial-backup-check.timer':
            if state.get('Unit')!=unit.replace('.timer', '.service'):raise ValueError('Effective timer association rejected.')
            continue
        fields,command,environment=_reviewed_service(profile,unit)
        expected_memory,expected_cpu=PROCESS_CAPS[unit]
        executions=re.findall(r'\{ path=(.*?) ; argv\[\]=(.*?) ;',state.get('ExecStart',''))
        if len(executions)!=1 or executions[0][0]!=command[0] or shlex.split(executions[0][1])!=command:
            raise ValueError('Effective executable contract rejected.')
        expected_file=fields.get('EnvironmentFile','')
        if expected_file:expected_file+=' (ignore_errors=no)'
        if (state.get('EnvironmentFiles','')!=expected_file or state.get('Slice')!='pam-trial.slice'
            or state.get('MemoryMax')!=str(expected_memory*1024**2) or _quota_us(state.get('CPUQuotaPerSecUSec'))!=expected_cpu*10000
            or state.get('NoNewPrivileges')!=fields['NoNewPrivileges'] or state.get('KillMode')!='control-group'
            or Path(state.get('WorkingDirectory',''))!=profile.release_root/'backend'
            or state.get('ControlPID')!='0' or not state.get('MainPID','').isdigit() or int(state['MainPID'])<=0
            or state.get('ControlGroup')!=group+'/'+unit):
            raise ValueError('Effective service scope or resource policy rejected.')
        if unit=='pam-caddy.service':_verify_caddy_binary(profile,command[0])
        try:
            process=_process_observation(int(state['MainPID']))
        except PermissionError:
            if unit!='pam-caddy.service':raise
            # The sole reviewed file-capability process is non-dumpable. Do not
            # pretend that exe/cwd/environ were read or broaden other services.
            process=_capability_process_observation(int(state['MainPID']))
            effective_env={}
            for entry in shlex.split(state.get('Environment','')):
                key,separator,value=entry.partition('=')
                if separator and key in ENV_KEYS:effective_env[key]=value
            if (process['argv']!=command or process['cgroup']!=state['ControlGroup'] or process['uids']!=[1006]*4
                or process['cap_eff']!=1024 or process['cap_prm']!=1024 or process['no_new_privs']!=0
                or any(effective_env.get(key)!=value for key,value in environment.items())):
                raise ValueError('Restricted capability process proof rejected.')
            verification[unit]='CAPABILITY_PROCESS_RESTRICTED'
        else:
            if (Path(process['exe'])!=Path(command[0]).resolve(strict=True) or process['argv']!=command
                or Path(process['cwd'])!=profile.release_root/'backend' or process['cgroup']!=state['ControlGroup']
                or any(process['environment'].get(key)!=value for key,value in environment.items())):
                raise ValueError('Actual process differs from reviewed execution context.')
            verification[unit]='FULL_PROCESS_CONTEXT'
        memory,quota,period=_cgroup_limits(state['ControlGroup'])
        if memory!=expected_memory*1024**2 or period<=0 or quota*100!=expected_cpu*period:
            raise ValueError('Actual service cgroup cap rejected.')
        after=_unit_state(unit)
        if after.get('MainPID')!=state['MainPID'] or after.get('ActiveState')!='active':
            raise ValueError('Process changed during activation verification.')
    return verification


def inspect_profile(profile):
    return dict(kind='PAMTrialInspection', phase=profile.phase, scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256, status='CONFIGURATION_VERIFIED_ONLY',
        jobs=[j['key'] for j in profile.jobs], source01_code_count=len(profile.sources['source01_codes']),
        source_calendar='NOT_ADMITTED', data_freshness='NOT_CLAIMED',
        source05='DISABLED_BY_PROFILE' if not any(j['key']=='bond-quote-refresh' for j in profile.jobs) else 'REQUIRES_MATCHED_RECEIPT',
        source06='DISABLED_BY_PROFILE' if not any(j['key']=='bond-contract-refresh' for j in profile.jobs) else 'REQUIRES_LIVE_QUALIFICATION',
        monthly_snapshot='DISABLED_BY_PROFILE' if not any(j['key']=='monthly-snapshot' for j in profile.jobs) else 'REQUIRES_ELIGIBILITY',
        formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False)


def _integration(profile):
    review = strict_json(private_bytes(profile.config_root / 'trial-integration.json'))
    closed(review, 'schema_version kind scope_sha256 rc_manifest_sha256 work_commit integrated_main_commit review_evidence_sha256 unit_files config_files result production_authorized')
    seal = strict_json(private_bytes(profile.release_root / 'rc-manifest.json', max_bytes=524288))
    raw = private_bytes(profile.config_root / 'trial-evidence/integration-review.json')
    evidence = strict_json(raw)
    for field in ('work_commit', 'integrated_main_commit'):
        import re
        if type(review[field]) is not str or not re.fullmatch('[0-9a-f]{40}', review[field]):
            raise ValueError('Integration commit rejected.')
    digest(review['review_evidence_sha256'])
    if (review['schema_version'] != 1 or review['kind'] != 'PAMTrialIntegration'
        or review['scope_sha256'] != profile.scope_sha256 or review['rc_manifest_sha256'] != profile.rc_manifest_sha256
        or review['work_commit'] != seal['source_commit'] or review['result'] != 'PASS'
        or review['production_authorized'] is not False or sha256(raw).hexdigest() != review['review_evidence_sha256']
        or type(evidence) is not dict or evidence.get('result') != 'PASS'
        or any(evidence.get(k) != review[k] for k in ('scope_sha256','rc_manifest_sha256','work_commit','integrated_main_commit','unit_files','config_files'))):
        raise ValueError('Actual reviewed integration receipt required.')
    for key, names, directory in (('unit_files', _bound_units(profile), UNIT_ROOT), ('config_files', BOUND_CONFIG, profile.config_root)):
        if type(review[key]) is not dict or set(review[key]) != names:
            raise ValueError('Complete fixed deployment binding required.')
        for name, expected in review[key].items():
            digest(expected)
            if sha256(private_bytes(directory / name)).hexdigest() != expected:
                raise ValueError('Reviewed deployment configuration drifted.')
    if getattr(profile, 'schema_version', 1) == 2:
        for unit in ('pam-trial-backup-check.service', 'pam-trial-restore-check.service'):
            _reviewed_service(profile, unit)


def accept_trial(profile):
    assert_trial_operation_allowed(profile, operation='exercise')
    raw = private_bytes(profile.config_root / 'trial-acceptance-candidate.json')
    evidence = strict_json(raw)
    result = _acceptance_hash(profile, evidence)
    target = profile.config_root / 'trial-acceptance.json'
    if target.exists() and strict_json(private_bytes(target)) != evidence:
        raise ValueError('Cannot replace accepted trial evidence.')
    atomic_private_json(target, evidence)
    return dict(status='TRIAL_EVIDENCE_ACCEPTED_ONLY', acceptance_sha256=result,
        formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False)


def start_trial(profile):
    # A test PASS alone cannot advance S. Ordinary integration and its independent
    # review must already have been published by the operator with exact bindings.
    _integration(profile)
    if getattr(profile, 'schema_version', 1) == 2:
        from .trial_v2 import validate_carry_database
        validate_carry_database(profile)
    evidence = strict_json(private_bytes(profile.config_root / 'trial-acceptance.json'))
    _acceptance_hash(profile, evidence)
    for unit in (*_business_units(profile), 'pam-test-expiry.service'):
        path = UNIT_ROOT / unit
        if not path.is_file() or path.is_symlink():
            raise ValueError('All reviewed user units must already be installed.')
    assert_trial_operation_allowed(profile, operation='start')
    try:
        _inactive_units(('pam-test-expiry.service',))
        stopped = _stop_units(profile)
        _systemctl('stop', *stopped)
        _inactive_units(stopped)
        window = commit_trial_start(profile, evidence, clock=lambda: datetime.now(timezone.utc))
        current = strict_json(private_bytes(profile.config_root / 'trial-profile.json'))
        current['phase'] = 'observation'
        atomic_private_json(profile.config_root / 'trial-profile.json', current)
        load_trial_profile(profile.config_root, profile.test_root, require_observation=True)
        atomic_private_bytes(UNIT_ROOT / 'pam-test-expiry.timer',
            private_bytes(profile.config_root / 'pam-test-expiry.timer'))
        _systemctl('daemon-reload')
        _systemctl('enable', '--now', *_business_units(profile))
        verification=_verify_effective_units(profile)
        _integration(profile)
    except Exception:
        # S remains immutable even after failed activation. The incident is real
        # downtime, never justification for starting a later fresh month.
        request_trial_stop(profile, reason='GUARD_FAILED', observed_at=datetime.now(timezone.utc))
        raise
    return dict(status='TRIAL_UNITS_ACTIVE', starts_at=window.starts_at.isoformat(),
        expires_at=window.expires_at.isoformat(),process_verification=verification,
        formal_gate5='BLOCKED_INDEPENDENT_COPY', production_authorized=False)


def _register(profile, activate):
    if getattr(profile, 'schema_version', 1) == 2:
        raise ValueError('V2 carries existing jobs; register/activate is forbidden.')
    assert_trial_operation_allowed(profile, operation='start')
    expected = {'PAM_CONFIG_ROOT':str(profile.config_root), 'PAM_DB_PATH':str(profile.db_path),
        'PAM_RELEASE_ROOT':str(profile.release_root), 'PAM_DATA_ROOT':str(profile.data_root),
        'PAM_ENVIRONMENT':'isolated_linux_test', 'DJANGO_SETTINGS_MODULE':'pam.config.production'}
    if any(os.environ.get(k) != v for k, v in expected.items()):
        raise ValueError('Explicit limited-runtime environment required for registration.')
    argv = [sys.executable, str(profile.release_root / 'backend/manage.py'), 'prepare_trial_jobs',
        '--trial-profile', str(profile.config_root / 'trial-profile.json')]
    if activate:
        argv.append('--activate')
    subprocess.run(argv, cwd=profile.release_root / 'backend', check=True, timeout=60,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dict(status='JOBS_ACTIVATED' if activate else 'JOBS_PREPARED_DISABLED', production_authorized=False)


def report_trial(profile):
    from .trial_monitor import write_daily_report, write_final_report
    from .trial_lifecycle import _window, SHANGHAI
    now = datetime.now(timezone.utc)
    start = profile.config_root / 'trial-start.json'
    if not start.is_file():
        return dict(status='NOT_STARTED', production_authorized=False)
    window = _window(profile, strict_json(private_bytes(start)))
    if now >= window.expires_at:
        _inactive_units((*_stop_units(profile),'pam-test-expiry.service'))
        receipt = write_final_report(profile, stopped_at=now)
        return dict(status='FINAL_REPORT_WRITTEN', sha256=receipt.sha256, production_authorized=False)
    day = now.astimezone(SHANGHAI).date().isoformat()
    def samples():
        for name in ('samples.jsonl.3','samples.jsonl.2','samples.jsonl.1','samples.jsonl'):
            path = Path(profile.monitor['report_root']) / name
            if path.is_file():
                for line in private_bytes(path, max_bytes=1048576).splitlines():
                    yield strict_json(line)
    receipt = write_daily_report(profile, samples(), local_day=day)
    return dict(status='PARTIAL_DAY_REPORT_WRITTEN', sha256=receipt.sha256, production_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--action', choices=('inspect','register','activate','accept','start','stop','report'), default='inspect')
    args = parser.parse_args(argv)
    try:
        path = Path(args.profile)
        if path != Path(APPROVED_ROOT) / 'config/trial-profile.json' or not path.is_absolute():
            raise ValueError('Exact approved profile path required.')
        if args.action == 'stop':
            print(json.dumps(_emergency_stop(path.parent),sort_keys=True))
            return 0
        readonly = args.action in ('inspect','report')
        profile = load_trial_profile(path.parent, path.parent.parent, allow_expired=readonly)
        if args.action == 'inspect':
            result = inspect_profile(profile)
        elif args.action in ('register','activate'):
            result = _register(profile, args.action == 'activate')
        elif args.action == 'accept':
            result = accept_trial(profile)
        elif args.action == 'start':
            result = start_trial(profile)
        elif args.action == 'report':
            result = report_trial(profile)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print('{"status":"OPERATOR_REFUSED","production_authorized":false}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
