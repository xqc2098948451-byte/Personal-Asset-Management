"""Scoped whole-source review regressions: BASE, catalogue identity, cache recovery."""
from datetime import timedelta,date
import json

import pytest

from tests.collector.test_retention_foundation import env,market_template
from tests.collector.test_gold_funds import FIXTURES,report_text
from tests.integration.test_gold_data import SLOT,setup_collection,evidence


def base_report():
    return ('嘉实黄金2026年第三季度报告160719 基金主代码160719 基金交易代码160719 '
        '本基金份额以人民币计价 本报告期自2026年7月1日起至9月30日止 '
        '业绩比较基准：上海黄金交易所Au99.99收益率\n'
        '3.2.1基金份额净值增长率及其与同期业绩比较基准收益率的比较 '
        '阶段过去三个月12.345%1.2%11.111%1.1%1.234%0.1% 3.2.2其他')


def catalogue(parent='161116',instance=1609164,*,empty=False):
    sections=[]
    for code,label in [('FB030','季度报告'),('FB010','中期/年度报告')]:
        row=('<tr><td>暂无相关数据</td></tr>' if empty or code=='FB010' else
            f'<tr><td><a href="instance_show_pdf_id.do?instanceid={instance}">黄金基金2026年第三季度报告</a></td><td>2026-10-27</td></tr>')
        sections.append(f'<table class="table_width"><tr><td>{label}<a href="advanced_search.html?queryType=1&amp;reportType={code}&amp;fundCode={parent}">更多</a></td></tr>'
                        f'<tr><td><table class="m-table3">{row}</table></td></tr></table>')
    return (f'<td id="sp_fundCode">{parent}</td><td id="sp_fundName">黄金基金</td>'+''.join(sections)).encode()


@pytest.mark.parametrize('parent',['000216','000307','160719','161116'])
def test_gold_catalogue_accepts_archived_official_structure(parent):
    from pam.market.gold_returns import parse_report_catalogue
    rows=parse_report_catalogue(parent,(FIXTURES/(parent+'.html')).read_bytes(),date(2026,11,7),allowed_parents=[parent])
    assert rows and all(row['parent_code']==parent for row in rows)


@pytest.mark.parametrize('excerpt',[None,'条'*20000],ids=['null','20000'])
def test_fee_revision_contract_accepts_nullable_full_excerpt(env,excerpt):
    from pam.market.gold_collectors import parse_fee
    from pam.market.gold_store import publish_revision,pool
    text=(FIXTURES/'1554168.txt').read_text(encoding='utf-8')
    ev=evidence(env,text.encode(),instance=1554168)
    row=dict(fundCode='161116',uploadInfoId=1554168,reportSendDate='2026-08-21',reportName='黄金基金产品资料概要',reportCode='FA010080',tableName='PDF')
    payload=parse_fee('161116',text,row=row,body_sha256=ev.body_id)
    payload['legal_fee_excerpt']=excerpt
    revision=publish_revision('FEE','161116',payload,ev,observed_at=SLOT)
    revision.clean()
    assert next(r for r in pool('quarter',at=SLOT)['rows'] if r['code']=='161116')['fees']['legal_fee_excerpt']==excerpt


def test_base_report_exact_identity_and_collector_archive_replay(env,monkeypatch):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report
    from pam.market import gold_collectors
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.fund_return_models import FundReturnEvidence
    from pam.market.http import PublicResponse
    from pam.backup.gold_data import validate_originals
    text=base_report();payload=parse_report('160719','2026Q3',text,publication_date='2026-10-27')[0]
    identity=identity_from_report(payload,text)
    assert identity is not None and identity['share_class']=='BASE'
    assert payload['status']=='AVAILABLE' and payload['deviation_pp']=='1.234'
    setup_collection(monkeypatch,'160719')
    monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf',lambda body:body.decode())
    monkeypatch.setattr(gold_collectors,'_run_benchmarks',lambda run:None)
    class Reader:
        def get(self,request,*,guard):
            guard();body=catalogue('160719') if request.kind=='report' else text.encode()
            return PublicResponse(body,{'content-type':'text/html'},request.url.replace('https:','http:'),SLOT)
    result=gold_collectors.run_returns(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert result['published']==1 and result['failed']==0
    objects={'market_goldfunddatarevision':{r.pk.hex:r for r in GoldFundDataRevision.objects.select_related('evidence__body')},
             'market_fundreturnevidence':{r.pk.hex:r for r in FundReturnEvidence.objects.select_related('body')}}
    assert {r.kind for r in objects['market_goldfunddatarevision'].values()}=={'PROFILE','RETURN'}
    validate_originals(objects,env['store'].read)


@pytest.mark.parametrize('change',[
    ('份额以人民币计价','份额以美元计价'),('基金主代码160719','基金主代码160720'),
    ('基金交易代码160719','基金交易代码160720'),('阶段过去','A类人民币阶段过去'),
    ('阶段过去','港币阶段过去')])
def test_base_report_rejects_foreign_or_mismatched_or_classed_identity(change):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report
    text=base_report().replace(*change)
    payload=parse_report('160719','2026Q3',text,publication_date='2026-10-27')[0]
    assert identity_from_report(payload,text) is None


@pytest.mark.parametrize('body',[
    b'<html><body>Temporary maintenance</body></html>',b'<table></table>',
    catalogue('160719'),catalogue().replace(b'class="m-table3"',b'class="changed"'),
    catalogue(empty=True).replace('暂无相关数据'.encode(),b''),
    catalogue().replace('第三季度报告</a>'.encode(),'第三季度报告已损坏</a>'.encode()),
    catalogue().replace(b'2026-10-27',b'not-a-date')],ids=['maintenance','empty','wrong-parent','changed-table','unverified-empty','broken-title','broken-date'])
def test_non_catalogue_never_claims_official_not_disclosed(env,monkeypatch,body):
    from pam.market import gold_collectors
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnResult,FundReturnEvidence
    setup_collection(monkeypatch,'161116')
    monkeypatch.setattr(gold_collectors,'_run_benchmarks',lambda run:None)
    class Reader:
        def get(self,request,*,guard):
            assert request.kind=='report'
            return PublicResponse(body,{'content-type':'text/html'},request.url.replace('https:','http:'),SLOT)
    result=gold_collectors.run_returns(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert result['failed']==1
    assert not FundReturnResult.objects.filter(reason='FUND_RETURN_GOLD_REPORT_NOT_DISCLOSED').exists()
    terminal=FundReturnResult.objects.get(reason='FUND_RETURN_GOLD_REPORT_CATALOG_INVALID')
    assert env['store'].read(terminal.evidence.body_id)==body and FundReturnEvidence.objects.count()==1


def test_verified_explicit_empty_catalogue_can_say_not_disclosed(env,monkeypatch):
    from pam.market import gold_collectors
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnResult
    setup_collection(monkeypatch,'161116');monkeypatch.setattr(gold_collectors,'_run_benchmarks',lambda run:None)
    class Reader:
        def get(self,request,*,guard):return PublicResponse(catalogue(empty=True),{'content-type':'text/html'},request.url.replace('https:','http:'),SLOT)
    result=gold_collectors.run_returns(slot=SLOT,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    assert result['failed']==0
    assert FundReturnResult.objects.filter(reason='FUND_RETURN_GOLD_REPORT_NOT_DISCLOSED',status='SUCCEEDED').count()==2


@pytest.mark.parametrize('lane',['fee','report'])
def test_failed_200_document_preserved_then_same_url_recovers_next_legal_slot(env,monkeypatch,lane):
    from pam.market import gold_collectors
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnEvidence,FundReturnResult
    from pam.market.gold_data_models import GoldFundDataRevision
    setup_collection(monkeypatch,'161116');clock=[SLOT];calls=[]
    monkeypatch.setattr(gold_collectors,'utc_now',lambda:clock[0])
    monkeypatch.setattr(gold_collectors,'_run_benchmarks',lambda run:None)
    text=(FIXTURES/'1554168.txt').read_text(encoding='utf-8') if lane=='fee' else report_text()
    def extract(body):
        if body==b'HTTP 200 temporary maintenance':raise ValueError('UNPARSEABLE_SOURCE')
        return body.decode()
    monkeypatch.setattr('pam.market.fund_announcements.extract_pdf',extract)
    monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf',extract)
    row=dict(fundCode='161116',uploadInfoId=1554168,reportSendDate='2026-08-21',reportName='黄金基金产品资料概要',reportCode='FA010080',tableName='PDF')
    class Reader:
        def get(self,request,*,guard):
            guard();calls.append((clock[0],request.kind,request.url))
            if request.kind=='summary':body=json.dumps(dict(iTotalRecords=1,aaData=[row])).encode()
            elif request.kind=='report':body=catalogue(instance=1554168)
            else:body=b'HTTP 200 temporary maintenance' if clock[0]==SLOT else text.encode()
            return PublicResponse(body,{'content-type':'text/html'},request.url.replace('https:','http:'),clock[0])
    collect=gold_collectors.run_fees if lane=='fee' else gold_collectors.run_returns
    def run():return collect(slot=clock[0],store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=Reader())
    first=run();assert first['failed']>=1
    bad=FundReturnResult.objects.get(reason='FUND_RETURN_GOLD_'+('FEE_PARSE_FAILED' if lane=='fee' else 'REPORT_PARSE_FAILED'))
    assert bad.evidence_id is not None
    before=len(calls);run();assert len(calls)==before  # no same-slot retry
    clock[0]=SLOT+timedelta(days=2,hours=-2 if lane=='fee' else 0)  # Monday18 / Monday20
    later=run()
    assert later['published']>=1
    documents=[url for _,kind,url in calls if kind=='document']
    assert len(documents)==2 and documents[0]==documents[1]
    assert env['store'].read(bad.evidence.body_id)==b'HTTP 200 temporary maintenance'
    assert FundReturnEvidence.objects.filter(request_url=bad.evidence.request_url).count()==2
    assert GoldFundDataRevision.objects.filter(kind='FEE' if lane=='fee' else 'RETURN').exists()
    clock[0]+=timedelta(days=1)
    run();assert len([r for r in calls if r[1]=='document'])==2  # validated original is reusable


@pytest.mark.parametrize('bad_endpoint',['base','end'])
def test_failed_200_sge_endpoint_recovers_after_backoff_without_discarding_valid_other_end(env,monkeypatch,bad_endpoint):
    from pam.market import gold_collectors
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import publish_revision
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch,'161116');clock=[SLOT];calls=[]
    monkeypatch.setattr(gold_collectors,'utc_now',lambda:clock[0])
    ev=evidence(env)
    payload=parse_report('161116','2026Q3',report_text(),publication_date='2026-10-27')[0]
    publish_revision('RETURN',payload['share_code']+':2026Q3',payload,ev,observed_at=SLOT)
    def fetch(url,guard):
        guard();which='base' if '2026-06-17' in url else 'end';calls.append((clock[0],url))
        day,value=('2026-06-30','750') if which=='base' else ('2026-09-30','825')
        body=(b'HTTP 200 maintenance' if clock[0]==SLOT and which==bad_endpoint else
                  (f'<table><tr><th>日期</th><th>合约</th><th>开盘价</th><th>最高价</th><th>最低价</th><th>收盘价</th></tr><tr><td>{day}</td><td>Au99.99</td><td>750</td><td>825</td><td>740</td><td>{value}</td></tr></table>').encode())
        return PublicResponse(body,{'content-type':'text/html'},url,clock[0])
    monkeypatch.setattr('pam.market.fund_return_collection.public_fetch',fetch)
    def run(slot):
        operation=gold_collectors._Run('report',slot=slot,store=env['store'],guard=lambda:None,write_guard=lambda:None)
        gold_collectors._run_benchmarks(operation)
    run(SLOT);bad=FundReturnResult.objects.get(reason='FUND_RETURN_GOLD_BENCHMARK_FAILED')
    before=len(calls);clock[0]+=timedelta(minutes=30);run(SLOT);assert len(calls)==before
    clock[0]=SLOT+timedelta(days=2);run(clock[0])
    assert GoldFundDataRevision.objects.filter(kind='BENCHMARK').count()==1
    assert len(calls)==3
    assert env['store'].read(bad.evidence.body_id)==b'HTTP 200 maintenance'
