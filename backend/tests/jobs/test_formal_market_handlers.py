from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from pam.jobs.formal_collection_scope import JOBS


def test_formal_handlers_have_exact_public_scope(tmp_path):
    from pam.jobs.formal_market_handlers import build_formal_market_handlers

    (tmp_path / 'raw-bodies').mkdir()
    profile = SimpleNamespace(data_root=tmp_path, check_job_scope=lambda *_: None, owner_ids=lambda: (), fx_enabled=False, announcement_split_from=None, job_keys=JOBS)

    handlers = build_formal_market_handlers(profile)

    assert set(handlers) == {
        'fund-nav-refresh', 'fund-universe-refresh', 'purchase-constraint-refresh',
        'fund-product-summary-refresh', 'fund-return-refresh', 'dividend-nav-refresh',
        'dividend-metadata-refresh', 'dividend-return-refresh', 'dividend-fee-refresh',
        'gold-nav-refresh', 'gold-metadata-refresh', 'gold-fee-refresh', 'gold-return-refresh',
        'bond-quote-refresh', 'yield-curve-refresh', 'calendar-refresh',
    }


def test_revoked_formal_capability_precedes_collector_callback(tmp_path):
    from pam.jobs.formal_market_handlers import build_formal_market_handlers

    (tmp_path / 'raw-bodies').mkdir()

    def scope(context, operation):
        assert context is marker and operation == 'callback'
        raise PermissionError('revoked')

    marker = object()
    profile = SimpleNamespace(data_root=tmp_path, check_job_scope=scope, owner_ids=lambda: (), fx_enabled=False, announcement_split_from=None, job_keys=JOBS)
    handlers = build_formal_market_handlers(profile)

    for handler in handlers.values():
        with pytest.raises(PermissionError, match='revoked'):
            handler(marker)


def test_formal_bond_job_refreshes_public_metrics_after_reference_phase(tmp_path, monkeypatch):
    from pam.jobs import formal_market_handlers as handlers
    from pam.jobs.market_refresh import MarketJobFailure
    from pam.jobs.scheduler import JobOutcome
    from pam.market import bond_metric_store

    slot = datetime(2026, 11, 26, 1, 30, tzinfo=timezone.utc)
    run = SimpleNamespace(ref=SimpleNamespace(run_id='test-bond-run'))
    events = []

    class BondCollector:
        def __init__(self, *args, **kwargs):
            assert kwargs['reference_enrichment'] and kwargs['reference_owner_ids']() == (12, 18)

        def quotes(self, context):
            assert context is run
            events.append('quote attempt')
            raise MarketJobFailure('SOURCE_FAILED')

        def contracts(self, context):
            assert context is run and self.reference_missing_only
            events.append('reference publication')
            return JobOutcome(True)

    def refresh_metrics(store, *, at, guard, write_guard, progress_guard):
        guard()
        events.append('metrics publication')

    def bind_slot(coordinator, persisted_slot):
        assert persisted_slot == slot

    (tmp_path / 'raw-bodies').mkdir()
    profile = SimpleNamespace(data_root=tmp_path, check_job_scope=lambda *_: None, owner_ids=lambda: (12, 18),
                              fx_enabled=False, announcement_split_from=None, job_keys=JOBS)
    monkeypatch.setattr(handlers, 'ConfirmedBondCollectors', BondCollector)
    monkeypatch.setattr(handlers.JobRun.objects, 'values_list', lambda *_, **__: SimpleNamespace(get=lambda **_: slot))
    monkeypatch.setattr(handlers.SourceCoordinator, '_bind_approved_slot', bind_slot)
    monkeypatch.setattr(bond_metric_store, 'refresh_metrics', refresh_metrics)

    with pytest.raises(MarketJobFailure, match='SOURCE_FAILED'):
        handlers.build_formal_market_handlers(profile)['bond-quote-refresh'](run)

    assert events == ['quote attempt', 'reference publication', 'metrics publication']

def test_split_announcement_handlers_call_only_their_own_collector_scope(tmp_path, monkeypatch):
    from pam.jobs import formal_market_handlers as handlers
    from pam.jobs.formal_collection_scope import FormalMarketProfile

    (tmp_path / 'collection-data' / 'raw-bodies').mkdir(parents=True)
    now = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    profile = FormalMarketProfile(now, tmp_path, announcement_split_from=now)
    context = object()
    calls = []

    class FundCollector:
        def __init__(self, *args, **kwargs):
            pass

        def constraints(self, ctx, *, group):
            assert ctx is context
            calls.append(group)

        def monitor_constraints(self, ctx):
            assert ctx is context
            calls.append('ROLLING')

    monkeypatch.setattr(FormalMarketProfile, 'check_job_scope', lambda *_: None)
    monkeypatch.setattr(handlers, '_check_context', lambda _: None)
    monkeypatch.setattr(handlers, 'run_short_write', lambda callback, **kwargs: callback())
    monkeypatch.setattr(handlers, 'LiveFundCollectors', FundCollector)
    actual = handlers.build_formal_market_handlers(profile)
    for name in ('purchase-constraint-nasdaq100-refresh', 'purchase-constraint-sp500-refresh',
                 'purchase-constraint-refresh'):
        actual[name](context)
    assert calls == ['NASDAQ100', 'SP500', 'ROLLING']
