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
    assert all(p.get('manager_name') is None for p in result['records'])


def test_fee_failure_reason_is_scoped_to_the_exact_share(env):
    from pam.market.dividend_data_store import current_fee_payloads
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult

    attempt = FundReturnAttempt.objects.create(request_key='dividend-fee/document/009051/' + 'a' * 64 + '/009052',
                                               slot_at=SLOT, claimed_at=SLOT)
    FundReturnResult.objects.create(attempt=attempt, status='FAILED',
        reason='FUND_RETURN_DIVIDEND_FEE_FETCH_FAILED', completed_at=SLOT + timedelta(seconds=1))
    reasons = {}
    assert current_fee_payloads(SLOT + timedelta(seconds=2), reasons=reasons) == {}
    assert reasons == {'009052': 'FUND_RETURN_DIVIDEND_FEE_FETCH_FAILED'}


@pytest.mark.parametrize('suffix', ['', '/008164'])
def test_unattributable_document_failure_does_not_mark_sibling_shares(env, suffix):
    from pam.market.dividend_data_store import current_fee_payloads
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult

    attempt = FundReturnAttempt.objects.create(
        request_key='dividend-fee/document/009051/' + 'b' * 64 + suffix,
        slot_at=SLOT, claimed_at=SLOT)
    FundReturnResult.objects.create(attempt=attempt, status='FAILED',
        reason='FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED', completed_at=SLOT + timedelta(seconds=1))
    reasons = {}
    assert current_fee_payloads(SLOT + timedelta(seconds=2), reasons=reasons) == {}
    assert reasons == {}


def test_manager_is_collected_from_same_profile_body_and_old_revisions_remain_valid(env,monkeypatch):
    from pam.market.dividend_data_store import profile_from_detail,publish_revision
    monkeypatch.setattr('django.utils.timezone.now',lambda:SLOT)
    body=detail('009051')+('<table><tr><td>基金管理人</td><td>示例基金管理有限公司</td>'
        '<td>基金托管人</td><td>示例银行</td></tr></table>').encode()
    evidence=archive_evidence(body=body,
        url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=7756',
        captured_at=SLOT,store=env['store'],write_guard=lambda:None)
    payload=profile_from_detail('009051',body,observed_on=SLOT.date())
    assert payload.get('manager_name')=='示例基金管理有限公司'
    old=profile_from_detail('009051',body,observed_on=SLOT.date(),legacy_manager=True)
    assert old['manager_name'] is None
    oldest=dict(old);oldest.pop('manager_name')
    oldest_row=publish_revision('PROFILE','009051',oldest,evidence,observed_at=SLOT)
    old_row=publish_revision('PROFILE','009051',old,evidence,observed_at=SLOT+timedelta(seconds=1))
    new_row=publish_revision('PROFILE','009051',payload,evidence,observed_at=SLOT+timedelta(seconds=2))
    monkeypatch.setattr('django.utils.timezone.now',lambda:SLOT+timedelta(seconds=3))
    record=next(p for p in live_research_snapshot()['records'] if p['parent_code']=='009051')
    assert record['manager_name']=='示例基金管理有限公司'
    assert new_row.pk!=old_row.pk
    from pam.backup.dividend_data import validate_originals
    originals = {'market_dividenddatarevision': {str(row.pk): row for row in (oldest_row, old_row, new_row)}}
    validate_originals(originals, env['store'].read)
    assert 'manager_name' not in oldest_row.payload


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
