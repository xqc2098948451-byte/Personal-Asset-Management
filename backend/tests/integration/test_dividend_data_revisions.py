from datetime import timedelta

import pytest

from pam.market.dividend_research import live_research_snapshot
from pam.market.fund_return_store import archive_evidence
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_dividend_live_collection import detail, SLOT


def test_operational_api_without_collection_does_not_leak_research_values(env):
    result = live_research_snapshot()
    assert result['observed_on'] is None
    assert result['operational'] is True
    assert result['purpose'] == 'LIVE_OFFICIAL_DATA'
    shares = [s for p in result['records'] for s in p['shares']]
    assert len(shares) == 149
    assert all(s['fee'] is None and s['nav'] is None and s['profile_status'] == 'MISSING' for s in shares)


def test_profile_revision_bound_to_original_deduplicates_and_updates_name(env, monkeypatch):
    from pam.market.dividend_data_store import publish_revision, latest_revision, profile_from_detail
    from pam.market.dividend_data_models import DividendDataRevision
    monkeypatch.setattr('django.utils.timezone.now', lambda: SLOT)
    body = detail('009051')
    evidence = archive_evidence(body=body,
        url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=7756',
        captured_at=SLOT, store=env['store'], write_guard=lambda: None)
    payload = profile_from_detail('009051', body, observed_on=SLOT.date())
    row = publish_revision('PROFILE', '009051', payload, evidence, observed_at=SLOT)
    duplicate = publish_revision('PROFILE', '009051', payload, evidence, observed_at=SLOT)
    assert row.pk == duplicate.pk
    assert latest_revision('PROFILE', '009051', SLOT).pk == row.pk
    bad = dict(payload, parent_code='012643')
    with pytest.raises(Exception):
        publish_revision('PROFILE', '009051', bad, evidence, observed_at=SLOT)
    assert DividendDataRevision.objects.count() == 1
    result = live_research_snapshot()
    parent = next(p for p in result['records'] if p['parent_code'] == '009051')
    assert parent['status'] == 'DETAIL_VERIFIED'
    assert all(s['profile_status'] == 'ACCEPTED' for s in parent['shares'])
