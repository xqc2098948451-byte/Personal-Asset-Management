from datetime import datetime, timezone
from types import SimpleNamespace

import pytest


def test_formal_handlers_have_exact_public_scope(tmp_path):
    from pam.jobs.formal_market_handlers import build_formal_market_handlers

    (tmp_path / 'raw-bodies').mkdir()
    profile = SimpleNamespace(data_root=tmp_path, check_job_scope=lambda *_: None, owner_ids=lambda: ())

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
    profile = SimpleNamespace(data_root=tmp_path, check_job_scope=scope, owner_ids=lambda: ())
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
    profile = SimpleNamespace(data_root=tmp_path, check_job_scope=lambda *_: None, owner_ids=lambda: (12, 18))
    monkeypatch.setattr(handlers, 'ConfirmedBondCollectors', BondCollector)
    monkeypatch.setattr(handlers.JobRun.objects, 'values_list', lambda *_, **__: SimpleNamespace(get=lambda **_: slot))
    monkeypatch.setattr(handlers.SourceCoordinator, '_bind_approved_slot', bind_slot)
    monkeypatch.setattr(bond_metric_store, 'refresh_metrics', refresh_metrics)

    with pytest.raises(MarketJobFailure, match='SOURCE_FAILED'):
        handlers.build_formal_market_handlers(profile)['bond-quote-refresh'](run)

    assert events == ['quote attempt', 'reference publication', 'metrics publication']
