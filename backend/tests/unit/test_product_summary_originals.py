"""Replay each archived EID directory using its original document category."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from pam.backup.product_summaries import validate_originals
from pam.backup.restore import RestoreInvalid
from pam.market.eid_product_transport import ProductSummaryRequest


def prospectus_original(**changes):
    row = dict(fundCode='017641', uploadInfoId=1600000, reportCode='FA010030', tableName='PDF',
               reportName='摩根标普500指数基金招募说明书更新', reportSendDate='2026-11-01')
    row.update(changes)
    body = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
    evidence = SimpleNamespace(kind='catalog', body_id=sha256(body).hexdigest(),
        request_url=ProductSummaryRequest('prospectus', '017641', date(2026, 1, 1), date(2026, 11, 18)).url)
    return body, evidence


def test_unused_prospectus_directory_does_not_invalidate_summary_backup():
    body, evidence = prospectus_original()
    objects = dict(market_fundproductsummaryevidence={1: evidence}, market_fundproductsummarysnapshot={})
    validate_originals(objects, lambda identity: body)


@pytest.mark.parametrize('changes', [
    dict(reportCode='FA010080'), dict(fundCode='000307'), dict(tableName='HTML'),
    dict(reportName='基金季度报告'),
])
def test_prospectus_directory_replay_still_rejects_mismatched_original(supplemented_originals, changes):
    objects, bodies = supplemented_originals
    original = _prospectus_catalog(objects)
    body = json.loads(bodies[original.body_id])
    body['aaData'][0].update(changes)
    _replace_catalog(objects, bodies, original, json.dumps(body).encode())
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)


@pytest.fixture
def supplemented_originals(monkeypatch):
    from pam.market import eid_product_summaries, fund_announcements, fund_prospectus_pdf
    at = datetime(2026, 11, 18, tzinfo=timezone.utc)
    bodies = {}
    evidence = {}

    attempt = SimpleNamespace(pk=1, code='016533', local_date=at.date(), slot_at=None,
                              claimed_at=at - timedelta(minutes=1))

    def add(kind, url, body):
        identity = sha256(body).hexdigest(); bodies[identity] = body
        row = SimpleNamespace(kind=kind, request_url=url, body_id=identity, captured_at=at,
                              attempt_id=attempt.pk, attempt=attempt)
        evidence[identity] = row
        return row

    def directory(kind, instance, title, report):
        row = dict(fundCode='016532', uploadInfoId=instance, reportCode=report, tableName='PDF',
                   reportName=title, reportSendDate='2026-11-01')
        request = ProductSummaryRequest(kind, '016532', date(2025, 11, 17), date(2026, 11, 18))
        return add('catalog', request.url, json.dumps(dict(iTotalRecords=1, aaData=[row])).encode())

    cat = directory('summary', 1600001, '嘉实纳斯达克100基金产品资料概要', 'FA010080')
    directory('prospectus', 1600002, '嘉实纳斯达克100招募说明书更新', 'FA010030')
    doc = add('document', eid_product_summaries.document_url('1600001'), b'%PDF-summary')
    supplement = add('document', eid_product_summaries.document_url('1600002'), b'%PDF-prospectus')
    base = dict(code='016533', subscription=[], subscription_reason='EID_SUMMARY_PURCHASE_NOT_EXPLICIT')
    payload = dict(base, catalog_sha256s=[cat.body_id], publication_date='2026-11-01',
                   title='嘉实纳斯达克100基金产品资料概要', verified_on='2026-11-18')
    payload.update(subscription=[dict(lower='0', upper=None, kind='RATE', value='0')], subscription_reason=None,
        subscription_evidence=dict(source_url=supplement.request_url, body_sha256=supplement.body_id,
            publication_date='2026-11-01', title='嘉实纳斯达克100招募说明书更新', method='EXPLICIT_PROSPECTUS_ZERO_V1'))
    snapshot = SimpleNamespace(pk=1, code='016533', document=doc, payload=payload, observed_at=at)
    monkeypatch.setattr(eid_product_summaries, 'parse_summary', lambda *a, **kw: dict(base))
    monkeypatch.setattr(fund_announcements, 'extract_pdf', lambda body: 'summary')
    monkeypatch.setattr(fund_prospectus_pdf, 'extract_prospectus',
        lambda body: '016532 016533 本基金C类基金份额不收取申购费用。')
    return dict(market_fundproductsummaryevidence=evidence,
                market_fundproductsummarysnapshot={1: snapshot},
                market_fundproductsummaryresult={1: SimpleNamespace(snapshot_id=snapshot.pk,
                    status='SUCCEEDED', reason='EID_SUMMARY_PUBLISHED', attempt=attempt)}), bodies


def _prospectus_catalog(objects):
    return next(item for item in objects['market_fundproductsummaryevidence'].values()
                if item.kind == 'catalog' and 'FA010080' not in item.request_url)


def _replace_catalog(objects, bodies, original, body):
    evidence = objects['market_fundproductsummaryevidence']
    del evidence[original.body_id]
    digest = sha256(body).hexdigest()
    row = SimpleNamespace(**vars(original))
    row.body_id = digest
    evidence[digest] = row
    bodies[digest] = body
    return row


def test_legacy_not_disclosed_replays_from_complete_empty_catalog(supplemented_originals):
    objects, bodies = supplemented_originals
    payload = objects['market_fundproductsummarysnapshot'][1].payload
    del payload['subscription_evidence']
    payload.update(subscription=[], subscription_reason='EID_SUMMARY_PROSPECTUS_NOT_DISCLOSED')
    _replace_catalog(objects, bodies, _prospectus_catalog(objects), b'{"iTotalRecords":0,"aaData":[]}')
    validate_originals(objects, bodies.__getitem__)


@pytest.mark.parametrize('failure', ['missing', 'late', 'unrelated_attempt', 'incomplete', 'disclosed'])
def test_not_disclosed_requires_complete_matching_originals(supplemented_originals, failure):
    objects, bodies = supplemented_originals
    payload = objects['market_fundproductsummarysnapshot'][1].payload
    del payload['subscription_evidence']
    payload.update(subscription=[], subscription_reason='EID_SUMMARY_PROSPECTUS_NOT_DISCLOSED')
    original = _prospectus_catalog(objects)
    if failure == 'missing':
        del objects['market_fundproductsummaryevidence'][original.body_id]
    elif failure != 'disclosed':
        body = dict(iTotalRecords=1 if failure == 'incomplete' else 0, aaData=[])
        capture = _replace_catalog(objects, bodies, original, json.dumps(body).encode())
        if failure == 'late':
            capture.captured_at += timedelta(seconds=1)
        elif failure == 'unrelated_attempt':
            capture.attempt_id = 2
            capture.attempt = SimpleNamespace(pk=2, slot_at=None)
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)


def test_unreferenced_failed_catalog_is_retained_and_hash_checked(supplemented_originals):
    objects, bodies = supplemented_originals
    failed = b'<html>temporarily unavailable</html>'
    digest = sha256(failed).hexdigest()
    original = _prospectus_catalog(objects)
    evidence = objects['market_fundproductsummaryevidence']
    evidence[digest] = SimpleNamespace(**(vars(original) | {'body_id': digest, 'attempt_id': 2,
        'attempt': SimpleNamespace(pk=2, slot_at=None)}))
    bodies[digest] = failed
    validate_originals(objects, bodies.__getitem__)
    bodies[digest] += b' changed'
    with pytest.raises(RestoreInvalid) as error:
        validate_originals(objects, bodies.__getitem__)
    assert str(error.value.__cause__) == 'Original hash differs.'


def test_replay_includes_archived_explicit_zero_prospectus(supplemented_originals):
    objects, bodies = supplemented_originals
    validate_originals(objects, bodies.__getitem__)


def test_scheduled_replay_accepts_sibling_catalog_only_from_same_slot(supplemented_originals):
    objects, bodies = supplemented_originals
    result = objects['market_fundproductsummaryresult'][1]
    prospectus = _prospectus_catalog(objects)
    result.attempt.slot_at = result.attempt.claimed_at
    prospectus.attempt_id = 2
    prospectus.attempt = SimpleNamespace(pk=2, slot_at=result.attempt.slot_at)
    prospectus.captured_at = result.attempt.claimed_at
    validate_originals(objects, bodies.__getitem__)
    prospectus.captured_at += timedelta(seconds=1)
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)
    prospectus.captured_at = result.attempt.claimed_at
    prospectus.attempt.slot_at -= timedelta(hours=1)
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)


def test_scheduled_replay_can_reuse_an_earlier_verified_supplement(supplemented_originals):
    objects, bodies = supplemented_originals
    snapshots = objects['market_fundproductsummarysnapshot']
    first = snapshots[1]
    tomorrow = first.observed_at + timedelta(days=1)
    payload = dict(first.payload, verified_on=tomorrow.date().isoformat())
    snapshots[2] = SimpleNamespace(pk=2, code=first.code, document=first.document, payload=payload, observed_at=tomorrow)
    attempt = SimpleNamespace(pk=2, code=first.code, local_date=tomorrow.date(), slot_at=tomorrow, claimed_at=tomorrow)
    objects['market_fundproductsummaryresult'][2] = SimpleNamespace(snapshot_id=2, attempt=attempt,
        status='SUCCEEDED', reason='EID_SUMMARY_PUBLISHED')
    evidence = objects['market_fundproductsummaryevidence']
    catalog = evidence[payload['catalog_sha256s'][0]]
    request = ProductSummaryRequest('summary', '016532', tomorrow.date()-timedelta(days=366), tomorrow.date())
    evidence['next-summary-catalog'] = SimpleNamespace(kind='catalog', body_id=catalog.body_id,
        request_url=request.url, captured_at=tomorrow, attempt_id=attempt.pk, attempt=attempt)

    validate_originals(objects, bodies.__getitem__)
    attempt.slot_at = None
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)


def test_supplement_replay_requires_the_unique_newest_prospectus(supplemented_originals):
    objects, bodies = supplemented_originals
    original = _prospectus_catalog(objects)
    body = json.loads(bodies[original.body_id])
    body['iTotalRecords'] = 2
    body['aaData'].append(dict(body['aaData'][0], uploadInfoId=1600003, reportSendDate='2026-11-02'))
    _replace_catalog(objects, bodies, original, json.dumps(body).encode())
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)


@pytest.mark.parametrize('failure', ['missing_document', 'missing_catalog', 'wrong_title', 'changed_fee',
                                    'unsupported_method', 'future_capture', 'conditional_clause'])
def test_supplement_replay_rejects_unproven_or_modified_fee(supplemented_originals, monkeypatch, failure):
    objects, bodies = supplemented_originals
    payload = objects['market_fundproductsummarysnapshot'][1].payload
    supplement = payload['subscription_evidence']
    evidence = objects['market_fundproductsummaryevidence']
    if failure == 'missing_document':
        del evidence[supplement['body_sha256']]
    elif failure == 'missing_catalog':
        for key, item in list(evidence.items()):
            if item.kind == 'catalog' and 'FA010080' not in item.request_url: del evidence[key]
    elif failure == 'wrong_title': supplement['title'] = '其他基金招募说明书'
    elif failure == 'changed_fee': payload['subscription'][0]['value'] = '0.01'
    elif failure == 'unsupported_method': supplement['method'] = 'ASSUMED_ZERO'
    elif failure == 'future_capture':
        evidence[supplement['body_sha256']].captured_at = datetime(2026, 11, 19, tzinfo=timezone.utc)
    elif failure == 'conditional_clause':
        from pam.market import fund_prospectus_pdf
        monkeypatch.setattr(fund_prospectus_pdf, 'extract_prospectus',
            lambda body: '016532 016533 仅限养老金客户：C类基金份额不收取申购费用。')
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, bodies.__getitem__)
