from datetime import date, datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from pam.jobs.market_refresh import MarketJobFailure
from pam.jobs.scheduler import JobOutcome
from pam.market import confirmed_bonds
from pam.market.adapters.chinabond_abc import ChinaBondQuoteCandidate, ChinaBondQuoteRowCandidate
from pam.market.bond_quotes import DateBindingEvidence
from pam.market.models import MarketSource
from pam.market.official_profiles import QUOTE_SOURCE_PROFILES
from pam.market.quote_capture import (
    OFFICIAL_UI_URL, EmptyQuoteUIEvidence, MatchedEmptyQuoteCapture, MatchedQuoteCapture, QuoteUIEvidence,
)
from pam.market.quote_diagnostics import QuoteDiagnostics, read_diagnostic
from pam.market.source_policy import PolicyRejected


DAY = date(2026, 11, 26)
NOW = datetime(2026, 11, 26, 4, tzinfo=timezone.utc)
BANKS = ('SOURCE05', 'SOURCE05_ICBC', 'SOURCE05_BOC', 'SOURCE05_CCB', 'SOURCE05_BOCOM', 'SOURCE05_CMB')


def matched(profile, *, empty=False):
    row = ChinaBondQuoteRowCandidate('250001', '示例债券', '记账式国债', '2.0', '3年', '101', '100', '5年', '12:00:00')
    candidate = ChinaBondQuoteCandidate(profile.source_id, profile.profile_id, profile.version,
        profile.validator_binding, uuid4(), 'a' * 64, DAY.isoformat(), NOW, () if empty else (row,))
    query = f'query-{profile.trader_code}'
    if empty:
        ui = EmptyQuoteUIEvidence(query, query, OFFICIAL_UI_URL, DAY.isoformat(), profile.trader_code,
            candidate.raw_sha256, NOW, 0, 'network', 'fetch', True)
        return MatchedEmptyQuoteCapture(candidate, ui)
    binding = DateBindingEvidence(DAY, DAY, query, query, query,
        candidate.raw_evidence_id, candidate.raw_sha256, profile.validator_binding, True, 'CONFLICT_FREE')
    title = f'{profile.bank_names[0]}2026年11月26日柜台流通式债券报价（现券买卖）'
    ui = QuoteUIEvidence(query, query, OFFICIAL_UI_URL, title, DAY.isoformat(), profile.trader_code,
        candidate.raw_sha256, NOW, 1, 'network', 'fetch')
    return MatchedQuoteCapture(candidate, binding, ui)


def test_bond_quote_collector_isolates_failed_empty_deferred_and_mismatched_banks(strategy_disk, tmp_path, monkeypatch):
    context = SimpleNamespace(ref=SimpleNamespace(run_id=uuid4(), attempt=1))
    captures, writers, witnesses, reports, failed = [], [], [], [], []

    class Capture:
        attempted = False
        received = False

        def __init__(self, profile):
            self.profile = profile

        def capture(self, *, quotation_date, request_guard):
            assert quotation_date == DAY
            request_guard()
            source_id = self.profile.source_id
            captures.append(source_id)
            if source_id == 'SOURCE05_BOCOM':
                raise PolicyRejected('DAILY')
            self.attempted = True
            if source_id == 'SOURCE05_BOC':
                raise ValueError('QUOTE_HTTP_STATUS')
            if source_id == 'SOURCE05_ICBC':
                return matched(QUOTE_SOURCE_PROFILES['SOURCE05'])
            return matched(self.profile, empty=source_id == 'SOURCE05_CCB')

    collector = confirmed_bonds.ConfirmedBondCollectors.__new__(confirmed_bonds.ConfirmedBondCollectors)
    collector.quote_capture_factory = Capture
    collector.clock = lambda: NOW
    collector.timezone_policy = None
    collector._start = lambda _: None
    collector._scope = lambda *_: None
    collector._done = lambda *_: False
    collector._outcome = lambda _: JobOutcome(True, last_success_data_date=DAY)
    collector._diagnostic = lambda ctx, profile: QuoteDiagnostics(
        tmp_path, ctx.ref.run_id, ctx.ref.attempt, NOW, source_id=profile.source_id,
        trader_code=profile.trader_code, clock=collector.clock)
    collector._writer = lambda _, key, source, kind, *, quote_capture: writers.append(
        (key, source, kind, quote_capture['trader_code']))
    collector._witness = lambda _, source, refs: witnesses.append((source, refs))
    collector.reporter = lambda _, report: reports.append(report)
    monkeypatch.setattr(confirmed_bonds, '_checked', lambda _: None)
    sides = SimpleNamespace(values_list=lambda *_args, **_kwargs: [])
    collector.quote_store = SimpleNamespace(
        update_state=lambda *_args, **_kwargs: 'CHANGED',
        publish=lambda *_args, **_kwargs: SimpleNamespace(snapshot=SimpleNamespace(pk=uuid4(), sides=sides), changed=True),
        record_empty=lambda *_args, **_kwargs: SimpleNamespace(snapshot=None),
        failed_refresh=lambda *, attempted_at, source_id: failed.append(source_id),
    )

    with pytest.raises(MarketJobFailure, match='SOURCE_CAPTURE_FAILED'):
        collector.quotes(context)

    assert tuple(captures) == BANKS
    assert set(MarketSource.objects.filter(version='2').values_list('identifier', flat=True)) >= set(BANKS)
    assert failed == ['SOURCE05_ICBC', 'SOURCE05_BOC']
    assert writers == [(f'confirmed-quote-complete:{source}', source, 'bond_quote',
                        QUOTE_SOURCE_PROFILES[source].trader_code) for source in ('SOURCE05', 'SOURCE05_CCB', 'SOURCE05_CMB')]
    assert [source for source, _ in witnesses] == ['SOURCE05', 'SOURCE05_CMB']
    assert [(r['source_id'], r['status']) for r in reports] == list(zip(BANKS, (
        'PUBLISHED', 'FAILED', 'FAILED', 'SKIPPED', 'SKIPPED', 'PUBLISHED'), strict=True))
    for source, status in zip(BANKS, ('SUCCEEDED', 'FAILED', 'FAILED', 'SUCCEEDED', 'DEFERRED', 'SUCCEEDED'), strict=True):
        diagnostic = read_diagnostic(tmp_path, context.ref.run_id, 1, source_id=source)
        assert (diagnostic['trader_code'], diagnostic['outcome']) == (QUOTE_SOURCE_PROFILES[source].trader_code, status)


def test_bond_quote_diagnostics_reject_cross_bank_trader_identity(tmp_path):
    with pytest.raises(ValueError, match='DIAGNOSTIC_BINDING'):
        QuoteDiagnostics(tmp_path, uuid4(), 1, NOW, source_id='SOURCE05_CCB', trader_code='0002')
