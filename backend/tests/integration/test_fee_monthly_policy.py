"""Monthly progress never substitutes old evidence for a current check."""
from datetime import datetime, timezone

import pytest

from tests.collector.test_retention_foundation import env, market_template


def slot(day=9, hour=10, month=11):
    return datetime(2026, month, day, hour, tzinfo=timezone.utc)


@pytest.fixture
def policy(env, monkeypatch):
    from pam.jobs import calendar_collection_policy as calendar
    from pam.market import fee_monthly_policy as monthly
    monkeypatch.setattr(calendar, 'enabled', lambda: True)
    monkeypatch.setattr(calendar, 'active_at', lambda at: at >= slot(7))
    monkeypatch.setattr(calendar, 'require_live_setting', lambda: None)
    monkeypatch.setattr(calendar, 'domestic_state', lambda day: 'OPEN' if day.weekday() < 5 else 'CLOSED')
    return monthly


def test_midmonth_missing_only_and_no_same_day_retry(policy):
    progress = policy.Progress('fund-fees', slot(), lambda: None)
    assert progress.due('017641')
    assert progress.claim(['017641'])
    assert not policy.Progress('fund-fees', slot(), lambda: None).due('017641')
    assert not policy.Progress('fund-fees', slot(hour=11), lambda: None).due('017641')
    assert policy.Progress('fund-fees', slot(10), lambda: None).due('017641')


@pytest.mark.parametrize('lane', ['fund-fees', 'dividend-fees'])
def test_weekend_rolls_unattempted_and_failed_shares_into_later_slots(policy, monkeypatch, lane):
    from pam.jobs import weekly_fund_policy as weekly

    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    first = policy.Progress(lane, slot(28), lambda: None)
    assert first.due('017641')
    assert first.claim(['017641', '019172'])
    first.succeed('019172')
    second = policy.Progress(lane, slot(28, 11), lambda: None)
    assert second.due('009051')
    assert not second.due('017641')
    retry = policy.Progress(lane, slot(29, 11), lambda: None)
    assert retry.due('017641')
    assert not retry.due('019172')
    assert not policy.Progress(lane, slot(29, 12), lambda: None).due('017641', changed='new')


def test_weekend_regular_gold_fee_check_accepts_later_closed_day(policy, monkeypatch):
    from pam.jobs import weekly_fund_policy as weekly

    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    assert policy.regular_fee_slot(slot(29, 13))
    assert not policy.regular_fee_slot(slot(29, 12))
    assert not policy.regular_fee_slot(slot(27, 13))


def test_success_is_per_share_and_month(policy):
    progress = policy.Progress('fund-fees', slot(), lambda: None)
    progress.claim(['017641', '019172'])
    progress.succeed('017641')
    assert not policy.Progress('fund-fees', slot(10), lambda: None).due('017641')
    assert policy.Progress('fund-fees', slot(10), lambda: None).due('019172')
    assert policy.Progress('fund-fees', slot(1, month=12), lambda: None).due('017641')


def test_parser_upgrade_does_not_fake_source_change_or_repeat_same_day(policy):
    old=policy.Progress('fund-fees',slot(),lambda:None)
    old.claim(['016533']);old.succeed('016533')
    today=policy.Progress('fund-fees',slot(10),lambda:None)
    assert today.due('016533',require_refresh=True)
    assert not policy.Progress('fund-fees',slot(10,11),lambda:None).due('016533',require_refresh=True)
    assert today.claim(['016533'])
    assert not today.due('016533',require_refresh=True)


def test_existing_real_success_counts_but_old_snapshot_does_not(policy):
    progress = policy.Progress('fund-fees', slot(), lambda: None)
    assert not progress.due('017641', success_at=slot(6))
    assert progress.due('017641', success_at=slot(31, month=10))


def test_closed_unknown_monitor_and_version_debt(policy, monkeypatch):
    from pam.jobs import calendar_collection_policy as calendar
    progress = policy.Progress('dividend-fees', slot(), lambda: None)
    progress.claim(['009051']); progress.succeed('009051')
    monkeypatch.setattr(calendar, 'domestic_state', lambda day: 'CLOSED')
    later = policy.Progress('dividend-fees', slot(14), lambda: None)
    assert not later.due('009051')
    assert later.due('009051', changed='new-document')
    later.claim(['009051'], changed='new-document')
    assert not policy.Progress('dividend-fees', slot(14, 11), lambda: None).due('009051', changed='new-document')
    monkeypatch.setattr(calendar, 'domestic_state', lambda day: 'UNKNOWN')
    assert not policy.Progress('dividend-fees', slot(16), lambda: None).due('009051')
    monkeypatch.setattr(calendar, 'domestic_state', lambda day: 'OPEN')
    assert policy.Progress('dividend-fees', slot(16), lambda: None).due('009051')


def test_pre_activation_and_wrong_hour_are_not_regular(policy):
    assert not policy.active(slot(6))
    assert not policy.Progress('fund-fees', slot(hour=11), lambda: None).due('017641')


def test_original_attempt_date_is_respected_after_activation(policy):
    progress = policy.Progress('fund-fees', slot(), lambda: None)
    assert not progress.due('017641', last_attempt_at=slot())
    assert progress.due('017641', last_attempt_at=slot(8))


def test_completed_document_can_skip_parse_for_other_missing_shares(policy):
    progress = policy.Progress('dividend-fees', slot(), lambda: None)
    progress.claim(['009051'])
    progress.succeed('009051', document_url='http://document', document_codes=['009051'])
    assert progress.skip_document('http://document', {'009052'})
    assert not progress.skip_document('http://document', {'009051'})
    assert not progress.skip_document('http://new', {'009052'})


def test_exact_source_versions_trigger_only_unseen_at_or_above_floor(policy, env):
    from pam.market.fund_return_store import archive_evidence
    # Use the actual admitted parent fundId to exercise the archive lookup.
    from pam.market.dividend_live_nav import catalog
    fund_id = catalog()['parents']['009051']['eid_fund_id']
    url = 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=' + fund_id
    body = ('<table><tr><td>2026-11-09</td><td><a href="instance_show_pdf_id.do?instanceid=991122">'
            '基金产品资料概要更新</a></td></tr></table>').encode()
    archive_evidence(body=body,url=url,captured_at=slot(),store=env['store'],write_guard=lambda:None)
    signal = policy.version_signal('009051',at=slot(),store=env['store'],publication_floor='2026-10-01')
    assert signal['changed'] is not None
    assert signal['status'] == 'VERSION_IDENTITIES'
    same = policy.version_signal('009051',at=slot(),store=env['store'],publication_floor='2026-10-01',
        known_urls=list(signal['versions']))
    assert same['changed'] is None
    assert policy.version_signal('009051',at=slot(),store=env['store'],publication_floor=None)['changed'] is None
    assert policy.version_signal('009051',at=slot(),store=env['store'],publication_floor='2026-11-10')['changed'] is None


def test_unrelated_or_absent_metadata_versions_are_unknown(policy, env):
    assert policy.version_signal('009051',at=slot(),store=env['store']) == dict(
        status='UNKNOWN',changed=None,versions={})


def test_explicit_fee_detail_scope_does_not_load_other_fund_catalogues(policy, env, monkeypatch):
    from pam.market import dividend_live_nav, gold_catalog
    from pam.market.fund_return_store import archive_evidence

    parent = '000216'
    fund_id = gold_catalog.catalog()['parents'][parent]['eid_fund_id']

    def unavailable():
        raise AssertionError('Gold fee checks must not load the dividend catalogue')

    monkeypatch.setattr(dividend_live_nav, 'catalog', unavailable)
    archive_evidence(body=('<tr><td>2026-11-09</td><td><a href="instance_show_pdf_id.do?instanceid=991122">'
        '基金产品资料概要更新</a></td></tr>').encode(),
        url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=' + fund_id,
        captured_at=slot(), store=env['store'], write_guard=lambda: None)
    signal = policy.version_signal(parent, detail_fund_id=fund_id, at=slot(), store=env['store'],
                                   publication_floor='2026-10-01')
    assert signal['status'] == 'VERSION_IDENTITIES'
    assert signal['changed']


def test_same_directory_signal_does_not_change_when_partial_success_advances(policy, env):
    from pam.market.fund_return_store import archive_evidence
    from pam.market.dividend_live_nav import catalog
    fund_id = catalog()['parents']['009051']['eid_fund_id']
    body = ''.join('<tr><td>2026-11-09</td><td><a href="instance_show_pdf_id.do?instanceid=' + identity +
        '">基金产品资料概要</a></td></tr>' for identity in ('991122','991123')).encode()
    archive_evidence(body=body,url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+fund_id,
        captured_at=slot(),store=env['store'],write_guard=lambda:None)
    first = policy.version_signal('009051',at=slot(),store=env['store'],publication_floor='2026-10-01')
    second = policy.version_signal('009051',at=slot(),store=env['store'],publication_floor='2026-10-01',
        known_urls=[next(iter(first['versions']))])
    assert first['changed'] == second['changed']


def test_observed_catalog_versions_are_not_mistaken_for_new_notifications(policy):
    import json
    progress = policy.Progress('fund-fees',slot(),lambda:None)
    body = json.dumps(dict(aaData=[dict(fundCode='017641',reportCode='FA010080',tableName='PDF',
        reportName='基金产品资料概要',uploadInfoId=991122,reportSendDate='2026-11-01')])).encode()
    progress.remember_versions('017641',body)
    assert progress.known_urls('017641') == {'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=991122'}


def test_failed_regular_attempt_cannot_immediately_retry_from_its_own_catalog(policy):
    progress = policy.Progress('fund-fees',slot(),lambda:None)
    progress.claim(['017641'])
    assert not progress.due('017641',changed='own-downloaded-catalog')


def test_same_document_identity_with_revised_source_date_is_a_version_signal(policy, env):
    from pam.market.fund_return_store import archive_evidence
    from pam.market.dividend_live_nav import catalog
    fund_id = catalog()['parents']['009051']['eid_fund_id']
    url = 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=991122'
    archive_evidence(body=b'<tr><td>2026-11-09</td><td><a href="instance_show_pdf_id.do?instanceid=991122">' +
        '基金产品资料概要'.encode() + b'</a></td></tr>',
        url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+fund_id,
        captured_at=slot(),store=env['store'],write_guard=lambda:None)
    signal = policy.version_signal('009051',at=slot(),store=env['store'],publication_floor='2026-10-01',
        known_urls=[url],known_versions={url:'2026-11-01'})
    assert signal['changed']
