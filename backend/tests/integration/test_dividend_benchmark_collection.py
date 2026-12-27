"""Offline official TR history publishes replayable, deduplicated benchmark evidence."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from pam.market.http import PublicResponse
from tests.collector.test_retention_foundation import env, market_template
from tests.unit.test_dividend_benchmarks import huazheng_history, official_quarter_body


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
    assert result == dict(attempted=1, published=1, failed=0, pending=4)
    stored = latest_revision('BENCHMARK', 'H00922:2026Q3', SLOT + timedelta(minutes=1))
    assert stored.payload['return_pct'] == '11.1585168793406779676802560097754605764'
    assert stored.evidence.request_url.endswith(
        'indexCode=H00922&startDate=20260616&endDate=20260930')
    assert reparse(stored.payload, env['store'].read(stored.evidence.body_id),
                   SLOT.date()) == stored.payload
    replay = collector.run_collection(**values)
    assert replay == dict(attempted=0, published=0, failed=0, pending=4)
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
    assert collector.run_collection(**values) == dict(attempted=1, published=0, failed=1, pending=4)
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
    assert result == dict(attempted=2, published=2, failed=0, pending=8)
    assert latest_revision('BENCHMARK', 'H00922:2025Y', SLOT + timedelta(minutes=1)).payload[
        'return_pct'] == '3.7625887878744218882821617416110766926'
    assert latest_revision('BENCHMARK', 'H00922:2026Q3', SLOT + timedelta(minutes=1)) is not None


def test_pending_benchmark_replays_retained_original_even_when_host_is_blocked(env, monkeypatch):
    from pam.market import dividend_benchmark_collection as collector
    from pam.market.dividend_benchmarks import ENDPOINT
    from pam.market.dividend_data_store import latest_revision
    from pam.market.fund_return_models import FundReturnAttempt
    from pam.market.fund_return_store import archive_evidence

    class BlockedReader:
        blocked = True

    at = SLOT + timedelta(seconds=30)
    url = ENDPOINT + '?indexCode=H00922&startDate=20251231&endDate=20260930'
    original = Path(__file__).parents[1].joinpath('fixtures/dividend-h00922-official-2026.json').read_bytes()
    evidence = archive_evidence(body=original, url=url, captured_at=SLOT - timedelta(days=1),
        store=env['store'], write_guard=lambda: None)
    monkeypatch.setattr(collector, 'approved_codes', lambda: ('H00922',))
    monkeypatch.setattr(collector, 'utc_now', lambda: at)
    result = collector.run_collection(slot=SLOT, periods=('2026Q3',), store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=BlockedReader())
    row = latest_revision('BENCHMARK', 'H00922:2026Q3', at)
    assert result['published'] == 1 and result['attempted'] == 0
    assert row is not None and row.evidence_id == evidence.id
    assert row.payload['base_date'] == '2026-06-30'
    assert not FundReturnAttempt.objects.exists()


def test_huazheng_revalidates_original_and_preserves_one_revision_for_equal_levels(env, monkeypatch):
    from pam.backup.dividend_data import validate_originals
    from pam.market import dividend_benchmark_collection as collector
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.fund_return_models import FundReturnResult

    class HuazhengReader:
        def get(self, request, *, guard):
            guard()
            data = json.loads(huazheng_history())
            data['requestId'] = slot.isoformat()
            return PublicResponse(json.dumps(data).encode(), {'content-type': 'application/json'},
                                  request.url, slot + timedelta(seconds=30))

    monkeypatch.setattr(collector, 'approved_codes', lambda: ('T95082',))
    monkeypatch.setattr(collector, 'utc_now', lambda: slot + timedelta(seconds=30))
    for hour, published in ((0, 1), (1, 0)):
        slot = SLOT + timedelta(hours=hour)
        result = collector.run_collection(slot=slot, periods=('2026Q3',), store=env['store'],
            guard=lambda: None, write_guard=lambda: None, transport=HuazhengReader())
        assert (result['attempted'], result['published'], result['failed']) == (1, published, 0)
    row = DividendDataRevision.objects.get(key='T95082:2026Q3')
    assert row.payload['base_value'] == '7139.41'
    validate_originals({'market_dividenddatarevision': {row.pk: row}}, env['store'].read)
    assert list(FundReturnResult.objects.order_by('completed_at').values_list('status', flat=True)) == [
        'SUCCEEDED', 'UNCHANGED']


def test_huazheng_old_rebased_chart_is_replayable_but_not_current(env):
    from pam.backup.dividend_data import validate_originals
    from pam.market.dividend_benchmarks import HUAZHENG_PREFIX, history_url, parse_history
    from pam.market.dividend_data_models import DividendDataRevision
    from pam.market.dividend_data_store import latest_revision, publish_revision, revision_hash
    from pam.market.dividend_return_store import build_comparisons
    from pam.market.fund_return_store import archive_evidence

    period, code = '2026Q3', 'T95082'
    key = code + ':' + period
    original_url = history_url(code, period)
    old_url = HUAZHENG_PREFIX + '20260616&endTime=20260930&displayReturnIndex=true'
    original_body = huazheng_history()
    old_body = huazheng_history(points=[4237.78, 4508.24], anchored=False)
    first = archive_evidence(body=original_body, url=original_url, captured_at=SLOT, store=env['store'],
                             write_guard=lambda: None)
    original = parse_history(original_body, code=code, period=period, observed_on=SLOT.date(), request_url=original_url)
    current = publish_revision('BENCHMARK', key, original, first, observed_at=SLOT)
    later = SLOT + timedelta(minutes=1)
    old = archive_evidence(body=old_body, url=old_url, captured_at=later, store=env['store'], write_guard=lambda: None)
    historical = parse_history(old_body, code=code, period=period, observed_on=SLOT.date(), request_url=old_url)
    with pytest.raises(ValueError, match='DIVIDEND_BENCHMARK_ORIGINAL_BASE'):
        publish_revision('BENCHMARK', key, historical, old, observed_at=later)
    legacy = DividendDataRevision.objects.create(kind='BENCHMARK', key=key, observed_at=later, evidence=old,
        payload=historical, payload_hash=revision_hash('BENCHMARK', key, historical, old))
    rows = {r.pk:r for r in (current, legacy)}
    validate_originals({'market_dividenddatarevision': rows}, env['store'].read)
    assert latest_revision('BENCHMARK', key, later).pk == current.pk
    comparison = build_comparisons(period, 'TRACKED_TOTAL_RETURN', at=later)
    selected = {r['benchmark_source_url'] for r in comparison['rows'] if r['index_code'] == 'HUAZHENG'}
    assert selected == {original_url}


class BenchmarkReader:
    def __init__(self, slot):
        self.now = slot + timedelta(seconds=30)
        self.csi = []
        self.huazheng = []

    def get(self, request, *, guard):
        from tests.unit.test_dividend_benchmarks import history, row

        guard()
        days = ('20260630', '20260930') if request.period == '2026Q3' else ('20241231', '20251231')
        if request.code == 'T95082':
            self.huazheng.append(request.period)
            body = huazheng_history().replace(b'20260630', days[0].encode()).replace(b'20260930', days[1].encode())
        else:
            self.csi.append((request.code, request.period))
            body = history([row(days[0], '100', request.code), row(days[1], '110', request.code)])
        return PublicResponse(body, {'content-type': 'application/json'}, request.url, self.now)


def run_benchmarks(env, monkeypatch, slot, periods):
    from pam.market import dividend_benchmark_collection as collector

    reader = BenchmarkReader(slot)
    monkeypatch.setattr(collector, 'utc_now', lambda: reader.now)
    result = collector.run_collection(slot=slot, periods=periods, store=env['store'],
        guard=lambda: None, write_guard=lambda: None, transport=reader)
    assert result['failed'] == 0
    assert sorted(reader.huazheng) == sorted(periods)
    assert result['attempted'] == len(reader.csi) + len(periods)
    return result, reader.csi


def test_missing_csindex_requests_resume_without_spending_pending_claims(env, monkeypatch):
    from pam.market.dividend_benchmarks import approved_codes
    from pam.market.fund_return_models import FundReturnAttempt

    codes = [code for code in approved_codes() if code != 'T95082']
    missing = {(code, '2026Q3') for code in codes}
    for hour, count in enumerate((8, 8, 4)):
        slot = SLOT + timedelta(hours=hour)
        result, calls = run_benchmarks(env, monkeypatch, slot, ('2026Q3',))
        assert len(calls) == count
        assert FundReturnAttempt.objects.filter(slot_at=slot).count() == count + 1
        assert result['pending'] == 4 + len(codes) - count
        if not hour:
            assert calls == [(code, '2026Q3') for code in codes[:8]]
        assert set(calls[:min(count, len(missing))]) <= missing
        missing.difference_update(calls)
    assert not missing


def test_existing_csindex_revalidates_oldest_four_across_periods(env, monkeypatch):
    from pam.market.dividend_data_models import DividendDataRevision

    periods = ('2026Q3', '2025Y')
    batches = []
    for hour in range(5):
        _, calls = run_benchmarks(env, monkeypatch, SLOT + timedelta(hours=hour), periods)
        batches.append(calls)
    assert DividendDataRevision.objects.filter(kind='BENCHMARK').count() == 40
    oldest = set(batches[0])
    for hour in range(3):
        result, calls = run_benchmarks(env, monkeypatch, SLOT + timedelta(days=1, hours=hour), periods)
        assert len(calls) == 4
        assert result['pending'] == 8 + 38 - 4
        if hour < 2:
            assert set(calls) <= oldest
            oldest.difference_update(calls)
        else:
            assert not oldest
            assert set(calls) <= set(batches[1])
