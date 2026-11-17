"""Replay each archived EID directory using its original document category."""
from datetime import date
from hashlib import sha256
import json
from types import SimpleNamespace
from datetime import datetime, timezone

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
def test_prospectus_directory_replay_still_rejects_mismatched_original(changes):
    body, evidence = prospectus_original(**changes)
    objects = dict(market_fundproductsummaryevidence={1: evidence}, market_fundproductsummarysnapshot={})
    with pytest.raises(RestoreInvalid):
        validate_originals(objects, lambda identity: body)


@pytest.fixture
def supplemented_originals(monkeypatch):
    from pam.market import eid_product_summaries, fund_announcements, fund_prospectus_pdf
    at = datetime(2026, 11, 18, tzinfo=timezone.utc)
    bodies = {}
    evidence = {}

    def add(kind, url, body):
        identity = sha256(body).hexdigest(); bodies[identity] = body
        row = SimpleNamespace(kind=kind, request_url=url, body_id=identity, captured_at=at)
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
    base = dict(subscription=[], subscription_reason='EID_SUMMARY_PURCHASE_NOT_EXPLICIT')
    payload = dict(base, catalog_sha256s=[cat.body_id], publication_date='2026-11-01',
                   title='嘉实纳斯达克100基金产品资料概要', verified_on='2026-11-18')
    payload.update(subscription=[dict(lower='0', upper=None, kind='RATE', value='0')], subscription_reason=None,
        subscription_evidence=dict(source_url=supplement.request_url, body_sha256=supplement.body_id,
            publication_date='2026-11-01', title='嘉实纳斯达克100招募说明书更新', method='EXPLICIT_PROSPECTUS_ZERO_V1'))
    snapshot = SimpleNamespace(code='016533', document=doc, payload=payload, observed_at=at)
    monkeypatch.setattr(eid_product_summaries, 'parse_summary', lambda *a, **kw: dict(base))
    monkeypatch.setattr(fund_announcements, 'extract_pdf', lambda body: 'summary')
    monkeypatch.setattr(fund_prospectus_pdf, 'extract_prospectus',
        lambda body: '016532 016533 本基金C类基金份额不收取申购费用。')
    return dict(market_fundproductsummaryevidence=evidence,
                market_fundproductsummarysnapshot={1: snapshot}), bodies


def test_replay_includes_archived_explicit_zero_prospectus(supplemented_originals):
    objects, bodies = supplemented_originals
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
