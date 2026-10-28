"""Operator defaults cannot activate jobs or invent a trial start."""
import pytest
from tests.integration.test_trial_profile import trial_layout, write_json  # noqa: F401


def test_default_action_is_read_only_inspection(monkeypatch, tmp_path):
    from pam.config import trial_operator as module
    calls = []
    profile = object()
    monkeypatch.setattr(module, 'APPROVED_ROOT', str(tmp_path))
    monkeypatch.setattr(module, 'load_trial_profile', lambda *args, **kwargs: profile)
    monkeypatch.setattr(module, 'inspect_profile', lambda p: {'status':'INSPECTED'} if p is profile else None)
    monkeypatch.setattr(module.subprocess, 'run', lambda *args, **kwargs: calls.append(args))
    assert module.main(['--profile',str(tmp_path / 'config/trial-profile.json')]) == 0
    assert calls == []


def test_operator_rejects_unknown_action_before_loading(monkeypatch):
    from pam.config import trial_operator as module
    monkeypatch.setattr(module, 'load_trial_profile', lambda *a, **k: pytest.fail('must not load'))
    with pytest.raises(SystemExit):
        module.main(['--profile','/home/pamtest/pam-wu040/config/trial-profile.json','--action','run-code'])


@pytest.mark.parametrize('path',['/tmp/elsewhere.json','relative/trial-profile.json'])
def test_profile_path_is_fixed_before_loading(monkeypatch, path):
    from pam.config import trial_operator as module
    monkeypatch.setattr(module, 'load_trial_profile', lambda *a, **k: pytest.fail('must not load'))
    assert module.main(['--profile',path]) == 1


def test_missing_real_integration_blocks_start_before_clock_or_units(monkeypatch, tmp_path):
    from pam.config import trial_operator as module
    from types import SimpleNamespace
    p = SimpleNamespace(config_root=tmp_path)
    monkeypatch.setattr(module, 'commit_trial_start', lambda *a, **k: pytest.fail('must not create S'))
    monkeypatch.setattr(module.subprocess, 'run', lambda *a, **k: pytest.fail('must not control units'))
    with pytest.raises((OSError, ValueError)):
        module.start_trial(p)


@pytest.fixture
def accepted_operator(trial_layout, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from hashlib import sha256
    from pam.config import trial_operator as module
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.test_trial_lifecycle import acceptance
    from pathlib import Path
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    now = datetime.now(timezone.utc)
    write_json(root / 'config/test-lifetime.json', {'test_root':str(root),
        'starts_at':(now-timedelta(hours=1)).isoformat(),'expires_at':(now+timedelta(days=1)).isoformat()})
    units = root / 'private-user-units'
    units.mkdir()
    monkeypatch.setattr(module, 'UNIT_ROOT', units)
    server=Path(__file__).resolve().parents[3]/'ops/server'
    replacements={'@RELEASE_ROOT@':profile.release_root.as_posix(),'@CONFIG_ROOT@':profile.config_root.as_posix(),
        '@DATA_ROOT@':profile.data_root.as_posix(),'@TEST_ROOT@':profile.test_root.as_posix(),
        '@VENV_ROOT@':(root/'runtime/venv').as_posix(),'@CADDY_BIN@':(root/'runtime/caddy').as_posix(),
        '@API_PORT@':'18000','@EXPIRY_TIME@':'2026-12-01 00:00:00 UTC'}
    for name in (*module.BOUND_UNITS,'pam-test-expiry.timer'):
        path = units / name
        text=(server/(name+'.in')).read_text()
        for key,value in replacements.items():text=text.replace(key,value)
        path.write_text(text)
        path.chmod(0o600)
    for name in module.BOUND_CONFIG:
        path = profile.config_root / name
        path.write_text('fixture configuration: ' + name)
        path.chmod(0o600)
    env=dict(PAM_RELEASE_ROOT=profile.release_root.as_posix(),PAM_CONFIG_ROOT=profile.config_root.as_posix(),
        PAM_DATA_ROOT=profile.data_root.as_posix(),PAM_DB_PATH=profile.db_path.as_posix(),
        DJANGO_SETTINGS_MODULE='pam.config.production',PAM_ENVIRONMENT='isolated_linux_test',PAM_TEST_ORIGIN=profile.https_origin)
    (profile.config_root/'web.env').write_text('\n'.join(k+'='+v for k,v in env.items()))
    candidate = acceptance(root, profile)
    write_json(root / 'config/trial-acceptance-candidate.json', candidate)
    module.accept_trial(profile)
    seal = module.strict_json(module.private_bytes(profile.release_root / 'rc-manifest.json'))
    proof = dict(result='PASS',scope_sha256=profile.scope_sha256,rc_manifest_sha256=profile.rc_manifest_sha256,
        work_commit=seal['source_commit'],integrated_main_commit='9'*40,
        unit_files={n:sha256((units/n).read_bytes()).hexdigest() for n in module.BOUND_UNITS},
        config_files={n:sha256((profile.config_root/n).read_bytes()).hexdigest() for n in module.BOUND_CONFIG})
    proof_hash = write_json(profile.config_root / 'trial-evidence/integration-review.json', proof)
    write_json(profile.config_root / 'trial-integration.json', dict(proof,schema_version=1,
        kind='PAMTrialIntegration',review_evidence_sha256=proof_hash,production_authorized=False))
    return module, profile, root


def test_start_records_actual_month_switches_profile_and_checks_each_unit(runtime_systemd):
    module,p,root,control=runtime_systemd
    result = module.start_trial(p)
    assert result['status'] == 'TRIAL_UNITS_ACTIVE'
    assert result['starts_at'] != result['expires_at']
    assert module.strict_json((p.config_root/'trial-profile.json').read_bytes())['phase'] == 'observation'
    assert {'pam-web.service','pam-caddy.service','pam-trial-backup-check.service','pam-test-expiry.timer'} <= set(control['calls'][0][1:])
    assert set(module.BUSINESS_UNITS) <= set(control['seen'])
    assert control['states']['pam-web.service']['MainPID'] != '200'
    assert (module.UNIT_ROOT/'pam-test-expiry.timer').read_bytes() == (p.config_root/'pam-test-expiry.timer').read_bytes()


def test_unit_configuration_drift_refuses_before_start(accepted_operator, monkeypatch):
    module, p, root = accepted_operator
    (module.UNIT_ROOT/'pam-web.service').write_text('unreviewed configuration')
    monkeypatch.setattr(module, 'commit_trial_start', lambda *a, **k: pytest.fail('must not create S'))
    monkeypatch.setattr(module, '_systemctl', lambda *a: pytest.fail('must not control services'))
    with pytest.raises(ValueError, match='drifted'):
        module.start_trial(p)
    assert not (p.config_root/'trial-start.json').exists()


def test_failed_unit_activation_stops_and_preserves_first_start(runtime_systemd, monkeypatch):
    module,p,root,control=runtime_systemd
    stopped = []
    control['fault']='inactive'
    monkeypatch.setattr(module, 'request_trial_stop', lambda profile, **kwargs: stopped.append(kwargs['reason']))
    with pytest.raises(ValueError):
        module.start_trial(p)
    original = (p.config_root/'trial-start.json').read_bytes()
    assert stopped == ['GUARD_FAILED']
    assert module.strict_json(original)['starts_at']
    # A retry uses the already-started profile and must preserve the first S/E.
    control['fault']=None
    current = module.load_trial_profile(p.config_root, p.test_root)
    module.start_trial(current)
    assert (p.config_root/'trial-start.json').read_bytes() == original


@pytest.fixture
def runtime_systemd(accepted_operator,monkeypatch):
    from pathlib import Path
    module,p,root=accepted_operator
    caps={'pam-web.service':(512,45),'pam-caddy.service':(160,15),'pam-scheduler.service':(256,32)}
    commands={
        'pam-web.service':[(root/'runtime/venv/bin/python').as_posix(),'-m','waitress','--listen=127.0.0.1:18000','--trusted-proxy=127.0.0.1','--trusted-proxy-headers=x-forwarded-proto','pam.config.wsgi:application'],
        'pam-caddy.service':[(root/'runtime/caddy').as_posix(),'run','--config',(p.config_root/'Caddyfile').as_posix(),'--adapter','caddyfile'],
        'pam-scheduler.service':[(root/'runtime/venv/bin/python').as_posix(),'manage.py','run_scheduler','--trial-profile',(p.config_root/'trial-profile.json').as_posix()]}
    for command in commands.values():
        binary=Path(command[0]);binary.parent.mkdir(parents=True,exist_ok=True);binary.touch()
    states={name:dict(Id=name,LoadState='loaded',ActiveState='inactive',MainPID='0',ControlPID='0',
        FragmentPath=str(module.UNIT_ROOT/name),DropInPaths='') for name in module.BOUND_UNITS|{'pam-test-expiry.timer'}}
    for name in module.BUSINESS_UNITS:
        if name.endswith('.timer'):
            states[name]['Unit']=name.replace('.timer','.service');states[name].pop('MainPID');states[name].pop('ControlPID')
    for name,pid in [('pam-web.service','200'),('pam-caddy.service','201')]:
        states[name].update(ActiveState='active',MainPID=pid,Slice='app.slice')
    state=dict(calls=[],seen=[],states=states,fault=None,processes={})
    def control(*args):
        state['calls'].append(args)
        if args[0]=='stop':
            for name in args[1:]:
                states[name]['ActiveState']='inactive'
                if name.endswith('.service'):states[name].update(MainPID='0',ControlPID='0')
        if args[:2]==('enable','--now'):
            states['pam-trial.slice'].update(ActiveState='active',ControlGroup='/user.slice/pam-trial.slice',MemoryMax=str(992*1024**2),CPUQuotaPerSecUSec='990ms')
            for index,name in enumerate(args[2:]):
                if states[name]['ActiveState']=='active':continue # model enable --now retaining old processes
                states[name]['ActiveState']='active'
                if name not in commands:continue
                command=commands[name];m,c=caps[name];pid=str(1000+index)
                group='/user.slice/pam-trial.slice/'+name
                env=dict(TMPDIR=(p.data_root/'tmp').as_posix())
                if name=='pam-caddy.service':env.update(XDG_DATA_HOME=(p.data_root/'caddy').as_posix(),XDG_CONFIG_HOME=(p.config_root/'caddy').as_posix())
                else:
                    env.update(PAM_RELEASE_ROOT=p.release_root.as_posix(),PAM_CONFIG_ROOT=p.config_root.as_posix(),PAM_DATA_ROOT=p.data_root.as_posix(),
                        PAM_DB_PATH=p.db_path.as_posix(),PAM_ENVIRONMENT='isolated_linux_test',DJANGO_SETTINGS_MODULE='pam.config.production',PAM_TEST_ORIGIN=p.https_origin,PYTHONDONTWRITEBYTECODE='1')
                states[name].update(MainPID=pid,Slice='pam-trial.slice',ControlGroup=group,WorkingDirectory=(p.release_root/'backend').as_posix(),
                    MemoryMax=str(m*1024**2),CPUQuotaPerSecUSec=str(c*10)+'ms',NoNewPrivileges='no' if name=='pam-caddy.service' else 'yes',KillMode='control-group',
                    EnvironmentFiles='' if name=='pam-caddy.service' else (p.config_root/'web.env').as_posix()+' (ignore_errors=no)',
                    ExecStart='{ path='+command[0]+' ; argv[]='+' '.join(command)+' ; ignore_errors=no ; }',
                    Environment=' '.join(k+'='+v for k,v in env.items()))
                process=dict(exe=str(Path(command[0]).resolve()),argv=command,cwd=str(p.release_root/'backend'),cgroup=group,environment=env)
                if name=='pam-caddy.service':
                    fault=state['fault']
                    if fault=='inactive':states[name]['ActiveState']='inactive'
                    if fault=='slice':states[name]['Slice']='app.slice'
                    if fault=='cap':states[name]['MemoryMax']=str(192*1024**2)
                    if fault=='dropin':states[name]['DropInPaths']='/unreviewed/override.conf'
                    if fault=='command':process['argv']=['/old/caddy','run']
                    if fault=='cwd':process['cwd']='/old/release/backend'
                    if fault=='env':process['environment']['XDG_CONFIG_HOME']='/old/config'
                    if fault=='cgroup':process['cgroup']='/user.slice/app.slice/pam-caddy.service'
                state['processes'][int(pid)]=process
    def observe(name):state['seen'].append(name);return dict(states[name])
    monkeypatch.setattr(module,'_systemctl',control)
    monkeypatch.setattr(module,'_unit_state',observe)
    monkeypatch.setattr(module,'_process_observation',lambda pid:state['processes'][pid],raising=False)
    monkeypatch.setattr(module,'_verify_caddy_binary',lambda *a:None,raising=False) # OS/filecap boundary; tested separately below.
    monkeypatch.setattr(module,'_cgroup_limits',lambda group:(992*1024**2,99000,100000) if group.endswith('pam-trial.slice') else (caps[group.rsplit('/',1)[1]][0]*1024**2,caps[group.rsplit('/',1)[1]][1]*1000,100000),raising=False)
    return module,p,root,state


@pytest.mark.parametrize('fault',['slice','cap','dropin','command','cwd','env','cgroup'])
def test_start_rejects_unreviewed_effective_process_or_resource_state(runtime_systemd,monkeypatch,fault):
    module,p,root,state=runtime_systemd
    state['fault']=fault
    stopped=[]
    monkeypatch.setattr(module,'request_trial_stop',lambda *a,**kw:stopped.append(kw['reason']))
    with pytest.raises(ValueError):module.start_trial(p)
    assert stopped==['GUARD_FAILED']


def test_quiesce_failure_is_inside_emergency_stop_protection(runtime_systemd,monkeypatch):
    module,p,root,state=runtime_systemd
    stopped=[]
    monkeypatch.setattr(module,'_systemctl',lambda *args: (_ for _ in ()).throw(module.subprocess.CalledProcessError(1,args)))
    monkeypatch.setattr(module,'request_trial_stop',lambda *a,**kw:stopped.append(kw['reason']))
    with pytest.raises(module.subprocess.CalledProcessError):module.start_trial(p)
    assert stopped==['GUARD_FAILED']
    assert not (p.config_root/'trial-start.json').exists()


@pytest.mark.parametrize('failure',['actor_running','stop_did_not_quiesce'])
def test_start_never_records_s_with_live_old_or_emergency_processes(runtime_systemd,monkeypatch,failure):
    module,p,root,state=runtime_systemd
    stopped=[]
    if failure=='actor_running':state['states']['pam-test-expiry.service'].update(ActiveState='activating',MainPID='99')
    else:monkeypatch.setattr(module,'_systemctl',lambda *args:None)
    monkeypatch.setattr(module,'request_trial_stop',lambda *a,**kw:stopped.append(kw['reason']))
    with pytest.raises(ValueError):module.start_trial(p)
    assert stopped==['GUARD_FAILED']
    assert not (p.config_root/'trial-start.json').exists()


def test_only_caddy_capability_process_can_use_explicit_restricted_proof(runtime_systemd,monkeypatch):
    module,p,root,state=runtime_systemd
    verified=[]
    def process(pid):
        if pid==1001:raise PermissionError('kernel dumpable restriction')
        return state['processes'][pid]
    def restricted(pid):
        observed=state['processes'][pid]
        return dict(argv=observed['argv'],cgroup=observed['cgroup'],uids=[1006]*4,cap_eff=1024,cap_prm=1024,no_new_privs=0)
    monkeypatch.setattr(module,'_process_observation',process)
    monkeypatch.setattr(module,'_capability_process_observation',restricted,raising=False)
    monkeypatch.setattr(module,'_verify_caddy_binary',lambda profile,binary:verified.append(binary),raising=False)
    result=module.start_trial(p)
    assert result['process_verification']['pam-caddy.service']=='CAPABILITY_PROCESS_RESTRICTED'
    assert result['process_verification']['pam-web.service']=='FULL_PROCESS_CONTEXT'
    assert verified==[(root/'runtime/caddy').as_posix()]


def test_normal_process_permission_failure_has_no_capability_exception(runtime_systemd,monkeypatch):
    module,p,root,state=runtime_systemd
    stopped=[]
    monkeypatch.setattr(module,'_process_observation',lambda pid: (_ for _ in ()).throw(PermissionError('denied')))
    monkeypatch.setattr(module,'_verify_caddy_binary',lambda *a:pytest.fail('web cannot use cap exception'),raising=False)
    monkeypatch.setattr(module,'request_trial_stop',lambda *a,**kw:stopped.append(kw['reason']))
    with pytest.raises(PermissionError):module.start_trial(p)
    assert stopped==['GUARD_FAILED']


@pytest.mark.parametrize('changed',['owner','mode','capabilities','sha256'])
def test_capability_binary_proof_rejects_metadata_or_binary_drift(tmp_path,monkeypatch,changed):
    from pam.config import trial_operator as module
    from types import SimpleNamespace
    record=dict(owner=0,mode=0o755,capabilities='cap_net_bind_service=ep',sha256='a'*64)
    write_json(tmp_path/'ops/server/runtime-components.json',{'caddy_linux_amd64_binary_sha256':'a'*64})
    monkeypatch.setattr(module,'_caddy_binary_metadata',lambda binary:dict(record),raising=False)
    module._verify_caddy_binary(SimpleNamespace(release_root=tmp_path),'/approved/caddy')
    record[changed]={'owner':1006,'mode':0o775,'capabilities':'cap_net_bind_service,cap_sys_admin=ep','sha256':'b'*64}[changed]
    with pytest.raises(ValueError):module._verify_caddy_binary(SimpleNamespace(release_root=tmp_path),'/approved/caddy')


@pytest.mark.parametrize('failure',['missing_profile','rc_drift','unreadable','disk_full'])
def test_emergency_stop_does_not_depend_on_profile_rc_or_writable_disk(monkeypatch,tmp_path,capsys,failure):
    from pam.config import trial_operator as module
    from types import SimpleNamespace
    calls=[]
    monkeypatch.setattr(module,'APPROVED_ROOT',str(tmp_path))
    monkeypatch.setattr(module,'load_trial_profile',lambda *a,**kw: (_ for _ in ()).throw(ValueError(failure)))
    monkeypatch.setattr(module.subprocess,'run',lambda argv,**kw: calls.append(argv) or SimpleNamespace(returncode=0))
    (tmp_path/'config').mkdir()
    if failure=='disk_full':
        monkeypatch.setattr(module,'atomic_private_json',lambda *a,**kw: (_ for _ in ()).throw(OSError('full')))
    assert module.main(['--profile',str(tmp_path/'config/trial-profile.json'),'--action','stop'])==0
    result=module.json.loads(capsys.readouterr().out)
    assert result['status']=='STOP_QUEUED'
    assert result['scope_sha256'] is None
    assert calls==[['systemctl','--user','--no-block','start','pam-test-expiry.service']]


@pytest.mark.parametrize(('bad_unit','state','load','pid'),[
    ('pam-trial-backup-check.service','active','loaded','42'),
    ('pam-storage-guard.service','active','loaded','42'),
    ('pam-trial-monitor.service','active','loaded','42'),
    ('pam-web.service','deactivating','loaded','42'),
    ('pam-caddy.service','failed','loaded','0'),
    ('pam-scheduler.service','inactive','not-found','0'),
    ('pam-test-expiry.timer','active','loaded','0'),
    ('pam-test-expiry.service','activating','loaded','42'),
])
def test_final_report_requires_exact_complete_stop(accepted_operator,monkeypatch,bad_unit,state,load,pid):
    from datetime import datetime,timezone
    from types import SimpleNamespace
    from pam.config.trial_lifecycle import commit_trial_start
    from tests.integration.test_trial_lifecycle import acceptance
    module,p,root=accepted_operator
    commit_trial_start(p,acceptance(root,p),clock=lambda:datetime(2026,1,1,tzinfo=timezone.utc))
    seen=[]
    def probe(argv,**kw):
        seen.append(argv)
        unit=argv[3] if argv[2]=='show' else ''
        fields=dict(Id=unit,LoadState=load if unit==bad_unit else 'loaded',ActiveState=state if unit==bad_unit else 'inactive',
            MainPID=pid if unit==bad_unit else '0',ControlPID='0')
        if unit.endswith('.timer'):
            fields.pop('MainPID');fields.pop('ControlPID');fields['Unit']=unit.replace('.timer','.service')
        return SimpleNamespace(returncode=3 if argv[2]=='is-active' else 0,stdout='\n'.join(k+'='+v for k,v in fields.items()))
    monkeypatch.setattr(module.subprocess,'run',probe)
    with pytest.raises(ValueError): module.report_trial(p)
    assert not (root/'data/trial-reports/final.json').exists()


def test_final_report_checks_all_inactive_services_and_processless_timers(accepted_operator,monkeypatch):
    from datetime import datetime,timezone
    from types import SimpleNamespace
    from pam.config.trial_lifecycle import commit_trial_start
    from tests.integration.test_trial_lifecycle import acceptance
    module,p,root=accepted_operator
    commit_trial_start(p,acceptance(root,p),clock=lambda:datetime(2026,1,1,tzinfo=timezone.utc))
    seen=[]
    def probe(argv,**kw):
        assert argv[2]=='show'
        unit=argv[3];seen.append(unit)
        fields=dict(Id=unit,LoadState='loaded',ActiveState='inactive')
        if unit.endswith('.timer'):fields['Unit']=unit.replace('.timer','.service')
        else:fields.update(MainPID='0',ControlPID='0')
        return SimpleNamespace(stdout='\n'.join(k+'='+v for k,v in fields.items()))
    monkeypatch.setattr(module.subprocess,'run',probe)
    assert module.report_trial(p)['status']=='FINAL_REPORT_WRITTEN'
    assert set(seen)==set(module.STOP_UNITS)|{'pam-test-expiry.service'}
