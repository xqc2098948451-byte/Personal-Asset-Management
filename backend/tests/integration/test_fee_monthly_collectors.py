"""Forward policy integration with real attempts, results and archived bytes."""
from datetime import timedelta
from pathlib import Path

import pytest

from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_fund_product_summary_collection import active, Wire, run
from tests.integration.test_dividend_fee_collection import setup_collector, Reader, SLOT


@pytest.fixture
def forward(monkeypatch):
    from pam.jobs import calendar_collection_policy as calendar
    from pam.market import fee_monthly_policy as monthly
    real_signal = monthly.version_signal
    monkeypatch.setattr(monthly, 'active', lambda at: True)
    monkeypatch.setattr(calendar, 'enabled', lambda: True)
    monkeypatch.setattr(calendar, 'active_at', lambda at: True)
    monkeypatch.setattr(calendar, 'require_live_setting', lambda: None)
    monkeypatch.setattr(calendar, 'domestic_state', lambda day: 'OPEN')
    monkeypatch.setattr(monthly, 'version_signal', lambda *a, **k:
        dict(status='UNKNOWN', changed=None, versions={}))
    return monthly, calendar, real_signal


def test_fund_existing_success_skips_month_and_retries_only_next_day(active, forward):
    _, clock = active
    clock[0] = clock[0].replace(day=9, hour=10)
    wire = Wire(clock)
    assert run(active, wire)['succeeded'] == 1
    clock[0] += timedelta(days=1)
    result = run(active, wire)
    assert result['attempted'] == 0
    assert result['monthly_pending'] == 0
    assert wire.requests == ['summary', 'document']


def test_fund_failure_spends_day_but_next_open_18_retries(active, forward):
    _, clock = active
    clock[0] = clock[0].replace(day=9, hour=10)
    wire = Wire(clock)
    def fail(*a, **k):
        raise ValueError('EID_SUMMARY_MISSING_OR_AMBIGUOUS')
    assert run(active, wire, collect=fail)['failed'] == 1
    clock[0] += timedelta(hours=1)
    assert run(active, wire)['attempted'] == 0
    clock[0] = clock[0].replace(day=10, hour=10)
    assert run(active, wire)['succeeded'] == 1


def test_fund_closed_unknown_signal_does_not_fetch_or_complete(active, forward, monkeypatch):
    _, clock = active
    clock[0] = clock[0].replace(day=9, hour=10)
    monkeypatch.setattr(forward[1], 'domestic_state', lambda day: 'UNKNOWN')
    wire = Wire(clock)
    result = run(active, wire)
    assert wire.requests == []
    assert result['monitor_unknown'] == 1
    assert result['monthly_pending'] == 1


@pytest.mark.parametrize('day, hour, domestic_state', [(26, 10, 'OPEN'), (29, 11, 'CLOSED')])
@pytest.mark.parametrize('minute, expected', [(14, 1), (15, 0)])
def test_fund_worker_honors_first_fifteen_minute_claim_limit(
        active, forward, monkeypatch, day, hour, domestic_state, minute, expected):
    from pam.jobs import collection_context, weekly_fund_policy as weekly

    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    # The database-bound evening fixture exercises the legacy claim window.
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    monkeypatch.setattr(forward[1], 'domestic_state', lambda _: domestic_state)
    _, clock = active
    at = clock[0].replace(day=day, hour=hour)
    clock[0] = at + timedelta(minutes=minute)
    monkeypatch.setattr(collection_context, 'utc_now', lambda: clock[0])
    wire = Wire(clock)
    with collection_context.worker_context('fund-fees', at, at + timedelta(minutes=50), lambda: None):
        result = run(active, wire)
    assert result['succeeded'] == expected
    assert wire.requests == (['summary', 'document'] if expected else [])
    if not expected:
        assert result['status'] == 'CLAIM_WINDOW_CLOSED'


def test_fund_changed_version_after_success_collects_once_on_closed_day(active, forward, monkeypatch):
    _, clock = active
    clock[0] = clock[0].replace(day=9, hour=10)
    wire = Wire(clock)
    run(active, wire)
    clock[0] += timedelta(days=1)
    monkeypatch.setattr(forward[1], 'domestic_state', lambda day: 'CLOSED')
    monkeypatch.setattr(forward[0], 'version_signal', lambda *a, **k:
        dict(status='VERSION_IDENTITIES', changed='version-2', versions={}))
    assert run(active, wire)['succeeded'] == 1
    clock[0] += timedelta(hours=1)
    assert run(active, wire)['attempted'] == 0


def test_dividend_month_success_skips_pdf_and_monthly_partial_stays_pending(env, setup_collector, forward, monkeypatch):
    collector, row, _ = setup_collector
    reader = Reader({'009051': [row]})
    kwargs = dict(parents=('009051',), store=env['store'], guard=lambda: None,
                  write_guard=lambda: None, transport=reader)
    first = collector.run_collection(slot=SLOT, **kwargs)
    missing = len(collector.catalog()['shares']) - 1
    assert first['monthly_pending'] == missing
    later = SLOT + timedelta(days=1)
    reader.fetched_at = later + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    # Fail if an already successful exact share is re-parsed on the next day.
    original = collector.parse_fee
    monkeypatch.setattr(collector, 'parse_fee', lambda code, *a, **k:
        pytest.fail('successful share parsed again') if code == '009051' else original(code, *a, **k))
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: pytest.fail('completed document extracted again'))
    result = collector.run_collection(slot=later, **kwargs)
    assert result['monthly_pending'] == missing


def test_dividend_forward_window_accepts_16_minutes(env, setup_collector, forward, monkeypatch):
    collector, _, _ = setup_collector
    monkeypatch.setattr(forward[1], 'effective_deadline', lambda lane, slot: slot + timedelta(minutes=50))
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(minutes=16))
    # Empty work proves both inner/outer guards without new network.
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={}, shares={}))
    result = collector.run_collection(slot=SLOT, parents=(), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=Reader({}))
    assert result['attempted'] == 0


@pytest.mark.parametrize('scheduled_slot', [SLOT, SLOT.replace(day=29, hour=7)])
def test_dividend_monthly_fee_publishes_under_scheduler_wire_fence(
        env, setup_collector, forward, monkeypatch, scheduled_slot):
    from pam.core.transactions import require_short_write_transaction, run_short_write
    from pam.market import dividend_data_store
    from pam.market.fund_return_models import FundReturnResult

    collector, row, _ = setup_collector
    monkeypatch.setattr(collector, 'publish_revision', dividend_data_store.publish_revision)
    monkeypatch.setattr(collector, 'latest_revision', dividend_data_store.latest_revision)
    reader = Reader({'009051': [row]})
    if scheduled_slot != SLOT:
        from pam.jobs import weekly_fund_policy as weekly
        monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
        monkeypatch.setattr(forward[1], 'domestic_state', lambda _: 'CLOSED')
        reader.fetched_at = scheduled_slot + timedelta(seconds=30)
        monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    result = collector.run_collection(slot=scheduled_slot, parents=('009051',), store=env['store'],
        guard=lambda: run_short_write(lambda: None), write_guard=require_short_write_transaction,
        transport=reader)
    fee = dividend_data_store.latest_revision('FEE', '009051', reader.fetched_at)
    assert result['published'] == 1 and result['failed'] == 0
    assert result['monthly_pending'] == len(collector.catalog()['shares']) - 1
    assert fee.payload['comprehensive_rate'] == '0.2'
    assert FundReturnResult.objects.filter(reason='FUND_RETURN_DIVIDEND_FEE_PARSED').exists()


def test_regressed_dividend_document_never_completes_month(env, setup_collector, forward):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    revisions['009051'] = dict(publication_date='2026-10-01')
    result = collector.run_collection(slot=SLOT,parents=('009051',),store=env['store'],
        guard=lambda:None,write_guard=lambda:None,transport=Reader({'009051':[row]}))
    assert result['monthly_pending'] == len(collector.catalog()['shares'])
    assert result['failed'] > 0
    assert FundReturnResult.objects.filter(attempt__request_key__endswith='/009051', status='FAILED',
        reason='FUND_RETURN_DIVIDEND_FEE_CATALOG_REGRESSION').exists()


def test_bounded_dividend_batch_defers_only_unselected_shares_and_rotates(env, setup_collector, forward, monkeypatch):
    collector, _, _ = setup_collector
    identity = collector.catalog()['shares']['009051']
    parents = ('009051','012643','016858')
    monkeypatch.setattr(collector,'catalog',lambda:dict(parents={p:{} for p in parents},
        shares={p:dict(identity,parent_code=p) for p in parents}))
    monkeypatch.setattr(collector,'MAX_PARENTS_PER_SLOT',1)
    reader = Reader({p:[] for p in parents})
    kwargs = dict(parents=parents,store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    result = collector.run_collection(slot=SLOT,**kwargs)
    assert result['status']=='PENDING' and result['monthly_pending']==3
    assert result['attempted'] < collector.MAX_REQUESTS_PER_SLOT and result['deferred'] == 2
    items = forward[0].Progress('dividend-fees', SLOT, None).read()['items']
    assert items['009051'] == dict(attempt_day='2026-11-08', debt=True)
    for parent in parents[1:]:
        assert items[parent] == dict(deferred_day='2026-11-08', debt=True)
    assert reader.calls == [('summary','009051',0)]
    later = SLOT + timedelta(hours=1)
    reader.fetched_at=later+timedelta(seconds=30)
    monkeypatch.setattr(collector,'utc_now',lambda:reader.fetched_at)
    assert collector.run_collection(slot=later,**kwargs)['deferred'] == 1
    assert reader.calls == [('summary','009051',0), ('summary','012643',0)]
    later = SLOT + timedelta(days=1)
    reader.fetched_at=later+timedelta(seconds=30)
    reader.blocked=True
    result = collector.run_collection(slot=later,**kwargs)
    assert reader.calls[-1] == ('summary','016858',0)
    assert result['status']=='PENDING' and result['monthly_pending']==3


def test_real_archived_metadata_changed_version_updates_completed_dividend_share(env, setup_collector, forward, monkeypatch):
    from pam.market import dividend_data_store
    from pam.market.fund_return_store import archive_evidence
    from pam.market.dividend_live_nav import catalog
    collector, row, _ = setup_collector
    full = collector.catalog()
    monkeypatch.setattr(collector,'catalog',lambda:dict(parents=full['parents'],shares={'009051':full['shares']['009051']}))
    monkeypatch.setattr(collector,'latest_revision',dividend_data_store.latest_revision)
    monkeypatch.setattr(collector,'publish_revision',dividend_data_store.publish_revision)
    reader = Reader({'009051':[row]})
    kwargs = dict(parents=('009051',),store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    assert collector.run_collection(slot=SLOT,**kwargs)['monthly_pending'] == 0
    later = SLOT + timedelta(days=1)
    reader.fetched_at = later + timedelta(seconds=30)
    monkeypatch.setattr(collector,'utc_now',lambda:reader.fetched_at)
    monkeypatch.setattr(forward[1],'domestic_state',lambda day:'CLOSED')
    # Restore the real signal reader; this test must discover the immutable
    # metadata archive instead of injecting a synthetic changed notification.
    monkeypatch.setattr(forward[0],'version_signal',forward[2])
    before = len(reader.calls)
    assert collector.run_collection(slot=later,**kwargs)['attempted'] == 0
    assert len(reader.calls) == before
    later += timedelta(hours=1)
    reader.fetched_at = later + timedelta(seconds=30)
    fund_id = catalog()['parents']['009051']['eid_fund_id']
    archive_evidence(body=b'<tr><td>2026-08-11</td><td><a href="instance_show_pdf_id.do?instanceid=991122">' +
        '基金产品资料概要更新'.encode() + b'</a></td></tr>',url='http://eid.csrc.gov.cn/fund/disclose/fund_detail.do?fundId='+fund_id,
        captured_at=later-timedelta(seconds=1),store=env['store'],write_guard=lambda:None)
    reader.rows={'009051':[dict(row,uploadInfoId=991122)]}
    result = collector.run_collection(slot=later,**kwargs)
    assert result['published'] == 1
    assert result['monthly_pending'] == 0
    assert dividend_data_store.latest_revision('FEE','009051',reader.fetched_at).payload['catalog_row']['uploadInfoId']==991122


def test_existing_month_legacy_unchanged_verification_counts_per_real_document(env, setup_collector, forward, monkeypatch):
    from pam.market import dividend_data_store
    from pam.market.fund_return_models import FundReturnResult
    collector,row,_ = setup_collector
    full=collector.catalog()
    monkeypatch.setattr(collector,'catalog',lambda:dict(parents=full['parents'],shares={'009051':full['shares']['009051']}))
    monkeypatch.setattr(collector,'latest_revision',dividend_data_store.latest_revision)
    monkeypatch.setattr(collector,'publish_revision',dividend_data_store.publish_revision)
    reader=Reader({'009051':[row]})
    kwargs=dict(parents=('009051',),store=env['store'],guard=lambda:None,write_guard=lambda:None,transport=reader)
    # Publish in October and perform a real unchanged check in November under
    # the legacy collector; no new FEE revision is published on that check.
    first=SLOT.replace(month=10,day=30)
    reader.fetched_at=first+timedelta(seconds=30)
    monkeypatch.setattr(collector,'utc_now',lambda:reader.fetched_at)
    monkeypatch.setattr(forward[0],'active',lambda at:False)
    assert collector.run_collection(slot=first,**kwargs)['published']==1
    reader.fetched_at=SLOT+timedelta(seconds=30)
    assert collector.run_collection(slot=SLOT,**kwargs)['published']==0
    assert FundReturnResult.objects.filter(status='UNCHANGED',reason='FUND_RETURN_DIVIDEND_FEE_PARSED').exists()
    later=SLOT+timedelta(days=1)
    monkeypatch.setattr(forward[0],'active',lambda at:True)
    monkeypatch.setattr(forward[1],'active_at',lambda at:at>=later)
    reader.fetched_at=later+timedelta(seconds=30)
    before=len(reader.calls)
    result=collector.run_collection(slot=later,**kwargs)
    assert result['monthly_pending']==0
    assert len(reader.calls)==before

def test_budget_limited_share_continues_next_hour_without_retrying_a_verified_sibling(
        env, setup_collector, forward, monkeypatch):
    from pam.market.fund_return_models import FundReturnResult
    collector, row, revisions = setup_collector
    sibling = dict(row, uploadInfoId=1549482, reportName=row['reportName'].replace('联接A', '联接C'))
    texts = {code: (Path(__file__).parents[1] / 'fixtures/dividend_fees' / (code + '.txt')).read_text(
        encoding='utf-8') for code in ('009051', '009052')}
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: texts[body.decode().split('-')[1]])
    monkeypatch.setattr(collector, 'MAX_REQUESTS_PER_SLOT', 2)
    reader = Reader({'009051': [row, sibling]}, {1549489: b'%PDF-009051', 1549482: b'%PDF-009052'})
    args = dict(parents=('009051',), store=env['store'], guard=lambda: None, write_guard=lambda: None,
                transport=reader)
    assert collector.run_collection(slot=SLOT, **args)['published'] == 1
    later = SLOT + timedelta(hours=1)
    reader.fetched_at = later + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    assert collector.run_collection(slot=later, **args)['published'] == 1
    assert set(revisions) == {'009051', '009052'}
    assert not FundReturnResult.objects.filter(status='FAILED').exists()
    assert [offset for kind, _, offset in reader.calls if kind == 'document'] == [1549489, 1549482]

def test_full_wire_budget_preserves_due_parents_outside_selected_batch(env, setup_collector, forward, monkeypatch):
    collector, _, _ = setup_collector
    identity = collector.catalog()['shares']['009051']
    parents = ('009051', '012643')
    monkeypatch.setattr(collector, 'catalog', lambda: dict(parents={p: {} for p in parents},
        shares={p: dict(identity, parent_code=p) for p in parents}))
    monkeypatch.setattr(collector, 'MAX_PARENTS_PER_SLOT', 1)
    monkeypatch.setattr(collector, 'MAX_REQUESTS_PER_SLOT', 1)
    reader = Reader({p: [] for p in parents})
    kwargs = dict(parents=parents, store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=reader)
    collector.run_collection(slot=SLOT, **kwargs)
    later = SLOT + timedelta(hours=1)
    reader.fetched_at = later + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    collector.run_collection(slot=later, **kwargs)
    assert reader.calls == [('summary', '009051', 0), ('summary', '012643', 0)]

def test_host_backoff_defers_uncontacted_share_without_recording_a_fetch_failure(
        env, setup_collector, forward, monkeypatch):
    from pam.market.fund_return_models import FundReturnResult
    collector, a_row, _ = setup_collector
    c_row = dict(a_row, uploadInfoId=1549482, reportName=a_row['reportName'].replace('联接A', '联接C'))
    reader = Reader({'009051': [a_row, c_row]}, {1549482: b'%PDF-009052'})
    original = reader.get
    def backoff(request, *, guard):
        if request.kind == 'document' and request.offset == 1549489:
            reader.blocked = True
            raise ValueError('host backoff')
        assert not reader.blocked, 'source received a request after host backoff'
        return original(request, guard=guard)
    reader.get = backoff
    args = dict(parents=('009051',), store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=reader)
    collector.run_collection(slot=SLOT, **args)
    assert FundReturnResult.objects.filter(status='FAILED', attempt__request_key__endswith='/009051').count() == 1
    assert not FundReturnResult.objects.filter(status='FAILED', attempt__request_key__endswith='/009052').exists()
    reader.blocked = False
    later = SLOT + timedelta(hours=1)
    reader.fetched_at = later + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    monkeypatch.setattr(collector, 'extract_pdf', lambda body: (Path(__file__).parents[1] /
        'fixtures/dividend_fees/009052.txt').read_text(encoding='utf-8'))
    assert collector.run_collection(slot=later, **args)['published'] == 1


def test_existing_weekend_backoff_does_not_consume_dividend_fee_opportunity(
        env, setup_collector, forward, monkeypatch):
    from pam.jobs import weekly_fund_policy as weekly
    from pam.market.collection_reports import defer_eid_host
    from pam.market.fund_return_models import FundReturnAttempt

    collector, row, _ = setup_collector
    monkeypatch.setattr(weekly, '_value', weekly.expected_manifest('2026-11-18T16:00:00+00:00'))
    monkeypatch.setattr(weekly, 'staggered_active_at', lambda slot: False)
    at = SLOT.replace(day=29)
    reader = Reader({'009051': [row]})
    reader.fetched_at = at + timedelta(seconds=30)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.fetched_at)
    defer_eid_host(at, at + timedelta(minutes=30))
    args = dict(parents=('009051',), store=env['store'], guard=lambda: None,
                write_guard=lambda: None, transport=reader)
    assert collector.run_collection(slot=at, **args)['host_deferred']
    assert not reader.calls
    assert not FundReturnAttempt.objects.filter(request_key__startswith='dividend-fee/summary/').exists()
    assert not forward[0].Progress('dividend-fees', at, lambda: None).read()['items']
    later = at + timedelta(hours=1)
    reader.fetched_at = later + timedelta(seconds=30)
    assert collector.run_collection(slot=later, **args)['published'] == 1
