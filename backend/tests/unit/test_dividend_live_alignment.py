from datetime import date

import pytest

from pam.market.dividend_live_nav import catalog, exact_navs
from tests.collector.test_dividend_live_collection import detail


def test_renamed_official_share_keeps_exact_code_and_class():
    body = detail('009051').replace('易方达中证红利ETF联接A'.encode(),
                                    '易方达中证红利ETF联接增强A'.encode())
    assert exact_navs('009051', body, observed_on=date(2026, 11, 8))['009051'].share_class == 'A'


def test_all_declared_collection_lanes_have_health_labels():
    from pam.api.collection_lane_health import LABELS
    from pam.jobs.collection_schedule import JOB_LANES
    assert set(JOB_LANES.values()) <= LABELS.keys()


def test_scope_catalog_does_not_load_dated_research_snapshot(monkeypatch):
    from pam.market import dividend_live_nav
    catalog.cache_clear()
    monkeypatch.setattr(dividend_live_nav, 'research_snapshot',
                        lambda: pytest.fail('Operational identity loaded dated research data'), raising=False)
    # The scope has identities, not current NAV/fee values.
    assert len(catalog()['shares']) == 149
    assert all('fee' not in row and 'nav' not in row for row in catalog()['shares'].values())
