"""Corrections must be derived from exact independently stored historical facts."""
from dataclasses import replace
from datetime import timedelta
import json

import pytest

from tests.history.helpers import env, market_template, history_env, cash, snapshot, confirmations, CAPTURED
from tests.history.test_reports import report


def fact_preview(e, s, *, amount=120000, **changes):
    from pam.history.amendments import AccountFact, preview_snapshot_amendment
    old = e.get('cash_revision') or cash(e)
    if 'cash_revision' not in e:
        e['cash_revision'] = old
    c = confirmations(e, when=CAPTURED + timedelta(days=1))
    revision = cash(e, confirmation=next(v for v in c if v.module == 'cash'), previous=old, amount=amount)
    e['cash_revision'] = revision
    return preview_snapshot_amendment(**(dict(owner_id=e['owner'].pk, snapshot_id=s.pk,
        corrections=(AccountFact('cash_position', str(revision.pk), 'amount_minor'),),
        reason='Accepted historical account correction') | changes))


def prepared(e):
    e['cash_revision'] = cash(e)
    return snapshot(e).snapshot


def test_verified_narrow_correction_keeps_original_and_original_strategy(history_env):
    from pam.history.amendments import commit_snapshot_amendment, validate_amendment_chain
    from pam.history.models import HistoryCorrectionRun
    e = history_env
    s = prepared(e)
    frozen = (s.payload, s.payload_hash, s.input_manifest, s.manifest_hash)
    p = fact_preview(e, s)
    assert p.status == 'READY' and p.original_strategy_bindings == {'2026-10': json.loads(s.payload)['strategy']}
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    assert a.original_strategy_bindings == p.original_strategy_bindings
    run = HistoryCorrectionRun.objects.get(pk=a.correction_run_id)
    assert run.replay_mode == 'VERIFIED_CORRECTION'
    assert json.loads(a.correction_manifest)['scope'] == 'EXPLICIT_VERIFIABLE_CORRECTION_INPUT'
    assert json.loads(run.output_manifest)['calculation_reproduced'] is False
    assert json.loads(a.corrected_payload)['accounts'][0]['data']['amount_minor'] == 120000
    s.refresh_from_db()
    assert frozen == (s.payload, s.payload_hash, s.input_manifest, s.manifest_hash)
    assert validate_amendment_chain(s, owner_id=e['owner'].pk, artifact_kind='SNAPSHOT') == [a]


def test_stale_preview_rejected_and_chain_is_append_only(history_env):
    from pam.history.amendments import commit_snapshot_amendment, AmendmentConflict, validate_amendment_chain
    e = history_env
    s = prepared(e)
    p, stale = fact_preview(e, s), fact_preview(e, s, amount=130000)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    with pytest.raises(AmendmentConflict, match='AMENDMENT_CHAIN_CONFLICT'):
        commit_snapshot_amendment(stale, owner_id=e['owner'].pk, token=stale.token)
    new = fact_preview(e, s, amount=140000)
    b = commit_snapshot_amendment(new, owner_id=e['owner'].pk, token=new.token)
    assert b.previous_amendment_id == a.pk and new.base_latest_amendment_id == str(a.pk)
    assert b.original_value_hash == a.corrected_payload_hash
    assert validate_amendment_chain(s, owner_id=e['owner'].pk, artifact_kind='SNAPSHOT') == [a, b]


@pytest.mark.parametrize('field,value', [('proposed_corrected_payload', '{}'), ('original_effective_view_hash', 'a'*64),
    ('reason', 'changed'), ('base_latest_amendment_id', '00000000-0000-0000-0000-000000000001')])
def test_preview_tampering_rejected(history_env, field, value):
    from pam.history.amendments import commit_snapshot_amendment
    e = history_env
    s = prepared(e)
    p = fact_preview(e, s)
    with pytest.raises(ValueError):
        commit_snapshot_amendment(replace(p, **{field: value}), owner_id=e['owner'].pk, token=p.token)


@pytest.mark.parametrize('input_kind', ['current_market', 'current_account', 'zero_default', 'guessed_data'])
def test_unverified_inputs_cannot_fill_history(history_env, input_kind):
    from pam.history.amendments import preview_snapshot_amendment
    s = prepared(history_env)
    with pytest.raises(ValueError, match='EXPLICIT_HISTORICAL_EVIDENCE_REQUIRED'):
        preview_snapshot_amendment(owner_id=history_env['owner'].pk, snapshot_id=s.pk,
            corrections=({'kind': input_kind, 'value': 0},))


def test_missing_old_inputs_recompute_unavailable_no_failed_run(history_env):
    from pam.history.amendments import preview_snapshot_amendment, commit_snapshot_amendment
    from pam.history.models import HistoryCorrectionRun
    s = snapshot(history_env).snapshot
    p = preview_snapshot_amendment(owner_id=history_env['owner'].pk, snapshot_id=s.pk, requires_recompute=True)
    assert p.status == 'RECOMPUTE_UNAVAILABLE'
    with pytest.raises(ValueError, match='RECOMPUTE_UNAVAILABLE'):
        commit_snapshot_amendment(p, owner_id=history_env['owner'].pk, token=p.token)
    assert HistoryCorrectionRun.objects.count() == 0


def test_recompute_uses_corrected_cash_and_original_valuation(history_env):
    from pam.history.amendments import commit_snapshot_amendment
    from pam.history.views import HistoryView
    from tests.history.helpers import historical_run

    e = history_env
    e['cash_revision'] = cash(e)
    run = historical_run(e)
    s = snapshot(e, run_id=run.pk).snapshot
    p = fact_preview(e, s, requires_recompute=True)
    assert p.status == 'READY'
    commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    view = HistoryView(owner_id=e['owner'].pk)
    original = view.snapshot(s.pk, mode='ORIGINAL')
    corrected = view.snapshot(s.pk)
    assert corrected.calculation_reproduced is True
    def cash_total(view):
        return next(m['value'] for m in view.payload['publication']['metrics']
            if m['metric_key'] == 'allocation.cash_total')
    assert cash_total(original) == '1000'
    assert cash_total(corrected) == '1200'


def test_snapshot_correction_does_not_change_report_without_explicit_report_amendment(history_env):
    from pam.history.amendments import (commit_snapshot_amendment, preview_report_amendment,
        commit_report_amendment, validate_amendment_chain)
    from pam.history.views import HistoryView
    e = history_env
    s = prepared(e)
    r = report(e).report
    view = HistoryView(owner_id=e['owner'].pk)
    before = view.report(r.pk)
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    assert view.report(r.pk).payload == before.payload
    assert view.report(r.pk).effective_hash == r.payload_hash
    rp = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk,
        snapshot_amendment_ids=(a.pk,), include_new_snapshots=False, reason='Explicit derived correction')
    ra = commit_report_amendment(rp, owner_id=e['owner'].pk, token=rp.token)
    corrected = view.report(r.pk)
    assert corrected.effective_hash == ra.corrected_payload_hash
    assert corrected.payload['periods']['2026-10']['snapshot_amendment_id'] == str(a.pk)
    assert validate_amendment_chain(r, owner_id=e['owner'].pk, artifact_kind='REPORT') == [ra]
    r.refresh_from_db()
    assert r.payload_hash == before.original_hash and json.loads(r.payload) == before.payload


def test_report_recomputes_metrics_from_explicit_month_correction(history_env):
    from pam.history.amendments import commit_report_amendment, commit_snapshot_amendment, preview_report_amendment
    from pam.history.views import HistoryView
    from tests.history.helpers import historical_run

    e = history_env
    e['cash_revision'] = cash(e)
    run = historical_run(e)
    s = snapshot(e, run_id=run.pk).snapshot
    r = report(e).report
    narrow = fact_preview(e, s)
    chosen = commit_snapshot_amendment(narrow, owner_id=e['owner'].pk, token=narrow.token)
    preview = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk,
        snapshot_amendment_ids=(chosen.pk,), requires_recompute=True)
    assert preview.status == 'READY'
    commit_report_amendment(preview, owner_id=e['owner'].pk, token=preview.token)
    view = HistoryView(owner_id=e['owner'].pk).report(r.pk)
    assert view.calculation_reproduced is True
    month = view.payload['periods'][s.period]
    assert month['snapshot_amendment_id'] == str(chosen.pk)
    metrics = {m['metric_key']: m['value'] for m in month['frozen_payload']['publication']['metrics']}
    assert metrics['allocation.cash_total'] == '1200'


def test_late_month_can_be_added_only_by_report_amendment(history_env):
    from pam.history.amendments import preview_report_amendment, commit_report_amendment
    e = history_env
    r = report(e).report
    snapshot(e)
    p = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk, include_new_snapshots=True)
    a = commit_report_amendment(p, owner_id=e['owner'].pk, token=p.token)
    assert json.loads(a.corrected_payload)['present_snapshot_count'] == 1
    assert json.loads(r.payload)['present_snapshot_count'] == 0


def test_preview_and_commit_owner_isolation(history_env):
    from pam.history.amendments import preview_snapshot_amendment, commit_snapshot_amendment
    from pam.history.models import MonthlySnapshot
    e = history_env
    s = prepared(e)
    with pytest.raises(MonthlySnapshot.DoesNotExist):
        preview_snapshot_amendment(owner_id=e['owner'].pk + 1, snapshot_id=s.pk)
    p = fact_preview(e, s)
    with pytest.raises(ValueError, match='PREVIEW_OWNER_MISMATCH'):
        commit_snapshot_amendment(p, owner_id=e['owner'].pk + 1, token=p.token)


def test_new_active_strategy_does_not_change_correction_strategy(history_env):
    from datetime import datetime, timezone
    from tests.history.test_reports import append_strategy
    from pam.history.amendments import commit_snapshot_amendment
    e = history_env
    s = prepared(e)
    active = append_strategy(e, datetime(2026, 11, 1, tzinfo=timezone.utc))
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    strategy = a.original_strategy_bindings['2026-10']
    assert strategy['id'] == str(s.strategy_version_id) and strategy['id'] != str(active.pk)
    assert strategy['content_hash'] == s.strategy_hash


def test_report_amendment_chain_preserves_prior_corrections(history_env):
    from pam.history.amendments import preview_report_amendment, commit_report_amendment, commit_snapshot_amendment
    e = history_env
    s = prepared(e)
    r = report(e).report
    amendments = []
    for amount in (120000, 130000):
        sp = fact_preview(e, s, amount=amount)
        sa = commit_snapshot_amendment(sp, owner_id=e['owner'].pk, token=sp.token)
        rp = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk, snapshot_amendment_ids=(sa.pk,))
        amendments.append(commit_report_amendment(rp, owner_id=e['owner'].pk, token=rp.token))
    assert amendments[1].previous_amendment_id == amendments[0].pk
    assert amendments[1].original_value_hash == amendments[0].corrected_payload_hash
    assert json.loads(amendments[1].corrected_payload)['periods']['2026-10']['frozen_payload']['accounts'][0]['data']['amount_minor'] == 130000
