"""Official summary history stays independent from sales-platform references."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace

import pytest
from django.db import connection, DatabaseError
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.contrib.auth import get_user_model

from tests.collector.test_retention_foundation import env, market_template

AT = datetime(2026, 11, 6, 1, tzinfo=timezone.utc)
CODE = '017641'
PDF = b'%PDF-1.7 official exact share fixture'
URL = 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=9001'


def parts():
    from pam.market import fund_product_summary_runtime as runtime, fund_product_summary_scope as scope
    from pam.market.fund_product_summary_models import (
        FundProductSummaryAttempt, FundProductSummaryEvidence, FundProductSummarySnapshot, FundProductSummaryResult)
    return runtime, scope, FundProductSummaryAttempt, FundProductSummaryEvidence, FundProductSummarySnapshot, FundProductSummaryResult


@pytest.fixture
def active(env, monkeypatch):
    from pam.jobs.models import SystemSetting
    runtime, scope, *_ = parts()
    monkeypatch.setattr(scope, '_sealed', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY, version=1, value=scope.expected_manifest())
    clock = [AT]
    monkeypatch.setattr(runtime, 'utc_now', lambda: clock[0])
    return env, clock


def summary(day='2026-11-06', rate='0.66'):
    return dict(version='EID_PRODUCT_SUMMARY_V1', parser_revision='EID_FEE_PARSE_V2',code=CODE, currency='CNY', customer='ORDINARY',
        source_name='中国证监会基金电子披露网站', source_url=URL,
        publication_date='2026-11-01', title='基金产品资料概要', body_sha256=sha256(PDF).hexdigest(),
        subscription=[dict(lower='0', upper=None, kind='RATE', value='0.012')],
        operating_included_in_nav=True, comprehensive_rate=rate, verified_on=day,
        fee_pages=[2], captured_at=AT.isoformat())


class Wire:
    def __init__(self, clock): self.clock, self.requests = clock, []
    def get(self, request, *, guard):
        guard()
        assert not connection.in_atomic_block
        _, _, Attempt, *_ = parts()
        assert Attempt.objects.filter(code=CODE, local_date=self.clock[0].date()).exists()
        self.requests.append(request.kind)
        body = PDF if request.kind == 'document' else b'{"aaData":[]}'
        return SimpleNamespace(body=body, url=request.url.replace('https://','http://',1),
            fetched_at=self.clock[0], headers={'content-type':'application/pdf' if request.kind=='document' else 'application/json'})


def collector(code, *, client, guard, observed_on):
    from pam.market.eid_product_transport import ProductSummaryRequest
    client.get(ProductSummaryRequest('summary', code, observed_on-timedelta(days=30), observed_on), guard=guard)
    response=client.get(ProductSummaryRequest('document', code, offset=9001), guard=guard)
    value=summary(observed_on.isoformat()); value['captured_at']=response.fetched_at.isoformat()
    return value, []


def run(active, wire, *, collect=collector, guard=lambda: None):
    runtime, *_ = parts()
    env, clock=active
    return runtime.run_product_summaries(at=clock[0], store=env['store'], owners=env['owners'],
        guard=guard, write_guard=guard, client=wire, collect=collect, codes=(CODE,))


def test_durable_daily_budget_caches_pdf_and_preserves_history(active):
    env, clock=active
    runtime, _, Attempt, Evidence, Snapshot, Result=parts()
    wire=Wire(clock)
    assert run(active, wire)['succeeded'] == 1
    assert run(active, wire)['attempted'] == 0
    assert wire.requests == ['summary','document']
    first=Snapshot.objects.get()
    assert env['store'].read(first.document.body_id) == PDF
    clock[0] += timedelta(days=1)
    assert run(active, wire)['succeeded'] == 1
    assert wire.requests == ['summary','document','summary']
    assert Snapshot.objects.count() == 2 and Result.objects.count() == Attempt.objects.count() == 2
    assert Evidence.objects.count() == 3
    from pam.market.fund_product_summary_store import read_product_summary, find_verified_summary
    value=read_product_summary(CODE, at=clock[0])
    assert value['summary']['comprehensive_rate'] == '0.66'
    assert value['summary']['captured_at'] == AT.isoformat()
    assert value['last_checked_at'] == clock[0].isoformat()
    assert value['provenance']['origin'] == 'EID_STORED'
    assert find_verified_summary(CODE, sha256(PDF).hexdigest()) == value['summary']
    from pam.market.models import RetentionPin
    assert RetentionPin.objects.filter(owner_id='EID_PRODUCT_SUMMARY_HISTORY', target_identity=sha256(PDF).hexdigest()).exists()


def test_archived_specialist_pdf_serves_common_attempt_and_offline_reader(active):
    from django.core.exceptions import ValidationError
    from pam.market.fund_product_summary_store import archive_document_origins
    from pam.market.fund_return_store import archive_evidence

    env, clock = active
    original = archive_evidence(body=PDF, url=URL, captured_at=AT, store=env['store'],
                                write_guard=lambda: None)
    clock[0] += timedelta(days=1)
    wire = Wire(clock)
    assert run(active, wire)['succeeded'] == 1
    assert wire.requests == ['summary']
    *_, Snapshot, _ = parts()
    saved = Snapshot.objects.select_related('document__attempt', 'document__body').get()
    assert saved.document.captured_at == clock[0]
    assert saved.payload['captured_at'] == AT.isoformat()
    assert saved.document.body_id == original.body_id
    with archive_document_origins([original]), CaptureQueriesContext(connection) as queries:
        saved.clean()
    assert not queries
    with archive_document_origins([]), pytest.raises(ValidationError):
        saved.clean()
    from pam.api.fund_product_summary_health import product_summary_health
    assert product_summary_health(at=clock[0])['wire_receipt_count'] == 1


def test_failure_keeps_last_success_and_spends_day(active):
    _, clock=active
    *_, Snapshot, Result=parts()
    wire=Wire(clock)
    run(active, wire)
    clock[0] += timedelta(days=1)
    def failed(code, *, client, guard, observed_on):
        from pam.market.eid_product_transport import ProductSummaryRequest
        client.get(ProductSummaryRequest('summary',code,observed_on-timedelta(days=30),observed_on),guard=guard)
        raise ValueError('EID_SUMMARY_MISSING_OR_AMBIGUOUS')
    assert run(active, wire, collect=failed)['failed'] == 1
    assert run(active, wire, collect=failed)['attempted'] == 0
    assert Snapshot.objects.count() == 1 and Result.objects.count() == 2
    from pam.market.fund_product_summary_store import read_product_summary
    value=read_product_summary(CODE,at=clock[0])
    assert value['summary']['verified_on'] == '2026-11-06'
    assert value['issue'] == 'EID_SUMMARY_MISSING_OR_AMBIGUOUS'
    assert value['last_checked_at'] == AT.isoformat()
    assert value['last_attempt_at'] == clock[0].isoformat()


def test_t_pdf_round(active, monkeypatch):
    """T-share PDFs must neither fail the round nor supply a monitored snapshot."""
    runtime, _, _, Evidence, Snapshot, Result = parts()
    env, clock = active
    clock[0] = datetime(2026, 12, 5, 1, tzinfo=timezone.utc)
    families = (
        ('007721', '天弘标普500发起（QDII-FOF）', 1639000, '031530', ('007721', '007722', '022523')),
        ('018043', '天弘纳斯达克100指数发起（QDII）', 1639007, '030178', ('018043', '018044', '022525')),
    )
    catalogs, documents, expected, advisory_bodies = {}, {}, {}, []
    for parent, name, advisory_id, advisory_code, codes in families:
        rows = []
        for offset, (share_class, code) in enumerate(zip('TACD', (advisory_code, *codes), strict=True)):
            instance = advisory_id - offset
            sent = '2026-12-01' if share_class == 'T' else '2026-11-30'
            title = f'{name}（{share_class}类份额）基金产品资料概要更新'
            rows.append(dict(fundCode=parent, reportCode='FA010080', reportName=title,
                             reportSendDate=sent, uploadInfoId=instance, tableName='PDF'))
            body = f'%PDF-1.7 {instance}'.encode()
            send_line = '2026年12月1日' if share_class == 'T' else '2026年11月30日'
            share_fields = f'基金简称{share_class} {name}{share_class} 基金代码{share_class} {code}'
            documents[instance] = (body, f'{title}\n送出日期：{send_line}\n本概要提供本基金的重要信息。\n'
                                   f'基金简称 {name} 基金代码 {parent}\n{share_fields}\n交易币种 人民币\n'
                                   '二、基金投资\n三、投资本基金涉及的费用\n基金销售相关费用\n'
                                   '基金运作相关费用\n基金运作综合费率（年化）0.66%\n四、风险揭示')
            if share_class == 'T':
                advisory_bodies.append(sha256(body).hexdigest())
            else:
                expected[code] = sha256(body).hexdigest()
        catalogs[parent] = json.dumps(dict(iTotalRecords=len(rows), aaData=rows)).encode()
    texts = dict(documents.values())
    from pam.market import eid_product_collection
    from unittest.mock import Mock
    extract = Mock(side_effect=lambda _root, body, *, guard: texts[body])
    parse_page = Mock(wraps=eid_product_collection.catalog_page)
    resolve = Mock(wraps=eid_product_collection.catalog_summary_identities)
    monkeypatch.setattr(runtime, 'fee_text', extract)
    monkeypatch.setattr(eid_product_collection, 'catalog_page', parse_page)
    monkeypatch.setattr(eid_product_collection, 'catalog_summary_identities', resolve)

    class Wire:
        def get(self, request, *, guard):
            guard()
            if request.kind == 'document':
                body, mime = documents[request.offset][0], 'application/pdf'
            else:
                body = catalogs[request.code] if request.kind == 'summary' else b'{"iTotalRecords":0,"aaData":[]}'
                mime = 'application/json'
            return SimpleNamespace(body=body, url=request.url, fetched_at=clock[0], headers={'content-type': mime})

    outcome = runtime.run_product_summaries(at=clock[0], store=env['store'], owners=env['owners'],
        guard=lambda: None, write_guard=lambda: None, client=Wire(), codes=tuple(expected))

    assert (outcome['status'], outcome['attempted'], outcome['succeeded'], outcome['failed']) == (
        'COMPLETED', 6, 6, 0), outcome['items']
    assert not Result.objects.filter(status='FAILED').exists()
    assert dict(Snapshot.objects.values_list('code', 'document__body_id')) == expected
    assert parse_page.call_count == len(catalogs)
    assert extract.call_count == resolve.call_count == len(documents)
    assert Evidence.objects.filter(kind='catalog', request_url__contains='FA010080').count() == len(expected)
    assert set(Evidence.objects.filter(body_id__in=advisory_bodies).values_list('body_id', flat=True)) == set(advisory_bodies)


def test_retained_pdf_after_parse_failure_is_reparsed_without_redownload(active):
    _,clock=active;wire=Wire(clock)
    def failed(code,*,client,guard,observed_on):
        from pam.market.eid_product_transport import ProductSummaryRequest
        client.get(ProductSummaryRequest('document',code,offset=9001),guard=guard)
        raise ValueError('EID_SUMMARY_SUBSCRIPTION_CLAUSE_UNSUPPORTED')
    assert run(active,wire,collect=failed)['failed']==1
    clock[0]+=timedelta(days=1)
    assert run(active,wire,collect=failed)['failed']==1
    assert wire.requests==['document']


def test_revocation_leaves_spent_attempt_and_never_publishes(active):
    _, clock=active
    _, _, Attempt, _, Snapshot, Result=parts()
    wire=Wire(clock); revoked=[False]
    def stop():
        if revoked[0]: raise PermissionError('scope revoked')
    def revoke(code, **kwargs):
        value=collector(code,**kwargs); revoked[0]=True
        return value
    with pytest.raises(PermissionError): run(active,wire,collect=revoke,guard=stop)
    assert Attempt.objects.count() == 1
    assert Snapshot.objects.count() == Result.objects.count() == 0
    assert run(active,wire)['attempted'] == 0


def test_api_is_read_only_and_packaged_fallback_is_explicit(active,monkeypatch):
    _, clock=active
    wire=Wire(clock); run(active,wire)
    import socket
    monkeypatch.setattr(socket,'getaddrinfo',lambda *args:pytest.fail('GET must not use network'))
    from pam.api.fund_product_summary import fund_product_summary
    monkeypatch.setattr('pam.api.fund_product_summary.timezone.now',lambda:clock[0])
    owner=get_user_model().objects.create(username='owner')
    request=RequestFactory().get('/api/v1/fund-product-summary/',{'code':CODE})
    request.user,request.request_id=owner,'official-read'
    with CaptureQueriesContext(connection) as queries: response=fund_product_summary(request)
    value=json.loads(response.content)
    assert response.status_code == 200
    assert value['data']['summary']['comprehensive_rate'] == '0.66'
    assert 'snapshot_id' not in value['data']['summary']
    assert value['data']['provenance']['origin'] == 'EID_STORED'
    assert not any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE','REPLACE')) for q in queries)
    request.GET=request.GET.copy();request.GET['code']='000307'
    fallback=json.loads(fund_product_summary(request).content)['data']
    assert fallback['provenance']['origin'] == 'VERIFIED_PACKAGED'
    assert fallback['summary']['verified_on'] == '2026-11-06'
    assert fallback['issue'] == 'EID_PRODUCT_SUMMARY_SEED_ONLY'


def test_immutable_sql_and_day_cap_are_not_bypassable(active):
    wire=Wire(active[1]);run(active,wire)
    with connection.cursor() as cursor:
        with pytest.raises(DatabaseError,match='IMMUTABLE'):
            cursor.execute('DELETE FROM market_fundproductsummarysnapshot')
        with pytest.raises(DatabaseError):
            cursor.execute("INSERT INTO market_fundproductsummaryattempt SELECT '11111111111111111111111111111111',code,local_date,claimed_at FROM market_fundproductsummaryattempt LIMIT 1")


def test_disabled_scope_never_writes_or_fetches(env,monkeypatch):
    runtime,scope,Attempt,*_=parts()
    monkeypatch.setattr(scope,'_sealed',None)
    value=runtime.run_product_summaries(at=AT,store=env['store'],owners=env['owners'],guard=lambda:None,write_guard=lambda:None,
        client=SimpleNamespace(get=lambda *a,**k:pytest.fail('disabled request')))
    assert value['attempted'] == 0 and Attempt.objects.count() == 0


def test_official_scope_stops_superseded_platform_wire(active,monkeypatch):
    from pam.market import fund_fee_scope
    monkeypatch.setattr(fund_fee_scope,'enabled',lambda:True)
    from pam.market.fund_fee_runtime import run_fund_fees
    value=run_fund_fees(at=AT,guard=lambda:None,write_guard=lambda:None,
        transport=lambda *a:pytest.fail('superseded sales platform network'))
    assert value['reason'] == 'SUPERSEDED_BY_OFFICIAL_EID'


def test_daily_definition_is_independent_and_explicitly_prepared(active):
    from django.core.management import call_command
    from pam.jobs.models import JobDefinition, SystemSetting
    _, scope, *_=parts()
    assert not JobDefinition.objects.filter(job_key=scope.JOB_KEY).exists()
    call_command('prepare_fund_product_summaries',start_at='2026-11-06T02:00:00+00:00',verbosity=0)
    row=JobDefinition.objects.get(job_key=scope.JOB_KEY)
    scope.validate_job(row)
    assert row.enabled and row.interval_seconds == 86400 and row.max_attempts == 1
    assert len(row.config['codes']) == 58
    call_command('prepare_fund_product_summaries',start_at='2026-11-06T02:00:00+00:00',verbosity=0)
    assert JobDefinition.objects.count() == 1
    assert SystemSetting.objects.get(pk=scope.SETTING_KEY).version == 1


def test_file_scope_checks_stay_outside_short_writer(active):
    runtime,*_=parts()
    env,clock=active
    def files():assert not connection.in_atomic_block,'private file scope cannot execute inside writer'
    def database():assert connection.in_atomic_block,'write fence must run inside writer'
    value=runtime.run_product_summaries(at=clock[0],store=env['store'],owners=env['owners'],
        guard=files,write_guard=database,client=Wire(clock),collect=collector,codes=(CODE,))
    assert value['succeeded'] == 1


def test_unparsed_subscription_preserves_disclosed_operating_rate(active):
    def operating_only(code,**kwargs):
        value,evidence=collector(code,**kwargs)
        value.update(subscription=[],subscription_reason='EID_SUMMARY_LAYOUT_UNSUPPORTED')
        return value,evidence
    assert run(active,Wire(active[1]),collect=operating_only)['succeeded'] == 1
    from pam.market.fund_product_summary_store import read_product_summary
    value=read_product_summary(CODE,at=AT)['summary']
    assert value['comprehensive_rate'] == '0.66' and value['subscription'] == []


def test_history_owner_requires_exact_existing_evidence_reference(active):
    from pam.market.fund_product_summary_store import OWNER
    env,clock=active;run(active,Wire(clock))
    _,_,_,Evidence,*_=parts()
    evidence=Evidence.objects.first()
    assert env['owners'].resolve(OWNER,'EID_SUMMARY:'+str(evidence.pk)) is True
    assert env['owners'].resolve(OWNER,'unrelated-reference') is None
    assert env['owners'].resolve(OWNER,'EID_SUMMARY:00000000-0000-0000-0000-000000000000') is None


def test_packaged_read_and_hash_lookup_choose_latest_reviewed_parse(env,monkeypatch):
    from pam.market import fund_product_summary_store as store,eid_product_summaries as parsed
    old=summary();new=dict(old,comprehensive_rate='0.77',field_evidence={'reviewed':True})
    monkeypatch.setattr(parsed,'verified_summaries',lambda:[old,new])
    monkeypatch.setattr(store,'verified_summaries',lambda:[old,new])
    assert store.read_product_summary(CODE,at=AT)['summary']['comprehensive_rate'] == '0.77'
    assert store.find_verified_summary(CODE,old['body_sha256']) == new


def test_collection_health_separates_unknown_rate_and_latest_failure(active):
    from pam.api.fund_product_summary_health import product_summary_health
    def unknown(code,**kwargs):
        value,evidence=collector(code,**kwargs)
        value.update(comprehensive_rate=None,comprehensive_rate_reason='EID_COMPREHENSIVE_NOT_MEASURED')
        return value,evidence
    run(active,Wire(active[1]),collect=unknown)
    with CaptureQueriesContext(connection) as queries:value=product_summary_health(at=AT)
    assert len(queries) < 15
    assert value['expected_count'] == 58 and value['status'] == 'PARTIAL'
    item=next(row for row in value['items'] if row['code']==CODE)
    assert item['reason'] == 'EID_COMPREHENSIVE_NOT_MEASURED'
    assert item['captured_at'] == AT.isoformat() and item['checked_at'] == AT.isoformat()
    assert item['publication_date'] == '2026-11-01'
    assert value['last_success_data_date'] == date(2026,11,1)
    active[1][0] += timedelta(days=1)
    def failed(*args,**kwargs):raise ValueError('EID_SUMMARY_CATALOG_INCOMPLETE')
    run(active,Wire(active[1]),collect=failed)
    current=product_summary_health(at=active[1][0])
    item=next(row for row in current['items'] if row['code']==CODE)
    assert item['reason'] == 'EID_SUMMARY_CATALOG_INCOMPLETE'
    assert item['last_attempt_at'] == active[1][0].isoformat() and item['checked_at'] == AT.isoformat()


def test_source_health_includes_official_summary_problem_row(active,monkeypatch):
    from pam.api import system_health
    monkeypatch.setattr(system_health.timezone,'now',lambda:AT)
    row=next(row for row in system_health._sources() if row['identifier']=='EID_PRODUCT_SUMMARIES')
    assert row['status'] == 'PARTIAL'
    assert row['collection_source_id'] == 'EID_PRODUCT_SUMMARIES'
    assert row['last_success_data_date'] is None


def test_monthly_summary_is_not_daily_overdue_but_failure_and_month_debt_remain(active, monkeypatch):
    from pam.api.fund_product_summary_health import product_summary_health
    from pam.market import fee_monthly_policy as monthly
    run(active, Wire(active[1]))
    monkeypatch.setattr(monthly, 'active', lambda *_: True)
    later=AT+timedelta(days=3, hours=12)
    item=next(r for r in product_summary_health(at=later)['items'] if r['code']==CODE)
    assert item['status']=='HEALTHY' and item['reason'] is None
    assert item['checked_at']==AT.isoformat()
    item=next(r for r in product_summary_health(at=later.replace(month=12))['items'] if r['code']==CODE)
    assert item['reason']=='EID_SUMMARY_MONTHLY_CHECK_PENDING'
    # Current mutable bookkeeping cannot certify a past complete recovery.
    with monkeypatch.context() as m:
        m.setattr(monthly.Progress,'read',lambda *_:{'schema':1,'items':{CODE:{'month':'2026-12','debt':False}}})
        item=next(r for r in product_summary_health(at=later.replace(month=12),read_progress=False)['items'] if r['code']==CODE)
        assert item['reason']=='EID_SUMMARY_MONTHLY_CHECK_PENDING'
        m.setattr(monthly.Progress,'read',lambda *_:{'schema':1,'items':{CODE:{'month':'2026-11','debt':True}}})
        item=next(r for r in product_summary_health(at=later,read_progress=False)['items'] if r['code']==CODE)
        assert item['status']=='HEALTHY' and item['checked_at']==AT.isoformat()
    active[1][0]+=timedelta(days=1)
    def failed(*args, **kwargs): raise ValueError('EID_SUMMARY_CATALOG_INCOMPLETE')
    with monkeypatch.context() as m:
        m.setattr(monthly, 'active', lambda *_: False)
        run(active, Wire(active[1]), collect=failed)
    item=next(r for r in product_summary_health(at=later)['items'] if r['code']==CODE)
    assert item['status']=='DEGRADED' and item['reason']=='EID_SUMMARY_CATALOG_INCOMPLETE'


def test_failed_html_document_is_retained_but_retried_on_next_natural_day(active):
    from pathlib import Path
    from pam.market.eid_product_summaries import verified_summary
    context,clock=active
    root=Path(__file__).resolve().parents[3]/'docs/work-units/evidence/DCA-EID-PRODUCT-SUMMARIES-20261106'
    bad=b'<html><title>Temporary unavailable</title></html>'
    class RecoveringWire:
        def __init__(self):self.documents=[]
        def get(self,request,*,guard):
            guard();name=CODE+'-catalog.json' if request.kind=='summary' else str(request.offset)+'.pdf'
            body=(root/name).read_bytes()
            if request.kind=='document':
                self.documents.append((clock[0].date(),request.offset))
                if clock[0]==AT:body=bad
            return SimpleNamespace(body=body,url=request.url.replace('https://','http://',1),fetched_at=clock[0],
                headers={'content-type':'text/html' if body==bad else 'application/json' if request.kind=='summary' else 'application/pdf'})
    runtime,_,_,Evidence,Snapshot,*_=parts();wire=RecoveringWire()
    def execute():
        return runtime.run_product_summaries(at=clock[0],store=context['store'],owners=context['owners'],
            guard=lambda:None,write_guard=lambda:None,client=wire,codes=(CODE,))
    assert execute()['failed']==1
    assert Evidence.objects.filter(body_id=sha256(bad).hexdigest()).exists()
    assert execute()['attempted']==0
    clock[0]+=timedelta(days=1)
    outcome=execute()
    assert outcome['succeeded']==1,outcome
    assert Snapshot.objects.get().payload['body_sha256']==verified_summary(CODE)['body_sha256']
    assert wire.documents[0][1]==wire.documents[1][1]


def test_valid_unselected_usd_summary_is_cached_without_a_success_snapshot(active):
    from pathlib import Path
    from pam.market.eid_product_transport import ProductSummaryRequest
    context,clock=active
    pdf=(Path(__file__).resolve().parents[3]/'docs/work-units/evidence/DCA-EID-PRODUCT-SUMMARIES-20261106/1502145.pdf').read_bytes()
    requested=[]
    class Wire:
        def get(self,request,*,guard):
            guard();requested.append(request.offset)
            return SimpleNamespace(body=pdf,url=request.url.replace('https://','http://',1),fetched_at=clock[0],headers={'content-type':'application/pdf'})
    def unselected(code,*,client,guard,observed_on):
        client.get(ProductSummaryRequest('document',code,offset=1502145),guard=guard)
        raise ValueError('EID_SUMMARY_MISSING_OR_AMBIGUOUS')
    assert run(active,Wire(),collect=unselected)['failed']==1
    clock[0]+=timedelta(days=1)
    assert run(active,Wire(),collect=unselected)['failed']==1
    assert requested==[1502145]


def test_subscription_unknown_is_monitored_independently_from_known_comprehensive_rate(active):
    from pam.api.fund_product_summary_health import product_summary_health
    def annual_only(code,**kwargs):
        value,evidence=collector(code,**kwargs)
        value.update(subscription=[],subscription_reason='EID_SUMMARY_LAYOUT_UNSUPPORTED')
        return value,evidence
    run(active,Wire(active[1]),collect=annual_only)
    value=product_summary_health(at=AT)
    item=next(row for row in value['items'] if row['code']==CODE)
    assert item['status']=='UNKNOWN' and item['subscription_status']=='UNKNOWN'
    assert item['subscription_reason']=='EID_SUMMARY_LAYOUT_UNSUPPORTED'
    assert item['comprehensive_rate']=='0.66' and item['comprehensive_status']=='HEALTHY'


def test_full_historical_summary_remains_verified_after_same_pdf_daily_recheck(active):
    from pam.market.fund_product_summary_store import has_verified_summary,find_verified_summary
    run(active,Wire(active[1]))
    before=summary();active[1][0]+=timedelta(days=1)
    run(active,Wire(active[1]))
    assert find_verified_summary(CODE,before['body_sha256'])['verified_on']=='2026-11-07'
    assert has_verified_summary(before)
    assert has_verified_summary(dict(before,comprehensive_rate='9.99')) is False


@pytest.mark.parametrize('floor',['stored','seed'])
def test_older_catalog_cannot_replace_known_newer_publication(active,monkeypatch,floor):
    from pam.market import fund_product_summary_store as store
    if floor=='stored':
        run(active,Wire(active[1]));active[1][0]+=timedelta(days=1)
    else:
        newer=summary();monkeypatch.setattr(store,'verified_summary',lambda code:newer if code==CODE else None)
    def older(code,**kwargs):
        value,evidence=collector(code,**kwargs);value['publication_date']='2026-10-01'
        return value,evidence
    outcome=run(active,Wire(active[1]),collect=older)
    assert outcome['failed']==1 and outcome['items'][0]['reason']=='EID_SUMMARY_CATALOG_REGRESSION'
    value=store.read_product_summary(CODE,at=active[1][0])
    assert value['summary']['publication_date']=='2026-11-01'


def test_read_does_not_hide_newer_verified_seed_behind_older_database_snapshot(active,monkeypatch):
    from pam.market import fund_product_summary_store as store
    run(active,Wire(active[1]))
    newer=dict(summary(),publication_date='2026-11-02')
    monkeypatch.setattr(store,'verified_summary',lambda code:newer if code==CODE else None)
    value=store.read_product_summary(CODE,at=AT)
    assert value['summary']['publication_date']=='2026-11-02'
    assert value['provenance']['origin']=='VERIFIED_PACKAGED'
    assert value['issue']=='EID_PRODUCT_SUMMARY_DB_BEHIND_VERIFIED_SEED'

def test_historical_recovery_requires_stored_terms_for_every_admitted_share(active, monkeypatch):
    from pam.api.collection_lane_health import _first_possible_fund_fee_recovery
    from pam.market import fund_fee_contracts

    env, clock = active
    wire = Wire(clock)
    assert run(active, wire)['succeeded'] == 1
    assert _first_possible_fund_fee_recovery() is None
    monkeypatch.setattr(fund_fee_contracts, 'fee_codes', lambda: (CODE,))
    assert _first_possible_fund_fee_recovery() == clock[0]
    clock[0] += timedelta(days=1)
    assert run(active, wire)['succeeded'] == 1
    assert _first_possible_fund_fee_recovery() == AT
