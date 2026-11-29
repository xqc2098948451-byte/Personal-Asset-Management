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


def catalogue(parent='161116',instance=1609164,*,empty=False,annual=False):
    sections=[]
    title, published = ('2025年年度报告', '2026-03-31') if annual else ('2026年第三季度报告', '2026-10-27')
    for code,label in [('FB030','季度报告'),('FB010','中期/年度报告')]:
        row=('<tr><td>暂无相关数据</td></tr>' if empty or (code=='FB010') != annual else
            f'<tr><td><a href="instance_show_pdf_id.do?instanceid={instance}">黄金基金{title}</a></td><td>{published}</td></tr>')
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


def test_annual_report_matches_domestic_share_heading_across_a_page_break():
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report

    title = '广发上海金交易型开放式证券投资基金联接基金2025年年度报告'
    page_header = f'\n{title}\n第11页 共67页\n'
    text = (
        f'{title} 基金主代码 008986 下属分级基金的交易代码 008986 008987 021738 '
        '本报告期自2025年1月1日起至2025年12月31日止 单位:人民币元\n'
        '3.2.1基金份额净值增长率及其与同期业绩比较基准收益率的比较 '
        '广发上海金ETF联接A:阶段 过去一年56.71%1.12%54.52%1.09%2.19%0.03% '
        f'广发上海金ETF联接C:{page_header}阶段 过去一年56.16%1.11%54.52%1.09%1.64%0.02% '
        '广发上海金ETF联接F:阶段 过去一年56.69%1.12%54.52%1.09%2.17%0.03% 3.2.2其他')
    rows = parse_report('008986', '2025Y', text, publication_date='2026-03-30')
    share = next(row for row in rows if row['share_code'] == '008987')
    assert (share['nav_return_pct'], share['benchmark_return_pct']) == ('56.16', '54.52')
    assert all(identity_from_report(row, text) for row in rows)
    assert identity_from_report(share, text.replace(page_header, page_header.replace('2025', '2024'))) is None
    assert identity_from_report(share, text.replace(page_header, page_header.replace(title, '其他基金2025年年度报告'))) is None
    assert identity_from_report(share, text.replace(page_header, page_header + '美元')) is None
    assert identity_from_report(share, text.replace('ETF联接C:', 'ETF联接A:')) is None


def annual_unclassified_report(parent):
    from pam.market.gold_catalog import catalog

    name = catalog()['parents'][parent]['name']
    return (
        f'{name}2025年年度报告 基金主代码{parent} 基金运作方式契约型开放式 '
        '本报告期自2025年1月1日起至12月31日止 本基金的记账本位币为人民币。\n'
        '3.2.1基金份额净值增长率及其与同期业绩比较基准收益率的比较 '
        '阶段 过去一年52.00%1.20%51.00%1.10%1.00%0.10% 3.2.2其他'
    )


@pytest.mark.parametrize('parent', ('160719', '320013'))
def test_annual_unclassified_gold_table_binds_only_the_reported_share(parent):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report

    text = annual_unclassified_report(parent)
    rows = {p['share_code']: p for p in parse_report(parent, '2025Y', text, publication_date='2026-03-31')}
    primary = rows[parent]
    assert primary['nav_return_pct'] == '52.00'
    assert identity_from_report(primary, text)
    assert not identity_from_report(primary, text.replace('记账本位币为人民币', '记账本位币为美元'))
    assert not identity_from_report(primary, text.replace('基金运作方式', '基金交易代码160720 基金运作方式'))
    assert not identity_from_report(primary, text.replace('阶段', 'C类人民币阶段'))
    if parent == '320013':
        from pam.market.gold_returns import is_historical_report_exclusion

        assert rows['027784']['reason'] == 'FULL_PERIOD_RETURN_MISSING'
        assert is_historical_report_exclusion(rows['027784'], text)
        assert not identity_from_report(rows['027784'], text)
        assert not is_historical_report_exclusion(rows['027784'], text.replace('基金主代码320013', '基金主代码320013 下属分级基金027784'))


def test_164701_annual_a_and_c_require_exact_code_order_and_cny_accounting_table():
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report

    a = '汇添富黄金及贵金属(QDII-LOF-FOF)A'
    c = '汇添富黄金及贵金属(QDII-LOF-FOF)C'
    text = (
        '汇添富黄金及贵金属(QDII-LOF-FOF)2025年年度报告 本报告期自2025年1月1日起至12月31日止 '
        '目录 基金份额净值增长率... 2.1基金基本情况 基金简称汇添富黄金及贵金属 '
        f'基金主代码164701 下属分级基金的基金简称{a}{c} 下属分级基金场内简称 黄金LOF - '
        '下属分级基金的交易代码 164701 018543 报告期末下属分级基金的份额总额 '
        '2.2基金产品说明 投资目标 '
        f'3.1主要会计数据和财务指标 金额单位:人民币元 {a} {c} 期末基金份额净值 3.2基金净值表现 '
        f'3.2.1基金份额净值增长率 {a} 阶段 过去一年52.00%1.20%51.00%1.10%1.00%0.10% '
        f'{c} 阶段 过去一年51.50%1.20%51.00%1.10%0.50%0.10% 3.2.2其他'
    )
    rows = parse_report('164701', '2025Y', text, publication_date='2026-03-31')
    assert {row['share_code']: row['nav_return_pct'] for row in rows} == {'164701': '52.00', '018543': '51.50'}
    assert all(identity_from_report(row, text) for row in rows)
    for bad in (text.replace('164701 018543', '018543 164701'), text.replace('金额单位:人民币元', '金额单位:美元'),
                text.replace(f'{a} 阶段', f'{a}美元 阶段')):
        assert not identity_from_report(next(r for r in rows if r['share_code'] == '164701'), bad)


def test_archive_replay_records_noan_coverage_gap_without_creating_a_c_share_identity(env, monkeypatch):
    from pam.backup.gold_data import validate_originals
    from pam.market import gold_collectors, gold_report_repair, gold_returns, gold_store
    from pam.market.fund_return_models import FundReturnEvidence
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.http import PublicResponse

    setup_collection(monkeypatch, '320013')
    monkeypatch.setattr(gold_collectors, '_run_benchmarks', lambda _: None)
    monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf', lambda body: body.decode())
    monkeypatch.setattr(gold_report_repair, 'extract_report_pdf', lambda body: body.decode())
    text = annual_unclassified_report('320013')

    class Reader:
        def get(self, request, *, guard):
            guard()
            body = catalogue('320013', 1457458, annual=True) if request.kind == 'report' else text.encode()
            return PublicResponse(body, {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), SLOT)

    with monkeypatch.context() as previous:
        previous.setattr(gold_store, 'identity_from_report', lambda *_: None)
        previous.setattr(gold_store, 'verified_summary_for_report', lambda *_, **__: None)
        previous.setattr(gold_returns, 'is_historical_report_exclusion', lambda *_: False)
        gold_collectors.run_returns(slot=SLOT, store=env['store'], guard=lambda: None,
                                    write_guard=lambda: None, transport=Reader())
    assert not GoldFundDataRevision.objects.exists()

    args = dict(store=env['store'], observed_at=SLOT + timedelta(minutes=1))
    codes = ('027784', '320013')
    preview = gold_report_repair.repair_archived_reports('2025Y', codes, **args)
    assert [(row['code'], row['state'], row['reason']) for row in preview['shares']] == [
        ('027784', 'PENDING', 'FULL_PERIOD_RETURN_MISSING'), ('320013', 'VERIFIED', None),
    ]
    assert gold_report_repair.repair_archived_reports('2025Y', codes, **args,
        write_guard=lambda: None, expected_preview=preview)['published'] == 2
    recorded = {row.key: row for row in GoldFundDataRevision.objects.select_related('evidence__body')}
    assert recorded['027784:2025Y'].payload['nav_return_pct'] is None
    assert recorded['320013:2025Y'].payload['nav_return_pct'] == '52.00'
    assert {row.kind for row in recorded.values()} == {'RETURN'}
    repeat = gold_report_repair.repair_archived_reports('2025Y', codes, **args)
    assert gold_report_repair.repair_archived_reports('2025Y', codes, **args,
        write_guard=lambda: None, expected_preview=repeat)['published'] == 0
    validate_originals({'market_goldfunddatarevision': {r.pk.hex: r for r in recorded.values()},
                        'market_fundreturnevidence': {e.pk.hex: e for e in FundReturnEvidence.objects.all()}},
                       env['store'].read)


def test_summary_corroboration_requires_exact_report_code_order_and_performance_heading():
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import report_matches_summary_share
    text = (
        '诺安全球黄金2026年第3季度报告 本报告期自2026年7月1日起至9月30日止 '
        '基金主代码320013 下属分级基金的基金简称 诺安全球黄金(QDII-FOF)A 诺安全球黄金(QDII-FOF)C '
        '下属分级基金的交易代码 320013 027784 报告期末下属分级基金的份额总额 '
        '3.2.1基金份额净值增长率 诺安全球黄金(QDII-FOF)A 阶段 过去三个月1.70%1.34%2.58%1.42%-0.88%-0.08% '
        '诺安全球黄金(QDII-FOF)C 阶段 过去三个月1.64%1.34%2.58%1.42%-0.94%-0.08% 3.2.2其他')
    rows = parse_report('320013', '2026Q3', text, publication_date='2026-10-27')
    assert all(report_matches_summary_share(row, text) for row in rows)
    assert not any(report_matches_summary_share(row, text.replace('320013 027784', '027784 320013')) for row in rows)
    assert not any(report_matches_summary_share(row, text.replace(' 阶段', ' 美元阶段')) for row in rows)
    a_share = next(row for row in rows if row['share_code'] == '320013')
    assert not report_matches_summary_share(a_share, text.replace('增长率 诺安全球黄金', '增长率 港币份额诺安全球黄金'))


@pytest.mark.parametrize('newer_claim', (False, True))
def test_archived_report_repair_only_appends_reviewed_missing_rows(env, monkeypatch, newer_claim):
    from pam.backup.gold_data import validate_originals
    from pam.market import gold_collectors, gold_report_repair, gold_store
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnEvidence, FundReturnResult
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.http import PublicResponse

    setup_collection(monkeypatch, '160719')
    monkeypatch.setattr(gold_collectors, '_run_benchmarks', lambda run: None)
    monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf', lambda body: body.decode())
    monkeypatch.setattr(gold_report_repair, 'extract_report_pdf', lambda body: body.decode())

    class Reader:
        def get(self, request, *, guard):
            guard()
            body = catalogue('160719') if request.kind == 'report' else base_report().encode()
            return PublicResponse(body, {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), SLOT)

    with monkeypatch.context() as previous:
        previous.setattr(gold_store, 'identity_from_report', lambda payload, text: None)
        previous.setattr(gold_store, 'verified_summary_for_report', lambda *args, **kwargs: None)
        gold_collectors.run_returns(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    original_counts = [m.objects.count() for m in (FundReturnAttempt, FundReturnEvidence, FundReturnResult)]
    args = {'store': env['store'], 'observed_at': SLOT + timedelta(minutes=1)}
    codes = ('160719', '161116')
    plan = gold_report_repair.repair_archived_reports('2026Q3', codes, **args)
    assert [(row['code'], row['state']) for row in plan['shares']] == [('160719', 'VERIFIED'), ('161116', 'PENDING')]
    assert GoldFundDataRevision.objects.count() == 0
    if newer_claim:
        previous = FundReturnAttempt.objects.get(request_key__startswith='gold-report/period/160719/2026Q3/')
        slot = SLOT + timedelta(days=1)
        FundReturnAttempt.objects.create(request_key=previous.request_key, slot_at=slot, claimed_at=slot)
        args['observed_at'] = slot + timedelta(minutes=1)
        with pytest.raises(ValueError, match='PREVIEW_CHANGED'):
            gold_report_repair.repair_archived_reports('2026Q3', codes, **args, write_guard=lambda: None, expected_preview=plan)
        assert GoldFundDataRevision.objects.count() == 0
        return
    with pytest.raises(ValueError, match='PREVIEW_CHANGED'):
        gold_report_repair.repair_archived_reports('2026Q3', codes, **args, write_guard=lambda: None, expected_preview={})
    assert GoldFundDataRevision.objects.count() == 0
    result = gold_report_repair.repair_archived_reports('2026Q3', codes, **args, write_guard=lambda: None, expected_preview=plan)
    assert result['published'] == 1
    replay = gold_report_repair.repair_archived_reports('2026Q3', codes, **args)
    assert [row['state'] for row in replay['shares']] == ['ALREADY_AVAILABLE', 'PENDING']
    assert [m.objects.count() for m in (FundReturnAttempt, FundReturnEvidence, FundReturnResult)] == original_counts
    row = GoldFundDataRevision.objects.select_related('evidence__body').get()
    assert row.key == '160719:2026Q3'
    validate_originals({'market_goldfunddatarevision': {row.pk.hex: row},
                        'market_fundreturnevidence': {row.evidence.pk.hex: row.evidence}}, env['store'].read)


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
