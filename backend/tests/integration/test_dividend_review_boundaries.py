from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from pam.market.http import PublicResponse
from tests.collector.test_dividend_live_collection import SLOT, detail, Reader
from tests.collector.test_retention_foundation import env, market_template


def test_nav_crossing_slot_deadline_keeps_raw_but_publishes_no_business_data(env, monkeypatch):
    from pam.market import dividend_live_collection as c, dividend_live_scope
    from pam.market.dividend_live_nav import new_codes
    from pam.market.models import Observation, DividendDataRevision
    from pam.market.fund_return_models import FundReturnResult, FundReturnEvidence
    clock = [SLOT]
    monkeypatch.setattr(c, 'utc_now', lambda: clock[0])
    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    class Late(Reader):
        def get(self, request, *, guard):
            value = super().get(request, guard=guard)
            clock[0] = SLOT + timedelta(minutes=16)
            return value
    result = c.run_collection(slot=SLOT, codes=new_codes(), store=env['store'], owners=env['owners'],
        guard=lambda: None, write_guard=lambda: None, transport=Late(detail('009051')))
    assert result['failed'] == 1
    assert Observation.objects.count() == 0
    assert DividendDataRevision.objects.count() == 0
    assert FundReturnEvidence.objects.count() == 1
    assert FundReturnResult.objects.get().status == 'FAILED'


def test_overlap_original_nav_source_is_visible_in_dividend_projection(env, monkeypatch):
    from pam.market.fund_live_nav import resolve_live_nav_contract
    from pam.market.registry import register_source
    from pam.market.evidence import archive
    from pam.market.contracts import NAV
    from pam.market.observations import accept
    from pam.market.dividend_research import live_research_snapshot
    monkeypatch.setattr('django.utils.timezone.now', lambda: SLOT)
    contract = resolve_live_nav_contract('021707')
    source = register_source(contract.spec)
    day = SLOT.date() - timedelta(days=1)
    evidence = archive(source, env['store'], b'original accepted official NAV fixture',
        fetched_at=SLOT, mime_type=contract.spec.mime_types[0], request_path=contract.spec.paths[0],
        parser_version=contract.parser, as_of_date=day)
    accept(source, evidence, NAV('021707', contract.share_class, 'CNY', day, Decimal('1.2'), None), observed_on=SLOT.date())
    row = next(s for p in live_research_snapshot()['records'] for s in p['shares'] if s['code'] == '021707')
    assert row['live_nav']['status'] == 'ACCEPTED'
    assert row['live_nav']['unit_nav'] == '1.2'


def test_failed_new_summary_check_marks_existing_fee_unverified(env, monkeypatch):
    import json
    from pathlib import Path
    from hashlib import sha256
    from pam.market.dividend_fee_parser import parse_fee
    from pam.market.dividend_data_store import publish_revision
    from pam.market.fund_return_store import archive_evidence
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    from pam.market.dividend_research import live_research_snapshot
    fixtures = Path(__file__).parents[1] / 'fixtures/dividend_fees'
    origin = json.loads((fixtures/'provenance.json').read_bytes())['records'][0]
    code, row = origin['code'], origin['row']
    body = b'%PDF-previous accepted summary'
    payload = parse_fee(code, (fixtures/(code+'.txt')).read_text(encoding='utf-8'),
        row=row, body_sha256=sha256(body).hexdigest())
    original = archive_evidence(body=body, url=payload['document_url'], captured_at=SLOT,
                               store=env['store'], write_guard=lambda: None)
    publish_revision('FEE', code, payload, original, observed_at=SLOT)
    later = SLOT + timedelta(seconds=10)
    monkeypatch.setattr('django.utils.timezone.now', lambda: later)
    attempt = FundReturnAttempt.objects.create(request_key='dividend-fee/document/'+row['fundCode']+'/new/'+code,
        slot_at=SLOT, claimed_at=SLOT+timedelta(seconds=1))
    evidence = archive_evidence(body=b'%PDF-new summary unreadable',
        url='http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1999999',
        captured_at=later, store=env['store'], write_guard=lambda: None)
    FundReturnResult.objects.create(attempt=attempt, evidence=evidence, completed_at=later,
        status='FAILED', reason='FUND_RETURN_DIVIDEND_FEE_PARSE_FAILED')
    current = next(s for p in live_research_snapshot()['records'] for s in p['shares'] if s['code'] == code)
    assert current['fee']['comprehensive_rate'] is None
    assert current['fee']['reason'] == 'LATEST_SUMMARY_CHECK_FAILED'

    # A subsequent check of the identical archived PDF may reuse its bytes.
    later_check = later + timedelta(seconds=3)
    monkeypatch.setattr('django.utils.timezone.now', lambda: later_check)
    retry = FundReturnAttempt.objects.create(
        request_key='dividend-fee/document/'+row['fundCode']+'/checked/'+code,
        slot_at=later_check, claimed_at=later_check)
    FundReturnResult.objects.create(attempt=retry, evidence=original, completed_at=later_check,
        status='UNCHANGED', reason='FUND_RETURN_DIVIDEND_FEE_PARSED')
    restored = next(s for p in live_research_snapshot()['records'] for s in p['shares'] if s['code'] == code)
    assert restored['fee']['comprehensive_rate'] == payload['comprehensive_rate']



def test_late_benchmark_failure_has_durable_result_without_value(env, monkeypatch):
    from pam.market import dividend_benchmark_collection as c
    from pam.market.models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnResult, FundReturnEvidence
    from tests.integration.test_dividend_benchmark_collection import Reader as BenchmarkReader, SLOT as BASE
    clock = [BASE + timedelta(seconds=30)]
    monkeypatch.setattr(c, 'utc_now', lambda: clock[0])
    monkeypatch.setattr(c, 'approved_codes', lambda: ('H00922',))
    class Late(BenchmarkReader):
        def get(self, request, *, guard):
            value = super().get(request, guard=guard)
            clock[0] = BASE + timedelta(minutes=16)
            return value
    result = c.run_collection(slot=BASE, periods=('2026Q3',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=Late())
    assert result['failed'] == 1 and result['published'] == 0
    assert DividendDataRevision.objects.count() == 0
    assert FundReturnEvidence.objects.count() == 1
    assert FundReturnResult.objects.get().status == 'FAILED'


def test_report_pdf_parsing_cannot_publish_after_window(env, monkeypatch, trial_collection_calendar):
    from pam.market import dividend_return_collection as c, dividend_return_scope
    from pam.market.dividend_live_nav import catalog
    from pam.market.dividend_return_models import DividendReturnObservation
    from pam.market.fund_return_models import FundReturnResult
    from tests.integration.test_dividend_return_collection import Reader as ReportReader, REPORT, SLOT as BASE
    scope = catalog()
    monkeypatch.setattr(c, 'catalog', lambda: dict(parents={'009051': scope['parents']['009051']},
        shares={code: s for code, s in scope['shares'].items() if s['parent_code'] == '009051'}))
    clock = [BASE + timedelta(seconds=30)]
    deadline = BASE + timedelta(minutes=50)
    monkeypatch.setattr(c, 'utc_now', lambda: clock[0])
    def extract(body):
        clock[0] = deadline
        return REPORT
    monkeypatch.setattr(c, 'extract_report_pdf', extract)
    monkeypatch.setattr(dividend_return_scope, 'require_live_setting', lambda: None)
    monkeypatch.setattr(dividend_return_scope, 'recheck_config', lambda: None)
    reader = ReportReader()
    result = c.run_collection(slot=BASE, parents=('009051',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)
    assert reader.calls == ['detail', 'document']
    assert result['failed'] == 1 and result['published'] == 0
    assert DividendReturnObservation.objects.count() == 0
    receipt = FundReturnResult.objects.get(attempt__request_key__startswith='dividend-parse/')
    assert receipt.status == 'FAILED' and receipt.reason == 'FUND_RETURN_DIVIDEND_PARSE_FAILED'
    assert receipt.evidence_id is not None and receipt.completed_at == deadline
