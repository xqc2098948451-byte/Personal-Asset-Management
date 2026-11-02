"""Exact CNY expansion: USD excluded and v1 remains immutable."""
from datetime import date
from decimal import Decimal
import importlib
import json

import pytest


DAY = date(2026, 11, 2)


def api():
    return importlib.import_module('pam.market.fund_live_nav')


def body(code='160213', *, name='国泰纳斯达克100指数(QDII)',
         fund='2932', classification='2030-1030', value='0.5075', day='2026-10-29'):
    return json.dumps({'aaData': [dict(code=code, shortName=name, fund={'idStr': fund},
        classification={'code': classification}, valuationDate=day,
        shareNetValue=value, totalNetValue=value)]}, ensure_ascii=False).encode()


def test_expansion_has_exact_58_cny_targets_and_preserves_26_literal_contracts():
    from pam.market.confirmed_funds import confirmed_nav_codes, resolve_confirmed_nav_contract
    contracts = api().nav_targets()
    assert len(contracts) == 58 and len({c.code for c in contracts}) == 58
    assert all(c.currency == 'CNY' for c in contracts)
    for code in confirmed_nav_codes():
        assert api().resolve_live_nav_contract(code) == resolve_confirmed_nav_contract(code)
    with pytest.raises(ValueError):
        api().resolve_live_nav_contract('999999')


def test_new_cny_nav_uses_exact_original_code_value_and_date():
    mod = api(); contract = mod.resolve_live_nav_contract('160213')
    nav = mod.parse_live_nav(contract, body(), observed_on=DAY).nav
    assert (nav.instrument, nav.share_class, nav.currency) == ('160213', 'UNLETTERED_SINGLE_CLASS', 'CNY')
    assert nav.unit_nav == nav.cumulative_nav == Decimal('0.5075')
    assert nav.as_of_date == date(2026, 10, 29)


@pytest.mark.parametrize('change', ['wrong_code', 'wrong_parent', 'wrong_currency', 'future', 'nan', 'conflict'])
def test_new_mapping_rejects_wrong_identity_currency_dates_and_conflicts(change):
    mod = api(); data = json.loads(body()); row = data['aaData'][0]
    if change == 'wrong_code': row['code'] = '007721'
    if change == 'wrong_parent': row['fund']['idStr'] = '2358'
    if change == 'wrong_currency': row['shortName'] = '国泰纳斯达克100指数美元'
    if change == 'future': row['valuationDate'] = '2026-11-03'
    if change == 'nan': row['shareNetValue'] = 'NaN'
    if change == 'conflict': data['aaData'].append({**row, 'shareNetValue': '99'})
    with pytest.raises(ValueError):
        mod.parse_live_nav(mod.resolve_live_nav_contract('160213'), json.dumps(data).encode(), observed_on=DAY)


def test_same_classification_number_is_local_to_parent_and_exact_code():
    mod = api()
    new = mod.parse_live_nav(mod.resolve_live_nav_contract('160213'), body(), observed_on=DAY).nav
    cny = mod.parse_live_nav(mod.resolve_live_nav_contract('012860'),
        body('012860', name='易方达标普500指数(QDII)C人民币', fund='1093', value='6.1871'), observed_on=DAY).nav
    assert new.currency == cny.currency == 'CNY'


def test_detail_binding_uses_share_title_not_parent_query_code():
    mod = api()
    raw = ("<td id='sp_fundCode'>007721</td><td id='sp_fundName'>天弘标普500发起式</td>"
        "<div id='isShowClassification1'><h3>净值日报天弘标普500发起式(QDII-FOF)C(007722) "
        "<a href='../disclose/list_net_classification.do?fundCode=007721&amp;classification=2030-1010'>更多</a></h3>"
        "<table><tr><th>估值日期</th><th>单位净值</th><th>累计净值</th></tr>"
        "<tr><td>2026-10-29</td><td>0.5075</td><td>0.5075</td></tr></table></div>").encode()
    result = mod.parse_detail_bindings('007721', raw)
    assert set(result) == {'007722'}
    assert result['007722']['classification'] == '2030-1010'
    assert result['007722']['currency'] == 'CNY'


def test_live_request_expands_only_fixed_cny_share_nav_scope():
    from pam.market.eid_transport import EIDRequest, LiveEIDRequest
    assert '160213' in LiveEIDRequest.nav('160213', date(2026, 10, 3), DAY).query
    with pytest.raises(ValueError): EIDRequest.nav('160213', date(2026, 10, 3), DAY)
    with pytest.raises(ValueError): LiveEIDRequest.nav('999999', date(2026, 10, 3), DAY)


def test_live_mapping_resource_cannot_change_without_new_reviewed_version(monkeypatch):
    mod = api()
    monkeypatch.setitem(mod._resource, 'version', 'FORGED')
    with pytest.raises(ValueError):
        mod.resolve_live_nav_contract('160213')
