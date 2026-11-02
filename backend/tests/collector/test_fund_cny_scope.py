from datetime import date

import pytest


def test_live_targets_are_exactly_58_cny_including_original_26():
    from pam.market.confirmed_funds import catalog, confirmed_nav_codes
    from pam.market.fund_live_nav import nav_targets
    expected = {code for code, row in catalog()['shares'].items() if row['currency'] == 'CNY'}
    expected.update(confirmed_nav_codes())
    targets = nav_targets()
    assert len(targets) == 58
    assert {c.code for c in targets} == expected
    assert all(c.currency == 'CNY' for c in targets)


def test_all_24_usd_shares_are_rejected_before_query_or_contract_resolution():
    from pam.market.confirmed_funds import catalog
    from pam.market.eid_transport import LiveEIDRequest
    from pam.market.fund_live_nav import resolve_live_nav_contract
    codes = [code for code, row in catalog()['shares'].items() if row['currency'] == 'USD']
    assert len(codes) == 24
    for code in codes:
        with pytest.raises(ValueError):
            resolve_live_nav_contract(code)
        with pytest.raises(ValueError):
            LiveEIDRequest.nav(code, date(2026, 10, 3), date(2026, 11, 2))
