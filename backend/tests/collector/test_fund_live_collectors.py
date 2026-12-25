from datetime import datetime, timezone
from hashlib import sha256
import importlib
import json

import httpx
import pytest
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_confirmed_funds import collection_context, DetailFixtureClient
from tests.collector.test_fund_announcements import WJ

NOW=datetime(2026,11,2,0,tzinfo=timezone.utc)


def api():return importlib.import_module('pam.market.fund_live_collectors')


def test_metadata_job_publishes_changed_document_lists_for_only_55_cny_shares(env):
    client=DetailFixtureClient(changed=True); reports=[]
    from pam.market.collection_reports import _validate
    def reporter(context,report):
        _validate(report,context=context);reports.append(report)
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=client,reporter=reporter)
    # Fixture responses have an earlier actual capture; this test fixes that
    # clock explicitly rather than accepting historical captures as a live fetch.
    original=client.get
    def get(request,*,guard):
        from dataclasses import replace
        return replace(original(request,guard=guard),fetched_at=NOW)
    client.get=get
    result=collector.universe(collection_context(env,'fund-universe-refresh'))
    assert result.complete
    from pam.market.models import FundDisclosure
    assert FundDisclosure.objects.filter(kind='METADATA').count()==23
    assert len(reports[0]['items'])==55 and reports[0]['counts']['failed']==0
    assert len(client.calls)==23


@pytest.mark.parametrize('broken_first', [False, True])
def test_umbrella_catalog_checks_manager_and_pdf_body_before_publication(env, broken_first):
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.market.collection_reports import _validate
    from pam.market.models import FundDisclosure
    from pam.market.http import PublicResponse
    from tests.integration.test_dividend_data_backup import pdf_original

    class Client:
        def get(self, request, *, guard):
            guard()
            if request.kind == 'document':
                if request.offset == 9999990:
                    return PublicResponse(b'%PDF-broken', {'content-type': 'application/pdf'}, request.url, NOW)
                body = pdf_original('自2026年11月2日起暂停旗下以下基金申购及定期定额投资业务。'
                                    '摩根标普500指数型发起式证券投资基金(QDII)017641。')
                return PublicResponse(body, {'content-type': 'application/pdf'}, request.url, NOW)
            rows = []
            if request.manager and request.code in ('017641', '019172'):
                rows.append(dict(fundId=None, organName='摩根', tableName='PDF',
                    uploadInfoId=9999991, reportName='旗下部分基金暂停申购及定投公告', reportSendDate='2026-11-02'))
                if broken_first:
                    rows.insert(0, dict(rows[0], uploadInfoId=9999990))
            body = json.dumps(dict(aaData=rows, iTotalRecords=len(rows), iTotalDisplayRecords=len(rows))).encode()
            return PublicResponse(body, {'content-type': 'application/json'}, request.url, NOW)

    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: NOW, client=Client(), reporter=lambda c, r: _validate(r, context=c))
    context = collection_context(env, 'purchase-constraint-refresh')
    if broken_first:
        with pytest.raises(MarketJobFailure):
            collector.constraints(context)
        assert not FundDisclosure.objects.filter(document_id='9999990').exists()
    else:
        assert collector.constraints(context).complete
    saved = FundDisclosure.objects.get(document_id='9999991')
    assert saved.parent_code == '017641'
    assert {e['share_code'] for e in saved.payload['events']} == {'017641', '019305'}
    assert {e['status'] for e in saved.payload['events']} == {'SUSPENDED'}


class AnnClient:
    def __init__(self):self.calls=[]
    def get(self,request,*,guard):
        from pam.market.http import PublicResponse
        from pam.market.confirmed_funds import catalog
        guard();self.calls.append(request)
        if request.kind=='document':
            assert request.code=='019441' and request.offset==1595894
            return PublicResponse(('<html>'+WJ+'</html>').encode(),{'content-type':'text/html'},request.url,NOW)
        row=dict(fundCode='019441',fundId=int(catalog()['parents']['019441']['fund_id']),
            reportName='调整大额申购（含定期定额投资）业务金额限制的公告',reportSendDate='2026-10-21',
            uploadInfoId=1595894,tableName='PDF')
        rows=[row]if request.code=='019441'else[]
        return PublicResponse(json.dumps(dict(aaData=rows,iTotalRecords=len(rows),iTotalDisplayRecords=len(rows))).encode(),
            {'content-type':'application/json'},request.url,NOW)


@pytest.mark.parametrize('transient', [False, True])
def test_new_announcement_is_parsed_and_committed_after_catalog_validation(env, monkeypatch, transient):
    reports=[];client=AnnClient()
    from pam.market.collection_reports import _validate
    from pam.market import pipeline
    from pam.jobs.market_refresh import MarketJobFailure

    attempts = []
    original_get = client.get
    def get(request, *, guard):
        if request.kind == 'document':
            attempts.append(request)
            if transient and len(attempts) == 1:
                guard()
                raise MarketJobFailure('SOURCE_FAILED')
        return original_get(request, guard=guard)

    client.get = get
    retry = pipeline.retry_transient
    monkeypatch.setattr(pipeline, 'retry_transient', lambda operation, **kwargs:
                        retry(operation, sleep=lambda _: None, **kwargs))
    def reporter(context,report):
        _validate(report,context=context);reports.append(report)
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=client,reporter=reporter)
    result=collector.constraints(collection_context(env,'purchase-constraint-refresh'))
    assert result.complete
    from pam.market.models import FundDisclosure
    row=FundDisclosure.objects.get(kind='ANNOUNCEMENT')
    assert row.document_id=='1595894' and row.catalog_evidence_id
    assert {(e['channel'], e['limit']) for e in row.payload['events']} == {
        ('MANAGER_OWN_DIRECT', '100'), ('OTHER', '5')}
    assert len([r for r in client.calls if r.kind=='document'])==1
    assert len(attempts) == (2 if transient else 1)
    assert reports[0]['counts']['requested'] == len(client.calls) + int(transient)
    assert reports[0]['counts']['failed']==0
    assert len(reports[0]['items'])==55


@pytest.mark.parametrize('catalogue_changed', [False, True], ids=['same-catalogue', 'reissued-catalogue'])
def test_saved_v3_pending_notice_is_reparsed_in_source04(env, monkeypatch, catalogue_changed):
    from datetime import date, timedelta
    from pam.jobs import weekly_fund_policy
    from pam.jobs.models import JobBatch, JobRun
    from pam.jobs.scheduler import begin_run, finish_run
    from pam.market import collection_reports
    from pam.market.fund_announcements import CURRENT_PARSER_VERSION
    from pam.market.fund_disclosures import select_constraint_events
    from pam.market.http import PublicResponse
    from pam.market.models import FundDisclosure
    from tests.collector.test_fund_disclosure_store import (
        DACHENG_CAPTURE, announcement, dacheng_announcement, dacheng_originals,
    )

    row, body = dacheng_originals()
    pending = dacheng_announcement(env, row, body)
    if catalogue_changed:
        row = dict(row, reportName=row['reportName'] + '（更新目录）')
    assert pending.payload['parse_status'] == 'PENDING'
    parsed_v3 = announcement(env)
    at = DACHENG_CAPTURE + timedelta(minutes=1)
    reports, downloads = [], []
    monkeypatch.setattr(weekly_fund_policy, 'active_at', lambda _: True)

    class ReportClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return at.astimezone(tz) if tz else at.replace(tzinfo=None)

    monkeypatch.setattr(collection_reports, 'datetime', ReportClock)

    class Client:
        def get(self, request, *, guard):
            guard()
            if request.kind == 'document':
                downloads.append(request.offset)
                if request.offset == 1595894:
                    return PublicResponse(env['store'].read(parsed_v3.evidence.body_id),
                                          {'content-type': 'text/html'}, request.url, at)
                assert request.offset == 1626195
                return PublicResponse(body + b'\n', {'content-type': 'application/pdf'}, request.url, at)
            if request.code == '000834':
                rows = [row]
            elif request.code == '019441':
                rows = json.loads(env['store'].read(parsed_v3.catalog_evidence.body_id))['aaData']
            else:
                rows = []
            catalogue = json.dumps(dict(aaData=rows, iTotalRecords=len(rows), iTotalDisplayRecords=len(rows))).encode()
            return PublicResponse(catalogue, {'content-type': 'application/json'}, request.url, at)

    def reporter(context, report):
        collection_reports._validate(report, context=context)
        reports.append(report)

    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: at, client=Client(), reporter=reporter)
    context = collection_context(env, 'purchase-constraint-refresh')
    result = collector.constraints(context)

    assert result.complete and reports[0]['counts']['failed'] == 0
    assert {item['code'] for item in reports[0]['items'] if item['status'] == 'PUBLISHED'} == {'000834', '008971', '019441', '019442'}
    assert sorted(downloads) == [1595894, 1626195]
    saved = list(FundDisclosure.objects.filter(document_id='1626195').order_by('observed_at'))
    assert [item.payload['parse_status'] for item in saved] == ['PENDING', 'PARSED']
    assert saved[0].pk == pending.pk
    assert saved[1].payload['parser_version'] == CURRENT_PARSER_VERSION
    assert saved[1].evidence.body_id != pending.evidence.body_id
    assert len(saved[1].payload['events']) == 4

    def share_receipts(ctx):
        return JobBatch.objects.get(run_id=ctx.ref.run_id, batch_key='announcement-check:000834').checkpoint['shares']

    assert {(item['state'], item['identity']) for item in share_receipts(context).values()} == {('UNKNOWN', str(pending.pk))}

    finish_run(context, succeeded=True)
    definition = JobRun.objects.get(pk=context.ref.run_id).definition_id
    at = DACHENG_CAPTURE + timedelta(days=3)
    next_context = begin_run(definition, at, context.token)
    assert collector.constraints(next_context).complete
    assert {(item['state'], item['identity']) for item in share_receipts(next_context).values()} == {('LIMITED', str(saved[1].pk))}
    assert sorted(downloads) == [1595894, 1626195]
    events = pending.payload['events'] + saved[1].payload['events']
    for code in ('000834', '008971'):
        for channel, cap in (('MANAGER_OWN_DIRECT', '50'), ('OTHER', '5')):
            rule = select_constraint_events(events, code=code, currency='CNY', on_date=date(2026, 11, 30), channel=channel)
            assert (rule['status'], rule['limit']) == ('LIMITED', cap)


def test_purchase_monitor_still_runs_when_a_us_fund_notice_is_pending(env, monkeypatch):
    from unittest.mock import Mock
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.market import fund_disclosure_store, purchase_monitor_collection

    parse = fund_disclosure_store.parse_announcement
    monkeypatch.setattr(fund_disclosure_store, 'parse_announcement',
                        lambda parent, **notice: parse(parent, **{**notice, 'text': ''}))
    monitor = Mock()
    monkeypatch.setattr(purchase_monitor_collection, 'run_monitor', monitor)
    reports = []
    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: NOW, client=AnnClient(), reporter=lambda _, report: reports.append(report))
    context = collection_context(env, 'purchase-constraint-refresh')
    with pytest.raises(MarketJobFailure):
        collector.constraints(context)
    assert reports[0]['status'] == 'PARTIAL'
    assert {i['code'] for i in reports[0]['items'] if i['reason'] == 'RELATED_NOTICE_PARSE_PENDING'} == {'019441', '019442'}
    monitor.assert_called_once_with(collector, context)


def test_document_request_is_exact_parent_and_id_with_no_foreign_target():
    api()
    from pam.market.eid_transport import LiveEIDRequest
    req=LiveEIDRequest.document('019441','1595894')
    assert req.path.endswith('instance_show_pdf_id.do') and req.query=='instanceid=1595894'
    with pytest.raises(ValueError):LiveEIDRequest.document('000055','1595894')
    with pytest.raises(ValueError):LiveEIDRequest.document('019441','https://example.com')


def test_nav_expansion_persists_52_eid_targets_and_keeps_manager_failures_honest(env,monkeypatch):
    from pam.market.confirmed_funds import catalog,confirmed_nav_codes
    from pam.market.fund_live_nav import nav_targets,_resource
    from pam.market.http import PublicResponse
    from pam.market.collection_reports import _validate
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.market import pipeline
    data=catalog();reports=[];calls=[];retries=[]
    retry = pipeline.retry_transient
    monkeypatch.setattr(pipeline, 'retry_transient', lambda operation, **kwargs:
                        retry(operation, sleep=lambda _: None, **kwargs))
    class Client:
        def get(self,request,*,guard):
            guard()
            if request.kind == 'nav' and not retries:
                retries.append(request)
                raise httpx.ReadTimeout('temporary')
            calls.append(request)
            if request.kind=='detail':
                raw=f"<td id='sp_fundCode'>{request.code}</td><td id='sp_fundName'>官方母基金</td>"
                for i,code in enumerate(data['parents'][request.code]['share_codes']):
                    row=data['shares'][code]
                    if row['currency']!='CNY':continue
                    binding=_resource['bindings'].get(code)
                    if not binding:continue
                    nav=row.get('nav')or{}
                    title=nav.get('eid_exact_title',binding['title']).removesuffix('更多').strip()
                    section=nav.get('eid_section_locator',binding['section']).removeprefix('#')
                    classification=nav.get('eid_classification',binding['classification'])
                    raw+=(f"<div id='{section}'><h3><span>{title}"
                        f"<a href='../disclose/list_net_classification.do?fundCode={request.code}&amp;classification={classification}'>更多</a>"
                        "</span></h3><table><tr><th>估值日期</th><th>单位净值</th><th>累计净值</th></tr>"
                        "<tr><td>2026-10-29</td><td>1.2</td><td>2.3</td></tr></table></div>")
                body=raw.encode();mime='text/html'
            else:
                code=request.code;row=data['shares'][code]
                binding=row.get('nav')or _resource['query_bindings'][code]
                body=json.dumps(dict(aaData=[dict(code=code,shortName=binding.get('eid_raw_share_name',binding.get('short_name')),
                    fund={'idStr':row['fund_id']},classification={'code':binding.get('eid_classification',binding.get('classification'))},
                    valuationDate='2026-10-29',shareNetValue='1.2',totalNetValue='2.3')])).encode();mime='application/json'
            return PublicResponse(body,{'content-type':mime},request.url,NOW)
    def reporter(context,report):_validate(report,context=context);reports.append(report)
    collector=api().LiveFundCollectors(env['store'],env['owners'],scope_checker=lambda *_:None,
        clock=lambda:NOW,client=Client(),reporter=reporter)
    manager_attempts = []
    def manager_unavailable(code, *, _on_error, **kwargs):
        manager_attempts.append(code)
        if len(manager_attempts) == 1:
            _on_error(httpx.ReadTimeout('temporary manager response failure'))
        raise ValueError('Synthetic test deliberately omits manager HTTP.')

    monkeypatch.setattr(collector.manager,'refresh',manager_unavailable)
    context=collection_context(env,'fund-nav-refresh',{'codes':[c.code for c in nav_targets()]})
    with pytest.raises(MarketJobFailure):collector.nav(context)
    expected={c.code for c in nav_targets()}-set(__import__('pam.market.funds',fromlist=['NAV_CONTRACTS']).NAV_CONTRACTS)
    accepted={r.payload['instrument']for r in env['m'].Observation.objects.filter(kind='nav')}
    assert accepted==expected
    assert len(accepted)==52 and len(reports[0]['items'])==58 and reports[0]['counts']['failed']==6
    assert len(retries) == 1 and calls.count(retries[0]) == 1
    assert len(manager_attempts) == 7 and manager_attempts[0] == manager_attempts[1]
    assert reports[0]['counts']['requested'] == len(calls) + len(retries) + len(manager_attempts)
    details=[r.code for r in calls if r.kind=='detail']
    assert len(details)==len(set(details))
    assert all(r.kind!='nav'or data['shares'][r.code]['currency']=='CNY'for r in calls)


def test_detail_capture_is_reused_across_collectors_in_the_same_slot(env, monkeypatch):
    from datetime import timedelta
    from pam.jobs import collection_context as worker
    from pam.market.eid_transport import EIDHTTP
    from pam.market.http import PublicResponse

    captured = NOW + timedelta(seconds=1)
    now = captured
    calls = []
    def fetch(self, request, *, guard):
        guard()
        calls.append(request)
        return PublicResponse(b'<html>official detail</html>', {'content-type': 'text/html'},
                              request.url.replace('https://', 'http://', 1), now)
    monkeypatch.setattr(EIDHTTP, 'get', fetch)
    monkeypatch.setattr(worker, 'utc_now', lambda: now)
    def read(lane, slot):
        collector = api().LiveFundCollectors(env['store'], env['owners'],
            scope_checker=lambda *_: None, clock=lambda: now)
        collector._batch_started = now
        collector._requests = []
        collector.detail_cache = {}
        collector.wire_requested = collector.wire_received = 0
        evidence = []
        with worker.worker_context(lane, slot, slot + timedelta(minutes=15), lambda: None):
            _, response, row = collector._detail(None, '019441', evidence)
        assert evidence == [row] and collector._requests[0]['evidence_id'] == str(row.pk)
        return response, row, collector.wire_received

    first = read('fund-nav', NOW)
    now += timedelta(seconds=3)
    reused = read('fund-metadata', NOW)
    assert len(calls) == 1
    assert first[:2] == reused[:2] and reused[2] == 0
    now = NOW + timedelta(hours=1, seconds=1)
    fresh = read('fund-metadata', NOW + timedelta(hours=1))
    assert len(calls) == 2 and fresh[0].fetched_at == now and fresh[2] == 1


def test_scheduled_nav_with_no_active_funds_records_a_valid_skip_without_network(env, monkeypatch):
    from datetime import timedelta
    from pam.jobs import collection_context as worker
    from pam.market import nav_collection_scope
    from pam.market.collection_reports import _validate
    from pam.market.fund_live_nav import nav_targets

    reports = []
    def reporter(context, report):
        _validate(report, context=context)
        reports.append(report)

    client = DetailFixtureClient()
    monkeypatch.setattr(nav_collection_scope, 'active_nav_codes', set)
    monkeypatch.setattr(worker, 'utc_now', lambda: NOW)
    collector = api().LiveFundCollectors(env['store'], env['owners'], clock=lambda: NOW,
        scope_checker=lambda *_: None, client=client, reporter=reporter)
    context = collection_context(env, 'fund-nav-refresh', {'codes': [row.code for row in nav_targets()]})
    with worker.worker_context('fund-nav', NOW, NOW + timedelta(minutes=15), lambda: None):
        assert collector.nav(context).complete
    assert client.calls == []
    assert reports[0]['status'] == 'SKIPPED' and reports[0]['reason'] == 'NO_ACTIVE_NAV_TARGETS'
    assert reports[0]['checked_at'] is reports[0]['captured_at'] is None


def test_workers_share_one_scope_per_slot_with_independent_calendar_receipts(env,monkeypatch):
    from datetime import timedelta
    from pam.jobs import collection_context as worker,scheduler
    from pam.market import nav_collection_scope as scope, trading_calendars, gold_catalog
    from pam.jobs.models import SystemSetting
    selected={'017641','SAFELY_UNMAPPED'}
    gold_code = '161116'
    assert gold_catalog.catalog()['shares'][gold_code]['group'] == 'gold_qdii'
    assert trading_calendars.evaluate_dca_subscription('gold', gold_code, None, NOW.date()).status == 'UNKNOWN'
    selected.add(gold_code)
    reads=[]
    def select(*,owner_ids,at):
        reads.append((owner_ids,at))
        return selected.copy()
    monkeypatch.setattr(scope,'collection_nav_codes',select)
    monkeypatch.setattr(scheduler,'_check_context',lambda _:None)
    receipts={}
    monkeypatch.setattr(scheduler,'commit_batch',lambda ctx,_,data,__ : receipts.update({ctx:data}))
    def targets(lane,slot):
        with worker.worker_context(lane,slot,slot+timedelta(minutes=15),lambda:None):
            return scope.scheduled_nav_codes(lane,owner_ids=(1,),slot=slot)
    expected = {'017641', gold_code}
    assert targets('fund-nav',NOW) == expected
    selected.clear()
    assert targets('dividend-nav',NOW) == targets('gold-nav',NOW) == expected
    assert len(reads)==1
    assert receipts=={'fund-nav':dict(unmapped=1,closed=0,calendar_unknown=0),
                      'dividend-nav':dict(unmapped=0,closed=0,calendar_unknown=0),
                      'gold-nav':dict(unmapped=0,closed=0,calendar_unknown=0)}
    assert targets('fund-nav',NOW+timedelta(hours=1))==set()
    assert len(reads)==2 and SystemSetting.objects.get(pk='scheduled-nav-union-v1').version==2


def test_group_partial_finishes_publishes_other_funds_and_retries_only_failure(env, monkeypatch):
    from datetime import timedelta
    from pam.jobs.models import JobRun
    from pam.jobs.scheduler import begin_run, finish_run
    from pam.market.announcement_checks import for_run
    from pam.market.collection_reports import _validate
    from pam.market.fund_return_contracts import share_scope

    class Client(AnnClient):
        def get(self, request, *, guard):
            from dataclasses import replace
            if request.code == '000834' and request.kind == 'fc' and not retry:
                from pam.market.http import PublicResponse
                self.calls.append(request)
                return PublicResponse(b'[]', {'content-type': 'application/json'}, request.url, at)
            return replace(super().get(request, guard=guard), fetched_at=at)

    at = NOW
    from django.utils import timezone as django_timezone
    monkeypatch.setattr(django_timezone, 'now', lambda: at)
    retry = False
    client = Client()
    reports = []
    def reporter(context, report):
        reports.append(_validate(report, context=context))

    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: at, client=client, reporter=reporter)
    nasdaq = collection_context(env, 'purchase-constraint-refresh')
    assert collector.constraints(nasdaq, group='NASDAQ100').complete
    assert reports[-1]['status'] == 'PARTIAL'
    receipts = for_run(JobRun.objects.get(pk=nasdaq.ref.run_id), at + timedelta(seconds=1))
    assert set(receipts) == set(share_scope('NASDAQ100'))
    assert {code for code, r in receipts.items() if r['result'] == 'FAILED'} == {'000834', '008971'}

    finish_run(nasdaq, succeeded=True)
    retry = True
    at += timedelta(hours=2)
    from pam.jobs.lease import acquire
    token = acquire(nasdaq.token.owner)
    next_run = begin_run(JobRun.objects.get(pk=nasdaq.ref.run_id).definition_id, at, token)
    client.calls.clear()
    assert collector.constraints(next_run, group='NASDAQ100').complete
    assert [request.code for request in client.calls] == ['000834']
    assert reports[-1]['status'] == 'UNCHANGED_RECONFIRMED'


def test_group_document_failure_leaves_another_share_publication(env):
    from pam.market.http import PublicResponse
    from pam.market.models import FundDisclosure

    class Client(AnnClient):
        def get(self, request, *, guard):
            if request.kind == 'document' and request.offset == 1595893:
                self.calls.append(request)
                raise ValueError('Synthetic document failure.')
            response = super().get(request, guard=guard)
            if request.kind == 'fc' and request.code == '019441':
                page = json.loads(response.body)
                good = dict(page['aaData'][0], reportName='C类基金份额调整大额申购业务公告')
                bad = dict(good, uploadInfoId=1595893, reportName='A类基金份额暂停申购公告')
                body = json.dumps(dict(aaData=[bad, good], iTotalRecords=2, iTotalDisplayRecords=2)).encode()
                return PublicResponse(body, response.headers, response.url, NOW)
            if request.kind == 'document':
                text = WJ.replace('A类份额和C类份额', 'C类份额').replace('A类、C类份额', 'C类份额')
                return PublicResponse(('<html>'+text+'</html>').encode(), response.headers, response.url, NOW)
            return response

    reports = []
    context = collection_context(env, 'purchase-constraint-refresh')
    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: NOW, client=Client(), reporter=lambda _, report: reports.append(report))
    assert collector.constraints(context, group='NASDAQ100').complete
    assert reports[-1]['status'] == 'PARTIAL'
    assert {i['code']: i['status'] for i in reports[-1]['items'] if i['code'] in ('019441', '019442')} == {
        '019441': 'FAILED', '019442': 'FAILED',
    }
    row = FundDisclosure.objects.get(document_id='1595894')
    assert {event['share_code'] for event in row.payload['events']} == {'019442'}


def test_group_source_backoff_records_failed_shares_without_requesting(env, monkeypatch):
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.market import confirmed_funds
    from pam.market.collection_reports import BudgetUnavailable, _validate
    from pam.market.fund_return_contracts import share_scope

    def backed_off(_now):
        raise BudgetUnavailable('SOURCE_BUDGET_HOST_BACKOFF')

    monkeypatch.setattr(confirmed_funds, 'assert_eid_host_available', backed_off)
    client, reports = AnnClient(), []
    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: NOW, client=client, reporter=lambda context, report: reports.append(_validate(report, context=context)))
    context = collection_context(env, 'purchase-constraint-refresh')
    with pytest.raises(MarketJobFailure):
        collector.constraints(context, group='SP500')
    assert not client.calls
    assert reports[0]['status'] == 'FAILED' and reports[0]['counts']['requested'] == 0
    assert {item['code'] for item in reports[0]['items']} == set(share_scope('SP500'))
    assert {item['reason'] for item in reports[0]['items']} == {'EID_NOTICE_SOURCE_BACKOFF'}


@pytest.mark.parametrize('parent,company', [('017641', '摩根'), ('160213', '国泰'), ('161125', '易方达')])
def test_company_catalog_without_fund_code(parent, company):
    validate = api().validate_catalog
    day = NOW.date()
    notice = dict(organName=company, tableName='PDF', uploadInfoId=1648874,
                  reportName='旗下部分基金暂停申购公告', reportSendDate=day.isoformat())
    for row in (notice, dict(notice, fundCode='')):
        for mode in (True, None):
            assert validate(parent, [dict(row, organName='其他公司'), row], today=day, manager=mode) == [row]
        with pytest.raises(ValueError):
            validate(parent, [row], today=day, manager=False)
    for bad in (None, {}, dict(notice, fundId=1), dict(notice, tableName='HTML')):
        with pytest.raises(ValueError):
            validate(parent, [bad], today=day, manager=True)


def test_manager_catalog_filters_substring_matches_without_relaxing_exact_queries():
    notice = dict(fundCode=None, fundId=None, organName='摩根', tableName='PDF', uploadInfoId=1648219,
                  reportName='旗下部分基金调整申购业务限制规则的公告', reportSendDate='2026-12-18')
    other = dict(notice, organName='摩根士丹利', uploadInfoId=9000001)
    validate = api().validate_catalog
    day = datetime(2026, 12, 22).date()
    for mode in (True, None):
        assert validate('017641', [other, notice], today=day, manager=mode) == [notice]
    with pytest.raises(ValueError):
        validate('017641', [other], today=day, manager=False)
    with pytest.raises(ValueError):
        validate('017641', [dict(notice, organName=None)], today=day, manager=True)
    with pytest.raises(ValueError):
        validate('017641', [dict(notice, reportSendDate='2026-12-23')], today=day, manager=True)


def test_umbrella_reuses_manager_pages_and_body_with_separate_evidence(env):
    from datetime import date
    from pam.market.collection_reports import _validate
    from pam.market.http import PublicResponse
    from pam.market.models import FundDisclosure
    from tests.collector.test_us_equity_reviewed import fixture_text
    from tests.integration.test_dividend_data_backup import pdf_original

    at = datetime(2026, 12, 22, tzinfo=timezone.utc)
    calls = []
    reports = []
    original = pdf_original(fixture_text('1648219'))
    notice = dict(fundCode=None, fundId=None, organName='摩根', tableName='PDF', uploadInfoId=1648219,
                  reportName='摩根基金管理（中国）有限公司关于旗下部分基金调整申购、定期定额投资及转换转入业务限制规则的公告',
                  reportSendDate='2026-12-18')
    rows = [dict(notice, organName='摩根士丹利', uploadInfoId=9000000+i) for i in range(20)] + [notice]

    class Client:
        def get(self, request, *, guard):
            guard()
            calls.append(request)
            if request.kind == 'document':
                assert request.offset == 1648219
                return PublicResponse(original, {'content-type': 'application/pdf'}, request.url, at)
            assert request.start == (date(2026, 12, 12) if request.manager else date(2026, 10, 19))
            matches = rows if request.manager and request.code in ('017641', '019172') else []
            page = dict(aaData=matches[request.offset:request.offset+20], iTotalRecords=len(matches),
                        iTotalDisplayRecords=len(matches))
            return PublicResponse(json.dumps(page).encode(), {'content-type': 'application/json'}, request.url, at)

    def report(context, data):
        _validate(data, context=context)
        reports.append(data)

    collector = api().LiveFundCollectors(env['store'], env['owners'], scope_checker=lambda *_: None,
        clock=lambda: at, client=Client(), reporter=report)
    assert collector.constraints(collection_context(env, 'purchase-constraint-refresh')).complete
    assert [r.offset for r in calls if r.manager and r.code in ('017641', '019172')] == [0, 20]
    assert [r.offset for r in calls if r.kind == 'document'] == [1648219]
    assert reports[0]['counts']['requested'] == reports[0]['counts']['received'] == len(calls)
    records = list(FundDisclosure.objects.filter(document_id='1648219'))
    assert {r.parent_code for r in records} == {'017641', '019172'}
    assert len({r.evidence_id for r in records}) == len({r.catalog_evidence_id for r in records}) == 2
    for record in records:
        record.clean()
        assert record.payload['parse_status'] == 'PARSED'
        assert {e['share_code'] for e in record.payload['events']} == set(api().cny_codes(record.parent_code))
