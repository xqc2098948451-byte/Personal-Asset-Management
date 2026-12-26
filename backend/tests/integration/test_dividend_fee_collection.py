"""Bounded scheduled fee checks preserve raw failures and durable progress."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pam.market.http import PublicResponse
from tests.collector.test_retention_foundation import env, market_template


SLOT = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)
FIXTURES = Path(__file__).parents[1] / 'fixtures/dividend_fees'


class Request:
    """Only substitutes request admission while its separate scope is integrated."""
    def __init__(self, kind, code, start=None, end=None, offset=0, report_type='FA010080'):
        self.report_type = report_type
        self.kind, self.code, self.start, self.end, self.offset = kind, code, start, end, offset

    @property
    def url(self):
        if self.kind == 'summary':
            return ('https://eid.csrc.gov.cn/fund/disclose/advanced_search_report.do'
                    '?fixture=' + self.code + '&offset=' + str(self.offset) + '&type=' + self.report_type)
        return ('https://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do'
                '?instanceid=' + str(self.offset))


class Reader:
    blocked = False

    def __init__(self, rows, bodies=None):
        self.rows, self.bodies, self.calls = rows, bodies or {}, []
        self.initial_calls = []
        self.fetched_at = SLOT + timedelta(seconds=30)

    def get(self, request, *, guard):
        guard()
        calls = self.initial_calls if request.report_type == 'FA010070' else self.calls
        calls.append((request.kind, request.code, request.offset))
        body = (json.dumps(dict(iTotalRecords=len(self.rows[request.code]),
                                aaData=self.rows[request.code][request.offset:request.offset + 20])).encode()
                if request.kind == 'summary' else self.bodies.get(request.offset, b'%PDF-original'))
        return PublicResponse(body, {'content-type': 'application/pdf'},
            request.url.replace('https://', 'http://', 1), self.fetched_at)


@pytest.fixture
def setup_collector(env, monkeypatch):
    from pam.market import dividend_fee_collection as collector
    from pam.market import fund_return_store
    from pam.market.dividend_live_nav import catalog

    complete = catalog()
    scope = dict(parents={'009051': complete['parents']['009051']},
        shares={code: row for code, row in complete['shares'].items() if row['parent_code'] == '009051'})
    source_kind = fund_return_store.source_kind
    # Only the production public catalogue admission is substituted; evidence,
    # body storage, durable attempts/results and the collector remain real.
    monkeypatch.setattr(fund_return_store, 'source_kind', lambda url:
        'CATALOG' if '/advanced_search_report.do?fixture=' in url else source_kind(url))
    monkeypatch.setattr(collector, 'DividendEIDRequest', Request)
    monkeypatch.setattr(collector, 'catalog', lambda: scope)
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(seconds=30))
    monkeypatch.setattr(collector.dividend_fee_scope, 'require_live_setting', lambda: None)
    revisions = {}
    monkeypatch.setattr(collector, 'latest_revision', lambda kind, code, at:
                        SimpleNamespace(payload=revisions[code]) if code in revisions else None)
    monkeypatch.setattr(collector, 'publish_revision', lambda kind, code, payload, evidence, **kwargs:
                        revisions.setdefault(code, payload))
    source = json.loads((FIXTURES / 'provenance.json').read_text(encoding='utf-8'))['records'][0]
    row = dict(source['row'], reportCode='FA010080', tableName='PDF')
    monkeypatch.setattr(collector, 'extract_pdf', lambda body:
                        (FIXTURES / '009051.txt').read_text(encoding='utf-8'))
    return collector, row, revisions


def run(collector, env, reader, *, parents=('009051',)):
    return collector.run_collection(slot=SLOT, parents=parents, store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)


def test_duplicate_slot_spends_no_more_wire_and_next_slot_reuses_immutable_pdf(env, setup_collector, monkeypatch):
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult, FundReturnEvidence
    collector, row, revisions = setup_collector
    reader = Reader({'009051': [row]})
    result = run(collector, env, reader)
    assert result['published'] == 1
    assert result['failed'] == 0
    assert revisions['009051']['comprehensive_rate'] == '0.2'
    assert revisions['009051']['document_sha256'] == sha256(b'%PDF-original').hexdigest()
    assert len(reader.calls) == 2
    assert run(collector, env, reader)['attempted'] == 0
    assert len(reader.calls) == 2
    assert (FundReturnAttempt.objects.count(), FundReturnResult.objects.count(), FundReturnEvidence.objects.count()) == (3, 3, 2)
    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr(collector, 'utc_now', lambda: later + timedelta(seconds=30))
    reader.get = lambda request, guard: PublicResponse(
        json.dumps(dict(iTotalRecords=1, aaData=[row])).encode(), {},
        request.url.replace('https://', 'http://', 1), later + timedelta(seconds=30))
    result = collector.run_collection(slot=later, parents=('009051',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)
    assert result['attempted'] == 1
    assert result['published'] == 0
    assert result['cached'] == 1
    assert FundReturnResult.objects.filter(status='UNCHANGED').exists()


def test_failed_pdf_parse_keeps_original_and_failure_result(env, setup_collector, monkeypatch):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: 'unreadable official PDF')
    result = run(collector, env, Reader({'009051': [row]}))
    assert result['failed'] == 1
    assert result['published'] == 0
    assert revisions == {}
    failed = FundReturnResult.objects.get(status='FAILED', evidence__isnull=False)
    assert failed.evidence is not None
    assert env['store'].read(failed.evidence.body_id) == b'%PDF-original'


def test_advisory_only_pdf_does_not_block_an_older_dividend_share(env, setup_collector, monkeypatch):
    from pam.market.fund_return_models import FundReturnResult
    from tests.unit.test_advisory_fee_documents import document

    collector, original, revisions = setup_collector
    advisory = dict(original, uploadInfoId=original['uploadInfoId'] + 1,
                    reportSendDate='2026-11-08', reportName='示例基金（T类份额）基金产品资料概要更新')
    text = document('009051', '下属基金简称 示例基金T 下属基金代码 031629', date_line='送出日期：2026年11月8日')
    ordinary_text = (FIXTURES / '009051.txt').read_text(encoding='utf-8')
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: text if body == b'%PDF-advisory' else ordinary_text)

    result = run(collector, env, Reader({'009051': [advisory, original]}, {advisory['uploadInfoId']: b'%PDF-advisory'}))

    assert result['failed'] == 0 and result['published'] == 1
    assert set(revisions) == {'009051'}
    receipt = FundReturnResult.objects.get(reason='FUND_RETURN_DIVIDEND_FEE_ADVISORY_SHARE_OUT_OF_SCOPE')
    assert receipt.status == 'UNCHANGED'
    assert env['store'].read(receipt.evidence.body_id) == b'%PDF-advisory'


@pytest.mark.parametrize('newer_catalogue', [False, True])
def test_monitor_recovers_first_wrapped_summary_from_failed_archive(env, setup_collector, monkeypatch, newer_catalogue):
    from pam.market import dividend_data_store
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_live_nav import catalog
    from pam.market.fund_return_models import FundReturnResult
    from tests.unit.test_dividend_fee_parser import WRAPPED_ROW, WRAPPED_SUMMARY

    collector, _, _ = setup_collector
    parent = '024906'
    scope = catalog()
    row = dict(WRAPPED_ROW, reportCode='FA010080', tableName='PDF')
    reader = Reader({parent: [row]})
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={parent: scope['parents'][parent]},
        shares={code: share for code, share in scope['shares'].items() if share['parent_code'] == parent}))
    monkeypatch.setattr(collector, 'latest_revision', dividend_data_store.latest_revision)
    monkeypatch.setattr(collector, 'publish_revision', dividend_data_store.publish_revision)
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: WRAPPED_SUMMARY)
    identities = collector.summary_identities
    monkeypatch.setattr(collector, 'summary_identities', lambda text: identities(text, allow_wrapped=False))
    assert run(collector, env, reader, parents=(parent,))['failed'] == 1
    failed = FundReturnResult.objects.get(reason='FUND_RETURN_DIVIDEND_FEE_IDENTITY_UNRESOLVED')
    assert not DividendDataRevision.objects.exists()

    if newer_catalogue:
        later = SLOT + timedelta(hours=1)
        reader.rows[parent] = [dict(row, uploadInfoId=1600000, reportSendDate='2026-11-05')]
        reader.fetched_at = later + timedelta(seconds=30)
        monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
        assert collector.run_collection(slot=later, parents=(parent,), store=env['store'],
            guard=lambda: None, write_guard=lambda: None, transport=reader)['failed'] == 1

    monkeypatch.setattr(collector, 'summary_identities', identities)
    monkeypatch.setattr(collector.monthly, 'active', lambda slot: True)
    monkeypatch.setattr(collector.monthly.calendar, 'require_live_setting', lambda: None)
    expected = [] if newer_catalogue else [
        ('024906', 'EID_COMPREHENSIVE_NOT_DISCLOSED', failed.evidence_id),
        ('024907', 'EID_COMPREHENSIVE_NOT_DISCLOSED', failed.evidence_id),
    ]
    call_count = len(reader.calls)
    for hours in (2, 3):
        later = SLOT + timedelta(hours=hours)
        monkeypatch.setattr(collector, 'utc_now', lambda: later + timedelta(seconds=30))
        result = collector.run_collection(slot=later, parents=(parent,), store=env['store'],
            guard=lambda: None, write_guard=lambda: None, transport=reader)
        assert result['attempted'] == result['failed'] == 0
        assert list(DividendDataRevision.objects.order_by('key').values_list(
            'key', 'payload__reason', 'evidence_id')) == expected
        display_reasons = {}
        dividend_data_store.current_fee_payloads(collector.utc_now(), reasons=display_reasons)
        for code, reason, _ in expected:
            assert display_reasons[code] == reason
            assert collector.monthly.Progress('dividend-fees', later, None).complete(code)
    assert len(reader.calls) == call_count
    assert FundReturnResult.objects.get(pk=failed.pk).status == 'FAILED'


def test_single_class_dividend_document_uses_dividend_share_scope(env, setup_collector, monkeypatch):
    collector, row, revisions = setup_collector
    from pam.market.dividend_live_nav import catalog

    parent = '020156'
    scope = catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={parent: scope['parents'][parent]},
        shares={code: share for code, share in scope['shares'].items() if share['parent_code'] == parent}))
    _, fees = (FIXTURES / '009051.txt').read_text(encoding='utf-8').split('基金销售相关费用', 1)
    text = ('红利指数联接基金（A类份额）基金产品资料概要更新\n'
            '送出日期：2026年8月11日\n本概要提供本基金的重要信息。\n'
            '一、产品概况 基金代码 020156 交易币种 人民币\n'
            '二、投资信息\n三、基金销售相关费用' + fees)
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: text)
    reader = Reader({parent: [dict(row, fundCode=parent, reportName='红利指数联接基金产品资料概要')]})
    result = run(collector, env, reader, parents=(parent,))
    assert result['failed'] == 0
    assert result['published'] == 1
    assert {code: fee['comprehensive_rate'] for code, fee in revisions.items()} == {parent: '0.2'}


def test_newest_unreadable_pdf_cannot_publish_an_older_fee(env, setup_collector, monkeypatch):
    collector, row, revisions = setup_collector
    newer = dict(row, uploadInfoId=1600000, reportSendDate='2026-10-01')
    reader = Reader({'009051': [newer, row]}, {1600000: b'%PDF-bad'})
    parse = collector.extract_pdf
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: 'unreadable' if body == b'%PDF-bad' else parse(body))
    result = run(collector, env, reader)
    assert result['published'] == 0
    assert revisions == {}
    assert reader.calls == [('summary', '009051', 0), ('document', '009051', 1600000)]


def test_oldest_parent_receives_next_bounded_round_after_restart(env, setup_collector, monkeypatch):
    collector, row, revisions = setup_collector
    complete = collector.catalog()
    parents = ('009051', '012643', '016858')
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={code: {} for code in parents}, shares=complete['shares']))
    monkeypatch.setattr(collector, 'MAX_PARENTS_PER_SLOT', 1)
    reader = Reader({code: [] for code in parents})
    run(collector, env, reader, parents=parents)
    assert reader.calls == [('summary', '009051', 0)]
    assert reader.initial_calls == [('summary', '009051', 0)]
    later = SLOT + timedelta(hours=1)
    monkeypatch.setattr(collector, 'utc_now', lambda: later + timedelta(seconds=30))
    reader.get = lambda request, guard: (reader.calls.append((request.kind, request.code, request.offset)) or
        PublicResponse(b'{"iTotalRecords":0,"aaData":[]}', {},
        request.url.replace('https://', 'http://', 1), later + timedelta(seconds=30)))
    collector.run_collection(slot=later, parents=parents, store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)
    assert reader.calls[-1] == ('summary', '012643', 0)


def test_conflicting_same_day_documents_cannot_choose_an_arbitrary_rate(env, setup_collector, monkeypatch):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    second = dict(row, uploadInfoId=1549490)
    reader = Reader({'009051': [row, second]}, {1549490: b'%PDF-different'})
    original = collector.extract_pdf
    monkeypatch.setattr(collector, 'extract_pdf', lambda body:
        original(body).replace('0.20%', '0.25%') if body == b'%PDF-different' else original(body))
    result = run(collector, env, reader)
    assert result['published'] == 0
    assert revisions == {}
    assert FundReturnResult.objects.filter(status='FAILED', evidence__isnull=False).count() == 2


@pytest.mark.parametrize('download_fails', [False, True])
def test_distinct_class_failure_does_not_block_verified_sibling(env, setup_collector, monkeypatch, download_fails):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    sibling = dict(row, uploadInfoId=1549482, reportName=row['reportName'].replace('联接A', '联接C'))
    broken = b'failed to load the PDF' if download_fails else b'%PDF-unreadable'
    reader = Reader({'009051': [row, sibling]}, {1549482: broken})
    parse = collector.extract_pdf
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: 'unreadable' if body == broken else parse(body))
    run(collector, env, reader)
    assert {code: fee['comprehensive_rate'] for code, fee in revisions.items()} == {'009051': '0.2'}
    assert FundReturnResult.objects.filter(status='FAILED').exists()


@pytest.mark.parametrize('missing_heading', [False, True])
def test_reparses_stored_combined_fee_without_downloading_its_pdf(env, setup_collector, monkeypatch, missing_heading):
    import re
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_data_store import publish_revision
    from pam.market.dividend_fee_parser import COMPREHENSIVE_PARSER_VERSION, COMPREHENSIVE_V2, parse_fee
    from pam.market.dividend_live_nav import catalog
    from pam.market.fund_return_store import archive_evidence
    collector, _, _ = setup_collector
    scope = catalog()
    codes = ('020456', '020457', '024611')
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={'020456': {}},
        shares={code: scope['shares'][code] for code in codes}))
    source = next(row for row in json.loads((FIXTURES / 'provenance.json').read_text(encoding='utf-8'))['records']
                  if row['code'] == '020456')
    text = (FIXTURES / '020456.txt').read_text(encoding='utf-8')
    if missing_heading:
        text = re.sub(r'平安上证红利低波动指数\s+A(?=\s+基金运作综合费率)', '未标注份额', text)
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: text)
    monkeypatch.setattr(collector, 'publish_revision', publish_revision)
    original = archive_evidence(body=b'%PDF-stored', url=source['document_url'], captured_at=SLOT,
                                store=env['store'], write_guard=lambda: None)
    for code in codes:
        payload = parse_fee(code, text, row=source['row'], body_sha256=original.body_id,
            legacy=not missing_heading, parser_version=COMPREHENSIVE_V2 if missing_heading else None)
        publish_revision('FEE', code, payload, original, observed_at=SLOT)
    reader = Reader({'020456': []})
    run(collector, env, reader, parents=('020456',))
    assert all(kind != 'document' for kind, _, _ in reader.calls)
    expected = {'020457': '1.07', '024611': '0.77'}
    if not missing_heading:
        expected['020456'] = '0.67'
    assert DividendDataRevision.objects.count() == len(codes) + len(expected)
    version = COMPREHENSIVE_PARSER_VERSION if missing_heading else COMPREHENSIVE_V2
    assert {r.key: r.payload['comprehensive_rate'] for r in DividendDataRevision.objects.filter(
        payload__comprehensive_parser_version=version)} == expected


@pytest.mark.parametrize('claim', ['current', 'deferred', 'older_check'])
def test_archive_repair_clears_only_confirmed_monthly_debt(env, setup_collector, monkeypatch, claim):
    from pam.market import dividend_data_store as store
    from pam.market.dividend_fee_parser import COMPREHENSIVE_V2, PAGE_BREAK_VERSION, parse_fee
    from pam.market.dividend_live_nav import catalog
    from pam.market.fund_return_store import archive_evidence
    from tests.unit.test_dividend_fee_parser import advisory_c_summary

    collector, _, _ = setup_collector
    text, row = advisory_c_summary()
    at = SLOT.replace(month=12)
    monkeypatch.setattr(collector, 'utc_now', lambda: at + timedelta(seconds=30))
    monkeypatch.setattr(collector, 'catalog', catalog)
    monkeypatch.setattr(collector, 'latest_revision', store.latest_revision)
    monkeypatch.setattr(collector, 'publish_revision', store.publish_revision)
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: text)
    monkeypatch.setattr(collector.monthly.calendar, 'require_live_setting', lambda: None)
    code = '023614'
    checked = at - timedelta(days=1) if claim == 'older_check' else at
    evidence = archive_evidence(body=b'%PDF-1634200', url=collector.document_url('1634200'),
                                captured_at=checked, store=env['store'], write_guard=lambda: None)
    old = parse_fee(code, text, row=row, body_sha256=evidence.body_id, parser_version=COMPREHENSIVE_V2)
    previous = store.publish_revision('FEE', code, old, evidence, observed_at=checked)
    progress = collector.monthly.Progress('dividend-fees', at, lambda: None)
    assert progress.claim([code, '023613'])
    if claim == 'deferred':
        progress.defer([code])
    due = {'023613': {code, '023613'}}
    assert collector._recover_archived_fees(env['store'], lambda: None, lambda: None,
        progress=progress, due_codes=due) == 1
    saved = store.latest_revision('FEE', code, collector.utc_now())
    assert saved.payload['comprehensive_parser_version'] == PAGE_BREAK_VERSION
    assert saved.payload['comprehensive_rate'] == '0.88'
    assert saved.evidence_id == evidence.pk
    from pam.backup.dividend_data import validate_originals
    monkeypatch.setattr('pam.market.fund_announcements.extract_pdf', lambda body: text)
    validate_originals({'market_dividenddatarevision': {r.pk: r for r in (previous, saved)}}, env['store'].read)
    if claim != 'current':
        assert not progress.complete(code) and due['023613'] == {code, '023613'}
        return
    assert progress.complete(code) and not progress.complete('023613')
    assert due['023613'] == {'023613'}
    assert progress.due(code, changed='new-publication')
    assert progress.claim([code], recheck={code})
    assert collector._recover_archived_fees(env['store'], lambda: None, lambda: None, progress=progress) == 0
    assert progress.complete(code)


def test_saturday_parent_cap_defers_18_shares_without_spending_request_budget(env, setup_collector, monkeypatch):
    from pam.market.dividend_live_nav import catalog

    collector, _, _ = setup_collector
    scope = catalog()
    parents = (*sorted(scope['parents'])[:13], '021375', '021707', '022144', '023746',
               '025388', '026671', '027137', '027705', '028257', '029088')
    shares = {code: item for code, item in scope['shares'].items() if item['parent_code'] in parents}
    remaining = {code for code, item in shares.items() if item['parent_code'] in parents[14:]}
    assert len(remaining) == 18
    slot = SLOT.replace(month=12, day=26, hour=6)
    monkeypatch.setattr('pam.jobs.formal_collection_scope.formal_policy_active', lambda: True)
    reader = Reader({p: [] for p in parents})
    reader.fetched_at = slot + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={p: {} for p in parents}, shares=shares))
    monkeypatch.setattr(collector.monthly, 'active', lambda _: True)
    monkeypatch.setattr(collector.weekly, 'staggered_active_at', lambda _: True)
    monkeypatch.setattr(collector.monthly.calendar, 'require_live_setting', lambda: None)
    old = collector.monthly.Progress('dividend-fees', slot - timedelta(days=7), lambda: None)
    assert old.claim(sorted(shares))
    args = dict(parents=parents, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=reader)
    result = collector.run_collection(slot=slot, **args)
    assert result['failed'] == 0 and result['attempted'] < collector.MAX_REQUESTS_PER_SLOT
    assert len(reader.calls) == collector.MAX_PARENTS_PER_SLOT == 14
    assert result['deferred'] == 18 and result['monthly_pending'] == len(shares)
    items = old.read()['items']
    assert {c for c in shares if items[c].get('deferred_day') == '2026-12-26'} == remaining
    assert all(items[c]['attempt_day'] == '2026-12-19' and items[c]['debt'] for c in remaining)
    assert collector.run_collection(slot=slot, **args)['attempted'] == 0
    assert old.read()['items'] == items


def test_duplicate_full_scope_slot_cannot_rotate_into_a_second_parent_batch(env, setup_collector, monkeypatch):
    collector, _, _ = setup_collector
    complete = collector.catalog()
    parents = ('009051', '012643', '016858')
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={code: {} for code in parents}, shares=complete['shares']))
    monkeypatch.setattr(collector, 'MAX_PARENTS_PER_SLOT', 1)
    reader = Reader({code: [] for code in parents})
    run(collector, env, reader, parents=parents)
    result = run(collector, env, reader, parents=parents)
    assert result['attempted'] == 0
    assert reader.calls == [('summary', '009051', 0)]


@pytest.mark.parametrize('monthly', [False, True])
def test_unmeasured_fee_is_pending_without_false_parser_or_round_failure(env, setup_collector, monkeypatch, monthly):
    from pam.market.fund_return_models import FundReturnResult
    collector, _, revisions = setup_collector
    from pam.market.dividend_live_nav import catalog
    complete = catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={'021707': complete['parents']['021707']},
        shares={code: row for code, row in complete['shares'].items() if row['parent_code'] == '021707'}))
    source = next(row for row in json.loads((FIXTURES / 'provenance.json').read_text(
        encoding='utf-8'))['records'] if row['code'] == '021707')
    row = dict(source['row'], reportCode='FA010080', tableName='PDF')
    monkeypatch.setattr(collector, 'extract_pdf', lambda body:
                        (FIXTURES / '021707.txt').read_text(encoding='utf-8'))
    if monthly:
        monkeypatch.setattr(collector.monthly, 'active', lambda slot: True)
        monkeypatch.setattr(collector.monthly, 'regular_fee_slot', lambda *args: True)
        monkeypatch.setattr(collector.monthly.calendar, 'require_live_setting', lambda: None)
    reader = Reader({'021707': [row]})
    result = run(collector, env, reader, parents=('021707',))
    assert result['published'] == 0
    assert result['pending'] == 1
    assert result['failed'] == 0
    assert revisions['021707']['reason'] == 'EID_COMPREHENSIVE_NOT_MEASURED'
    if monthly:
        progress = collector.monthly.Progress('dividend-fees', SLOT, None)
        assert progress.complete('021707')
        assert progress.due('021707', changed='new-publication')
    pdf = FundReturnResult.objects.get(evidence__request_url__contains='instanceid=')
    assert pdf.status == 'UNCHANGED'
    assert pdf.reason == 'FUND_RETURN_DIVIDEND_FEE_NOT_AVAILABLE'
    assert pdf.evidence_id is not None
    assert env['store'].read(pdf.evidence.body_id) == b'%PDF-original'
    assert FundReturnResult.objects.get(attempt__request_key='dividend-fee/round').status == 'UNCHANGED'
    assert not FundReturnResult.objects.filter(status='FAILED').exists()
    later = SLOT + timedelta(hours=1)
    reader.fetched_at = later + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    result = collector.run_collection(slot=later, parents=('021707',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)
    if monthly:
        assert result['attempted'] == 0
        assert result['monthly_pending'] == 1
        assert progress.complete('021707') and not progress.complete('021708')
        return
    assert result['pending'] == 1
    assert result['published'] == 0
    assert result['failed'] == 0
    assert result['cached'] == 1
    assert len(revisions) == 1
    assert not FundReturnResult.objects.filter(status='FAILED').exists()
    assert not FundReturnResult.objects.filter(status='SUCCEEDED',
                                               evidence__request_url__contains='instanceid=').exists()


def test_five_rounds_give_all_67_parents_an_initial_check(env, setup_collector, monkeypatch):
    collector, _, _ = setup_collector
    parents = tuple(f'{number:06d}' for number in range(1, 68))
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={code: {} for code in parents}, shares={}))
    reader = Reader({code: [] for code in parents})
    for index in range(5):
        slot = SLOT + timedelta(hours=index)
        reader.fetched_at = slot + timedelta(seconds=30)
        monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
        before = len(reader.calls)
        result = collector.run_collection(slot=slot, parents=parents, store=env['store'],
            guard=lambda: None, write_guard=lambda: None, transport=reader)
        assert result['attempted'] <= 32
        assert len(reader.calls) - before <= 14
    assert {code for kind, code, offset in reader.calls} == set(parents)


def test_expired_slot_never_claims_or_sends_a_request(env, setup_collector, monkeypatch):
    from pam.market.fund_return_models import FundReturnAttempt
    collector, row, _ = setup_collector
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(minutes=15))
    reader = Reader({'009051': [row]})
    with pytest.raises(ValueError, match='WINDOW_EXPIRED'):
        run(collector, env, reader)
    assert reader.calls == []
    assert FundReturnAttempt.objects.count() == 0


def test_incomplete_catalog_page_is_a_parse_failure_with_original(env, setup_collector):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    reader = Reader({'009051': [row]})
    reader.get = lambda request, guard: PublicResponse(
        json.dumps(dict(iTotalRecords=2, aaData=[row])).encode(), {},
        request.url.replace('https://', 'http://', 1), SLOT + timedelta(seconds=30))
    result = run(collector, env, reader)
    assert result['failed'] == 1
    assert revisions == {}
    failed = FundReturnResult.objects.get(status='FAILED', evidence__isnull=False)
    assert b'"iTotalRecords": 2' in env['store'].read(failed.evidence.body_id)


def test_public_request_catalogue_and_fee_revision_integrate_without_admission_stubs(env, monkeypatch):
    from pam.market import dividend_fee_collection as collector
    from pam.market.dividend_live_nav import catalog
    from pam.market.dividend_data_store import latest_revision
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnResult

    complete = catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={'009051': complete['parents']['009051']},
        shares={code: row for code, row in complete['shares'].items() if row['parent_code'] == '009051'}))
    monkeypatch.setattr(collector.dividend_fee_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(seconds=30))
    monkeypatch.setattr(collector, 'extract_pdf', lambda body:
                        (FIXTURES / '009051.txt').read_text(encoding='utf-8'))
    source = json.loads((FIXTURES / 'provenance.json').read_text(encoding='utf-8'))['records'][0]
    row = dict(source['row'], reportCode='FA010080', tableName='PDF')
    reader = Reader({'009051': [row]})
    result = run(collector, env, reader)
    assert result['published'] == 1
    revision = latest_revision('FEE', '009051', SLOT + timedelta(minutes=1))
    assert revision.payload['comprehensive_rate'] == '0.2'
    assert revision.payload['catalog_row']['uploadInfoId'] == 1549489
    assert revision.payload['document_sha256'] == revision.evidence.body_id
    assert revision.payload['document_url'] == revision.evidence.request_url
    assert env['store'].read(revision.evidence.body_id) == b'%PDF-original'
    assert DividendDataRevision.objects.filter(kind='FEE').count() == 1
    assert FundReturnResult.objects.filter(status='FAILED').count() == 0


def test_request_budget_defers_incomplete_latest_group_without_publishing_partial_fees(env, setup_collector, monkeypatch):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    monkeypatch.setattr(collector, 'MAX_REQUESTS_PER_SLOT', 2)
    second = dict(row, uploadInfoId=1549490)
    reader = Reader({'009051': [row, second]})
    result = run(collector, env, reader)
    assert result['attempted'] == 2
    assert result['published'] == 0
    assert revisions == {}
    deferred = FundReturnResult.objects.get(evidence__request_url__contains='instanceid=')
    assert (deferred.status, deferred.reason) == ('UNCHANGED', 'FUND_RETURN_DIVIDEND_FEE_BUDGET_DEFERRED')

@pytest.mark.parametrize('ambiguous', [False, True])
def test_offline_december_mixed_advisory_needs_unique_latest_directory(env, monkeypatch, ambiguous):
    from pam.market import archive_replay, dividend_fee_collection as collector
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    from tests.unit.test_dividend_fee_parser import december_advisory

    slot = SLOT.replace(month=12, day=26)
    monkeypatch.setattr('pam.jobs.formal_collection_scope.formal_policy_active', lambda: True)
    parents = ('021707', '022144', '023746')
    scope = collector.catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={p: scope['parents'][p] for p in parents},
        shares={c: s for c, s in scope['shares'].items() if s['parent_code'] in parents}))
    monkeypatch.setattr(collector.dividend_fee_scope, 'enabled', lambda: True)
    monkeypatch.setattr(collector.dividend_fee_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(collector, 'utc_now', lambda: slot + timedelta(seconds=30))
    texts, rows, bodies = {}, {}, {}
    for parent in parents:
        text, row = december_advisory(parent)
        rows[parent] = [row]
        if ambiguous and parent == '022144':
            rows[parent].append(dict(row, uploadInfoId=1700000))
        for item in rows[parent]:
            body = b'%PDF-' + str(item['uploadInfoId']).encode()
            bodies[item['uploadInfoId']] = body
            texts[body] = text
    reader = Reader(rows, bodies)
    reader.fetched_at = collector.utc_now()
    monkeypatch.setattr(collector, 'extract_pdf', texts.__getitem__)
    with monkeypatch.context() as old:
        old.setattr(collector, 'advisory_fee_scope', lambda *a, **kw: None)
        result = collector.run_collection(slot=slot, parents=parents, store=env['store'],
            guard=lambda: None, write_guard=lambda: None, transport=reader)
        assert result['failed'] == len(bodies)
    assert not DividendDataRevision.objects.exists()
    attempts = FundReturnAttempt.objects.count()
    monkeypatch.setattr(collector, 'utc_now', lambda: slot + timedelta(minutes=20))
    monkeypatch.setattr('pam.market.eid_transport.EIDHTTP.get', lambda *a, **kw: pytest.fail('unexpected HTTP'))
    for expected in (0 if ambiguous else 2, 0):
        result = archive_replay.replay_archived_parses(store=env['store'], guard=lambda: None)
        assert result['dividend']['published'] == expected
    assert set(DividendDataRevision.objects.values_list('key', flat=True)) == (
        set() if ambiguous else {'022144', '022145'})
    assert FundReturnAttempt.objects.count() == attempts
    assert FundReturnResult.objects.filter(status='FAILED',
        reason='FUND_RETURN_DIVIDEND_FEE_IDENTITY_UNRESOLVED').count() == len(bodies)


def test_december_empty_updates_recheck_archived_initial_pdfs_per_parent(env, monkeypatch):
    from pam.api.collection_lane_health import _dividend_fee_month_complete
    from pam.market import dividend_fee_collection as collector
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_data_store import current_fee_payloads, verified_fee
    from pam.market.fund_return_models import FundReturnResult
    from pam.market.fund_return_store import archive_evidence
    from tests.unit.test_dividend_fee_parser import combined_summary, december_advisory

    slot = SLOT.replace(month=12, day=26)
    monkeypatch.setattr('pam.jobs.formal_collection_scope.formal_policy_active', lambda: True)
    now = slot + timedelta(seconds=30)
    initial = ('025432', '025570', '026671', '028257', '029088')
    parents = ('022144', *initial)
    scope = collector.catalog()
    shares = {k: v for k, v in scope['shares'].items() if v['parent_code'] in parents}
    monkeypatch.setattr(collector, 'catalog', lambda: dict(
        parents={p: scope['parents'][p] for p in parents}, shares=shares))
    monkeypatch.setattr(collector.dividend_fee_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(collector.monthly, 'active', lambda slot: True)
    monkeypatch.setattr(collector.monthly, 'regular_fee_slot', lambda *args: True)
    monkeypatch.setattr(collector.monthly.calendar, 'require_live_setting', lambda: None)
    monkeypatch.setattr(collector, 'utc_now', lambda: now)
    assert collector.dividend_fee_scope.catalog_extension() is None
    rows, documents, calls = {}, {}, []
    for parent in parents:
        codes = sorted(c for c, v in shares.items() if v['parent_code'] == parent)
        if parent in initial:
            name = shares[parent]['share_name'][:-1]
            tables = ''.join(f'{name}{kind}\n基金运作综合费率（年化）\n{rate}%\n'
                             for kind, rate in [('A', '0.4'), ('C', '0.6')])
            text, row = combined_summary(name, codes, tables if parent != '028257' else '无。')
            text = text.replace('2026年', '2025年')
            row.update(reportCode='FA010070', tableName='PDF', uploadInfoId=int(parent),
                       reportSendDate='2025-10-20')
        else:
            text, row = december_advisory(parent)
        rows[parent] = row
        body = b'%PDF-' + parent.encode()
        documents[body] = text
        evidence = archive_evidence(body=body, url=collector.document_url(str(row['uploadInfoId'])),
            captured_at=SLOT if parent in initial else slot - timedelta(days=2),
            store=env['store'], write_guard=lambda: None)
        if parent in initial:
            for code in codes:
                fee = collector.parse_fee(code, text, row=row, body_sha256=evidence.body_id)
                assert verified_fee(fee)
                collector.publish_revision('FEE', code, fee, evidence, observed_at=SLOT)

    class DirectoryOnly:
        def get(self, request, *, guard):
            guard()
            assert request.kind == 'summary' and request.end == slot.date()
            calls.append((request.code, request.report_type))
            if request.report_type == 'FA010070':
                assert request.code in initial and request.start == collector.FEE_HISTORY_START
            else:
                assert request.start == slot.date() - timedelta(days=366)
            row = rows[request.code]
            batch = [row] if row['reportCode'] == request.report_type else []
            return PublicResponse(json.dumps(dict(iTotalRecords=len(batch), aaData=batch)).encode(), {},
                                  request.url.replace('https://', 'http://', 1), now)

    monkeypatch.setattr(collector, 'extract_pdf', documents.__getitem__)
    previous = collector.monthly.Progress('dividend-fees', slot - timedelta(days=1), lambda: None)
    assert previous.claim(sorted(shares))
    result = collector.run_collection(slot=slot, parents=parents, store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=DirectoryOnly())
    assert sorted(calls) == sorted([(p, 'FA010080') for p in parents] + [(p, 'FA010070') for p in initial])
    assert result['cached'] == len(parents) and result['attempted'] == len(calls)
    assert result['failed'] == result['monthly_pending'] == 0
    assert result['status'] == 'COMPLETED' and result['published'] == 2
    assert DividendDataRevision.objects.count() == len(shares)
    receipts = FundReturnResult.objects.filter(attempt__slot_at=slot, status='UNCHANGED', reason__in=(
        'FUND_RETURN_DIVIDEND_FEE_PARSED', 'FUND_RETURN_DIVIDEND_FEE_NOT_AVAILABLE'))
    assert {r.attempt.request_key.split('/')[-1] for r in receipts} == set(shares)
    current = current_fee_payloads(now)
    assert set(current) == set(shares) and all(map(verified_fee, current.values()))
    assert _dividend_fee_month_complete(current, now, read_progress=False)
    progress = collector.monthly.Progress('dividend-fees', slot, lambda: None)
    assert all(progress.complete(code) for code in shares)
    assert all(progress.read()['items'][code]['debt'] is False for code in shares)
    # Simulate an interrupted progress write. Same-month per-share receipts
    # prove the recheck even though the accepted revisions are from November.
    assert progress.claim(sorted(shares), recheck=set(shares))
    assert not _dividend_fee_month_complete(current, now)
    assert collector._recover_archived_fees(env['store'], lambda: None, lambda: None, progress=progress) == 0
    assert _dividend_fee_month_complete(current, now)


@pytest.mark.parametrize('paged', [False, True])
def test_extended_target_uses_both_catalogues_and_latest_exact_share_from_all_dates(env, monkeypatch, paged):
    from urllib.parse import parse_qs, urlsplit
    from pam.market import dividend_fee_collection as collector
    from pam.market import dividend_fee_scope
    from pam.market.dividend_data_store import latest_revision
    from pam.market.dividend_live_nav import catalog
    from pam.market.fund_return_models import FundReturnResult

    code = '009052'
    parent = '009051'
    original = json.loads((FIXTURES / 'provenance.json').read_text(encoding='utf-8'))['records']
    a_row, c_row = original[0]['row'], original[1]['row']
    initial = dict(c_row, reportCode='FA010070', reportSendDate='2024-08-11', uploadInfoId=99020)
    older = dict(c_row, reportSendDate='2023-08-11', uploadInfoId=99021)
    clock = [SLOT + timedelta(seconds=30)]
    source = {('FA010080', parent): [older, a_row], ('FA010070', parent): [initial]}
    requests = []
    if paged:
        source['FA010080', parent] += [dict(a_row, uploadInfoId=99500 + i) for i in range(19)]
        monkeypatch.setattr(collector, 'MAX_REQUESTS_PER_SLOT', 1)

    class CatalogWire:
        blocked = False

        def get(self, request, *, guard):
            guard()
            url = request.url.replace('https://', 'http://', 1)
            if request.kind == 'summary':
                values = {v['name']: v['value'] for v in json.loads(parse_qs(urlsplit(url).query)['aoData'][0])}
                assert values['startUploadDate'] == '1970-01-01'
                rows = source[(values['reportType'], request.code)]
                requests.append((values['reportType'], request.offset))
                body = json.dumps(dict(iTotalRecords=len(rows), aaData=rows[request.offset:request.offset + 20])).encode()
            else:
                requests.append(request.offset)
                body = b'%PDF-latest-C'
            return PublicResponse(body, {}, url, clock[0])

    scope = catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={parent: scope['parents'][parent]},
        shares={k: v for k, v in scope['shares'].items() if v['parent_code'] == parent}))
    monkeypatch.setattr(dividend_fee_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(collector.monthly, 'active', lambda slot: True)
    monkeypatch.setattr(collector.monthly.calendar, 'require_live_setting', lambda: None)
    monkeypatch.setattr(collector, 'utc_now', lambda: clock[0])
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: (FIXTURES / '009052.txt').read_text(
        encoding='utf-8').replace('2026年', '2024年'))
    monkeypatch.setattr(dividend_fee_scope, 'catalog_extension', lambda: dict(recheck_shares=[code]), raising=False)
    args = dict(parents=(parent,), store=env['store'], guard=lambda: None, write_guard=lambda: None,
                transport=CatalogWire())
    for i in range(4 if paged else 1):
        slot = SLOT + timedelta(hours=i)
        clock[0] = slot + timedelta(seconds=30)
        result = collector.run_collection(slot=slot, target_codes=(code,), **args)
        if paged:
            assert result['attempted'] == 1 and result['failed'] == 0
            assert result['recheck_remaining'] == (0 if i == 3 else 1)
    assert result['published'] == 1 and result['failed'] == 0
    expected = [('FA010080', 0)] + ([('FA010080', 20)] if paged else []) + [('FA010070', 0), 99020]
    assert requests == expected
    fee = latest_revision('FEE', code, clock[0])
    assert fee.payload['publication_date'] == initial['reportSendDate']
    assert fee.payload['catalog_row']['reportCode'] == 'FA010070'
    assert latest_revision('FEE', parent, clock[0]) is None
    assert FundReturnResult.objects.filter(attempt__request_key__endswith='/' + code, status='SUCCEEDED').exists()
    clock[0] += timedelta(hours=1)
    repeated = collector.run_collection(slot=slot + timedelta(hours=1), target_codes=(code,), **args)
    assert repeated['attempted'] == repeated['recheck_remaining'] == 0


def test_combined_parser_failure_is_recorded_only_against_the_affected_share(env, setup_collector, monkeypatch):
    from pam.market.dividend_live_nav import catalog
    from pam.market.fund_return_models import FundReturnResult
    collector, _, revisions = setup_collector
    parent = '020456'
    scope = catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={parent: scope['parents'][parent]},
        shares={k: v for k, v in scope['shares'].items() if v['parent_code'] == parent}))
    row = next(rec['row'] for rec in json.loads((FIXTURES / 'provenance.json').read_text(
        encoding='utf-8'))['records'] if rec['code'] == parent)
    monkeypatch.setattr(collector, 'extract_pdf', lambda _: (FIXTURES / '020456.txt').read_text(encoding='utf-8'))
    parse = collector.parse_fee
    def one_failure(code, *args, **kwargs):
        if code == '020457':
            raise ValueError('layout')
        return parse(code, *args, **kwargs)
    monkeypatch.setattr(collector, 'parse_fee', one_failure)
    result = run(collector, env, Reader({parent: [row]}), parents=(parent,))
    assert result['failed'] == 1 and set(revisions) == {parent, '024611'}
    failed = FundReturnResult.objects.get(reason='FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED')
    assert failed.attempt.request_key.endswith('/020457')
    assert FundReturnResult.objects.filter(attempt__request_key__endswith='/024611', status='SUCCEEDED').exists()

def test_agreeing_same_day_combined_and_single_share_pdfs_prefer_exact_class_and_retain_both_receipts(
        env, setup_collector, monkeypatch):
    from pam.market.dividend_live_nav import catalog
    from pam.market.fund_return_models import FundReturnResult
    collector, _, revisions = setup_collector
    parent = '020456'
    scope = catalog()
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={parent: scope['parents'][parent]},
        shares={k: v for k, v in scope['shares'].items() if v['parent_code'] == parent}))
    row = next(rec['row'] for rec in json.loads((FIXTURES / 'provenance.json').read_text(
        encoding='utf-8'))['records'] if rec['code'] == parent)
    merged = (FIXTURES / '020456.txt').read_text(encoding='utf-8')
    fees = (FIXTURES / '009051.txt').read_text(encoding='utf-8').split('基金销售相关费用', 1)[1]
    single = ('红利指数联接基金（A类份额）基金产品资料概要更新\n送出日期：2026年9月30日\n'
              '本概要提供本基金的重要信息。一、产品概况 下属基金代码 020456 交易币种 人民币\n'
              '二、投资信息\n三、基金销售相关费用' + fees.replace('0.20%', '0.67%'))
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: single if body == b'%PDF-single' else merged)
    extra = dict(row, uploadInfoId=993451, reportName='红利指数联接基金（A类份额）基金产品资料概要更新')
    result = run(collector, env, Reader({parent: [row, extra]}, {993451: b'%PDF-single'}), parents=(parent,))
    assert result['failed'] == 0
    assert revisions[parent]['comprehensive_rate'] == '0.67'
    assert revisions[parent]['catalog_row']['uploadInfoId'] == 993451
    assert FundReturnResult.objects.filter(attempt__request_key__endswith='/' + parent,
        reason='FUND_RETURN_DIVIDEND_FEE_PARSED').count() == 2
