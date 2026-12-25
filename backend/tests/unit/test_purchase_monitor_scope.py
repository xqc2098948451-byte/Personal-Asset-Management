from datetime import date
import json

import pytest


def test_monitor_universe_has_every_listed_renminbi_share():
    from pam.market.purchase_monitor_scope import universe

    parents = universe()
    assert (len(parents), sum(len(p['shares']) for p in parents.values())) == (108, 247)
    assert parents['021707']['shares'] == {'021707': 'A', '021708': 'C'}
    assert parents['000307']['fund_id'] == '2733'
    assert parents['160719']['pool'] == 'GOLD'
    assert len({entry['fund_id'] for entry in parents.values()}) == len(parents)


@pytest.mark.parametrize('fields', [{}, {'fundCode': ''}, {'fundCode': None}])
def test_company_holiday_pdf_without_fund_code(fields):
    from pam.market.purchase_monitor_scope import validate_catalogue

    row = dict(fields, organName='易方达', tableName='PDF', uploadInfoId=1648874,
               reportName='旗下部分基金节假日暂停申购公告', reportSendDate='2026-12-22')
    assert validate_catalogue('161116', [row], observed_on=date(2026, 12, 22)) == [row]


def test_purchase_monitor_request_binds_exact_fund_period_and_page():
    from pam.market.purchase_monitor_scope import MonitorEIDRequest, catalogue_page

    day = date(2026, 11, 22)
    request = MonitorEIDRequest.fc('021707', date(2026, 11, 1), day)
    row = dict(fundCode='021707',fundId='14344',reportName='暂停大额申购',
               uploadInfoId=1620452,reportSendDate='2026-11-17',tableName='PDF')
    body = dict(iTotalRecords=1,iTotalDisplayRecords=1,aaData=[row])
    assert catalogue_page(request, json.dumps(body).encode(), observed_on=day) == (1,[row])
    body['aaData'][0]['fundId'] = '14345'
    with pytest.raises(ValueError, match='CATALOGUE_IDENTITY'):
        catalogue_page(request, json.dumps(body).encode(), observed_on=day)
    with pytest.raises(ValueError, match='MONITOR_REQUEST_SCOPE'):
        MonitorEIDRequest.document('000000','1620452')


def test_http_success_with_explicit_source_rejection_is_never_empty_catalogue():
    from pam.market.eid_transport import catalogue_requests_backoff
    from pam.market.purchase_monitor_scope import MonitorEIDRequest, catalogue_page

    day = date(2026, 11, 22)
    request = MonitorEIDRequest.fc('022097', day, day)
    body = json.dumps(dict(success=False, msg='请求繁忙，请稍后再试！',
                          aaData=[], iTotalRecords=0, iTotalDisplayRecords=0)).encode()
    assert catalogue_requests_backoff(body)
    with pytest.raises(ValueError, match='CATALOGUE_PAGE'):
        catalogue_page(request, body, observed_on=day)
