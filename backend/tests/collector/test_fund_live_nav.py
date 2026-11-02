"""Exact all-share expansion: no cross-currency substitution or v1 rewrite."""
from datetime import date
from decimal import Decimal
import importlib
import json

import pytest


DAY = date(2026, 11, 2)


def api():
    return importlib.import_module('pam.market.fund_live_nav')


def body(code='012751', *, name='建信纳斯达克100指数（QDII）A美元现汇',
         fund='2987', classification='2030-1010', value='0.5075', day='2026-10-29'):
    return json.dumps({'aaData': [dict(code=code, shortName=name, fund={'idStr': fund},
        classification={'code': classification}, valuationDate=day,
        shareNetValue=value, totalNetValue=value)]}, ensure_ascii=False).encode()


def test_expansion_has_exact_82_targets_and_preserves_26_literal_contracts():
    from pam.market.confirmed_funds import confirmed_nav_codes, resolve_confirmed_nav_contract
    contracts = api().nav_targets()
    assert len(contracts) == 82 and len({c.code for c in contracts}) == 82
    assert sum(c.currency == 'USD' for c in contracts) == 24
    for code in confirmed_nav_codes():
        assert api().resolve_live_nav_contract(code) == resolve_confirmed_nav_contract(code)
    with pytest.raises(ValueError):
        api().resolve_live_nav_contract('999999')


def test_usd_nav_is_an_original_currency_value_not_cny_or_fx():
    mod = api(); contract = mod.resolve_live_nav_contract('012751')
    nav = mod.parse_live_nav(contract, body(), observed_on=DAY).nav
    assert (nav.instrument, nav.share_class, nav.currency) == ('012751', 'A', 'USD')
    assert nav.unit_nav == nav.cumulative_nav == Decimal('0.5075')
    assert nav.as_of_date == date(2026, 10, 29)


@pytest.mark.parametrize('change', ['wrong_code', 'wrong_parent', 'wrong_currency', 'future', 'nan', 'conflict'])
def test_new_mapping_rejects_wrong_identity_currency_dates_and_conflicts(change):
    mod = api(); data = json.loads(body()); row = data['aaData'][0]
    if change == 'wrong_code': row['code'] = '539001'
    if change == 'wrong_parent': row['fund']['idStr'] = '2358'
    if change == 'wrong_currency': row['shortName'] = '建信纳斯达克100指数A人民币'
    if change == 'future': row['valuationDate'] = '2026-11-03'
    if change == 'nan': row['shareNetValue'] = 'NaN'
    if change == 'conflict': data['aaData'].append({**row, 'shareNetValue': '99'})
    with pytest.raises(ValueError):
        mod.parse_live_nav(mod.resolve_live_nav_contract('012751'), json.dumps(data).encode(), observed_on=DAY)


def test_same_classification_number_is_local_to_parent_and_exact_code():
    mod = api()
    usd = mod.parse_live_nav(mod.resolve_live_nav_contract('012751'), body(), observed_on=DAY).nav
    cny = mod.parse_live_nav(mod.resolve_live_nav_contract('000834'),
        body('000834', name='大成纳斯达克100ETF联接(QDII)A', fund='2358', value='6.1871'), observed_on=DAY).nav
    assert usd.currency == 'USD' and cny.currency == 'CNY'


def test_manager_xml_fills_exact_morgan_cash_and_spot_codes_independently():
    mod = api()
    raw = ("<Funds><Fund FundCode='017642' FundName='摩根标普500美钞' FundType='QDII' "
        "FundDate='2026-10-29' NetValue='0.2502' TotalNetValue='0.2502'/>"
        "<Fund FundCode='017643' FundName='摩根标普500美汇' FundType='QDII' "
        "FundDate='2026-10-29' NetValue='0.2503' TotalNetValue='0.2503'/></Funds>").encode()
    cash = mod.parse_live_nav(mod.resolve_live_nav_contract('017642'), raw, observed_on=DAY).nav
    spot = mod.parse_live_nav(mod.resolve_live_nav_contract('017643'), raw, observed_on=DAY).nav
    assert cash.currency == spot.currency == 'USD'
    assert cash.instrument != spot.instrument and cash.unit_nav != spot.unit_nav
    with pytest.raises(ValueError):
        mod.parse_live_nav(mod.resolve_live_nav_contract('017642'), raw.replace(b'017642', b'000000'), observed_on=DAY)


def test_detail_binding_uses_share_title_not_parent_query_code():
    mod = api()
    raw = ("<td id='sp_fundCode'>539001</td><td id='sp_fundName'>建信纳斯达克100指数</td>"
        "<div id='isShowClassification1'><h3>净值日报建信纳斯达克100指数（QDII）A美元现汇(012751) "
        "<a href='../disclose/list_net_classification.do?fundCode=539001&amp;classification=2030-1010'>更多</a></h3>"
        "<table><tr><th>估值日期</th><th>单位净值</th><th>累计净值</th></tr>"
        "<tr><td>2026-10-29</td><td>0.5075</td><td>0.5075</td></tr></table></div>").encode()
    result = mod.parse_detail_bindings('539001', raw)
    assert set(result) == {'012751'}
    assert result['012751']['classification'] == '2030-1010'
    assert result['012751']['currency'] == 'USD'


def test_live_request_expands_only_fixed_79_share_nav_scope():
    from pam.market.eid_transport import EIDRequest, LiveEIDRequest
    assert '012751' in LiveEIDRequest.nav('012751', date(2026, 10, 3), DAY).query
    with pytest.raises(ValueError): EIDRequest.nav('012751', date(2026, 10, 3), DAY)
    with pytest.raises(ValueError): LiveEIDRequest.nav('999999', date(2026, 10, 3), DAY)


def test_live_mapping_resource_cannot_change_without_new_reviewed_version(monkeypatch):
    mod = api()
    monkeypatch.setitem(mod._resource, 'version', 'FORGED')
    with pytest.raises(ValueError):
        mod.resolve_live_nav_contract('012751')
