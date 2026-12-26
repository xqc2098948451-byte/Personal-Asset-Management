from datetime import date
import pytest


def test_single_same_code_share_uses_current_official_name_without_inventing_nav_classification():
    from pam.market.fund_disclosures import parse_metadata
    body="<span id='sp_fundCode'>160213</span><span id='sp_fundName'>国泰纳斯达克100指数(QDII)</span>".encode()
    row=parse_metadata('160213',body)['shares']['160213']
    assert row['share_name']=='国泰纳斯达克100指数(QDII)'
    assert row['identity_basis']=='EXACT_CODE_CURRENT_PARENT_NAME'
    assert row['classification'] is None
    assert parse_metadata('160213',body,legacy_replay=True)['shares']['160213']['share_name'] is None


def test_current_parent_name_is_not_used_for_unlabelled_sibling_share():
    from pam.market.fund_disclosures import parse_metadata
    body="<span id='sp_fundCode'>000834</span><span id='sp_fundName'>大成纳斯达克100</span>".encode()
    assert parse_metadata('000834',body)['shares']['008971']['share_name'] is None


def test_report_absence_requires_identified_class_table_not_merely_missing_regex():
    from pam.market.fund_return_parsers import parse_domestic_report
    text='000834 008971 大成2025年年度报告 3.2.1基金份额净值增长率 '
    text+='大成人民币A 阶段 过去三个月1.00%0.70%1.10%0.80%-0.10%-0.10% 自基金合同生效起至今1.00%0.70%1.10%0.80%-0.10%-0.10% 3.2.2累计净值'
    rows={r['share_code']:r for r in parse_domestic_report('000834','2025Y',text)}
    assert rows['000834']['reason']=='REPORT_PERIOD_NOT_COVERED'
    assert rows['008971']['reason']=='REPORT_TABLE_LAYOUT_UNSUPPORTED'


def test_backup_replays_historical_missing_return_without_changing_its_reason(monkeypatch):
    from hashlib import sha256
    from types import SimpleNamespace

    from pam.backup.fund_returns import validate_originals
    from pam.backup.restore import RestoreInvalid
    from pam.market import fund_return_parsers

    body = b'%PDF-test'
    text = ('000834 008971 大成2025年年度报告 3.2.1基金份额净值增长率 '
            '大成人民币A 阶段 过去三个月1.00%0.70%1.10%0.80%-0.10%-0.10% '
            '自基金合同生效起至今1.00%0.70%1.10%0.80%-0.10%-0.10% 3.2.2累计净值')
    monkeypatch.setattr(fund_return_parsers, 'extract_report_pdf', lambda raw: text)
    evidence = SimpleNamespace(body_id=sha256(body).hexdigest(), request_url='official-report.pdf')
    row = SimpleNamespace(kind='DOMESTIC', identity='000834', period='2025Y', evidence=evidence,
                          payload=dict(nav_return_pct=None, reason='FULL_PERIOD_RETURN_MISSING'))
    objects = {'market_fundreturninput': {'historical': row}}
    validate_originals(objects, lambda identity: body)
    assert row.payload['reason'] == 'FULL_PERIOD_RETURN_MISSING'
    row.payload['nav_return_pct'] = '1.00'
    with pytest.raises(RestoreInvalid, match='performance original differs'):
        validate_originals(objects, lambda identity: body)


def test_prospectus_zero_requires_exact_parent_share_and_explicit_clause():
    from pam.market.fund_fee_supplement import parse_subscription
    text='016532 016533 021838 嘉实纳斯达克100指数 本基金C类基金份额不收取申购费用，I类基金份额不收取申购费用。'
    assert parse_subscription('016533',text)['value']=='0'
    assert parse_subscription('021838',text)['value']=='0'
    for bad in (text.replace('016533','999999'),text.replace('不收取申购费用','未列示申购费用'),text.replace('016532','999998')):
        with pytest.raises(ValueError):parse_subscription('016533',bad)


PROSPECTUS_1654835 = ('016532 016533 021838 嘉实纳斯达克100指数\n'
                      '（2）本基金C类基金份额（包含C类人民币基金份额、C类美元基金份额，下同）'
                      '和I类基金份额申购费率为0。')


@pytest.mark.parametrize('rate', ['0', '0%', '0.00', '0.0％'])
def test_1654835_zero_subscription_includes_both_cny_classes(rate):
    from pam.market.fund_fee_supplement import parse_subscription
    text = PROSPECTUS_1654835.replace('为0', '为' + rate)
    for code in ('016533', '021838'):
        assert parse_subscription(code, text) == dict(lower='0', upper=None, kind='RATE', value='0')
    with pytest.raises(ValueError, match='CLAUSE_UNSUPPORTED'):
        parse_subscription('016532', text)


@pytest.mark.parametrize('invalid', ['0.01%', '0.10%', '01%', '0元', '0%-1%', '0%（仅限养老金）',
                                     '0%（特定投资群体）', '0%（指定机构）', '0%（网上直销渠道优惠）',
                                     '0%（金额小于100万）'])
def test_1654835_rejects_partial_zero_or_conditional_rate(invalid):
    from pam.market.fund_fee_supplement import parse_subscription
    with pytest.raises(ValueError, match='CLAUSE_UNSUPPORTED'):
        parse_subscription('021838', PROSPECTUS_1654835.replace('为0', '为' + invalid))


def test_1654835_rejects_a_class_even_with_currency_definition():
    from pam.market.fund_fee_supplement import parse_subscription
    with pytest.raises(ValueError, match='CLAUSE_UNSUPPORTED'):
        parse_subscription('021838', PROSPECTUS_1654835.replace('C类', 'A类'))


def test_qqqm_official_growth_uses_exact_total_return_nav_endpoints():
    from pam.market.fund_return_parsers import parse_qqqm_growth
    value=dict(cusip='46138G649',performanceName='growthOf10K',currency='USD',baseline=10000,
        effectiveDate='2026-10-31',inceptionDate='2020-10-13',timePeriod='10Y',lineChartData=[
        dict(type='Shareclass',label='Invesco NASDAQ 100 ETF',data=[
            dict(date='2026-06-30',value=20000,returnPercent=100),
            dict(date='2026-09-30',value=20200,returnPercent=102)]),
        dict(type='Index',data=[dict(date='2026-06-30',value=10000),dict(date='2026-09-30',value=12000)])])
    assert parse_qqqm_growth('2026Q3',value)['nav_return_pct']=='1'
    value['lineChartData'][0]['data'][0]['date']='2026-06-29'
    with pytest.raises(ValueError,match='ENDPOINT'):parse_qqqm_growth('2026Q3',value)


@pytest.mark.parametrize('code,category',[
    ('EID_SUMMARY_PDF_TIMEOUT','TECHNICAL'),('EID_SUMMARY_HTTP_403','RESTRICTED'),
    ('EID_SUMMARY_HTTP_429','DEFERRED'),('EID_SUMMARY_PURCHASE_NOT_EXPLICIT','NOT_DISCLOSED'),
    ('EID_PRODUCT_SUMMARY_NOT_COLLECTED','NOT_COLLECTED')])
def test_diagnostic_distinguishes_absence_from_failed_acquisition(code,category):
    from pam.market.fund_data_status import diagnostic
    assert diagnostic(code)['category']==category


@pytest.mark.parametrize('clause',[
    'C类基金份额（仅限养老金客户）不收取申购费用。',
    '仅限养老金客户：C类基金份额不收取申购费用。',
    'C类基金份额不收取申购费用（仅限直销渠道）。'])
def test_conditional_free_subscription_is_not_ordinary_zero(clause):
    from pam.market.fund_fee_supplement import parse_subscription
    with pytest.raises(ValueError):parse_subscription('016533','016532 016533 '+clause)


def test_broken_annual_label_is_a_technical_failure_not_proven_absence():
    from pam.market.fund_return_parsers import parse_domestic_report
    text='000834 008971 大成2025年年度报告 3.2.1基金份额净值增长率 '
    text+='大成人民币A 阶段 过去三个月1.00%0.70%1.10%0.80%-0.10%-0.10% '
    text+='过去一2025年年度报告2年10.00%0.70%10.10%0.80%-0.10%-0.10% '
    text+='自基金合同生效起至今11.00%0.70%11.10%0.80%-0.10%-0.10% 3.2.2累计净值'
    row=next(r for r in parse_domestic_report('000834','2025Y',text) if r['share_code']=='000834')
    assert row['reason']=='REPORT_TABLE_LAYOUT_UNSUPPORTED'


@pytest.mark.parametrize('series',[[None],[dict(type='Shareclass',label='Invesco NASDAQ 100 ETF',data=[None])]])
def test_qqqm_malformed_series_has_a_persistable_safe_error(series):
    from pam.market.fund_return_parsers import parse_qqqm_growth
    value=dict(cusip='46138G649',performanceName='growthOf10K',currency='USD',baseline=10000,
        effectiveDate='2026-10-31',inceptionDate='2020-10-13',timePeriod='10Y',lineChartData=series)
    with pytest.raises(ValueError,match='FUND_RETURN_GROWTH_SHAPE'):parse_qqqm_growth('2026Q3',value)


def test_fee_missing_subscription_fetches_latest_official_prospectus_and_preserves_proof():
    import json
    from types import SimpleNamespace
    from pam.market.fund_fee_supplement import supplement
    requests=[]
    class Client:
        def get(self,request,*,guard):
            requests.append(request);guard()
            row=dict(fundCode='016532',reportCode='FA010030',tableName='PDF',uploadInfoId=1549143,
                reportName='嘉实纳斯达克100招募说明书更新',reportSendDate='2026-08-10')
            body=json.dumps(dict(iTotalRecords=1,aaData=[row])).encode() if request.kind=='prospectus' else b'%PDF-fixture'
            return SimpleNamespace(body=body,url=request.url)
    payload=dict(code='016533',subscription=[],subscription_reason='EID_SUMMARY_PURCHASE_NOT_EXPLICIT')
    result=supplement(payload,client=Client(),guard=lambda:None,observed_on=date(2026,11,10),
        extract=lambda b:'016532 016533 本基金C类基金份额不收取申购费用。')
    assert result['subscription'][0]['value']=='0'
    assert result['subscription_evidence']['method']=='EXPLICIT_PROSPECTUS_ZERO_V1'
    assert [r.kind for r in requests]==['prospectus','document']


def test_prospectus_without_numeric_codes_requires_verified_parent_catalog_and_full_legal_title():
    from pam.market.fund_fee_supplement import parse_subscription
    text='建信纳斯达克100指数型证券投资基金（QDII）招募说明书 本基金C类、D类基金份额不收取申购费。'
    assert parse_subscription('023422',text,catalog_parent='539001')['value']=='0'
    with pytest.raises(ValueError):parse_subscription('023422',text,catalog_parent='040046')
    with pytest.raises(ValueError):parse_subscription('023422',text.replace('建信','其他'),catalog_parent='539001')


def test_latest_catalog_check_is_separate_from_old_fact_date():
    from pam.market.fund_data_status import catalog_checks
    report=dict(checked_at='2026-11-09T14:08:32+00:00',attempted_at='2026-11-09T14:00:00+00:00',
        items=[dict(code='000834',status='UNCHANGED_RECONFIRMED',reason='ORIGINAL_FACT_DATES_RETAINED'),
               dict(code='008971',status='FAILED',reason='CATALOG_OR_ANNOUNCEMENT_FAILED')])
    checks=catalog_checks(report)
    assert checks['000834']['status']=='UNCHANGED_RECONFIRMED'
    assert checks['000834']['checked_at']==report['checked_at']
    assert checks['008971']['checked_at'] is None
    assert 'source_date' not in checks['000834']


def test_completed_worker_with_failed_results_is_not_unchanged_or_healthy():
    from pam.market.fund_data_status import outcome_health
    assert outcome_health([dict(status='FAILED',reason='EID_SUMMARY_HTTP_403')])==dict(status='FAILED',reason='EID_SUMMARY_HTTP_403')
    assert outcome_health([dict(status='SUCCEEDED',reason='EID_SUMMARY_UNCHANGED')])==dict(status='UNCHANGED',reason=None)
