from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_gold_funds import report_text, FIXTURES

SLOT = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)


def evidence(env, body=b'original report', instance=1554168):
    from pam.market.fund_return_store import archive_evidence
    return archive_evidence(body=body, url=f'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid={instance}',
                            captured_at=SLOT, store=env['store'], write_guard=lambda: None)


def test_empty_pool_is_read_only_and_research_values_are_never_runtime_data(env):
    from pam.market.gold_store import pool
    from pam.market.gold_data_models import GoldFundDataRevision
    result = pool('quarter', at=SLOT)
    assert result['periods'] == {'quarter': None, 'annual': None}
    assert len(result['rows']) == 43
    assert all(r['nav'] is None and r['fees'] is None for r in result['rows'])
    assert GoldFundDataRevision.objects.count() == 0
    with pytest.raises(ValueError):
        pool('2026Q3', at=SLOT)


def test_new_quarter_one_qualified_row_switches_entire_pool_without_old_fallback(env):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import publish_revision, pool
    ev = evidence(env)
    old = parse_report('161116', '2026Q3', report_text(), publication_date='2026-10-25')
    for payload in old:
        publish_revision('RETURN', payload['share_code'] + ':2026Q3', payload, ev, observed_at=SLOT)
    new = dict(old[0], period='2026Q4', publication_date='2027-01-20')
    at = datetime(2027, 1, 21, tzinfo=timezone.utc)
    publish_revision('RETURN', new['share_code'] + ':2026Q4', new, ev, observed_at=at)
    value = pool('quarter', at=at)
    assert value['periods']['quarter']['period'] == '2026Q4'
    missing = next(r for r in value['rows'] if r['code'] == '161116')
    assert missing['comparison']['nav_return_pct'] is None
    assert value['periods']['annual'] is None


def test_independent_report_and_common_columns_and_immutable_dedup(env):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import publish_revision, pool
    from pam.market.gold_data_models import GoldFundDataRevision
    ev = evidence(env)
    payload = parse_report('161116', '2026Q3', report_text(), publication_date='2026-10-25')[0]
    row = publish_revision('RETURN', payload['share_code'] + ':2026Q3', payload, ev, observed_at=SLOT)
    assert publish_revision('RETURN', row.key, payload, ev, observed_at=SLOT).pk == row.pk
    actual = next(r for r in pool('quarter', at=SLOT)['rows'] if r['code'] == payload['share_code'])
    assert actual['comparison']['report']['status'] == 'AVAILABLE'
    assert actual['comparison']['common']['status'] == 'PENDING'
    assert actual['comparison']['report']['deviation_pp'] == payload['deviation_pp']
    with pytest.raises(Exception):
        GoldFundDataRevision.objects.filter(pk=row.pk).update(payload={})


def test_failed_parse_retains_evidence_and_duplicate_slot_does_not_refetch(env, monkeypatch):
    from pam.market import gold_collectors, gold_scope
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnResult
    monkeypatch.setattr(gold_scope, '_value', gold_scope.expected_manifest())
    monkeypatch.setattr(gold_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(gold_scope, 'slot_parents', lambda slot: ('000216',))
    monkeypatch.setattr(gold_collectors, 'utc_now', lambda: SLOT)
    class Reader:
        def get(self, request, *, guard):
            guard()
            return PublicResponse(b'<html>malformed official response</html>', {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), SLOT)
    result = gold_collectors.run_nav(slot=SLOT, store=env['store'], owners=env['owners'],
                                     guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert result['failed'] == 1
    terminal = FundReturnResult.objects.get(attempt__request_key__startswith='gold-nav/')
    assert terminal.status == 'FAILED' and terminal.evidence_id is not None
    assert env['store'].read(terminal.evidence.body_id).startswith(b'<html>')
    again = gold_collectors.run_nav(slot=SLOT, store=env['store'], owners=env['owners'],
                                   guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert again['attempted'] == 0


def setup_collection(monkeypatch, parent):
    from pam.market import gold_collectors, gold_scope
    monkeypatch.setattr(gold_scope, '_value', gold_scope.expected_manifest())
    monkeypatch.setattr(gold_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(gold_scope, 'slot_parents', lambda slot: (parent,))
    monkeypatch.setattr(gold_collectors, 'utc_now', lambda: SLOT)


@pytest.mark.parametrize('selected_codes, wanted', [(None, True), ({'000307'}, False), ({'002963'}, True)])
def test_nav_success_reuses_original_000307_source_and_scopes_other_shares(env, monkeypatch, selected_codes, wanted):
    from pam.core.transactions import require_short_write_transaction, run_short_write
    from pam.market.gold_collectors import run_nav
    from pam.market.gold_store import pool
    from pam.market.models import MarketSource
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch, '000307')
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import identity_from_report, publish_revision
    text = (FIXTURES / '1609005.txt').read_text(encoding='utf-8')
    report = evidence(env, text.encode(), instance=1609005)
    for payload in parse_report('000307', '2026Q3', text, publication_date='2026-10-27'):
        identity = identity_from_report(payload, text)
        assert identity is not None
        publish_revision('PROFILE', 'share:' + payload['share_code'], identity, report, observed_at=SLOT)
    body = (FIXTURES / '000307.html').read_bytes()
    if selected_codes == {'002963'}:
        assert b'>2.8456<' in body
        body = body.replace(b'>2.8456<', b'>bad NAV<', 1)
    class Reader:
        def get(self, request, *, guard):
            guard()
            return PublicResponse(body, {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), SLOT)
    result = run_nav(slot=SLOT, store=env['store'], owners=env['owners'],
                     guard=lambda: run_short_write(lambda: None),
                     write_guard=require_short_write_transaction, transport=Reader(), selected_codes=selected_codes)
    assert result['failed'] == 0 and result['accepted'] == int(wanted)
    assert not MarketSource.objects.filter(identifier='official-gold-nav-000307').exists()
    actual = next(r for r in pool('quarter', at=SLOT)['rows'] if r['code'] == '002963')
    assert (actual['nav'] is not None) == wanted
    assert actual['profile_status'] == ('ACCEPTED' if wanted else 'MISSING')


def test_report_collector_actual_pdf_and_common_benchmark_failure_are_independent(env, monkeypatch):
    from pam.core.transactions import require_short_write_transaction, run_short_write
    from pam.market.gold_collectors import run_returns
    from pam.market.gold_store import pool
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnResult
    import httpx
    setup_collection(monkeypatch, '161116')
    def fail(url, guard):
        raise httpx.HTTPStatusError('403', request=httpx.Request('GET', url), response=httpx.Response(403))
    monkeypatch.setattr('pam.market.fund_return_collection.public_fetch', fail)
    class Reader:
        def get(self, request, *, guard):
            guard()
            body = ((FIXTURES / '161116.html').read_bytes() if request.kind == 'report'
                    else (FIXTURES / '1609164.pdf').read_bytes())
            return PublicResponse(body, {'content-type': 'text/html' if request.kind == 'report' else 'application/pdf'},
                                  request.url.replace('https:', 'http:'), SLOT)
    result = run_returns(slot=SLOT, store=env['store'], guard=lambda: run_short_write(lambda: None),
                         write_guard=require_short_write_transaction, transport=Reader())
    assert result['published'] >= 2
    row = next(r for r in pool('quarter', at=SLOT)['rows'] if r['code'] == '161116')
    assert row['comparison']['report']['deviation_pp'] == '-0.43'
    assert row['comparison']['common']['status'] == 'PENDING'
    failure = FundReturnResult.objects.get(attempt__request_key__startswith='gold-benchmark/')
    assert failure.status == 'FAILED' and failure.retry_at == SLOT + timedelta(hours=1)
    assert FundReturnResult.objects.filter(attempt__request_key__startswith='gold-report/', status='FAILED', evidence__isnull=False).count() >= 1


def test_fee_collector_real_pdf_month_success_and_same_day_failure_cap(env, monkeypatch):
    from pam.core.transactions import require_short_write_transaction, run_short_write
    from pam.market.gold_collectors import run_fees
    from pam.market.gold_store import pool
    from pam.market.http import PublicResponse
    import json
    setup_collection(monkeypatch, '161116')
    SLOT = datetime(2026, 10, 7, 12, tzinfo=timezone.utc)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: SLOT)
    entries = [dict(fundCode='161116', uploadInfoId=n, reportSendDate='2026-08-21',
                    reportName='易方达黄金主题产品资料概要', reportCode='FA010080', tableName='PDF') for n in (1554168, 1554162)]
    class Reader:
        def get(self, request, *, guard):
            guard()
            body = json.dumps(dict(iTotalRecords=2, aaData=entries)).encode() if request.kind == 'summary' else (FIXTURES / f'{request.offset}.pdf').read_bytes()
            return PublicResponse(body, {'content-type': 'application/json' if request.kind == 'summary' else 'application/pdf'},
                                  request.url.replace('https:', 'http:'), SLOT)
    result = run_fees(slot=SLOT, store=env['store'], guard=lambda: run_short_write(lambda: None),
                      write_guard=require_short_write_transaction, transport=Reader())
    assert result['failed'] == 0 and result['published'] == 2
    row = next(r for r in pool('annual', at=SLOT)['rows'] if r['code'] == '161116')
    assert row['fees']['comprehensive_rate'] == '1.24'
    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: later)
    assert run_fees(slot=later, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())['attempted'] == 0
    # A later month verifies the immutable originals without parsing unchanged PDFs.
    later = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: later)
    monkeypatch.setattr('pam.market.fund_announcements.extract_pdf', lambda body: (_ for _ in ()).throw(ValueError('unchanged PDF should not be reparsed')))
    class LaterReader(Reader):
        def get(self, request, *, guard):
            response = super().get(request, guard=guard)
            return PublicResponse(response.body, response.headers, response.url, later)
    result = run_fees(slot=later, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=LaterReader())
    assert result['failed'] == 0 and result['cached'] == 2 and result['published'] == 0


def test_advisory_only_pdf_does_not_block_an_older_gold_share(env, monkeypatch):
    import json
    from pam.market import fund_announcements, gold_collectors
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.http import PublicResponse
    from tests.unit.test_advisory_fee_documents import document

    setup_collection(monkeypatch, '161116')
    rows = [dict(fundCode='161116', uploadInfoId=instance, reportSendDate=published,
                 reportName='易方达黄金主题基金产品资料概要', reportCode='FA010080', tableName='PDF')
            for instance, published in ((1554169, '2026-11-07'), (1554168, '2026-08-21'), (1554162, '2026-08-21'))]
    advisory = document('161116', '份额简称 易方达黄金主题T 份额代码 031629', date_line='送出日期：2026年11月7日')
    extract = fund_announcements.extract_pdf
    monkeypatch.setattr(fund_announcements, 'extract_pdf', lambda body: advisory if body == b'%PDF-advisory' else extract(body))

    class Reader:
        def get(self, request, *, guard):
            guard()
            if request.kind == 'summary':
                body = json.dumps(dict(iTotalRecords=len(rows), aaData=rows)).encode()
            elif request.offset == 1554169:
                body = b'%PDF-advisory'
            else:
                body = (FIXTURES / f'{request.offset}.pdf').read_bytes()
            return PublicResponse(body, {}, request.url.replace('https:', 'http:'), SLOT)

    result = gold_collectors.run_fees(slot=SLOT, store=env['store'], guard=lambda: None,
                                      write_guard=lambda: None, transport=Reader())

    assert result['failed'] == 0 and result['published'] == 2
    receipt = FundReturnResult.objects.get(reason='FUND_RETURN_GOLD_FEE_ADVISORY_SHARE_OUT_OF_SCOPE')
    assert receipt.status == 'UNCHANGED'
    assert not GoldFundDataRevision.objects.filter(evidence=receipt.evidence).exists()


@pytest.mark.parametrize('advisory', [False, True])
def test_combined_gold_fee_reparses_archived_original_without_new_source_attempt(env, monkeypatch, advisory):
    from pam.market.gold_catalog import COMBINED_FEE_VERSION, COMBINED_FEE_V2
    from pam.market.gold_collectors import parse_fee, run_fees
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.gold_store import fee_check_timestamp, latest_revision, pool, publish_revision, replay_revision
    from pam.market.fund_return_models import FundReturnAttempt

    setup_collection(monkeypatch, '320013')
    text = (FIXTURES / '1498190.txt').read_text(encoding='utf-8')
    if advisory:
        text = text.replace('注：①本基金管理费率', '诺安全球黄金（QDII-FOF）T：基金运作综合费率（年化）1.10%\n注：①本基金管理费率')
    ev = evidence(env, body=text.encode(), instance=1498190)
    entry = dict(fundCode='320013', uploadInfoId=1498190, reportSendDate='2026-05-29',
                 reportName='诺安全球黄金基金产品资料概要更新')
    previous = []
    for code in ('320013', '027784'):
        payload = parse_fee(code, text, row=entry, body_sha256=ev.body_id, legacy_combined_rate=not advisory,
                            parser_version=COMBINED_FEE_VERSION if advisory else None)
        assert payload['reason'] == ('EID_COMPREHENSIVE_VALUE_AMBIGUOUS' if advisory else 'EID_COMPREHENSIVE_NOT_DISCLOSED')
        previous.append(publish_revision('FEE', code, payload, ev, observed_at=SLOT))
    FundReturnAttempt.objects.create(request_key='gold-fee/opportunity/320013', slot_at=SLOT, claimed_at=SLOT)
    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: later)
    loads = []

    def extract(body):
        loads.append(body)
        return body.decode()

    monkeypatch.setattr('pam.market.fund_announcements.extract_pdf', extract)

    class Reader:
        def get(self, *args, **kwargs):
            raise AssertionError('Archived fee repair cannot fetch a document')

    for expected in (2, 0):
        result = run_fees(slot=later, store=env['store'], guard=lambda: None, write_guard=lambda: None,
                          transport=Reader())
        assert (result['published'], result['attempted'], result['failed']) == (expected, 0, 0)
    assert len(loads) == 1
    assert GoldFundDataRevision.objects.filter(kind='FEE').count() == 4
    assert FundReturnAttempt.objects.count() == 1
    rows = {row['code']: row for row in pool('quarter', at=later)['rows']}
    for old, rate in zip(previous, ('1.3', '1.5'), strict=True):
        saved = latest_revision('FEE', old.key, later)
        assert rows[old.key]['fees']['comprehensive_rate'] == rate
        assert rows[old.key]['fee_reason'] is None
        assert saved.evidence_id == old.evidence_id
        assert saved.payload['comprehensive_parser_version'] == COMBINED_FEE_V2
        assert fee_check_timestamp(saved) == SLOT
        assert replay_revision(old, env['store'].read) == old.payload
        assert replay_revision(saved, env['store'].read) == saved.payload


def test_common_benchmark_official_endpoints_and_report_conflict_stay_visible(env, monkeypatch):
    from pam.market.gold_returns import parse_report, benchmark_payload, history_url
    from pam.market.gold_store import publish_revision, pool
    from pam.market.fund_return_store import archive_evidence
    ev = evidence(env)
    payload = parse_report('161116', '2026Q3', report_text(), publication_date='2026-10-25')[0]
    publish_revision('RETURN', payload['share_code'] + ':2026Q3', payload, ev, observed_at=SLOT)
    base = archive_evidence(body=b'base original', url=history_url(datetime(2026, 6, 17).date(), datetime(2026, 6, 30).date()),
                            captured_at=SLOT, store=env['store'], write_guard=lambda: None)
    end = archive_evidence(body=b'end original', url=history_url(datetime(2026, 9, 16).date(), datetime(2026, 9, 30).date()),
                           captured_at=SLOT, store=env['store'], write_guard=lambda: None)
    benchmark = benchmark_payload('2026Q3', base_date='2026-06-30', base_value='750', end_date='2026-09-30', end_value='825')
    benchmark['base_evidence_id'] = str(base.pk)
    publish_revision('BENCHMARK', 'Au99.99:2026Q3', benchmark, end, observed_at=SLOT)
    row = next(r for r in pool('quarter', at=SLOT)['rows'] if r['code'] == payload['share_code'])
    assert row['comparison']['common']['deviation_pp'] == '2.1'
    conflict = dict(payload, nav_return_pct='13.1', deviation_pp='1.989')
    publish_revision('RETURN', payload['share_code'] + ':2026Q3', conflict, ev, observed_at=SLOT)
    row = next(r for r in pool('quarter', at=SLOT)['rows'] if r['code'] == payload['share_code'])
    assert row['comparison']['report']['reason'] == 'REPORT_CONFLICT'
    assert row['comparison']['common']['status'] == 'PENDING'


def test_fee_failure_invalidates_current_verification_but_keeps_original_history(env, monkeypatch):
    from pam.market.gold_collectors import run_fees
    from pam.market.gold_store import pool
    from pam.market.fund_return_models import FundReturnResult
    import httpx
    setup_collection(monkeypatch, '161116')
    class Failure:
        def get(self, request, *, guard):
            guard()
            raise httpx.ConnectError('offline fixture')
    result = run_fees(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Failure())
    assert result['failed'] == 2  # failed source read and parent opportunity
    assert FundReturnResult.objects.filter(attempt__request_key__startswith='gold-fee/', status='FAILED').count() == 2
    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: later)
    assert run_fees(slot=later, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Failure())['attempted'] == 0
    row = next(r for r in pool('quarter', at=later)['rows'] if r['code'] == '161116')
    assert row['fee_reason'] == 'LATEST_SUMMARY_CHECK_FAILED'


def test_collectors_unchanged_body_does_not_create_another_business_revision(env, monkeypatch):
    from pam.market.gold_collectors import run_nav
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.http import PublicResponse
    from pam.market.models import Observation
    setup_collection(monkeypatch, '160719')
    from pam.market.gold_store import identity_from_summary, publish_revision
    text = (FIXTURES / '1503235.txt').read_text(encoding='utf-8')
    entry = dict(fundCode='160719', reportSendDate='2026-06-10', uploadInfoId=1503235)
    identity = identity_from_summary('160719', text, row=entry)
    publish_revision('PROFILE', 'share:160719', identity, evidence(env, text.encode(), instance=1503235), observed_at=SLOT)
    class Reader:
        def get(self, request, *, guard):
            return PublicResponse((FIXTURES / '160719.html').read_bytes(), {'content-type': 'text/html'},
                                  request.url.replace('https:', 'http:'), SLOT)
    run_nav(slot=SLOT, store=env['store'], owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: later)
    class LaterReader:
        def get(self, request, *, guard):
            return PublicResponse((FIXTURES / '160719.html').read_bytes(), {'content-type': 'text/html'},
                                  request.url.replace('https:', 'http:'), later)
    result = run_nav(slot=later, store=env['store'], owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=LaterReader())
    assert result['unchanged'] == 1
    assert GoldFundDataRevision.objects.filter(kind='PROFILE', key='160719').count() == 1
    assert Observation.objects.filter(source__identifier='official-gold-nav-160719').count() == 1


def test_nav_without_archived_explicit_cny_identity_is_not_published(env, monkeypatch):
    from pam.market.gold_collectors import run_nav
    from pam.market.models import Observation
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch, '161116')
    class Reader:
        def get(self, request, *, guard):
            return PublicResponse((FIXTURES / '161116.html').read_bytes(), {'content-type': 'text/html'},
                                  request.url.replace('https:', 'http:'), SLOT)
    result = run_nav(slot=SLOT, store=env['store'], owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert result['accepted'] == 0
    assert result['identity_pending'] == 2
    assert Observation.objects.filter(source__identifier__startswith='official-gold-nav-').count() == 0


def test_original_replay_rejects_plausible_but_wrong_report_payload(env):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import publish_revision, replay_revision
    text = (FIXTURES / '1609164.txt').read_text(encoding='utf-8')
    original = evidence(env, (FIXTURES / '1609164.pdf').read_bytes(), instance=1609164)
    payload = parse_report('161116', '2026Q3', text, publication_date='2026-10-27')[0]
    good = publish_revision('RETURN', payload['share_code'] + ':2026Q3', payload, original, observed_at=SLOT)
    assert replay_revision(good, env['store'].read) == payload
    altered = dict(payload, nav_return_pct='2.5', deviation_pp='0.54')
    wrong = publish_revision('RETURN', payload['share_code'] + ':2026Q3', altered, original, observed_at=SLOT)
    with pytest.raises(ValueError):
        replay_revision(wrong, env['store'].read)


def test_summary_identity_survives_fee_failure_and_nav_can_follow_next_slot(env, monkeypatch):
    from pam.market import gold_collectors
    from pam.market.gold_store import currency_verified
    from pam.market.http import PublicResponse
    import json
    setup_collection(monkeypatch, '161116')
    row = dict(fundCode='161116', uploadInfoId=1554168, reportSendDate='2026-08-21', reportName='产品资料概要', reportCode='FA010080', tableName='PDF')
    class Reader:
        def get(self, request, *, guard):
            body = json.dumps(dict(iTotalRecords=1, aaData=[row])).encode() if request.kind == 'summary' else (FIXTURES / '1554168.pdf').read_bytes()
            return PublicResponse(body, {'content-type': 'application/pdf'}, request.url.replace('https:', 'http:'), SLOT)
    monkeypatch.setattr(gold_collectors, 'parse_fee', lambda *a, **kw: (_ for _ in ()).throw(ValueError('fee paragraph rejected')))
    result = gold_collectors.run_fees(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert result['published'] == 0 and result['failed'] > 0
    assert currency_verified('161116', at=SLOT) is True
    assert currency_verified('007976', at=SLOT) is False


def test_common_benchmark_collector_uses_only_two_fixed_bounded_official_requests(env, monkeypatch):
    from pam.market.gold_collectors import run_returns
    from pam.market.gold_store import pool
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch, '161116')
    requested = []
    def fetch(url, guard):
        guard()
        requested.append(url)
        day, value = ('2026-06-30', '750') if '2026-06-17' in url else ('2026-09-30', '825')
        body = (f'<table><tr><th>日期</th><th>合约</th><th>开盘价</th><th>最高价</th><th>最低价</th><th>收盘价</th></tr>'
                f'<tr><td>{day}</td><td>Au99.99</td><td>1</td><td>1</td><td>1</td><td>{value}</td></tr></table>').encode()
        return PublicResponse(body, {'content-type': 'text/html'}, url, SLOT)
    monkeypatch.setattr('pam.market.fund_return_collection.public_fetch', fetch)
    class Reader:
        def get(self, request, *, guard):
            body = (FIXTURES / ('161116.html' if request.kind == 'report' else '1609164.pdf')).read_bytes()
            return PublicResponse(body, {'content-type': 'application/pdf'}, request.url.replace('https:', 'http:'), SLOT)
    run_returns(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert requested == ['https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-06-17&end_date=2026-06-30',
                         'https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=2026-09-16&end_date=2026-09-30']
    row = next(r for r in pool('quarter', at=SLOT)['rows'] if r['code'] == '161116')
    assert row['comparison']['common']['deviation_pp'] == '-8.47'


def test_sample_json_matches_current_pool_contract_and_numbers_are_strings(env):
    from pam.market.gold_store import pool
    import json
    sample = json.loads((FIXTURES.parent / 'gold-fund-pool-v1.json').read_text(encoding='utf-8'))
    actual = pool('quarter', at=SLOT)
    assert set(sample) == set(actual)
    assert len(sample['rows']) == len(actual['rows']) == 43
    assert set(sample['rows'][0]) == set(actual['rows'][0])
    populated = next(r for r in sample['rows'] if r['code'] == '161116')
    assert populated['identity_status'] == 'VERIFIED'
    assert isinstance(populated['nav']['unit_nav'], str)
    assert isinstance(populated['fees']['comprehensive_rate'], str)
    assert isinstance(populated['comparison']['common']['deviation_pp'], str)


def test_market_migration_state_matches_models_on_valid_isolated_database(env, capsys):
    from django.core.management import call_command
    from django.db import connection
    call_command('makemigrations', 'market', check=True, dry_run=True, verbosity=1)
    assert 'No changes detected' in capsys.readouterr().out
    assert 'market_goldfunddatarevision' in connection.introspection.table_names()
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='market_goldfunddatarevision'")
        assert len(cursor.fetchall()) == 4


@pytest.mark.parametrize('inception_only, reason', (
    (False, 'AMBIGUOUS_REPORT_TABLE'), (True, 'REPORT_PERIOD_NOT_COVERED')))
def test_missing_full_annual_class_does_not_borrow_another_share_or_quarter(env, monkeypatch, inception_only, reason):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import publish_revision, pool, replay_revision
    text = report_text('2025Y')
    if inception_only:
        text = text.replace('C类人民币 阶段 过去一年', 'C类人民币 阶段 自基金合同生效起至今')
    else:
        text = text.split('C类人民币 阶段')[0] + '3.2.2其他'
    rows = parse_report('161116', '2025Y', text, publication_date='2026-03-31')
    original = evidence(env, body=text.encode())
    for row in rows:
        publish_revision('RETURN', row['share_code'] + ':2025Y', row, original, observed_at=SLOT)
    result = pool('annual', at=SLOT)
    assert result['periods']['annual']['period'] == '2025Y'
    assert result['periods']['quarter'] is None
    c = next(r for r in result['rows'] if r['code'] == '007976')
    assert c['comparison']['report']['reason'] == reason
    assert c['comparison']['nav_return_pct'] is None
    assert next(r for r in result['rows'] if r['code'] == '027784')['comparison']['nav_return_pct'] is None
    if not inception_only:
        legacy = dict(next(row for row in rows if row['share_code'] == '007976'),
                      reason='FULL_PERIOD_RETURN_MISSING')
        old = publish_revision('RETURN', '007976:2025Y', legacy, original, observed_at=SLOT)
        monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf', bytes.decode)
        assert replay_revision(old, env['store'].read) == legacy


def report_catalogue(instance=1609164, *, empty=False):
    sections = []
    for code, label in [('FB030', '季度报告'), ('FB010', '中期/年度报告')]:
        row = ('<tr><td>暂无相关数据</td></tr>' if empty or code == 'FB010' else
               f'<tr><td><a href="instance_show_pdf_id.do?instanceid={instance}">'
               '易方达黄金主题2026年第三季度报告</a></td><td>2026-10-27</td></tr>')
        sections.append(f'<table class="table_width"><tr><td>{label}<a href="advanced_search.html?queryType=1&amp;reportType={code}&amp;fundCode=161116">更多</a></td></tr>'
                        f'<tr><td><table class="m-table3">{row}</table></td></tr></table>')
    return ('<td id="sp_fundCode">161116</td><td id="sp_fundName">易方达黄金主题基金</td>' + ''.join(sections)).encode()


@pytest.mark.parametrize('invalid', ['unknown_currency', 'mismatched_class_codes'])
def test_unverified_report_identity_preserves_evidence_without_returns_or_period_switch(env, monkeypatch, invalid):
    from pam.market.gold_collectors import run_returns
    from pam.market.gold_store import pool
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch, '161116')
    text = report_text()
    if invalid == 'unknown_currency':
        text = text.replace('人民币', '港币')
    else:
        text = text.replace('份额代码:161116', '份额代码:TEMP').replace('份额代码:007976', '份额代码:161116').replace('份额代码:TEMP', '份额代码:007976')
    raw = text.encode()
    monkeypatch.setattr('pam.market.fund_return_parsers.extract_report_pdf', lambda body: body.decode())
    monkeypatch.setattr('pam.market.fund_return_collection.public_fetch', lambda *a: (_ for _ in ()).throw(AssertionError('unqualified report must not request benchmarks')))
    class Reader:
        def get(self, request, *, guard):
            return PublicResponse(report_catalogue() if request.kind == 'report' else raw,
                                  {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), SLOT)
    result = run_returns(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert result['published'] == 0 and result['failed'] >= 1
    assert GoldFundDataRevision.objects.filter(kind='RETURN').count() == 0
    assert pool('quarter', at=SLOT)['periods']['quarter'] is None
    terminal = FundReturnResult.objects.get(attempt__request_key__startswith='gold-report/document/')
    assert terminal.status == 'FAILED'
    assert env['store'].read(terminal.evidence.body_id) == raw


@pytest.mark.parametrize('state,expected', [
    ('parse_failed', 'REPORT_PARSE_UNVERIFIED'),
    ('read_failed', 'REPORT_READ_FAILED'),
    ('budget_pending', 'REPORT_DOCUMENT_PENDING'),
    ('interrupted_after_discovery', 'REPORT_DOCUMENT_PENDING'),
    ('not_disclosed', 'REPORT_NOT_DISCLOSED'),
])
def test_discovered_report_period_distinguishes_document_failure_from_not_disclosed(env, monkeypatch, state, expected):
    from pam.market import gold_collectors, gold_scope
    from pam.market.gold_store import publish_revision, pool
    from pam.market.gold_returns import parse_report
    from pam.market.http import PublicResponse
    from pam.market.fund_return_models import FundReturnResult
    import httpx
    # Another parent qualifies Q3: the failed parent's missing row must use Q3's check state.
    text = (FIXTURES / '1609005.txt').read_text(encoding='utf-8')
    original = evidence(env, text.encode(), instance=1609005)
    payload = parse_report('000307', '2026Q3', text, publication_date='2026-10-27')[0]
    publish_revision('RETURN', payload['share_code'] + ':2026Q3', payload, original, observed_at=SLOT)
    setup_collection(monkeypatch, '161116')
    monkeypatch.setattr('pam.market.fund_return_collection.public_fetch', lambda *a: (_ for _ in ()).throw(ValueError('offline benchmark fixture')))
    if state == 'budget_pending':
        manifest = gold_scope.expected_manifest()
        monkeypatch.setattr(gold_scope, 'expected_manifest', lambda: dict(manifest, max_requests_per_slot=1))
    class Reader:
        def get(self, request, *, guard):
            if request.kind == 'document' and state == 'interrupted_after_discovery':
                raise RuntimeError('simulated interruption after durable discovery')
            if request.kind == 'document' and state == 'read_failed':
                raise httpx.ConnectError('offline report fixture')
            body = ((report_catalogue(empty=True) if state == 'not_disclosed' else report_catalogue())
                    if request.kind == 'report' else b'invalid PDF original')
            return PublicResponse(body, {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), SLOT)
    if state == 'interrupted_after_discovery':
        with pytest.raises(RuntimeError):
            gold_collectors.run_returns(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    else:
        gold_collectors.run_returns(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    result = pool('quarter', at=SLOT)
    assert result['periods']['quarter']['period'] == '2026Q3'
    row = next(r for r in result['rows'] if r['code'] == '161116')
    assert row['comparison']['report']['reason'] == expected
    if state == 'parse_failed':
        terminal = FundReturnResult.objects.get(attempt__request_key__startswith='gold-report/document/')
        assert terminal.status == 'FAILED' and env['store'].read(terminal.evidence.body_id) == b'invalid PDF original'


@pytest.mark.parametrize('nav_changed', [False, True])
def test_same_profile_from_different_detail_bodies_reuses_business_revision_and_keeps_checks(env, monkeypatch, nav_changed):
    from pam.market.gold_collectors import run_nav
    from pam.market.gold_store import identity_from_summary, publish_revision
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.fund_return_models import FundReturnEvidence, FundReturnResult
    from pam.market.models import Observation
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch, '160719')
    text = (FIXTURES / '1503235.txt').read_text(encoding='utf-8')
    entry = dict(fundCode='160719', reportSendDate='2026-06-10', uploadInfoId=1503235)
    publish_revision('PROFILE', 'share:160719', identity_from_summary('160719', text, row=entry),
                     evidence(env, text.encode(), instance=1503235), observed_at=SLOT)
    first = (FIXTURES / '160719.html').read_bytes()
    body = first
    now = SLOT
    class Reader:
        def get(self, request, *, guard):
            return PublicResponse(body, {'content-type': 'text/html'}, request.url.replace('https:', 'http:'), now)
    run_nav(slot=now, store=env['store'], owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    original = GoldFundDataRevision.objects.get(kind='PROFILE', key='160719')
    body = first + b'<!-- changed detail markup, no profile data -->'
    if nav_changed:
        body = body.replace(b'2026-11-05', b'2026-11-06').replace(b'1.805', b'1.806')
    now = SLOT + timedelta(hours=1)
    monkeypatch.setattr('pam.market.gold_collectors.utc_now', lambda: now)
    result = run_nav(slot=now, store=env['store'], owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    assert GoldFundDataRevision.objects.filter(kind='PROFILE', key='160719').count() == 1
    original.refresh_from_db()
    original.clean()  # its first original-bound hash/FK remain valid and immutable
    checks = FundReturnResult.objects.filter(attempt__request_key__startswith='gold-nav/').order_by('completed_at')
    assert checks.count() == 2
    assert checks.last().evidence_id != original.evidence_id
    assert checks.last().status == ('SUCCEEDED' if nav_changed else 'UNCHANGED')
    assert result['unchanged'] == (0 if nav_changed else 1)
    assert FundReturnEvidence.objects.filter(request_url__contains='fundId=3101').count() == 2
    assert env['store'].read(checks.last().evidence.body_id) == body
    assert Observation.objects.filter(source__identifier='official-gold-nav-160719').count() == (2 if nav_changed else 1)


def test_profile_a_b_a_reversion_uses_forward_revision_even_when_a_original_is_identical(env):
    from pam.market.gold_store import profile_from_detail, publish_revision, revision_hash, replay_revision, pool
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.fund_return_store import archive_evidence
    body = (FIXTURES / '160719.html').read_bytes()
    changed_body = body.replace('嘉实黄金证券投资基金（LOF）'.encode(), '嘉实黄金证券投资基金（LOF）修订名称'.encode())
    def archive(raw):
        return archive_evidence(body=raw, url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId=3101',
                                captured_at=SLOT, store=env['store'], write_guard=lambda: None)
    original = archive(body)
    a = profile_from_detail('160719', body, observed_on=SLOT.date())
    legacy = profile_from_detail('160719', body, observed_on=SLOT.date(), legacy_manager=True)
    assert legacy['manager_name'] is None
    # Keep a literal v1 row: forward hashes must not invalidate its old clean/replay.
    first = GoldFundDataRevision(kind='PROFILE', key='160719', payload=legacy, evidence=original,
        observed_at=SLOT, payload_hash=revision_hash('PROFILE', '160719', legacy, original))
    first.save()
    b = profile_from_detail('160719', changed_body, observed_on=SLOT.date())
    publish_revision('PROFILE', '160719', b, archive(changed_body), observed_at=SLOT + timedelta(seconds=1))
    final = publish_revision('PROFILE', '160719', a, archive(body), observed_at=SLOT + timedelta(seconds=2))
    assert final.pk != first.pk
    assert final.evidence_id == first.evidence_id
    assert GoldFundDataRevision.objects.filter(kind='PROFILE', key='160719').count() == 3
    current = next(r for r in pool('quarter', at=SLOT + timedelta(seconds=2))['rows'] if r['code'] == '160719')
    assert current['name'] == a['fund_name']
    assert current['manager'] == '嘉实基金管理有限公司'
    first.clean()
    assert replay_revision(first, env['store'].read) == legacy
    assert replay_revision(final, env['store'].read) == a


def test_split_gold_detail_updates_only_weekly_profile_or_selected_nav(env,monkeypatch):
    from pam.market import gold_collectors
    from pam.market.gold_data_models import GoldFundDataRevision
    from pam.market.models import Observation
    from pam.market.http import PublicResponse
    setup_collection(monkeypatch,'000307')
    calls=[]
    class Reader:
        def get(self,request,*,guard):
            guard();calls.append(request.code)
            return PublicResponse((FIXTURES/'000307.html').read_bytes(),{'content-type':'text/html'},
                                  request.url.replace('https:', 'http:'), SLOT)
    args=dict(slot=SLOT,store=env['store'],owners=env['owners'],guard=lambda:None,
              write_guard=lambda:None,transport=Reader())
    assert gold_collectors.run_nav(**args,work='nav',selected_codes={'000307'})['attempted'] == 0
    assert not calls and not GoldFundDataRevision.objects.exists()
    assert gold_collectors.run_nav(**args,work='metadata')['profiles'] == 1
    assert calls == ['000307'] and not Observation.objects.exists()


def test_nav_mode_matches_exact_daily_share_across_all_pools(env, monkeypatch):
    from types import SimpleNamespace
    from pam.api.equity import candidate_nav
    from pam.market import nav_collection_scope
    from pam.market.dividend_research import live_research_snapshot
    from pam.market.gold_store import pool
    from pam.market.fund_live_nav import resolve_live_nav_contract

    selected = {'161116', '009051', '000834'}
    monkeypatch.setattr(nav_collection_scope, 'collection_nav_codes', lambda **kw: selected)
    gold = {row['code']: row for row in pool('quarter', at=SLOT, owner_id=1)['rows']}
    dividend = {s['code']: s['live_nav'] for p in live_research_snapshot(owner_id=1)['records'] for s in p['shares']}
    ctx = SimpleNamespace(manifest={'owner_id': 1, 'selected_observation_ids': []})
    def equity():
        return candidate_nav(ctx, '000834', resolve_live_nav_contract('000834').share_class, 'CNY')
    assert gold['161116']['nav_status'] == dividend['009051']['status'] == equity()['status'] == 'MISSING'
    assert gold['161116']['nav_collection_mode'] == dividend['009051']['nav_collection_mode'] == equity()['nav_collection_mode'] == 'SCHEDULED'
    selected.clear()
    assert gold['007976']['nav_reason'] == dividend['009052']['reason'] == equity()['reason'] == 'ON_DEMAND_NOT_HELD'
    assert gold['007976']['nav_collection_mode'] == dividend['009052']['nav_collection_mode'] == equity()['nav_collection_mode'] == 'ON_DEMAND'


def test_newer_same_day_report_and_unrelated_benchmark_failure(env):
    from pam.market.gold_returns import parse_report
    from pam.market.gold_store import benchmark_requests, publish_revision, pool
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    first = parse_report('161116', '2026Q3', report_text(), publication_date='2026-10-25')[0]
    key = first['share_code'] + ':2026Q3'
    later = SLOT + timedelta(seconds=10)
    old = publish_revision('RETURN', key, first, evidence(env), observed_at=SLOT)
    revised = dict(first, nav_return_pct='13.1', deviation_pp='1.989')
    new = publish_revision('RETURN', key, revised, evidence(env, b'correction', 1554169), observed_at=later)
    assert new.pk != old.pk
    def fail(period):
        endpoint = next(benchmark_requests(period))[3]
        attempt = FundReturnAttempt.objects.create(request_key=endpoint, slot_at=SLOT, claimed_at=SLOT)
        FundReturnResult.objects.create(attempt=attempt, status='FAILED',
            reason='FUND_RETURN_GOLD_BENCHMARK_FAILED', completed_at=later)
    def comparison(at):
        return next(r['comparison'] for r in pool('quarter', at=at)['rows'] if r['code'] == first['share_code'])
    fail('2025Y')
    assert comparison(SLOT)['nav_return_pct'] == first['nav_return_pct']
    assert comparison(later)['nav_return_pct'] == '13.1'
    assert comparison(later)['common']['reason'] == 'AU9999_HISTORY_NOT_COLLECTED'
    fail('2026Q3')
    assert comparison(later)['common']['reason'] == 'AU9999_HISTORY_CHECK_FAILED'


def test_failed_fee_sibling_cannot_mask_verified_share(env, monkeypatch):
    import json
    from pam.market import gold_collectors
    from pam.market.http import PublicResponse
    from pam.market.gold_store import pool
    setup_collection(monkeypatch, '161116')
    entries = [dict(fundCode='161116', uploadInfoId=n, reportSendDate='2026-08-21',
                    reportName='易方达黄金主题产品资料概要', reportCode='FA010080', tableName='PDF')
               for n in (1554168, 1554162)]
    class Reader:
        def get(self, request, *, guard):
            guard()
            body = (json.dumps(dict(iTotalRecords=2, aaData=entries)).encode()
                    if request.kind == 'summary' else (FIXTURES / f'{request.offset}.pdf').read_bytes())
            return PublicResponse(body, {'content-type': 'application/pdf'}, request.url.replace('https:', 'http:'), SLOT)
    parse = gold_collectors.parse_fee
    def reject_one(code, *args, **kw):
        if code == '007976':
            raise ValueError('fee paragraph rejected')
        return parse(code, *args, **kw)
    monkeypatch.setattr(gold_collectors, 'parse_fee', reject_one)
    gold_collectors.run_fees(slot=SLOT, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=Reader())
    rows = {row['code']: row for row in pool('annual', at=SLOT)['rows']}
    assert rows['161116']['fees']['comprehensive_rate'] == '1.24'
    assert rows['007976']['fee_reason'] == 'LATEST_SUMMARY_CHECK_FAILED'
