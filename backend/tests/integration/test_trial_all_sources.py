from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from tests.integration.test_trial_dispatcher import trial, publication_env, env, market_template

ALL_JOBS = {'fund-nav-refresh','fund-universe-refresh','purchase-constraint-refresh','bond-quote-refresh','bond-contract-refresh','valuation-risk-refresh'}


def profile_from_trial(trial):
    from pam.config.trial_sources import POLICY
    from pam.market.confirmed_funds import confirmed_nav_codes, CATALOG_SHA256
    e,p,_ = trial
    p.admission={'policy': POLICY}
    p.schema_version=2
    p.sources.update(source01_codes=list(confirmed_nav_codes()),source06_codes=['269953','260016','250420','250220','2604103','2605682','2603001'],nav_max_runs_per_local_day=12,contract_max_runs_per_local_day=1,quote_max_opportunities_per_local_day=12)
    jobs=[]
    for key in sorted(ALL_JOBS):
        valuation=key=='valuation-risk-refresh'
        config=({'synthetic_owner_id':p.synthetic_owner_id,'trigger_mode':'ON_INPUT_GENERATION_CHANGE'} if valuation else
            {'codes':p.sources['source01_codes']} if key=='fund-nav-refresh' else
            {'codes':p.sources['source06_codes']} if key=='bond-contract-refresh' else
            {'request_day_mode':'ACTUAL_LOCAL_SLOT_DAY','receipt_mode':'MATCHED_TYPED_RECEIPT_V1'} if key=='bond-quote-refresh' else {'catalog_sha256':CATALOG_SHA256})
        jobs.append(dict(key=key,handler=key,interval_seconds=300 if valuation else 3600,max_attempts=1,config_version=3 if key=='fund-nav-refresh' else 2,version_bindings={'trial-runtime':1} if valuation else {'trial-runtime':1,'source-activation':1},config=config,required_for_trial=key in {'fund-nav-refresh','valuation-risk-refresh'}))
    p.jobs=jobs
    return e,p


def test_all_confirmed_expected_handlers_cadence_and_versions(trial):
    from pam.jobs.trial_runtime import _expected
    _,p=profile_from_trial(trial)
    expected=_expected(p)
    assert set(expected)==ALL_JOBS
    assert expected['fund-nav-refresh']['config_version']==3
    assert expected['fund-nav-refresh']['misfire_grace_seconds']==900
    assert expected['valuation-risk-refresh']['misfire_grace_seconds']==120
    assert expected['valuation-risk-refresh']['interval_seconds']==300


def test_all_confirmed_refuses_source_retry_or_unreviewed_handler(trial):
    from pam.jobs.trial_runtime import _expected
    _,p=profile_from_trial(trial)
    next(j for j in p.jobs if j['key']=='bond-quote-refresh')['max_attempts']=2
    with pytest.raises(ValueError):_expected(p)


def test_source19_slot_allows_only_bounded_same_opportunity_grace():
    from pam.market.source_policy import SourceCoordinator,ClockSample
    slot=datetime(2026,10,30,11,0,tzinfo=timezone.utc)
    policy=SimpleNamespace(timezone='Asia/Shanghai')
    legacy=SourceCoordinator()
    assert legacy._time_conditions(policy,ClockSample(slot+timedelta(seconds=1),1))=='WINDOW'
    admitted=SourceCoordinator(approved_slot=slot)
    assert admitted._time_conditions(policy,ClockSample(slot+timedelta(seconds=899),1)) is None
    assert admitted._time_conditions(policy,ClockSample(slot+timedelta(seconds=901),1)) in {'WINDOW','SLOT'}
    assert admitted._time_conditions(policy,ClockSample(slot+timedelta(hours=1),1)) in {'WINDOW','SLOT'}
    with pytest.raises(ValueError):SourceCoordinator(approved_slot=slot+timedelta(minutes=1))
from tests.integration.test_trial_profile import trial_layout, write_json
from tests.integration.test_trial_v2 import v2_layout


def test_all_profile_rejects_old_two_job_scope_as_all(v2_layout):
    from pam.config.trial_sources import POLICY
    from pam.config.trial_profile import load_trial_profile
    root,p,seal=v2_layout
    p['admission']['policy']=POLICY
    seal()
    with pytest.raises(ValueError):load_trial_profile(root/'config',root)


def test_activation_is_audited_cas_and_keeps_old_anchor_and_runs(trial,monkeypatch):
    from pam.jobs import trial_runtime as runtime
    from pam.jobs.models import JobDefinition,JobRun,SystemSetting
    from pam.config.trial_sources import POLICY
    from tests.collector.test_retention_foundation import NOW
    e,p,_=trial
    runtime.configure_trial_jobs(p,start_at=NOW,activate=True)
    old=JobDefinition.objects.get(job_key='fund-nav-refresh')
    run=JobRun.objects.create(definition=old,scheduled_slot=NOW,status='SUCCEEDED',config_version=2)
    _,p=profile_from_trial(trial)
    p.profile_sha256='1'*64;p.contract_sha256='2'*64;p.rc_manifest_sha256='3'*64
    from pam.config.trial_v2 import hash_json
    p.carry={'setting_value_sha256':hash_json(SystemSetting.objects.get(pk='trial-runtime').value)}
    p.admission.update(records_root=str(e['db'].parent/'activation'),source_activation={'sha256':'4'*64})
    monkeypatch.setattr(runtime,'_validate_amendment',lambda p:None)
    monkeypatch.setattr(runtime,'_validate_predecessor_database',lambda p:None)
    runtime.register_confirmed_source_jobs(p,registered_at=NOW+timedelta(days=1))
    assert JobDefinition.objects.filter(enabled=False,config_version=1).count()==4
    preimage=runtime.snapshot_trial_definitions()
    stamp=NOW+timedelta(days=1,minutes=17)
    runtime.activate_confirmed_source_jobs(p,activated_at=stamp,preimage=preimage)
    old.refresh_from_db();run.refresh_from_db()
    assert old.config_version==3 and old.start_at==NOW and old.pk==run.definition_id
    assert old.next_slot==stamp.replace(minute=0,second=0,microsecond=0)+timedelta(hours=1)
    assert run.config_version==2 and run.status=='SUCCEEDED'
    assert JobDefinition.objects.filter(enabled=True).count()==6
    assert SystemSetting.objects.get(pk='trial-runtime').version==1
    assert SystemSetting.objects.get(pk='source-activation').version==1
    runtime.activate_confirmed_source_jobs(p,activated_at=stamp,preimage=preimage)
    runtime.validate_confirmed_source_database(p)
    import pam.config.trial_sources as amendment
    monkeypatch.setattr(amendment,'source_amendment',lambda p:None)
    from pam.config.trial_v2 import validate_carry_database
    validate_carry_database(p)
    JobDefinition.objects.filter(pk=old.pk).update(next_slot=old.next_slot+timedelta(hours=1))
    runtime.validate_confirmed_source_database(p)
    JobDefinition.objects.filter(pk=old.pk).update(start_at=stamp,config_version=4)
    with pytest.raises(ValueError):runtime.validate_confirmed_source_database(p)


def test_exact_fund_forward_scope_preserves_original_activation_record(trial,monkeypatch):
    from pam.jobs import trial_runtime as runtime
    from pam.jobs.models import JobDefinition,SystemSetting
    from pam.market import fund_live_scope as scope
    from pam.config.trial_v2 import hash_json
    from tests.collector.test_retention_foundation import NOW
    e,p,_=trial
    runtime.configure_trial_jobs(p,start_at=NOW,activate=True)
    _,p=profile_from_trial(trial)
    p.profile_sha256='1'*64;p.contract_sha256='2'*64;p.rc_manifest_sha256='3'*64
    p.carry={'setting_value_sha256':hash_json(SystemSetting.objects.get(pk='trial-runtime').value)}
    p.admission.update(records_root=str(e['db'].parent/'activation'),source_activation={'sha256':'4'*64})
    monkeypatch.setattr(runtime,'_validate_amendment',lambda p:None)
    monkeypatch.setattr(runtime,'_validate_predecessor_database',lambda p:None)
    runtime.register_confirmed_source_jobs(p,registered_at=NOW+timedelta(days=1))
    runtime.activate_confirmed_source_jobs(p,activated_at=NOW+timedelta(days=1,minutes=17),preimage=runtime.snapshot_trial_definitions())
    old=SystemSetting.objects.get(pk='source-activation').value
    monkeypatch.setattr(scope,'_sealed',scope.encoded(scope.expected_manifest()))
    monkeypatch.setattr(scope,'enabled',lambda candidate:candidate is p)
    nav=JobDefinition.objects.get(job_key='fund-nav-refresh');cursor=nav.next_slot;anchor=nav.start_at
    SystemSetting.objects.create(key='fund-live-cny',version=1,value=scope.expected_manifest())
    nav.config_version=4;nav.config={'codes':scope.expected_manifest()['nav_codes']}
    nav.version_bindings={**nav.version_bindings,'fund-live-cny':1};nav.save(update_fields=['config_version','config','version_bindings'])
    runtime.validate_confirmed_source_database(p)
    nav.refresh_from_db()
    assert nav.next_slot==cursor and nav.start_at==anchor
    assert SystemSetting.objects.get(pk='source-activation').value==old

@pytest.fixture
def all_layout(v2_layout):
    from pathlib import Path
    import copy,json,hashlib
    from pam.config import trial_v2 as v, trial_sources as a
    root,p,_=v2_layout;config=root/'config';records=Path(p['admission']['records_root'])
    decision=Path(p['binding']['release_root'])/a.SOURCE_DECISION_PATH
    decision.parent.mkdir(parents=True,exist_ok=True)
    decision.write_bytes((Path(__file__).resolve().parents[3]/a.SOURCE_DECISION_PATH).read_bytes())
    def ref(path,value):
        write_json(path,value);raw=path.read_bytes()
        return dict(path=path.relative_to(config).as_posix(),sha256=hashlib.sha256(raw).hexdigest(),size=len(raw))
    old=copy.deepcopy(p);old_ref=ref(config/'trial-source-history/predecessor.json',old)
    old_scope=v.scope_sha256(old);old_contract=v.contract_sha256(old)
    accept=ref(config/'trial-acceptance.json',{'predecessor':True})
    event=dict(schema_version=3,profile='TRIAL_MONTH_V2',test_root=str(root),profile_sha256=old_ref['sha256'],
        scope_sha256=old_scope,contract_sha256=old_contract,rc_manifest_sha256=p['binding']['rc_manifest_sha256'],
        acceptance_evidence_sha256=accept['sha256'],owner_decision_sha256=old['authority']['owner_decision_sha256'],
        starts_at='2026-10-29T16:08:51.590327+00:00',expires_at='2026-11-29T16:08:51.590327+00:00',timezone='Asia/Shanghai',state='RUNNING')
    start=ref(config/'trial-start.json',event);life=ref(config/'test-lifetime.json',event)
    s=p['sources'];s.update(source01_codes=list(a.confirmed_nav_codes()),source06_codes=list(__import__('pam.config.trial_profile',fromlist=['CONTRACT_CODES']).CONTRACT_CODES),source05_profile='CHINABOND_ABC_0002/v1/strict-v2',nav_max_runs_per_local_day=12,quote_max_opportunities_per_local_day=12)
    p['providers'].update(quote_date='MATCHED_TYPED_RECEIPT_V1',quote_receipt_root=str(config/'quote-date-receipts'))
    jobs=[]
    for key in sorted(a.SOURCE_KEYS):
        source=key!='valuation-risk-refresh'
        conf=({'codes':s['source01_codes']} if key=='fund-nav-refresh' else {'codes':s['source06_codes']} if key=='bond-contract-refresh' else
            {'request_day_mode':'ACTUAL_LOCAL_SLOT_DAY','receipt_mode':'MATCHED_TYPED_RECEIPT_V1'} if key=='bond-quote-refresh' else {'catalog_sha256':a.CATALOG_SHA256} if source else
            {'synthetic_owner_id':p['data']['synthetic_owner_id'],'trigger_mode':'ON_INPUT_GENERATION_CHANGE'})
        jobs.append(dict(key=key,handler=key,interval_seconds=3600 if source else 300,max_attempts=1,config_version=3 if key=='fund-nav-refresh' else 2,required_for_trial=key in {'fund-nav-refresh','valuation-risk-refresh'},version_bindings={'trial-runtime':1,'source-activation':1} if source else {'trial-runtime':1},config=conf))
    p['jobs']=jobs
    manifest=dict(schema_version=1,kind='PAMTrialConfirmedSourcesAmendment',owner_instruction_sha256=a.OWNER_INSTRUCTION_SHA256,catalog_sha256=a.CATALOG_SHA256,new_rc_manifest_sha256=p['binding']['rc_manifest_sha256'],base=dict(scope_sha256=old_scope,contract_sha256=old_contract,rc_manifest_sha256=p['binding']['rc_manifest_sha256'],profile_sha256=old_ref['sha256'],profile=old_ref,start=start,lifetime=life,acceptance=accept),backup_carry=None,cadence=a.CADENCE)
    activation=records/'source-activation-manifest.json';write_json(activation,manifest)
    raw=activation.read_bytes()
    p['admission'].update(policy=a.POLICY,source_activation=dict(path=activation.name,sha256=hashlib.sha256(raw).hexdigest(),size=len(raw)))
    def seal():
        authority=a.expected_authority(v.scope_sha256(p));h=write_json(config/'trial-authority.json',authority)
        p['authority']=dict(authority,authority_file_sha256=h);write_json(config/'trial-profile.json',p)
    seal()
    return root,p,seal


def test_all_confirmed_profile_loads_exact_amendment_without_replaying_admission(all_layout):
    from pam.config.trial_profile import load_trial_profile
    from pam.config.trial_lifecycle import validate_trial_lifetime
    from pam.config.trial_v2 import validate_admission
    import json
    root,_,_=all_layout;now=datetime(2026,10,30,tzinfo=timezone.utc)
    p=load_trial_profile(root/'config',root,now=now)
    window=validate_trial_lifetime(p,json.loads((root/'config/test-lifetime.json').read_bytes()),now=now)
    assert window.starts_at==datetime(2026,10,29,16,8,51,590327,tzinfo=timezone.utc)
    assert len(p.jobs)==6 and len(p.sources['source01_codes'])==26
    with pytest.raises(ValueError,match='replay'):validate_admission(p,{},now=now)


@pytest.mark.parametrize('change',['scope','catalog','cadence','provider'])
def test_all_confirmed_profile_rejects_unapproved_delta(all_layout,change):
    from pam.config.trial_profile import load_trial_profile
    root,p,seal=all_layout
    if change=='scope':p['sources']['source01_codes'].pop()
    if change=='catalog':next(j for j in p['jobs'] if j['key']=='fund-universe-refresh')['config']['catalog_sha256']='0'*64
    if change=='cadence':next(j for j in p['jobs'] if j['key']=='bond-quote-refresh')['interval_seconds']=300
    if change=='provider':p['providers']['source_calendar']='GUESSED'
    seal()
    with pytest.raises(ValueError):load_trial_profile(root/'config',root,now=datetime(2026,10,30,tzinfo=timezone.utc))


def test_all_factory_wires_shared_fund_and_bound_bond_collectors(trial,monkeypatch):
    from pam.jobs import trial_runtime as r
    from pam.market import confirmed_funds as f,confirmed_bonds as b
    from pam.jobs.models import JobDefinition,JobRun
    from tests.collector.test_retention_foundation import NOW
    e,p=profile_from_trial(trial)
    p.profile_sha256='1'*64;p.contract_sha256='2'*64;p.rc_manifest_sha256='3'*64
    p.data_root=e['store'].root.parent
    (p.data_root/'raw-bodies').mkdir(mode=0o700,exist_ok=True)
    p.test_root=e['db'].parent
    monkeypatch.setattr(r,'validate_trial_definitions',lambda p:None)
    instances=[]
    class Funds:
        def __init__(self,*args,**kwargs):self.kwargs=kwargs;instances.append(self)
        def nav(self,c):return 'nav'
        def universe(self,c):return 'universe'
        def constraints(self,c):return 'constraints'
    class Bonds:
        def __init__(self,*args,**kwargs):self.kwargs=kwargs;instances.append(self)
        def quotes(self,c):return 'quotes'
        def contracts(self,c):return 'contracts'
    monkeypatch.setattr(f,'ConfirmedFundCollectors',Funds)
    monkeypatch.setattr(b,'ConfirmedBondCollectors',Bonds)
    handlers=r.build_trial_handlers(p)
    assert set(handlers)==ALL_JOBS
    assert len(instances)==2
    assert handlers['fund-nav-refresh'](None)=='nav'
    assert handlers['fund-universe-refresh'](None)=='universe'
    assert handlers['purchase-constraint-refresh'](None)=='constraints'
    assert handlers['bond-contract-refresh'](None)=='contracts'
    assert callable(instances[0].kwargs['reporter']) and callable(instances[1].kwargs['batch_claimer'])
from tests.integration.test_trial_source_amendment import amended, rewrite, encode


def test_carried_daily_report_requires_exact_bytes_and_predecessor(amended):
    from hashlib import sha256
    from pam.config.trial_sources import carried_backup_report
    p,m,path=amended;c=m['backup_carry']
    current={target:c[source] for target,source in dict(revision_sha256='current_revision_sha256',
        personal_backup_id='personal_backup_id',backup_id='market_backup_id',snapshot_id='snapshot_id',
        source_snapshot_sha256='source_snapshot_sha256',personal_hash='personal_hash',market_hash='market_hash').items()}
    report={k:c[k] for k in ('scope_sha256','contract_sha256','rc_manifest_sha256','profile_sha256')};report['current']=current
    raw=encode(report);c['report_sha256']=sha256(raw).hexdigest();rewrite(p,path,m)
    assert carried_backup_report(p,raw,report)
    assert not carried_backup_report(p,raw+b'\n',report)
    report['rc_manifest_sha256']='0'*64
    with pytest.raises(ValueError):carried_backup_report(p,raw,report)


def test_all_confirmed_authority_requires_exact_owner_decision(all_layout):
    from pathlib import Path
    from pam.config.trial_sources import SOURCE_DECISION_PATH
    from pam.config.trial_profile import load_trial_profile
    root,p,_=all_layout
    (Path(p['binding']['release_root'])/SOURCE_DECISION_PATH).write_bytes(b'changed Owner decision')
    with pytest.raises(ValueError,match='decision'):load_trial_profile(root/'config',root,now=datetime(2026,10,30,tzinfo=timezone.utc))


def test_amendment_cannot_reseal_a_different_predecessor_scope(amended):
    from hashlib import sha256
    import json
    from pam.config.trial_sources import source_amendment
    p,m,path=amended
    m['base']['scope_sha256']='0'*64
    for key,name in (('start','trial-start.json'),('lifetime','test-lifetime.json')):
        value=json.loads((p.config_root/name).read_bytes());value['scope_sha256']='0'*64
        raw=encode(value);(p.config_root/name).write_bytes(raw)
        m['base'][key].update(sha256=sha256(raw).hexdigest(),size=len(raw))
    rewrite(p,path,m)
    with pytest.raises(ValueError):source_amendment(p)



def test_source_slot_authorization_remains_a_pure_static_check():
    from pam.market.source_policy import SourceCoordinator,ClockSample,_Claim,_Attempt,PolicyRejected
    from uuid import uuid4
    slot=datetime(2026,10,30,11,tzinfo=timezone.utc)
    sample=ClockSample(slot,100)
    claim=_Claim(_Attempt(uuid4()),None,1,slot.date(),19,slot,None,100,sample,slot)
    SourceCoordinator._authorize(claim,ClockSample(slot+timedelta(seconds=899),999))
    with pytest.raises(PolicyRejected):SourceCoordinator._authorize(claim,ClockSample(slot+timedelta(seconds=901),1001))


def test_quote_factory_keeps_real_durable_monotonic_debt_across_hourly_runs(trial,monkeypatch):
    from pam.jobs import trial_runtime as r
    from pam.jobs.models import JobDefinition,JobRun
    from pam.market import confirmed_funds as f,confirmed_bonds as b,source_policy as policy
    from pam.market.models import SourceRefreshAttempt
    from pam.jobs.scheduler import JobOutcome
    e,p=profile_from_trial(trial)
    p.profile_sha256='1'*64;p.contract_sha256='2'*64;p.rc_manifest_sha256='3'*64
    p.test_root=e['db'].parent;p.data_root=e['store'].root.parent
    (p.data_root/'raw-bodies').mkdir(mode=0o700,exist_ok=True)
    current=[datetime(2026,10,30,0,tzinfo=timezone.utc),10000.0]
    original_coordinator=policy.SourceCoordinator
    monkeypatch.setattr(policy,'SourceCoordinator',lambda **kwargs:original_coordinator(clock=lambda:policy.ClockSample(*current),**kwargs))
    policy.configure_policy('bond_refresh',expected_version=1,enabled=True)
    monkeypatch.setattr(r,'validate_trial_definitions',lambda p:None)
    checked=[]
    monkeypatch.setattr(r,'check_job_scope',lambda p,c,op:checked.append((c.ref.run_id,op)))
    coordinators=[]
    class Funds:
        def __init__(self,*a,**k):pass
        nav=universe=constraints=lambda self,c:JobOutcome(True)
    class Bonds:
        def __init__(self,*a,**k):pass
        contracts=lambda self,c:JobOutcome(True)
        def quotes(self,c):
            from pathlib import Path
            assert self.quote_capture.binary==Path('/opt/pam-wu042/chromium-1248/chrome-headless-shell-linux64/chrome-headless-shell')
            coordinator=self.quote_capture.transport._coordinator;coordinators.append(coordinator)
            attempt=coordinator.acquire_one_shot('CHINABOND_ABC_0002')
            claim=coordinator._claim_send(attempt)
            assert claim.approved_slot==current[0]
            coordinator._authorize(claim,policy.ClockSample(*current))
            coordinator._complete(attempt,outcome='OK',feedback=(),wire=policy.ClockSample(*current))
            return JobOutcome(True)
    monkeypatch.setattr(f,'ConfirmedFundCollectors',Funds);monkeypatch.setattr(b,'ConfirmedBondCollectors',Bonds)
    handlers=r.build_trial_handlers(p)
    definition=JobDefinition.objects.create(job_key='bond-quote-refresh',handler_key='bond-quote-refresh',start_at=current[0],interval_seconds=3600,config_version=2)
    for hour in (0,1):
        current[:]=[datetime(2026,10,30,hour,tzinfo=timezone.utc),10000.0+hour*3600]
        run=JobRun.objects.create(definition=definition,scheduled_slot=current[0],status='RUNNING',config_version=2)
        context=SimpleNamespace(ref=SimpleNamespace(run_id=run.pk))
        assert handlers['bond-quote-refresh'](context).complete
        JobRun.objects.filter(pk=run.pk).update(status='SUCCEEDED')
    assert coordinators[0] is coordinators[1]
    assert SourceRefreshAttempt.objects.filter(phase='COMPLETED',outcome='OK').count()==2
    assert len(checked)==2
    # A fresh process retains the conservative first-hour restart debt, but its
    # next actual hourly run uses those same anchors and can collect again.
    restarted=r.build_trial_handlers(p)
    for hour,blocked in ((2,True),(3,False)):
        current[:]=[datetime(2026,10,30,hour,tzinfo=timezone.utc),10000.0+hour*3600]
        run=JobRun.objects.create(definition=definition,scheduled_slot=current[0],status='RUNNING',config_version=2)
        context=SimpleNamespace(ref=SimpleNamespace(run_id=run.pk))
        if blocked:
            with pytest.raises(policy.PolicyRejected,match='DEBT'):restarted['bond-quote-refresh'](context)
        else:assert restarted['bond-quote-refresh'](context).complete
    assert SourceRefreshAttempt.objects.filter(phase='COMPLETED',outcome='OK').count()==3


@pytest.mark.parametrize('local_hour',[7,20])
def test_trial_scheduler_skips_closed_calendar_before_physical_attempt(trial,monkeypatch,local_hour):
    from pam.jobs import trial_runtime as r
    from pam.jobs.models import JobDefinition,JobRun,JobAttempt
    from pam.jobs.scheduler import reconcile_slots,JobOutcome
    from pam.jobs.lease import acquire
    e,p=profile_from_trial(trial)
    slot=datetime(2026,10,30,tzinfo=timezone.utc)+timedelta(hours=local_hour-8)
    monkeypatch.setattr(r.timezone,'now',lambda:slot)
    invoked=[]
    definition=JobDefinition.objects.create(job_key='bond-quote-refresh',handler_key='bond-quote-refresh',start_at=slot,
        next_slot=slot,interval_seconds=3600,max_attempts=1,misfire_grace_seconds=900,config_version=2)
    runtime=r.TrialSchedulerRuntime(p,handlers={'bond-quote-refresh':lambda c:(invoked.append(c),JobOutcome(True))[1]})
    guards=[];monkeypatch.setattr(runtime,'_guard',lambda operation:guards.append(operation))
    runtime.token=acquire('calendar-before-attempt',ttl_seconds=300)
    reconcile_slots(runtime.token,now=slot,startup=False)
    runtime._execute_pending(definition.pk)
    run=JobRun.objects.get(definition=definition)
    assert run.status=='SKIPPED' and run.error_category=='SKIPPED_CALENDAR'
    assert run.attempt==0 and not JobAttempt.objects.exists() and not invoked
    assert guards==['retry']


@pytest.mark.parametrize('delay,status,attempts',[(899,'SUCCEEDED',1),(901,'SKIPPED',0)])
def test_trial_scheduler_keeps19_grace_and_skips_expired_slot(trial,monkeypatch,delay,status,attempts):
    from pam.jobs import trial_runtime as r
    from pam.jobs.models import JobDefinition,JobRun,JobAttempt
    from pam.jobs.scheduler import reconcile_slots,JobOutcome
    from pam.jobs.lease import acquire
    e,p=profile_from_trial(trial)
    slot=datetime(2026,10,30,11,tzinfo=timezone.utc)
    now=slot+timedelta(seconds=delay)
    monkeypatch.setattr(r.timezone,'now',lambda:now)
    definition=JobDefinition.objects.create(job_key='bond-quote-refresh',handler_key='bond-quote-refresh',start_at=slot,
        next_slot=slot,interval_seconds=3600,max_attempts=1,misfire_grace_seconds=900,config_version=2)
    runtime=r.TrialSchedulerRuntime(p,handlers={'bond-quote-refresh':lambda c:JobOutcome(True)})
    monkeypatch.setattr(runtime,'_guard',lambda operation:None)
    runtime.token=acquire('calendar19-grace',ttl_seconds=300)
    reconcile_slots(runtime.token,now=now,startup=False)
    runtime._execute_pending(definition.pk)
    run=JobRun.objects.get(definition=definition)
    assert run.status==status and run.attempt==attempts
    assert JobAttempt.objects.count()==attempts
    if not attempts:assert run.error_category=='MISSED_SLOT'


def test_trial_calendar_never_converts_revoked_authority_to_a_normal_skip(trial,monkeypatch):
    from pam.jobs import trial_runtime as r
    from pam.jobs.models import JobDefinition,JobRun,JobAttempt
    from pam.jobs.scheduler import JobOutcome
    e,p=profile_from_trial(trial)
    slot=datetime(2026,10,30,12,tzinfo=timezone.utc)
    definition=JobDefinition.objects.create(job_key='bond-quote-refresh',handler_key='bond-quote-refresh',start_at=slot,interval_seconds=3600)
    run=JobRun.objects.create(definition=definition,scheduled_slot=slot,config_version=1)
    runtime=r.TrialSchedulerRuntime(p,handlers={'bond-quote-refresh':lambda c:JobOutcome(True)})
    def revoke(operation):raise ValueError('Owner authority revoked')
    monkeypatch.setattr(runtime,'_guard',revoke)
    with pytest.raises(ValueError,match='revoked'):runtime._execute_pending(definition.pk)
    run.refresh_from_db()
    assert run.status=='QUEUED' and run.attempt==0 and not JobAttempt.objects.exists()
