"""Offline fee repair through archived catalogues and the production parsers."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import pytest

from pam.backup.product_summaries import validate_originals
from pam.jobs.models import SystemSetting
from pam.market import archive_replay as replay, fund_announcements
from pam.market.eid_product_transport import ProductSummaryRequest
from pam.market.fund_product_summary_store import archive_response
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_archive_replay import offline
from tests.integration import test_fund_product_summary_collection as summaries


@pytest.mark.parametrize('code', ['000307', '021838'])
def test_summary_uses_archived_catalogue_and_passes_backup_replay(env, monkeypatch, code):
    from tests.collector.test_fund_data_repair import PROSPECTUS_1654835
    from tests.unit.test_eid_product_summaries import GOLD_1650501

    scope = replay.summaries
    monkeypatch.setattr(scope, '_sealed', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY, version=1, value=scope.expected_manifest())
    slot = datetime(2026, 12, 26, 10, tzinfo=timezone.utc)
    monkeypatch.setattr(replay, 'utc_now', lambda: slot + timedelta(hours=1))
    day = slot.date()
    attempt = replay.SummaryAttempt.objects.create(code=code, local_date=day, claimed_at=slot, slot_at=slot)
    parent = '000307' if code == '000307' else '016532'
    store = env['store']

    def retain(kind, number, report, title, published, pdf):
        row = dict(fundCode=parent, tableName='PDF', reportCode=report, uploadInfoId=number,
                   reportName=title, reportSendDate=published)
        catalogue = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
        for request, body, mime in [
            (ProductSummaryRequest(kind, parent, day-timedelta(days=366), day), catalogue, 'application/json'),
            (ProductSummaryRequest('document', parent, offset=number), pdf, 'application/pdf'),
        ]:
            response = replay.PublicResponse(body, {'content-type': mime}, request.url, slot + timedelta(seconds=1))
            archive_response(attempt, request, response, store=store, write_guard=lambda: None)

    reason = 'EID_SUMMARY_VALIDATION_FAILED'
    if code == '000307':
        retain('summary', 1650501, 'FA010080', '易方达黄金ETF联接A基金产品资料概要更新', '2026-12-22', summaries.PDF)
        text = GOLD_1650501
    else:
        reason = 'EID_SUMMARY_SUBSCRIPTION_CLAUSE_UNSUPPORTED'
        retain('summary', 9001, 'FA010080', '嘉实纳斯达克100基金产品资料概要更新', '2026-12-26', summaries.PDF)
        text = ('基金产品资料概要更新\n送出日期2026年12月26日\n基金代码016532 下属基金代码021838\n'
                '交易币种人民币\n二、投资\n基金运作综合费率（年化）0.66%')
        retain('prospectus', 1654835, 'FA010030', '嘉实纳斯达克100更新招募说明书', '2026-12-26', b'%PDF-1654835')
        monkeypatch.setattr('pam.market.fund_prospectus_pdf.extract_prospectus',
                            {b'%PDF-1654835': PROSPECTUS_1654835}.__getitem__)
    replay.SummaryResult.objects.create(attempt=attempt, status='FAILED', completed_at=slot+timedelta(seconds=2),
                                        reason=reason)
    monkeypatch.setattr('pam.market.eid_product_collection.extract_pdf', lambda body: text)
    monkeypatch.setattr(fund_announcements, 'extract_pdf', lambda body: text)
    for expected in (1, 0):
        assert replay.replay_archived_parses(store=store, guard=lambda: None)['summaries'] == dict(published=expected, failed=0)
    assert replay.SummaryResult.objects.get(status='FAILED', attempt=attempt).reason == reason
    assert replay.SummaryResult.objects.get(status='SUCCEEDED').attempt.slot_at is None
    payload = replay.Snapshot.objects.get().payload
    assert payload['verified_on'] == day.isoformat()
    if code == '000307':
        assert payload['subscription'][-1] == dict(lower='5000000', upper=None, kind='FIXED', value='1000')
        assert 'subscription_evidence' not in payload
    else:
        assert payload['subscription'] == [dict(lower='0', upper=None, kind='RATE', value='0')]
        assert payload['subscription_evidence']['body_sha256'] == sha256(b'%PDF-1654835').hexdigest()
    validate_originals({model._meta.db_table: model.objects.in_bulk() for model in (
        replay.SummaryEvidence, replay.Snapshot, replay.SummaryResult)}, store.read)
