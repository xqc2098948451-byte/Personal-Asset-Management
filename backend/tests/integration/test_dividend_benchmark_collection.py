"""Offline official TR history publishes replayable, deduplicated benchmark evidence."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pam.market.http import PublicResponse
from tests.collector.test_retention_foundation import env, market_template
from tests.unit.test_dividend_benchmarks import official_quarter_body


SLOT = datetime(2026, 11, 7, 10, tzinfo=timezone.utc)


class Reader:
    blocked = False

    def __init__(self, body=None):
        self.body = official_quarter_body() if body is None else body

    def get(self, request, *, guard):
        guard()
        return PublicResponse(self.body, {'content-type': 'application/json'},
                              request.url, SLOT + timedelta(seconds=30))


def test_official_history_archives_and_publishes_once_per_slot(env, monkeypatch):
    from pam.core.transactions import run_short_write
    from pam.market import dividend_benchmark_collection as collector
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_data_store import latest_revision
    from pam.market.dividend_benchmarks import reparse
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult

    monkeypatch.setattr(collector, 'approved_codes', lambda: ('H00922',))
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(seconds=30))
    values = dict(slot=SLOT, periods=('2026Q3',), store=env['store'], guard=lambda: run_short_write(lambda: None),
                  write_guard=lambda: None, transport=Reader())
    result = collector.run_collection(**values)
    assert result == dict(attempted=1, published=1, failed=0, pending=6)
    stored = latest_revision('BENCHMARK', 'H00922:2026Q3', SLOT + timedelta(minutes=1))
    assert stored.payload['return_pct'] == '11.1585168793406779676802560097754605764'
    assert stored.evidence.request_url.endswith(
        'indexCode=H00922&startDate=20260616&endDate=20260930')
    assert reparse(stored.payload, env['store'].read(stored.evidence.body_id),
                   SLOT.date()) == stored.payload
    replay = collector.run_collection(**values)
    assert replay == dict(attempted=0, published=0, failed=0, pending=6)
    assert (FundReturnAttempt.objects.count(), FundReturnResult.objects.count(),
            DividendDataRevision.objects.filter(kind='BENCHMARK').count()) == (1, 1, 1)


def test_failed_identity_consumes_persistent_slot_without_publishing(env, monkeypatch):
    from pam.market import dividend_benchmark_collection as collector
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnAttempt, FundReturnResult

    monkeypatch.setattr(collector, 'approved_codes', lambda: ('H00922',))
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(seconds=30))
    wrong = official_quarter_body().replace(b'"H00922"', b'"000922"')
    values = dict(slot=SLOT, periods=('2026Q3',), store=env['store'], guard=lambda: None,
                  write_guard=lambda: None, transport=Reader(wrong))
    assert collector.run_collection(**values) == dict(attempted=1, published=0, failed=1, pending=6)
    assert collector.run_collection(**values)['attempted'] == 0
    assert DividendDataRevision.objects.filter(kind='BENCHMARK').count() == 0
    assert FundReturnAttempt.objects.count() == 1
    assert FundReturnResult.objects.get().status == 'FAILED'


def test_quarter_and_annual_targets_are_checked_in_the_same_round(env, monkeypatch):
    from pam.market import dividend_benchmark_collection as collector
    from pam.market.dividend_data_store import latest_revision

    class BothPeriods(Reader):
        def get(self, request, *, guard):
            if request.period == '2025Y':
                self.body = Path(__file__).parents[1].joinpath(
                    'fixtures/dividend-h00922-official-2025.json').read_bytes()
            else:
                self.body = official_quarter_body()
            return super().get(request, guard=guard)
    monkeypatch.setattr(collector, 'approved_codes', lambda: ('H00922',))
    monkeypatch.setattr(collector, 'utc_now', lambda: SLOT + timedelta(seconds=30))
    result = collector.run_collection(slot=SLOT, periods=('2026Q3', '2025Y'),
        store=env['store'], guard=lambda: None, write_guard=lambda: None, transport=BothPeriods())
    assert result == dict(attempted=2, published=2, failed=0, pending=12)
    assert latest_revision('BENCHMARK', 'H00922:2025Y', SLOT + timedelta(minutes=1)).payload[
        'return_pct'] == '3.7625887878744218882821617416110766926'
    assert latest_revision('BENCHMARK', 'H00922:2026Q3', SLOT + timedelta(minutes=1)) is not None
