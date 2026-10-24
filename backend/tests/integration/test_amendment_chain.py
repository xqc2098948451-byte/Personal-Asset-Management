from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import json

from django.db import connections, close_old_connections

from tests.history.helpers import env, market_template, history_env
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report
from tests.collector.test_retention_foundation import add, NOW
from tests.history.helpers import historical_run, snapshot
from tests.history.test_snapshot_gc import supersede


def test_concurrent_snapshot_amendments_have_one_winner(history_env):
    from pam.history.amendments import commit_snapshot_amendment, AmendmentConflict
    from pam.history.models import SnapshotAmendment, HistoryCorrectionRun
    e = history_env
    s = prepared(e)
    previews = [fact_preview(e, s, amount=a) for a in (120000, 130000)]
    gate = Barrier(2)
    def commit(p):
        close_old_connections()
        gate.wait(timeout=20)
        try:
            commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
            return 'COMMITTED'
        except AmendmentConflict:
            return 'AMENDMENT_CHAIN_CONFLICT'
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(commit, previews))
    assert sorted(results) == ['AMENDMENT_CHAIN_CONFLICT', 'COMMITTED']
    assert SnapshotAmendment.objects.count() == HistoryCorrectionRun.objects.count() == 1


def test_concurrent_report_amendments_have_one_winner(history_env):
    from pam.history.amendments import preview_report_amendment, commit_report_amendment, AmendmentConflict
    from pam.history.models import ReportAmendment
    e = history_env
    r = report(e).report
    snapshot(e)
    previews = [preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk, include_new_snapshots=True) for _ in range(2)]
    gate = Barrier(2)
    def commit(p):
        close_old_connections()
        gate.wait(timeout=20)
        try:
            commit_report_amendment(p, owner_id=e['owner'].pk, token=p.token)
            return 'COMMITTED'
        except AmendmentConflict:
            return 'AMENDMENT_CHAIN_CONFLICT'
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(commit, previews))
    assert sorted(results) == ['AMENDMENT_CHAIN_CONFLICT', 'COMMITTED']
    assert ReportAmendment.objects.count() == 1


def test_gc_and_reopen_preserve_originals_and_both_correction_chains(history_env, monkeypatch):
    from pam.history.amendments import commit_snapshot_amendment, preview_report_amendment, commit_report_amendment
    from pam.history.views import HistoryView
    from pam.market.models import Observation, RawBody, RetentionPin
    e = history_env
    e['cash_revision'] = __import__('tests.history.helpers', fromlist=['cash']).cash(e)
    nav = add(e)
    historical_run(e, observation_ids=(nav.pk,))
    s = snapshot(e).snapshot
    r = report(e).report
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    rp = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk, snapshot_amendment_ids=(a.pk,))
    ra = commit_report_amendment(rp, owner_id=e['owner'].pk, token=rp.token)
    frozen = [(v.payload_hash, v.manifest_hash) for v in (s, r)] + [(v.corrected_payload_hash, v.manifest_hash) for v in (a, ra)]
    assert not RetentionPin.objects.filter(owner_id='WU023_HISTORICAL_EVIDENCE').exists()
    supersede(e)
    assert e['service'].delete_observation(e['service'].candidate(nav.pk, NOW))
    assert e['service'].prune_body(e['service'].body_candidate(nav.evidence.body_id, NOW))
    connections.close_all()
    view = HistoryView(owner_id=e['owner'].pk)
    for kind, identity in ((view.snapshot, s.pk), (view.report, r.pk)):
        original, corrected = kind(identity, mode='ORIGINAL'), kind(identity)
        assert original.integrity_status == corrected.integrity_status == 'VALID'
        assert corrected.amendment_chain and corrected.replay_availability == 'UNAVAILABLE'
    for v in (s, r, a, ra):
        v.refresh_from_db()
    assert frozen == [(v.payload_hash, v.manifest_hash) for v in (s, r)] + [(v.corrected_payload_hash, v.manifest_hash) for v in (a, ra)]
    for text in (r.payload, r.input_manifest, a.corrected_payload, a.correction_manifest, ra.corrected_payload, ra.correction_manifest):
        assert 'unit_nav' not in text and 'official-fixture' not in text and 'sample_ids' not in text

    # Compact integrity paths have no live market join even after reopening.
    def forbidden(*args, **kwargs):
        raise AssertionError('Live market access in compact integrity')
    monkeypatch.setattr('pam.history.views.snapshot_replay_availability', lambda *a, **k: 'UNAVAILABLE')
    monkeypatch.setattr('pam.history.views.snapshot_evidence_availability', lambda *a, **k: 'UNAVAILABLE')
    for model in (Observation, RawBody):
        for method in ('filter', 'get', 'all'):
            monkeypatch.setattr(model.objects, method, forbidden)
    assert view.snapshot(s.pk).integrity_status == view.report(r.pk).integrity_status == 'VALID'
