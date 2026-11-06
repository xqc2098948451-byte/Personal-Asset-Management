import json
from datetime import date
from pathlib import Path
import sys

import pytest

from pam.market.dividend_research import research_snapshot
from pam.market.eid_product_summaries import comprehensive_fee
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ops.dividend_funds.collect import parse_detail, summary_catalog


def test_dated_research_scope_is_separate_and_validated():
    data = research_snapshot()
    assert data['candidate_leads'] == 74
    assert len(data['methods']) == 24
    assert data['purpose'] == 'RESEARCH_ONLY_NOT_PURCHASE_OR_VALUATION_INPUT'
    assert data['collected_leads'] == len(data['records'])


def test_exact_parent_share_and_dated_nav_parsing():
    body = b'''<span id="sp_fundCode">000001</span><span id="sp_fundName">\xe7\xba\xa2\xe5\x88\xa9\xe6\x8c\x87\xe6\x95\xb0\xe5\x9f\xba\xe9\x87\x91</span>
    <div id="isShowClassification1"><table><tr><td>\xe5\x87\x80\xe5\x80\xbc\xe6\x97\xa5\xe6\x8a\xa5\xe7\xba\xa2\xe5\x88\xa9\xe6\x8c\x87\xe6\x95\xb0A(000001)</td><td><a href="list_net_classification.do?fundCode=000001&amp;classification=2030-1010">\xe6\x9b\xb4\xe5\xa4\x9a</a></td></tr>
    <tr><td>\xe4\xbc\xb0\xe5\x80\xbc\xe6\x97\xa5\xe6\x9c\x9f</td><td>\xe5\x8d\x95\xe4\xbd\x8d\xe5\x87\x80\xe5\x80\xbc</td><td>\xe7\xb4\xaf\xe8\xae\xa1\xe5\x87\x80\xe5\x80\xbc</td></tr>
    <tr><td>2026-11-06</td><td>1.2345</td><td>1.5000</td></tr></table></div>'''
    parsed = parse_detail(body, parent='000001', fund_id='123', observed_on=date(2026, 11, 6))
    assert parsed['shares'][0]['nav']['unit_nav'] == '1.2345'
    assert parsed['shares'][0]['code'] == '000001'
    with pytest.raises(ValueError, match='PARENT_MISMATCH'):
        parse_detail(body, parent='000002', fund_id='123', observed_on=date(2026, 11, 6))


def test_name_remains_known_when_old_product_has_no_share_section():
    body = '<span id="sp_fundCode">000001</span><span id="sp_fundName">红利指数基金</span>'.encode()
    result = parse_detail(body, parent='000001', fund_id='123', observed_on=date(2026, 11, 6))
    assert result['fund_name'] == '红利指数基金'
    assert result['shares'] == []


def test_summary_catalog_rejects_wrong_parent():
    row = dict(fundCode='000002', reportCode='FA010080', tableName='PDF',
               reportName='基金产品资料概要', uploadInfoId=123, reportSendDate='2026-11-01')
    body = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
    with pytest.raises(ValueError, match='CATALOG_IDENTITY'):
        summary_catalog(body, '000001', date(2026, 11, 6))


def test_combined_share_pdf_cannot_assign_one_operating_rate_to_both_classes():
    text = ('红利基金产品资料概要\n下属基金交易代码999001\n下属基金交易代码999002\n交易币种人民币\n'
            '二、基金投资与净值表现\n基金运作综合费用测算\n基金运作综合费率（年化） 0.45%\n')
    assert comprehensive_fee(text, code='999001')['comprehensive_rate'] is None
