"""Real normalized payload through the worker-only publication branch; no IO."""
from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests.collector.test_bond_quotes import candidate, binding, DAY, NOW


@pytest.mark.parametrize('unchanged', [False, True])
def test_worker_publication_compares_fixed_units_without_source_payload_fields(monkeypatch, unchanged):
    from pam.jobs.collection_context import worker_context
    from pam.market import bond_quote_store as mod
    from pam.market.bond_quotes import normalize

    c = candidate()
    b = binding(c)
    normalized = normalize(c, date_binding=b, observed_on=DAY)
    payloads = [s.payload() for s in normalized.sides]
    assert all(not {'price_basis', 'currency', 'face_unit'} & p.keys() for p in payloads)
    for p in payloads:
        p.update(maturity_date=None, maturity_revision_id=None)
        p['provenance'].update(maturity=None, maturity_status='NOT_EVALUATED',
                               maturity_reason='NO_ACCEPTED_MATURITY_REVISION')
    evidence = SimpleNamespace(pk=c.raw_evidence_id, content_hash=c.raw_sha256,
                               source=SimpleNamespace(pk=uuid4()))
    previous = SimpleNamespace(pk=uuid4(), quote_date=DAY, raw_evidence=evidence,
        manifest=dict(sides=payloads, exclusions=[], timezone_policy=None))
    monkeypatch.setattr(mod, 'storage_lock', nullcontext)
    monkeypatch.setattr(mod, 'verify_stored_candidate', lambda *a: evidence)
    monkeypatch.setattr(mod, 'validate_evidence', lambda *a: None)
    monkeypatch.setattr(mod, 'validate_complete', lambda value: None)
    monkeypatch.setattr(mod, 'maturity_for', lambda *a, **kw:
                        (None, None, None, 'NO_ACCEPTED_MATURITY_REVISION'))
    monkeypatch.setattr(mod, '_durable_write', lambda callback, **kw: callback())

    class EvidenceQuery:
        def select_related(self, *args): return self
        def get(self, **kw): return evidence

    class ReachedNewSnapshot(Exception): pass

    class SnapshotQuery:
        def select_related(self, *args): return self
        def get(self, **kw):
            assert unchanged and kw['pk'] == previous.pk
            return previous
        def filter(self, **kw):
            # The new-snapshot path is reached only after semantic comparison.
            assert not unchanged and 'snapshot_hash' in kw
            raise ReachedNewSnapshot()

    class CurrentQuery:
        def filter(self, **kw):
            assert kw['source'] is evidence.source
            assert kw['instrument_code__in'] == {c.rows[0].bond_code}
            return self
        def only(self, *fields):
            assert fields == ('id', 'instrument_code', 'side', 'quote')
            return self
        def annotate(self, **fields):
            assert set(fields) == {'prior_snapshot', 'prior_date', 'prior_fetched_at'}
            return [SimpleNamespace(instrument_code=s.instrument_code, side=s.side, prior_snapshot=previous.pk)
                    for s in normalized.sides] if unchanged else []

    monkeypatch.setattr(mod, 'RawMarketEvidence', SimpleNamespace(objects=EvidenceQuery()))
    monkeypatch.setattr(mod, 'BondQuoteSnapshot', SimpleNamespace(objects=SnapshotQuery()))
    monkeypatch.setattr(mod, 'BondQuoteCurrent', SimpleNamespace(_base_manager=CurrentQuery()))
    store = mod.BondQuoteStore(object(), SimpleNamespace(register=lambda *a: None))
    refresh = []
    monkeypatch.setattr(store, '_record_refresh', lambda *a, **kw: refresh.append((a, kw)))
    with worker_context('abc-bond', NOW, NOW + timedelta(minutes=15), lambda: None):
        if unchanged:
            result = store.publish(c, date_binding=b, created_at=NOW)
            assert result.snapshot is previous and result.changed is False
            assert len(refresh) == 1
        else:
            with pytest.raises(ReachedNewSnapshot):
                store.publish(c, date_binding=b, created_at=NOW)
            assert not refresh
