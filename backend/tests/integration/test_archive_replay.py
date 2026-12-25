from contextlib import nullcontext
from datetime import timedelta
from io import StringIO
import json
import socket
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from django.core.management import call_command

from pam.jobs.models import SystemSetting
from pam.market import archive_replay as replay, fund_return_collection as collector
from pam.market.fund_return_models import FundReturnAttempt, FundReturnInput, FundReturnResult, FundReturnComparison
from pam.market.fund_return_store import archive_evidence
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_fund_return_collection import SUNDAY
from tests.integration import test_fund_product_summary_collection as summaries


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('network attempted during archive replay')

    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(httpx.Client, 'send', forbidden)
    monkeypatch.setattr(collector, 'public_fetch', forbidden)
    monkeypatch.setattr('pam.market.eid_transport.EIDHTTP.get', forbidden)
    monkeypatch.setattr(replay, 'utc_now', lambda: SUNDAY + timedelta(days=2))


def enable_returns(monkeypatch):
    scope = collector.scope
    monkeypatch.setattr(scope, '_value', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.KEY, version=1, value=scope.expected_manifest())
    monkeypatch.setattr(collector, 'utc_now', lambda: SUNDAY)


def fx_body(day):
    return f'<table><tr><th>Date</th><th>USD</th></tr><tr><td>{day}</td><td>712</td></tr></table>'.encode()


def test_real_hosts_and_successful_safe_receipts(env, monkeypatch):
    enable_returns(monkeypatch)
    monkeypatch.setattr(collector, 'report_check_due', lambda *a, **kw: True)
    monkeypatch.setattr(collector, 'extract_report_pdf', lambda body: 'invalid')

    def wire(url, guard):
        guard()
        parts = urlsplit(url)
        body = fx_body(parse_qs(parts.query)['endDate'][0]) if parts.hostname == 'www.safe.gov.cn' else b'bad'
        return SimpleNamespace(url=url, body=body, fetched_at=SUNDAY)

    collector.run_fund_return_collection(at=SUNDAY, slot_at=SUNDAY, store=env['store'],
        guard=lambda: None, write_guard=lambda: None, fetch=wire)
    rows = FundReturnResult.objects.filter(attempt__request_key__contains='/parse/')
    hosts = set()
    for row in rows:
        host = urlsplit(row.evidence.request_url).hostname
        hosts.add(host)
        assert row.attempt.request_key.startswith(host + '/parse/')
        if host == 'www.safe.gov.cn':
            assert row.status == 'SUCCEEDED' and row.reason == 'FUND_RETURN_PARSE_ACCEPTED'
    assert hosts == {'www.safe.gov.cn', 'eid.csrc.gov.cn', 'workplace.vanguard.com', 'personal1.vanguard.com',
                     'www.invesco.com', 'dng-api.invesco.com'}


def receipt(key, evidence=None, status='FAILED'):
    attempt = FundReturnAttempt.objects.create(request_key=key, claimed_at=SUNDAY, slot_at=SUNDAY)
    return FundReturnResult.objects.create(attempt=attempt, status=status, completed_at=SUNDAY,
        evidence=evidence, reason='FUND_RETURN_VALIDATION_FAILED' if status == 'FAILED' else 'FUND_RETURN_RAW_CAPTURED')


@pytest.mark.parametrize('host, identity, groups', [
    ('eid.csrc.gov.cn', 'VOO', {'SP500'}),
    ('workplace.vanguard.com', 'VOO', {'SP500'}),
    ('www.invesco.com', 'QQQM', {'NASDAQ100'}),
    ('dng-api.invesco.com', 'QQQM', {'NASDAQ100'}),
    ('eid.csrc.gov.cn', '2026-09-30', {'NASDAQ100', 'SP500'}),
    ('www.safe.gov.cn', '2026-09-30', {'NASDAQ100', 'SP500'}),
])
def test_monitor_scopes_legacy_and_current_parse_keys(env, host, identity, groups):
    from pam.api.fund_collection_monitor import _return_state

    receipt(f'{host}/parse/{identity}/2026Q3')
    run = SimpleNamespace(scheduled_slot=SUNDAY, started_at=SUNDAY, finished_at=SUNDAY, status='SUCCEEDED')
    assert {group for group in collector.INDEX_TICKERS
            if _return_state(group, run, collector.share_scope(group), SUNDAY).get('status') == 'FAILED'} == groups


def test_command_recovers_once_without_rewriting_failure_or_body(env, monkeypatch):
    from pam.jobs.management.commands import replay_archived_parses as command

    enable_returns(monkeypatch)
    store = env['store']
    day = '2026-09-30'
    evidence = archive_evidence(body=fx_body(day), url=collector.fx_url(day), captured_at=SUNDAY,
                                store=store, write_guard=lambda: None)
    failure = receipt('eid.csrc.gov.cn/parse/' + day + '/2026Q3', evidence)
    receipt('www.safe.gov.cn/parse/2026-06-30/2026Q3', evidence)
    profile = SimpleNamespace(data_root=store.root.parent, operations_root=None, policy_context=nullcontext)
    monkeypatch.setattr(command, 'require_collection', lambda at: profile)
    monkeypatch.setattr(command, 'BodyStore', lambda path: SimpleNamespace(read=store.read, require_private_root=lambda: None))
    for expected in (1, 0):
        output = StringIO()
        call_command('replay_archived_parses', stdout=output)
        assert json.loads(output.getvalue())['returns'] == dict(published=expected, failed=1)
    failure.refresh_from_db()
    assert failure.status == 'FAILED' and FundReturnAttempt.objects.count() == 2
    assert FundReturnInput.objects.get().payload == dict(date=day, cny_per_usd='7.12')
    assert FundReturnComparison.objects.count() == 2
    assert store.read(evidence.body_id) == fx_body(day)


@pytest.mark.parametrize('stale', [False, True])
def test_replay_repairs_interrupted_comparison_publish(env, monkeypatch, stale):
    enable_returns(monkeypatch)
    store = env['store']
    day = '2026-09-30'
    evidence = archive_evidence(body=fx_body(day), url=collector.fx_url(day), captured_at=SUNDAY,
                                store=store, write_guard=lambda: None)
    receipt(f'www.safe.gov.cn/parse/{day}/2026Q3', evidence)
    if stale:
        replay.publish_comparison('SP500', '2026Q3', at=SUNDAY)

    def crash(*args, **kwargs):
        raise RuntimeError('interrupted after accept')

    with monkeypatch.context() as patch:
        patch.setattr(replay, 'publish_comparison', crash)
        with pytest.raises(RuntimeError, match='interrupted'):
            replay.replay_archived_parses(store=store, guard=lambda: None)
    accepted = FundReturnInput.objects.get()
    assert FundReturnComparison.objects.count() == int(stale)
    for _ in range(2):
        result = replay.replay_archived_parses(store=store, guard=lambda: None)
        assert result['returns'] == dict(published=0, failed=0)
        assert FundReturnInput.objects.get().pk == accepted.pk
        current = FundReturnComparison.objects.filter(observed_at__gte=accepted.observed_at)
        assert {row.index for row in current} == {'NASDAQ100', 'SP500'}
        assert all(row.payload['inputs'][0]['id'] == str(accepted.pk) for row in current)
        assert FundReturnComparison.objects.count() == 2 + int(stale)


def test_summary_uses_archived_catalogue_and_passes_backup_replay(env, monkeypatch):
    from pam.backup.product_summaries import validate_originals
    from pam.market import eid_product_summaries, fund_announcements
    from pam.market.fund_product_summary_store import archive_response
    from pam.market.eid_product_transport import ProductSummaryRequest

    code = summaries.CODE
    scope = replay.summaries
    monkeypatch.setattr(scope, '_sealed', None)
    scope.install_scope(scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY, version=1, value=scope.expected_manifest())
    day = SUNDAY.date()
    slot = SUNDAY.replace(hour=10)
    attempt = replay.SummaryAttempt.objects.create(code=code, local_date=day, claimed_at=slot, slot_at=slot)
    parent = collector.catalog_data()['shares'][code]['parent_code']
    row = dict(fundCode=parent, tableName='PDF', reportCode='FA010080', uploadInfoId=9001,
               reportName='基金产品资料概要', reportSendDate='2026-11-01')
    catalogue = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode()
    store = env['store']
    for request, body, mime in [
        (ProductSummaryRequest('summary', parent, day-timedelta(days=366), day), catalogue, 'application/json'),
        (ProductSummaryRequest('document', parent, offset=9001), summaries.PDF, 'application/pdf'),
    ]:
        response = replay.PublicResponse(body, {'content-type': mime}, request.url, slot + timedelta(seconds=1))
        archive_response(attempt, request, response, store=store, write_guard=lambda: None)
    replay.SummaryResult.objects.create(attempt=attempt, status='FAILED', completed_at=slot+timedelta(seconds=2),
                                        reason='EID_SUMMARY_VALIDATION_FAILED')
    monkeypatch.setattr('pam.market.eid_product_collection.catalog_summary_identities', lambda *a, **kw: {(code, 'CNY')})
    monkeypatch.setattr('pam.market.eid_product_collection.extract_pdf', lambda body: 'fixture')
    monkeypatch.setattr(fund_announcements, 'extract_pdf', lambda body: 'fixture')

    def parse(*args, **kwargs):
        value = summaries.summary(day.isoformat())
        for key in ('verified_on', 'captured_at', 'parser_revision'):
            value.pop(key)
        return value

    monkeypatch.setattr('pam.market.eid_product_collection.parse_summary', parse)
    monkeypatch.setattr(eid_product_summaries, 'parse_summary', parse)
    for expected in (1, 0):
        assert replay.replay_archived_parses(store=store, guard=lambda: None)['summaries']['published'] == expected
    assert replay.SummaryResult.objects.filter(status='FAILED').count() == 1
    assert replay.Snapshot.objects.get().payload['verified_on'] == day.isoformat()
    validate_originals({model._meta.db_table: model.objects.in_bulk() for model in (
        replay.SummaryEvidence, replay.Snapshot, replay.SummaryResult)}, store.read)


def test_domestic_and_benchmark_originals_restore_missing_inputs(env, monkeypatch):
    from tests.unit.test_fund_return_parsers import table

    enable_returns(monkeypatch)

    def archive(url, body):
        return archive_evidence(body=body, url=url, captured_at=SUNDAY, store=env['store'], write_guard=lambda: None)

    parent = '017641'
    detail = 'http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=' + collector.catalog_data()['parents'][parent]['fund_id']
    url = 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1606923'
    catalogue = archive(detail, f'<tr><td><a href="{url}">2026第三季度报告</a></td><td>2026-10-27</td></tr>'.encode())
    receipt('eid.csrc.gov.cn/fund_detail.do/fixture', catalogue, 'SUCCEEDED')
    text = ('017641 019305 摩根标普500指数2026年第3季度报告 3.2.1基金份额净值增长率'
            + table('摩根标普500指数人民币A', '过去三个月1.08%0.77%1.12%0.78%-0.04%-0.01%')
            + table('摩根标普500指数人民币C', '过去三个月1.01%0.77%1.12%0.78%-0.11%-0.01%')
            + '3.2.2自基金合同生效以来')
    receipt('eid.csrc.gov.cn/parse/017641/2026Q3', archive(url, text.encode()))
    fact = b'VOO As of September 30, 2026 Quarter Year to date 1 year Net asset value (NAV) return 3 2.30% 12.72% 15.70% Market price return 4 2.31 12.74 15.78'
    receipt('eid.csrc.gov.cn/parse/VOO/2026Q3', archive(collector.benchmark_url('VOO', '2026Q3'), fact))
    monkeypatch.setattr(collector, 'extract_report_pdf', bytes.decode)
    for count in (3, 0):
        result = replay.replay_archived_parses(store=env['store'], guard=lambda: None)
        assert result['returns'] == dict(published=count, failed=0)
    assert set(FundReturnInput.objects.values_list('identity', flat=True)) == {'017641', '019305', 'VOO'}


def test_both_fee_repairs_reuse_existing_originals(env, monkeypatch):
    from tests.integration import test_dividend_fee_collection as d, test_gold_data as g
    from pam.market import dividend_data_store, gold_store

    for scope in (replay.dividend.dividend_fee_scope, replay.gold.gold_scope):
        monkeypatch.setattr(scope, 'enabled', lambda: True)
        monkeypatch.setattr(scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(replay.dividend, 'utc_now', replay.utc_now)
    source = next(item for item in json.loads((d.FIXTURES / 'provenance.json').read_text('utf-8'))['records']
                  if item['code'] == '020456')
    text = (d.FIXTURES / '020456.txt').read_text('utf-8')
    original = archive_evidence(body=text.encode(), url=source['document_url'], captured_at=d.SLOT,
                                store=env['store'], write_guard=lambda: None)
    payload = replay.dividend.parse_fee('020456', text, row=source['row'], body_sha256=original.body_id, legacy=True)
    dividend_data_store.publish_revision('FEE', '020456', payload, original, observed_at=d.SLOT)
    text = (g.FIXTURES / '1498190.txt').read_text('utf-8')
    original = g.evidence(env, body=text.encode(), instance=1498190)
    entry = dict(fundCode='320013', uploadInfoId=1498190, reportSendDate='2026-05-29',
                 reportName='诺安全球黄金基金产品资料概要更新')
    payload = replay.gold.parse_fee('320013', text, row=entry, body_sha256=original.body_id, legacy_combined_rate=True)
    gold_store.publish_revision('FEE', '320013', payload, original, observed_at=g.SLOT)
    monkeypatch.setattr(replay.dividend, 'extract_pdf', bytes.decode)
    monkeypatch.setattr('pam.market.fund_announcements.extract_pdf', bytes.decode)
    for expected in (1, 0):
        result = replay.replay_archived_parses(store=env['store'], guard=lambda: None)
        assert result['dividend']['published'] == result['gold']['published'] == expected
    assert not FundReturnAttempt.objects.exists()


def test_monitor_offline_upgrade_preserves_originals(env, monkeypatch):
    from pam.jobs.management.commands import replay_archived_parses as command
    from pam.market import purchase_monitor_store as notices
    from pam.market.models import FundDisclosure, RawMarketEvidence
    from pam.market.purchase_monitor_collection import CHECK_PREFIX, _pending_entry
    from pam.market.purchase_notices.contracts import NOTICE_V10, NOTICE_V11
    from tests.integration.test_purchase_monitor_backup import NOW, originals
    from tests.market.test_purchase_monitor_v11 import START, TITLE

    parent = '016452'
    text = TITLE + START + '调整后本基金A类、C类基金份额限额1万元,I类基金份额限额2万元。以上均不含本数。'
    body, row, raw, ev, cat = originals(env, parent=parent, title=TITLE, content=text, published='2026-01-05')
    payload = notices._build_payload(parent, body, row, evidence=ev, catalog_evidence=cat, parser_version=NOTICE_V10)
    assert payload['disposition'] == 'PENDING'
    old = notices._publish(notices.KIND, parent, payload, evidence=ev, catalog_evidence=cat, owners=env['owners'])
    pending = _pending_entry(cat, row, NOW.date(), payload['reason'], ev, parser_version=NOTICE_V10)
    check = dict(status='CHECKED_WITH_PENDING_DOCUMENTS', reviewed_on=str(NOW.date()), parser_version=NOTICE_V10,
                 pending_documents={'123456': pending}, pending_from=row['reportSendDate'], baseline_days=730)
    setting = SystemSetting.objects.create(key=CHECK_PREFIX + parent, value=check)
    healthy = SystemSetting.objects.create(key=CHECK_PREFIX + '160719', value=dict(
        status='CHECKED', parser_version=NOTICE_V10, pending_documents={}, baseline_days=730))
    store = env['store']
    profile = SimpleNamespace(data_root=store.root.parent, operations_root=None, policy_context=nullcontext)
    monkeypatch.setattr(command, 'require_collection', lambda at: profile)
    monkeypatch.setattr(command, 'BodyStore', lambda path: store)
    monkeypatch.setattr(store, 'require_private_root', lambda: None)
    monkeypatch.setattr(command, 'replay_archived_parses', lambda **kwargs: {})
    monkeypatch.setattr(replay, 'utc_now', lambda: NOW + timedelta(days=1))
    before = RawMarketEvidence.objects.count()
    for expected in (1, 0):
        output = StringIO()
        call_command('replay_archived_parses', '--include-purchase-monitor', stdout=output)
        totals = json.loads(output.getvalue())['purchase_monitor']
        assert totals['updated'] == expected and totals['failed'] == 0
    healthy.refresh_from_db()
    assert healthy.version == 1 and healthy.value['parser_version'] == NOTICE_V10
    setting.refresh_from_db()
    assert setting.value['parser_version'] == NOTICE_V11 and setting.value['status'] == 'CHECKED'
    assert setting.value['pending_documents'] == {} and setting.version == 2
    assert setting.value['reviewed_on'] == check['reviewed_on']
    assert RawMarketEvidence.objects.count() == before + 1
    fresh = FundDisclosure.objects.exclude(pk=old.pk).get(parent_code=parent)
    assert fresh.evidence_id != old.evidence_id and fresh.evidence.body_id == ev.body_id
    assert fresh.payload['disposition'] == 'PARSED'
    for record in (old, fresh):
        notices.validate_original(record, body, raw)


@pytest.mark.parametrize('fields', [{}, {'fundCode': ''}])
def test_monitor_unrelated_manager_and_unavailable_documents(env, fields):
    from pam.market import purchase_monitor_store as notices
    from pam.market.evidence import archive
    from pam.market.models import RawMarketEvidence
    from pam.market.purchase_monitor_collection import CHECK_PREFIX, _pending_entry
    from pam.market.purchase_notices.contracts import NOTICE_V10, NOTICE_V11
    from pam.market.registry import register_source
    from tests.integration.test_purchase_monitor_backup import NOW, originals

    parent = '017641'
    _, _, _, ev, _ = originals(env, parent=parent)
    row = dict(fields, organName='摩根', uploadInfoId=123456, reportName='关于旗下部分基金暂停申购业务的公告',
               reportSendDate='2026-11-18', tableName='PDF')
    raw = json.dumps(dict(aaData=[row], iTotalRecords=1, iTotalDisplayRecords=1)).encode()
    spec = notices.monitor_spec('CATALOG', parent)
    cat = archive(register_source(spec), env['store'], raw, fetched_at=NOW, mime_type='application/json',
                  request_path=spec.paths[0], parser_version=notices.RAW_PARSER)
    item = _pending_entry(cat, row, NOW.date(), 'NOTICE_PARSE_FAILED', ev, parser_version=NOTICE_V10)
    missing = dict(item, document=None, published='2026-11-19')
    setting = SystemSetting.objects.create(key=CHECK_PREFIX + parent, value=dict(
        status='CHECKED_WITH_PENDING_DOCUMENTS', parser_version=NOTICE_V10,
        pending_documents={'123456': item, '123457': missing}))
    before = RawMarketEvidence.objects.count()
    totals = replay.replay_purchase_monitor_pending(store=env['store'], guard=lambda: None)
    assert totals == dict(updated=1, resolved=1, pending=1, failed=1)
    setting.refresh_from_db()
    assert setting.value['pending_documents'] == {'123457': missing}
    assert setting.value['status'] == 'CHECKED_WITH_PENDING_DOCUMENTS'
    assert setting.value['parser_version'] == NOTICE_V10
    assert setting.value['pending_from'] == missing['published']
    assert RawMarketEvidence.objects.count() == before


def test_still_pending_replay_preserves_check_and_retry_evidence(env, monkeypatch):
    from pam.market.models import RawMarketEvidence
    from pam.market.purchase_monitor_collection import CHECK_PREFIX, _pending_entry
    from pam.market.purchase_notices.contracts import NOTICE_V10
    from tests.integration.test_purchase_monitor_backup import NOW, originals

    _, row, _, ev, cat = originals(env, content='基金主代码160719。待确认申购规则。')
    item = _pending_entry(cat, row, NOW.date(), 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE', ev, parser_version=NOTICE_V10)
    check = dict(status='CHECKED_WITH_PENDING_DOCUMENTS', parser_version=NOTICE_V10,
                 pending_documents={'123456': item}, pending_from=item['published'])
    setting = SystemSetting.objects.create(key=CHECK_PREFIX + '160719', value=check)
    monkeypatch.setattr(replay, 'utc_now', lambda: NOW + timedelta(days=1))
    before = RawMarketEvidence.objects.count()
    for _ in range(2):
        totals = replay.replay_purchase_monitor_pending(store=env['store'], guard=lambda: None)
        assert totals == dict(updated=0, resolved=0, pending=1, failed=0)
        setting.refresh_from_db()
        assert setting.version == 1 and setting.value == check
        assert RawMarketEvidence.objects.count() == before + 1
