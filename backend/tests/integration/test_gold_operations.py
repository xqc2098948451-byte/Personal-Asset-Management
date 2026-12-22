from datetime import datetime, timedelta, timezone
import json
import sqlite3
from shutil import copyfile
import pytest
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_gold_data import FIXTURES, SLOT
from tests.calculation.test_publication import publication_env


def test_gold_archive_closed_replay_and_fresh_database_import(env, market_template, tmp_path, monkeypatch):
    from pam.market.gold_store import profile_from_detail, publish_revision, revision_hash, identity_from_report
    from pam.market.fund_return_store import archive_evidence
    from pam.backup import split_all_sources_contract as contract
    from pam.backup.split_contract import projection
    monkeypatch.setattr('django.utils.timezone.now',lambda:SLOT)
    original=(FIXTURES/'160719.html').read_bytes()
    ev=archive_evidence(body=original,url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=3101',
        captured_at=SLOT,store=env['store'],write_guard=lambda:None)
    p=profile_from_detail('160719',original,observed_on=SLOT.date())
    from pam.market.gold_data_models import GoldFundDataRevision
    # Literal historical v1 plus semantic A -> B -> A must remain replayable.
    GoldFundDataRevision.objects.create(kind='PROFILE',key='160719',payload=p,evidence=ev,
        observed_at=SLOT,payload_hash=revision_hash('PROFILE','160719',p,ev))
    body2=original.replace('嘉实黄金证券投资基金（LOF）'.encode(),'嘉实黄金证券投资基金（LOF）修订'.encode())
    ev2=archive_evidence(body=body2,url=ev.request_url,captured_at=SLOT,store=env['store'],write_guard=lambda:None)
    publish_revision('PROFILE','160719',profile_from_detail('160719',body2,observed_on=SLOT.date()),ev2,observed_at=SLOT+timedelta(seconds=1))
    publish_revision('PROFILE','160719',p,ev,observed_at=SLOT+timedelta(seconds=2))
    from pam.market.gold_returns import parse_report,history_url,benchmark_payload
    text=(FIXTURES/'1609164.txt').read_text(encoding='utf8')
    report=archive_evidence(body=(FIXTURES/'1609164.pdf').read_bytes(),url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1609164',captured_at=SLOT,store=env['store'],write_guard=lambda:None)
    for payload in parse_report('161116','2026Q3',text,publication_date='2026-10-27'):
        publish_revision('RETURN',payload['share_code']+':2026Q3',payload,report,observed_at=SLOT)
        publish_revision('PROFILE','share:'+payload['share_code'],identity_from_report(payload,text),report,observed_at=SLOT+timedelta(seconds=10))
    from datetime import date
    endpoints=[]
    for day,value,url in [('2026-06-30','750',history_url(date(2026,6,17),date(2026,6,30))),
                          ('2026-09-30','825',history_url(date(2026,9,16),date(2026,9,30)))]:
        body=(f'<table><tr><th>日期</th><th>合约</th><th>开盘价</th><th>最高价</th><th>最低价</th><th>收盘价</th></tr><tr><td>{day}</td><td>Au99.99</td><td>1</td><td>1</td><td>1</td><td>{value}</td></tr></table>').encode()
        endpoints.append(archive_evidence(body=body,url=url,captured_at=SLOT,store=env['store'],write_guard=lambda:None))
    benchmark=benchmark_payload('2026Q3',base_date='2026-06-30',base_value='750',end_date='2026-09-30',end_value='825')
    benchmark['base_evidence_id']=str(endpoints[0].pk)
    publish_revision('BENCHMARK','Au99.99:2026Q3',benchmark,endpoints[1],observed_at=SLOT)
    from pam.market import gold_collectors,gold_scope
    monkeypatch.setattr(gold_scope,'_value',gold_scope.expected_manifest())
    monkeypatch.setattr(gold_scope,'require_live_setting',lambda:None)
    monkeypatch.setattr(gold_scope,'slot_parents',lambda slot:('161116',))
    detail=archive_evidence(body=(FIXTURES/'161116.html').read_bytes(),
        url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=3073',
        captured_at=SLOT,store=env['store'],write_guard=lambda:None)
    monkeypatch.setattr(gold_collectors,'utc_now',lambda:SLOT+timedelta(seconds=20))
    class Reader:
        def get(self,request,*,guard):pytest.fail('must reuse original cached detail')
    assert gold_collectors.run_nav(slot=SLOT,store=env['store'],owners=env['owners'],guard=lambda:None,write_guard=lambda:None,transport=Reader())['accepted']==2
    from pam.market.models import Observation
    assert all(row.evidence.fetched_at==detail.captured_at and row.created_at==SLOT+timedelta(seconds=20)
               for row in Observation.objects.all())
    with sqlite3.connect(env['db']) as db:
        personal=projection(db)
        tables=contract.select_projection(db,(SLOT+timedelta(minutes=1)).isoformat(),personal)[0]
    assert len(tables['market_goldfunddatarevision']['rows'])==9
    originals={r['content_hash']:env['store'].read(r['content_hash']) for r in contract.records(tables,'market_rawbody')}
    with connection.execute_wrapper(lambda *args:pytest.fail('archive must not query live DB')):
        contract.validate_semantics(tables,(SLOT+timedelta(minutes=1)).isoformat(),personal)
        contract.validate_body_provenance(tables,originals.__getitem__,(SLOT+timedelta(minutes=1)).isoformat())
    restored=tmp_path/'gold-restore.sqlite3'
    copyfile(market_template,restored)
    with sqlite3.connect(restored) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA recursive_triggers=ON')
        before=projection(db)
        contract.import_projection(db,tables)
        assert contract.read_tables(db)==tables
        assert projection(db)==before
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
    from copy import deepcopy
    from pam.backup.restore import RestoreInvalid
    broken=deepcopy(tables)
    broken['market_fundreturnevidence']['rows']=[r for r in broken['market_fundreturnevidence']['rows']if r[0]!=endpoints[0].pk.hex]
    with pytest.raises(RestoreInvalid):contract.validate_semantics(broken,(SLOT+timedelta(minutes=1)).isoformat(),personal)
    broken=deepcopy(tables)
    broken['market_goldfunddatarevision']['rows']=[r for r in broken['market_goldfunddatarevision']['rows']if not r[2].startswith('share:')]
    with pytest.raises(RestoreInvalid):contract.validate_semantics(broken,(SLOT+timedelta(minutes=1)).isoformat(),personal)


def test_pre_gold_schema_remains_trusted_and_dependency_hole_rejected(env):
    from pam.backup.schema_compat import trusted_migrations
    from pam.backup import split_all_sources_contract as contract
    from pam.backup.restore import RestoreInvalid
    current=set(MigrationLoader(None).disk_migrations)
    gold=('market','0036_gold_fund_data_revisions')
    suffix = {('market', name) for name in (
        '0037_purchase_notice_override', '0038_chinabond_bank_guards', '0039_fund_portfolio_disclosures')}
    assert not trusted_migrations([list(x) for x in sorted(current - {gold})])
    assert trusted_migrations([list(x) for x in sorted(current - suffix - {gold})])
    with sqlite3.connect(env['db']) as db:tables=contract.read_tables(db)
    assert 'market_goldfunddatarevision' in tables
    legacy={k:v for k,v in tables.items()if k not in set(contract.PORTFOLIO_TABLES) | {'market_goldfunddatarevision'}}
    contract.validate_tables(legacy)
    with pytest.raises(RestoreInvalid):
        contract.validate_tables({k:v for k,v in tables.items()if k!='market_calendarcheck'})


def test_initial_activity_uses_real_slot_single_total_budget_and_cannot_restart(env,monkeypatch):
    from pam.market import gold_scope,gold_collectors
    from pam.jobs.models import SystemSetting
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnAttempt
    from pam.market.gold_initial import InitialActivity,run_initial,KEY
    start=datetime(2026,11,9,7,17,23,tzinfo=timezone.utc)
    activity=InitialActivity(start,start+timedelta(seconds=900),('160719',),1,0,2*1024*1024,0,'a'*64)
    monkeypatch.setattr(gold_scope,'_value',gold_scope.expected_manifest())
    SystemSetting.objects.create(key=gold_scope.KEY,version=1,value=gold_scope._value)
    SystemSetting.objects.create(key=KEY,version=1,value=activity.manifest())
    monkeypatch.setattr(gold_collectors,'utc_now',lambda:start)
    monkeypatch.setattr('pam.market.gold_initial.utc_now',lambda:start)
    monkeypatch.setattr('pam.jobs.collection_context.utc_now',lambda:start)
    class Reader:
        def get(self,request,*,guard):
            guard()
            return PublicResponse(b'invalid source body',{'content-type':'text/html'},request.url.replace('https:','http:'),start)
    from dataclasses import replace
    with pytest.raises(ValueError,match='SETTING'):
        run_initial(replace(activity,authority_sha256='b'*64),store=env['store'],owners=env['owners'],
            guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert not FundReturnAttempt.objects.exists()
    result=run_initial(activity,store=env['store'],owners=env['owners'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert result['requests']==1
    assert set(FundReturnAttempt.objects.values_list('slot_at',flat=True))=={start}
    assert not __import__('pam.jobs.models',fromlist=['JobRun']).JobRun.objects.exists()
    with pytest.raises(ValueError,match='SPENT'):
        run_initial(activity,store=env['store'],owners=env['owners'],guard=lambda:None,write_guard=lambda:None,transport=Reader())


def test_gold_fee_scheduled_failure_retries_only_later_open_day_18(env,monkeypatch):
    from pam.market import gold_scope,gold_collectors
    from pam.jobs.collection_context import worker_context
    from pam.market.fund_return_models import FundReturnAttempt
    from tests.integration.test_gold_data import setup_collection
    import httpx
    setup_collection(monkeypatch,'160719')
    class Reader:
        def get(self,request,*,guard):
            guard();raise httpx.ConnectError('offline fixture')
    def run(at):
        monkeypatch.setattr(gold_collectors,'utc_now',lambda:at)
        with worker_context('gold-fees',at,at+timedelta(seconds=3000),lambda:None):
            return gold_collectors.run_fees(slot=at,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    at=datetime(2026,11,9,10,tzinfo=timezone.utc)
    assert run(at)['attempted']==1
    assert run(at+timedelta(hours=1))['attempted']==0
    assert run(at+timedelta(days=1,hours=1))['attempted']==0
    assert run(at+timedelta(days=2))['attempted']==1
    assert FundReturnAttempt.objects.filter(request_key='gold-fee/opportunity/160719').count()==2


def test_gold_fee_worker_retries_on_sunday_after_saturday_source_failure(env, monkeypatch):
    import httpx
    from pam.jobs import calendar_collection_policy, weekly_fund_policy as weekly
    from pam.jobs.collection_context import worker_context
    from pam.market import gold_collectors
    from pam.market.collection_reports import defer_eid_host
    from pam.market.fund_return_models import FundReturnAttempt
    from tests.integration.test_gold_data import setup_collection

    setup_collection(monkeypatch, '160719')
    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    monkeypatch.setattr(calendar_collection_policy, 'domestic_state', lambda _: 'CLOSED')
    class Reader:
        def get(self, request, *, guard):
            guard()
            raise httpx.ConnectError('offline fixture')

    def run(at):
        monkeypatch.setattr(gold_collectors, 'utc_now', lambda: at)
        with worker_context('gold-fees', at, at + timedelta(minutes=50), lambda: None):
            return gold_collectors.run_fees(slot=at, store=env['store'],
                guard=lambda: None, write_guard=lambda: None, transport=Reader())

    saturday = datetime(2026,11,28,11,tzinfo=timezone.utc)
    defer_eid_host(saturday, saturday + timedelta(minutes=30))
    assert run(saturday)['host_deferred']
    assert not FundReturnAttempt.objects.exists()
    assert run(saturday + timedelta(hours=1))['attempted'] == 1
    assert run(saturday + timedelta(hours=2))['attempted'] == 0
    assert run(saturday + timedelta(days=1))['attempted'] == 1
    assert FundReturnAttempt.objects.filter(request_key='gold-fee/opportunity/160719').count() == 2


@pytest.mark.parametrize('interrupted',[False,True])
@pytest.mark.parametrize('retry_hour',[10,11])
def test_current_month_new_archived_version_reenters_but_does_not_reset_daily_cap(env,monkeypatch,interrupted,retry_hour):
    from pam.market import gold_collectors
    from pam.market.gold_store import publish_revision
    from pam.market.fund_return_store import archive_evidence
    from pam.jobs.collection_context import worker_context
    from tests.integration.test_gold_data import setup_collection
    import httpx
    setup_collection(monkeypatch,'160719')
    at=datetime(2026,11,10,11,tzinfo=timezone.utc)
    text=(FIXTURES/'1503235.txt').read_text(encoding='utf8')
    entry=dict(fundCode='160719',reportSendDate='2026-06-10',uploadInfoId=1503235,reportName='产品资料概要')
    evidence=archive_evidence(body=text.encode(),url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1503235',
        captured_at=at-timedelta(days=1),store=env['store'],write_guard=lambda:None)
    fee=gold_collectors.parse_fee('160719',text,row=entry,body_sha256=evidence.body_id)
    publish_revision('FEE','160719',fee,evidence,observed_at=at-timedelta(days=1))
    class Reader:
        def get(self,request,*,guard):
            if interrupted and at.day==10:raise RuntimeError('process interrupted after durable claims')
            guard();raise httpx.ConnectError('offline changed version')
    def run():
        monkeypatch.setattr(gold_collectors,'utc_now',lambda:at)
        with worker_context('gold-fees',at,at+timedelta(seconds=3000),lambda:None):
            return gold_collectors.run_fees(slot=at,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert run()['attempted']==0
    body=b'<tr><td><a href="instance_show_pdf_id.do?instanceid=1666666">'+ '产品资料概要'.encode()+b'</a></td><td>2026-11-10</td></tr>'
    archive_evidence(body=body,url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=3101',
        captured_at=at,store=env['store'],write_guard=lambda:None)
    if interrupted:
        with pytest.raises(RuntimeError,match='interrupted'):run()
        from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
        opportunity=FundReturnAttempt.objects.get(request_key='gold-fee/opportunity/160719')
        assert not FundReturnResult.objects.filter(attempt=opportunity).exists()
        assert FundReturnAttempt.objects.filter(request_key__startswith='gold-fee/version/160719/').count()==1
    else:assert run()['attempted']==1
    at+=timedelta(hours=1)
    assert run()['attempted']==0
    at=datetime(2026,11,11,retry_hour,tzinfo=timezone.utc)
    assert run()['attempted']==(1 if retry_hour==10 else 0)


def test_only_held_gold_nav_enters_new_capture_and_old_capture_keeps_exact_ids(publication_env,monkeypatch):
    from types import SimpleNamespace
    from pam.market import gold_scope,gold_collectors
    from pam.market.gold_store import identity_from_summary,publish_revision
    from pam.market.fund_return_store import archive_evidence
    from pam.market.http import PublicResponse
    from pam.accounts.models import Holding,FundInstrument
    from pam.jobs.trial_runtime import accepted_input_config
    from pam.market.models import Observation
    from pam.calculation.inputs import capture_inputs
    from tests.integration.test_gold_data import setup_collection
    env=publication_env
    setup_collection(monkeypatch,'160719')
    text=(FIXTURES/'1503235.txt').read_text(encoding='utf8')
    entry=dict(fundCode='160719',reportSendDate='2026-06-10',uploadInfoId=1503235)
    ev=archive_evidence(body=text.encode(),url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1503235',
        captured_at=SLOT,store=env['store'],write_guard=lambda:None)
    publish_revision('PROFILE','share:160719',identity_from_summary('160719',text,row=entry),ev,observed_at=SLOT)
    body=(FIXTURES/'160719.html').read_bytes();now=SLOT
    class Reader:
        def get(self,request,*,guard):
            return PublicResponse(body,{'content-type':'text/html'},request.url.replace('https:','http:'),now)
    def collect():return gold_collectors.run_nav(slot=now,store=env['store'],owners=env['owners'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    collect()
    profile=SimpleNamespace(synthetic_owner_id=env['owner'].pk,sources={'source01_codes':['000307']},
        profile_sha256=gold_scope.BASE_PROFILE,rc_manifest_sha256=gold_scope.BASE_RC)
    assert accepted_input_config(profile,None,at=now)['observation_ids']==()
    holding=Holding.objects.create(owner=env['owner'],fund=FundInstrument.objects.create(fund_code='160719'),module='gold')
    from pam.accounts.models import HoldingRevision,AccountConfirmation
    confirmation=AccountConfirmation.objects.get(owner=env['owner'],module='gold')
    HoldingRevision.objects.create(holding=holding,confirmation=confirmation,logical_entity_type='holding',
        logical_entity_id=holding.pk,created_at=confirmation.confirmed_at,as_of_date=confirmation.as_of_date,
        source_timezone='Asia/Shanghai',units_scaled=100000000,total_cost_minor=10000,
        pending_kind='NONE',conflict_status='CLEAR',operation='CREATE')
    config=accepted_input_config(profile,None,at=now)
    first=Observation.objects.get(source__identifier='official-gold-nav-160719')
    assert config['observation_ids']==(first.pk,)
    captured=capture_inputs(owners=env['owners'],**config)
    manifest=captured.manifest
    body=body.replace(b'2026-11-05',b'2026-11-06').replace(b'1.805',b'1.806')
    now+=timedelta(hours=1);monkeypatch.setattr(gold_collectors,'utc_now',lambda:now)
    collect()
    assert accepted_input_config(profile,None,at=now)['observation_ids']!=(first.pk,)
    captured.refresh_from_db()
    assert captured.manifest==manifest
    assert str(first.pk) in manifest
    assert Holding.objects.count()==1


def test_monitor_reads_all_installed_definitions_without_phantom_jobs(env,monkeypatch):
    from pam.jobs.models import JobDefinition
    from pam.market import gold_scope
    from pam.config.trial_monitor import read_database
    from types import SimpleNamespace
    for i in range(16):
        JobDefinition.objects.create(job_key='synthetic-'+str(i),handler_key='synthetic-'+str(i),
            start_at=SLOT,interval_seconds=3600)
    monkeypatch.setattr(gold_scope,'_value',gold_scope.expected_manifest())
    profile=SimpleNamespace(config_root=env['db'].parent,db_path=env['db'],synthetic_owner_id=1)
    assert len(read_database(profile,now=SLOT)['jobs'])==16


def test_initial_report_identity_then_nav_survives_independent_sge_failure(env,monkeypatch):
    from pam.core.transactions import require_short_write_transaction, run_short_write
    from pam.market import gold_scope,gold_collectors,gold_initial
    from pam.jobs.models import SystemSetting
    from pam.market.http import PublicResponse
    from pam.market.models import Observation
    from tests.integration.test_gold_data import report_catalogue
    import httpx
    start=datetime(2026,11,9,7,17,23,tzinfo=timezone.utc)
    a=gold_initial.InitialActivity(start,start+timedelta(seconds=3000),('161116',),8,1,16*1024*1024,2,'a'*64)
    monkeypatch.setattr(gold_scope,'_value',gold_scope.expected_manifest())
    with monkeypatch.context() as settings_clock:
        settings_clock.setattr('django.utils.timezone.now', lambda: start)
        SystemSetting.objects.create(key=gold_scope.KEY,version=1,value=gold_scope._value)
        SystemSetting.objects.create(key=gold_initial.KEY,version=1,value=a.manifest())
    now=start
    for target in (gold_collectors,gold_initial):monkeypatch.setattr(target,'utc_now',lambda:now)
    monkeypatch.setattr('pam.jobs.collection_context.utc_now',lambda:now)
    # Model defaults use their bound function, so control the publication clock too.
    monkeypatch.setattr(Observation._meta.get_field('created_at'),'_get_default',lambda:now)
    def unavailable(url,guard):
        nonlocal now
        now+=timedelta(seconds=1)
        guard();raise httpx.ConnectError('independent source offline')
    monkeypatch.setattr('pam.market.fund_return_collection.public_fetch',unavailable)
    class Reader:
        def get(self,request,*,guard):
            nonlocal now
            now+=timedelta(seconds=1)
            guard()
            if request.kind=='summary':body=b'{"iTotalRecords":0,"aaData":[]}'
            elif request.kind=='document':body=(FIXTURES/'1609164.pdf').read_bytes()
            else:body=(FIXTURES/'161116.html').read_bytes()
            return PublicResponse(body,{'content-type':'application/pdf' if request.kind=='document' else 'text/html'},request.url.replace('https:','http:'),now)
    result=gold_initial.run_initial(a,store=env['store'],owners=env['owners'],
        guard=lambda:run_short_write(lambda:None),write_guard=require_short_write_transaction,transport=Reader())
    assert result['results']['fees']['published']==0
    assert result['results']['returns']['published']==1
    assert result['results']['returns']['failed']>=1
    assert result['results']['nav']['accepted']==1
    assert {row.payload['instrument']for row in Observation.objects.all()}=={'161116'}
    from pam.market.gold_data_models import GoldFundDataRevision
    nav=Observation.objects.get()
    identity=GoldFundDataRevision.objects.get(kind='PROFILE',key='share:161116')
    assert nav.evidence.fetched_at==start+timedelta(seconds=2)
    assert nav.evidence.fetched_at<identity.observed_at<nav.created_at
    from pam.backup import split_all_sources_contract as contract
    from pam.backup.split_contract import projection
    cutoff=(now+timedelta(minutes=1)).isoformat()
    with sqlite3.connect(env['db']) as db:
        personal=projection(db)
        tables=contract.select_projection(db,cutoff,personal)[0]
    originals={r['content_hash']:env['store'].read(r['content_hash']) for r in contract.records(tables,'market_rawbody')}
    with connection.execute_wrapper(lambda *args:pytest.fail('initial archive queried live ORM')):
        contract.validate_semantics(tables,cutoff,personal)
        contract.validate_body_provenance(tables,originals.__getitem__,cutoff)
    # Identity obtained after publication must still fail the archive contract.
    from copy import deepcopy
    from pam.backup.restore import RestoreInvalid
    late=deepcopy(tables)
    for row in late['market_observation']['rows']:
        row[late['market_observation']['columns'].index('created_at')]=(identity.observed_at-timedelta(microseconds=1)).isoformat()
    with pytest.raises(RestoreInvalid):contract.validate_semantics(late,cutoff,personal)


@pytest.mark.parametrize('initial_first',[False,True])
def test_initial_and_normal_fee_claim_share_atomic_parent_local_day(env,monkeypatch,initial_first):
    from pam.market import gold_collectors,gold_initial
    from pam.jobs.models import SystemSetting
    from pam.market.fund_return_models import FundReturnAttempt
    from tests.integration.test_gold_data import setup_collection
    setup_collection(monkeypatch,'160719')
    normal_slot=datetime(2026,11,9,10,tzinfo=timezone.utc)
    start=normal_slot+timedelta(seconds=1)
    activity=gold_initial.InitialActivity(start,start+timedelta(seconds=3000),('160719',),1,0,1024,0,'a'*64)
    SystemSetting.objects.create(key=gold_initial.KEY,version=1,value=activity.manifest())
    monkeypatch.setattr(gold_collectors,'utc_now',lambda:start)
    args=dict(store=env['store'],guard=lambda:None,write_guard=lambda:None)
    normal=gold_collectors._Run('fee',slot=normal_slot,**args)
    token=gold_initial._current.set(gold_initial.Budget(activity))
    try:
        initial=gold_collectors._Run('fee',slot=start,**args)
        key='gold-fee/opportunity/160719'
        # Both callers observed no daily opportunity before either starts its write.
        assert not FundReturnAttempt.objects.filter(request_key=key).exists()
        first,second=(initial,normal) if initial_first else (normal,initial)
        daily_reads=[]
        def inspect(execute,sql,params,many,context):
            if 'SELECT' in sql and 'market_fundreturnattempt' in sql and key in (params or ()) and '>=' in sql and '<' in sql:
                daily_reads.append(context['connection'].in_atomic_block)
            return execute(sql,params,many,context)
        with connection.execute_wrapper(inspect):
            assert first.claim(key) is not None
            assert second.claim(key) is None
        assert daily_reads==[True,True]
        assert list(FundReturnAttempt.objects.filter(request_key=key).values_list('slot_at',flat=True))==[first.slot]
    finally:gold_initial._current.reset(token)


def test_archive_initial_attempt_after_ordinary_window_uses_only_paired_settings(env,monkeypatch):
    from pam.market import gold_scope,gold_initial
    from pam.market.fund_return_models import FundReturnAttempt
    from pam.jobs.models import SystemSetting
    from pam.backup import split_all_sources_contract as contract
    from pam.backup.split_contract import projection
    start=datetime(2026,11,9,7,17,23,tzinfo=timezone.utc)
    activity=gold_initial.InitialActivity(start,start+timedelta(seconds=3000),('160719',),1,0,1024,0,'a'*64)
    monkeypatch.setattr('django.utils.timezone.now',lambda:start)
    scope=gold_scope.expected_manifest()
    SystemSetting.objects.create(key=gold_scope.KEY,version=1,value=scope)
    SystemSetting.objects.create(key=gold_initial.KEY,version=1,value=activity.manifest())
    with gold_scope.validation_scope(scope),gold_initial.validation_activity(activity.manifest()):
        FundReturnAttempt.objects.create(request_key='gold-nav/detail/160719/fixture',slot_at=start,claimed_at=start+timedelta(seconds=1000))
    monkeypatch.setattr(gold_scope,'_value',None)
    with sqlite3.connect(env['db']) as db:
        personal=projection(db)
        tables=contract.select_projection(db,(start+timedelta(seconds=1500)).isoformat(),personal)[0]
    with connection.execute_wrapper(lambda *args:pytest.fail('archive initial queried live ORM')):
        contract.validate_semantics(tables,(start+timedelta(seconds=1500)).isoformat(),personal)
    assert len(tables['market_fundreturnattempt']['rows'])==1
    assert tables['market_goldfunddatarevision']['rows']==[]


def test_gold_health_separates_missing_coverage_and_source_failure(env):
    from types import SimpleNamespace
    from pam.api.collection_lane_health import _gold_result
    from pam.market.fund_return_models import FundReturnAttempt,FundReturnResult
    run=SimpleNamespace(scheduled_slot=SLOT,started_at=SLOT,finished_at=SLOT+timedelta(seconds=1),status='SUCCEEDED')
    row=dict(lane='gold-fees',checked_at=None)
    _gold_result(row,run)
    assert row['status']=='PENDING' and row['reason']=='GOLD_FEES_COVERAGE_INCOMPLETE'
    attempt=FundReturnAttempt.objects.create(request_key='gold-fee/summary/160719/test',slot_at=SLOT,claimed_at=SLOT)
    FundReturnResult.objects.create(attempt=attempt,status='FAILED',reason='FUND_RETURN_GOLD_FETCH_FAILED',completed_at=SLOT)
    _gold_result(row,run)
    assert row['status']=='FAILED' and row['reason']=='FUND_RETURN_GOLD_FETCH_FAILED'
