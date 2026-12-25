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
