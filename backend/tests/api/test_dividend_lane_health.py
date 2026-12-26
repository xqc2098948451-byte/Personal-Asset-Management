from types import SimpleNamespace
from datetime import timedelta

from pam.api.collection_lane_health import read_lanes
from tests.collector.test_retention_foundation import env, market_template
from tests.collector.test_dividend_live_collection import detail, Reader, SLOT


def test_new_lanes_read_durable_results_and_show_missing_coverage(env, tmp_path, monkeypatch):
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market import dividend_live_collection, dividend_live_scope
    from pam.market.dividend_live_nav import new_codes
    monkeypatch.setattr(collection_scope, 'enabled', lambda *_: True)
    monkeypatch.setattr(collection_scope, 'active_lanes', lambda: {'dividend-nav-refresh': 'dividend-nav'})
    monkeypatch.setattr(dividend_live_scope, 'slot_parents', lambda slot: ('009051',))
    monkeypatch.setattr(dividend_live_collection, 'utc_now', lambda: SLOT)
    dividend_live_collection.run_collection(slot=SLOT, codes=new_codes(), store=env['store'],
        owners=env['owners'], guard=lambda: None, write_guard=lambda: None, transport=Reader(detail('009051')))
    # Construct only the read adapter's queried job records; no scheduler mutation.
    definition = JobDefinition.objects.create(job_key='dividend-nav-refresh', handler_key='dividend-nav-refresh',
        start_at=SLOT, next_slot=SLOT + timedelta(hours=1), interval_seconds=3600)
    JobRun.objects.create(definition=definition, config_version=1, scheduled_slot=SLOT, started_at=SLOT,
                          finished_at=SLOT + timedelta(seconds=2), status='SUCCEEDED')
    result = read_lanes(SimpleNamespace(data_root=tmp_path), reports={})
    row = next(r for r in result if r['lane'] == 'dividend-nav')
    assert row['status'] == 'PENDING'
    assert row['checked_at'] == SLOT
    assert row['business_date'].isoformat() == '2026-11-06'
    assert row['reason'] == 'DIVIDEND_NAV_COVERAGE_INCOMPLETE'


def test_historical_fees_cannot_hide_a_latest_unknown_fee(env, tmp_path, monkeypatch):
    from pam.jobs import collection_scope
    from pam.jobs.models import JobDefinition, JobRun
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    from pam.market import dividend_data_store
    monkeypatch.setattr(collection_scope, 'enabled', lambda *_: True)
    monkeypatch.setattr(collection_scope, 'active_lanes', lambda: {'dividend-fee-refresh': 'dividend-fees'})
    current = {str(n).zfill(6): {'comprehensive_rate': '0.2'} for n in range(149)}
    current['000000'] = {'comprehensive_rate': None}
    monkeypatch.setattr(dividend_data_store, 'current_fee_payloads', lambda at: current)
    attempt = FundReturnAttempt.objects.create(request_key='dividend-fee/round', slot_at=SLOT, claimed_at=SLOT)
    FundReturnResult.objects.create(attempt=attempt, status='UNCHANGED',
        reason='FUND_RETURN_DIVIDEND_FEE_ROUND_CHECKED', completed_at=SLOT)
    definition = JobDefinition.objects.create(job_key='dividend-fee-refresh', handler_key='dividend-fee-refresh',
        start_at=SLOT, next_slot=SLOT + timedelta(hours=1), interval_seconds=3600)
    JobRun.objects.create(definition=definition, config_version=1, scheduled_slot=SLOT, started_at=SLOT,
                          finished_at=SLOT, status='SUCCEEDED')
    result = read_lanes(SimpleNamespace(data_root=tmp_path), reports={})
    row = next(r for r in result if r['lane'] == 'dividend-fees')
    assert row['status'] == 'PENDING' and row['reason'] == 'DIVIDEND_FEE_COVERAGE_INCOMPLETE'


def _failed_round(lane):
    from pam.jobs.models import JobDefinition, JobRun
    job = {'dividend-metadata': 'dividend-metadata-refresh', 'dividend-fees': 'dividend-fee-refresh'}[lane]
    definition = JobDefinition.objects.create(job_key=job, handler_key=job, start_at=SLOT, interval_seconds=3600)
    run = JobRun.objects.create(definition=definition, config_version=1, scheduled_slot=SLOT, started_at=SLOT,
        finished_at=SLOT + timedelta(minutes=2), status='FAILED', error_category='SOURCE_FAILED')
    return run, {job: lane}


def _receipt(key, reason, evidence=None, status='FAILED', slot=SLOT):
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult
    attempt = FundReturnAttempt.objects.create(request_key=key, slot_at=slot, claimed_at=slot)
    return FundReturnResult.objects.create(attempt=attempt, status=status, reason='FUND_RETURN_' + reason,
                                           completed_at=slot + timedelta(minutes=1), evidence=evidence)


def test_007466_profile_replay_needs_same_evidence_complete_scope_and_as_of_time(env, tmp_path, monkeypatch):
    from pam.jobs.models import JobRun
    from pam.market import dividend_live_nav as nav, dividend_live_scope
    from pam.market.dividend_data_store import profile_from_detail, publish_revision
    from pam.market.fund_return_store import archive_evidence
    from tests.unit.test_dividend_live_pipeline import shifted_detail

    run, lanes = _failed_round('dividend-metadata')
    parent = '007466'
    url = nav.DividendEIDRequest('detail', parent).url.replace('https://', 'http://', 1)
    original = archive_evidence(body=shifted_detail().encode(), url=url, captured_at=SLOT,
                                store=env['store'], write_guard=lambda: None)
    failure = _receipt('dividend-metadata/' + parent, 'DIVIDEND_PARSE_FAILED', original)
    repair = SLOT + timedelta(minutes=20)

    def read(at):
        return read_lanes(SimpleNamespace(data_root=tmp_path), reports={}, at=at, job_lanes=lanes)[0]

    for code in nav.catalog()['parents'].keys() - {parent, '009051'}:
        _receipt('dividend-metadata/' + code, 'DIVIDEND_METADATA_CHECKED', status='SUCCEEDED')
    monkeypatch.setattr(dividend_live_scope, 'enabled', lambda: True)
    monkeypatch.setattr(dividend_live_scope, 'require_live_setting', lambda: None)
    assert nav.recover_archived_profiles(env['store'], lambda: None, lambda: None, at=repair) == 1
    assert read(repair)['status'] == 'FAILED'  # Missing a different parent.
    _receipt('dividend-metadata/009051', 'DIVIDEND_METADATA_CHECKED', status='SUCCEEDED')
    assert read(repair - timedelta(seconds=1))['status'] == 'FAILED'
    recovered = read(repair)
    assert recovered['status'] == 'CHANGED' and recovered['reason'] is None
    assert recovered['checked_at'] == failure.completed_at and recovered['today']['unresolved'] is None
    run.refresh_from_db()
    assert run.status == 'FAILED' and JobRun.objects.count() == 1
    later = SLOT + timedelta(hours=1)
    retry = JobRun.objects.create(definition=run.definition, config_version=1, scheduled_slot=later,
                                  started_at=later, status='RUNNING')
    assert read(later)['today']['unresolved'] is None
    _receipt('dividend-metadata/' + parent, 'DIVIDEND_PARSE_FAILED', original, slot=later)
    retry.status = 'FAILED'
    retry.error_category = 'SOURCE_FAILED'
    retry.finished_at = later + timedelta(minutes=2)
    retry.save()
    for code in nav.catalog()['parents'].keys() - {parent}:
        _receipt('dividend-metadata/' + code, 'DIVIDEND_METADATA_CHECKED', status='SUCCEEDED', slot=later)
    different = archive_evidence(body=detail(parent), url=url, captured_at=later,
                                 store=env['store'], write_guard=lambda: None)
    payload = profile_from_detail(parent, detail(parent), observed_on=later.date())
    publish_revision('PROFILE', parent, payload, different, observed_at=later + timedelta(minutes=5))
    failed = read(later + timedelta(minutes=6))
    assert failed['status'] == 'FAILED' and failed['today']['unresolved']['scheduled_slot'] == later


def test_replayed_combined_fee_needs_each_exact_share_and_no_monthly_debt(env, tmp_path, monkeypatch):
    from pam.jobs.models import JobRun
    from pam.market import dividend_data_store as store, dividend_fee_collection as fees
    from pam.market.fund_return_store import archive_evidence
    from tests.unit.test_dividend_fee_parser import december_advisory

    run, lanes = _failed_round('dividend-fees')
    parent = '022144'
    text, row = december_advisory(parent)
    row['reportSendDate'] = '2026-11-03'
    text = text.replace('2026年12月3日', '2026年11月3日')
    request = fees.DividendEIDRequest('document', parent, offset=row['uploadInfoId'])
    evidence = archive_evidence(body=b'%PDF-mixed', url=fees.document_url(str(request.offset)), captured_at=SLOT,
                                store=env['store'], write_guard=lambda: None)
    _receipt(fees._request_key(request), 'DIVIDEND_FEE_IDENTITY_UNRESOLVED', evidence)
    _receipt('dividend-fee/round', 'DIVIDEND_FEE_ROUND_FAILED')
    repair = SLOT + timedelta(minutes=10)
    current = {code: dict(comprehensive_rate='0.4') for code in fees.catalog()['shares']}
    progress = {code: dict(month='2026-11', debt=False) for code in current}
    monkeypatch.setattr(fees.monthly, 'active', lambda _: True)
    monkeypatch.setattr(fees.monthly.Progress, 'read', lambda _: dict(schema=1, items=progress))
    monkeypatch.setattr(store, 'current_fee_payloads', lambda at: current)

    def read(at=repair):
        return read_lanes(SimpleNamespace(data_root=tmp_path), reports={}, at=at, job_lanes=lanes)[0]

    for code in ('022144', '022145'):
        assert read()['status'] == 'FAILED'
        current[code] = fees.parse_fee(code, text, row=row, body_sha256=evidence.body_id)
        store.publish_revision('FEE', code, current[code], evidence, observed_at=repair)
    progress['022145']['debt'] = True
    assert read()['status'] == 'FAILED'
    progress['022145']['debt'] = False
    assert read(repair - timedelta(seconds=1))['status'] == 'FAILED'
    assert read()['status'] == 'CHANGED' and read()['today']['unresolved'] is None
    later = SLOT + timedelta(hours=1)
    JobRun.objects.create(definition=run.definition, config_version=1, scheduled_slot=later,
                          started_at=later, status='RUNNING')
    assert read(later)['today']['unresolved'] is None
    _receipt('dividend-fee/document/023746/other', 'DIVIDEND_FEE_FETCH_FAILED')
    assert read(later)['today']['unresolved']['scheduled_slot'] == SLOT
    assert not JobRun.objects.filter(status='SUCCEEDED').exists()
