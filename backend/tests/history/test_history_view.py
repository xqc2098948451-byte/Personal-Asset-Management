import json

import pytest

from tests.history.helpers import env, market_template, history_env
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report


def test_original_corrected_views_and_deterministic_chain(history_env):
    from pam.history.amendments import commit_snapshot_amendment
    from pam.history.views import HistoryView
    e = history_env
    s = prepared(e)
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    p2 = fact_preview(e, s, amount=130000)
    b = commit_snapshot_amendment(p2, owner_id=e['owner'].pk, token=p2.token)
    view = HistoryView(owner_id=e['owner'].pk)
    original = view.snapshot(s.pk, mode='ORIGINAL')
    corrected = view.snapshot(s.pk)
    assert original.payload == json.loads(s.payload) and original.effective_hash == s.payload_hash
    assert corrected.payload == json.loads(b.corrected_payload) and corrected.effective_hash == b.corrected_payload_hash
    assert [x['id'] for x in corrected.amendment_chain] == [str(a.pk), str(b.pk)]
    assert corrected.integrity_status == 'VALID' and corrected.replay_availability == 'UNAVAILABLE'
    assert corrected.correction_scope == 'EXPLICIT_VERIFIABLE_CORRECTION_INPUT'
    assert corrected.calculation_reproduced is False
    assert view.snapshot(s.pk) == corrected


def test_history_view_owner_scope_and_invalid_mode(history_env):
    from pam.history.views import HistoryView
    from pam.history.models import MonthlySnapshot, HistoricalReport
    e = history_env
    s, r = prepared(e), report(e).report
    foreign = HistoryView(owner_id=e['owner'].pk + 1)
    with pytest.raises(MonthlySnapshot.DoesNotExist):
        foreign.snapshot(s.pk)
    with pytest.raises(HistoricalReport.DoesNotExist):
        foreign.report(r.pk)
    with pytest.raises(ValueError):
        HistoryView(owner_id=e['owner'].pk).snapshot(s.pk, mode='LATEST')


def test_integrity_failure_is_explicit_and_separate_from_availability(history_env, monkeypatch):
    from pam.history.views import HistoryView
    e = history_env
    s = prepared(e)
    def bad(*a, **k):
        raise ValueError('Synthetic compact corruption')
    monkeypatch.setattr('pam.history.views.effective_artifact', bad)
    result = HistoryView(owner_id=e['owner'].pk).snapshot(s.pk)
    assert result.integrity_status == 'INVALID' and result.payload is None
    assert result.replay_availability == 'UNAVAILABLE'


def test_same_timestamp_chain_follows_links_instead_of_uuid_order(history_env):
    from datetime import datetime, timezone
    from pam.history.amendments import commit_snapshot_amendment
    from pam.history.views import HistoryView
    e = history_env
    s = prepared(e)
    at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    amendments = []
    for amount in (120000, 130000, 140000):
        p = fact_preview(e, s, amount=amount, clock=lambda: at)
        amendments.append(commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token))
    assert [a['id'] for a in HistoryView(owner_id=e['owner'].pk).snapshot(s.pk).amendment_chain] == [str(a.pk) for a in amendments]


@pytest.mark.parametrize('kind', ['SNAPSHOT', 'REPORT'])
def test_concurrent_append_cannot_mix_effective_payload_and_amendment_chain(history_env, monkeypatch, kind):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connections, close_old_connections
    from pam.calculation.models import json_text
    from pam.calculation.context import digest
    import pam.history.views as views
    from pam.history.amendments import (commit_snapshot_amendment, preview_report_amendment,
        commit_report_amendment)
    from tests.history.helpers import snapshot
    e = history_env
    if kind == 'SNAPSHOT':
        original = prepared(e)
        preview = fact_preview(e, original)
        commit = commit_snapshot_amendment
        read_name = 'snapshot'
    else:
        original = report(e).report
        snapshot(e)
        preview = preview_report_amendment(owner_id=e['owner'].pk, report_id=original.pk, include_new_snapshots=True)
        commit, read_name = commit_report_amendment, 'report'
    resolver = views.effective_artifact
    def writer():
        close_old_connections()
        try:
            return commit(preview, owner_id=e['owner'].pk, token=preview.token)
        finally:
            connections.close_all()
    def interleaved(*args, **kwargs):
        resolved = resolver(*args, **kwargs)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(writer).result(timeout=20)
        return resolved
    monkeypatch.setattr(views, 'effective_artifact', interleaved)
    result = getattr(views.HistoryView(owner_id=e['owner'].pk), read_name)(original.pk)
    assert result.integrity_status == 'VALID'
    assert digest(json_text(result.payload)) == result.effective_hash
    assert result.effective_hash == (result.amendment_chain[-1]['corrected_payload_hash']
        if result.amendment_chain else original.payload_hash)
    monkeypatch.setattr(views, 'effective_artifact', resolver)
    fresh = getattr(views.HistoryView(owner_id=e['owner'].pk), read_name)(original.pk)
    assert len(fresh.amendment_chain) == 1 and fresh.effective_hash != original.payload_hash
