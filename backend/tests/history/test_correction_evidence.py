"""Independent review regressions: self-consistent hashes are not factual proof."""
from datetime import date, datetime, timedelta
import json

import pytest
from django.db import connection

from tests.history.helpers import env, market_template, history_env, confirmations, CAPTURED, snapshot
from tests.history.test_amendments import prepared, fact_preview


def forged(e, mode):
    from pam.calculation.models import json_text
    from pam.calculation.context import digest
    from pam.history.models import HistoryCorrectionRun, SnapshotAmendment
    s = prepared(e)
    p = fact_preview(e, s)
    evidence, output = json.loads(p.correction_input_manifest), json.loads(p.proposed_corrected_payload)
    m = json.loads(p.proposed_correction_manifest)
    if mode == 'value':
        evidence['patches'][0]['value'] = 999999999
        output['accounts'][0]['data']['amount_minor'] = 999999999
    elif mode == 'provenance':
        evidence['patches'][0]['provenance']['revision_hash'] = 'f'*64
    elif mode == 'strategy':
        m['corrected_strategy_bindings'] = {}
    inputs, corrected = json_text(evidence), json_text(output)
    m.update(evidence=evidence, correction_input_hash=digest(inputs), corrected_payload_hash=digest(corrected))
    manifest = json_text(m)
    run = HistoryCorrectionRun(owner_id=e['owner'].pk, artifact_kind='SNAPSHOT', artifact_id=s.pk,
        original_strategy_bindings=p.original_strategy_bindings, original_artifact_hash=s.payload_hash,
        input_manifest=inputs, input_hash=digest(inputs), calculator_versions=m['calculator_versions'],
        rule_versions=m['rule_versions'], output_manifest=manifest, output_hash=digest(manifest), replay_mode='VERIFIED_CORRECTION')
    a = SnapshotAmendment(owner_id=e['owner'].pk, original_snapshot=s, correction_run=run,
        corrected_at=datetime.fromisoformat(p.corrected_at), reason=p.reason, original_value_hash=s.payload_hash,
        corrected_payload=corrected, corrected_payload_hash=digest(corrected), correction_manifest=manifest,
        manifest_hash=digest(manifest), original_strategy_bindings=p.original_strategy_bindings)
    return s, run, a


@pytest.mark.parametrize('mode', ['value', 'provenance', 'strategy'])
def test_ordinary_orm_rejects_self_hashed_false_correction_evidence(history_env, mode):
    from pam.history.models import HistoryCorrectionRun, SnapshotAmendment
    s, run, a = forged(history_env, mode)
    with pytest.raises(ValueError, match='CORRECTION_(EVIDENCE|OUTPUT|STRATEGY)_MISMATCH'):
        run.save()
    assert not HistoryCorrectionRun.objects.exists() and not SnapshotAmendment.objects.exists()


def raw_insert(row):
    fields = row._meta.concrete_fields
    columns = ','.join(connection.ops.quote_name(f.column) for f in fields)
    params = [f.get_db_prep_save(getattr(row, f.attname), connection=connection) for f in fields]
    with connection.cursor() as cursor:
        cursor.execute(f'INSERT INTO {row._meta.db_table} ({columns}) VALUES ({",".join(["%s"] * len(fields))})', params)


def test_independent_read_rejects_false_fact_even_when_model_validation_was_bypassed(history_env):
    from pam.history.views import HistoryView
    s, run, a = forged(history_env, 'value')
    raw_insert(run)
    raw_insert(a)
    result = HistoryView(owner_id=history_env['owner'].pk).snapshot(s.pk)
    assert result.integrity_status == 'INVALID' and result.payload is None


def test_bond_scalar_correction_cannot_break_original_quantity_conversion(history_env):
    from pam.accounts.models import BondInstrument, BondHolding, BondHoldingRevision
    from pam.accounts.bonds import UNIT_FACTOR
    from pam.history.amendments import AccountFact, preview_snapshot_amendment
    e = history_env
    holding = BondHolding.objects.create(owner=e['owner'],
        instrument=BondInstrument.objects.create(bond_code='SYNTHETIC-WU023-CONTEXT'))
    c = next(c for c in e['confirmations'] if c.module == 'bond')
    common = dict(holding=holding, logical_entity_type='bond_holding', logical_entity_id=holding.pk,
        as_of_date=c.as_of_date, source_timezone='Asia/Shanghai', quantity_basis='UNITS_CONVERSION',
        face_value_per_unit_minor=10000, unit_source_kind='USER_MANUAL', total_cost_minor=10000)
    old = BondHoldingRevision.objects.create(**common, confirmation=c, created_at=c.confirmed_at,
        original_units_scaled=UNIT_FACTOR, face_amount_minor=10000, unit_source_confirmation=c, operation='CREATE')
    s = snapshot(e).snapshot
    c2 = next(c for c in confirmations(e, when=CAPTURED+timedelta(days=1)) if c.module == 'bond')
    new = BondHoldingRevision.objects.create(**common, confirmation=c2, created_at=c2.confirmed_at,
        original_units_scaled=2*UNIT_FACTOR, face_amount_minor=20000, unit_source_confirmation=c2,
        previous_revision=old, operation='REVISE')
    with pytest.raises(ValueError, match='CORRECTION_ACCOUNT_CONTEXT_MISMATCH'):
        preview_snapshot_amendment(owner_id=e['owner'].pk, snapshot_id=s.pk,
            corrections=(AccountFact('bond_holding', str(new.pk), 'face_amount_minor'),))


@pytest.mark.parametrize('context', [{'frequency_kind': 'WEEKLY'}, {'effective_date': date(2026, 12, 1)}, {'active': False}])
def test_dca_amount_cannot_be_spliced_into_other_frequency_or_effective_context(history_env, context):
    from pam.accounts.models import DCAPlanRevision
    from tests.history.test_snapshot_archives import holding
    from pam.history.amendments import AccountFact, preview_snapshot_amendment
    e = history_env
    _, old = holding(e, True)
    s = snapshot(e).snapshot
    c = next(c for c in confirmations(e, when=CAPTURED+timedelta(days=1)) if c.module == 'equity')
    new = DCAPlanRevision.objects.create(**(dict(plan=old.plan, confirmation=c, logical_entity_type='dca_plan',
        logical_entity_id=old.plan_id, previous_revision=old, created_at=c.confirmed_at,
        as_of_date=old.as_of_date, source_timezone='Asia/Shanghai', amount_minor=20000,
        frequency_kind='MONTHLY', active=True, effective_date=old.effective_date) | context))
    with pytest.raises(ValueError, match='CORRECTION_ACCOUNT_CONTEXT_MISMATCH'):
        preview_snapshot_amendment(owner_id=e['owner'].pk, snapshot_id=s.pk,
            corrections=(AccountFact('dca_plan', str(new.pk), 'amount_minor'),))


def test_cash_amount_correction_preserves_original_intended_asset_semantics(history_env):
    from pam.accounts.models import CashPositionRevision
    from pam.history.amendments import AccountFact, preview_snapshot_amendment
    e = history_env
    s = prepared(e)
    old = e['cash_revision']
    c = next(c for c in confirmations(e, when=CAPTURED+timedelta(days=1)) if c.module == 'cash')
    new = CashPositionRevision.objects.create(position=old.position, confirmation=c,
        logical_entity_type='cash_position', logical_entity_id=old.position_id, previous_revision=old,
        created_at=c.confirmed_at, as_of_date=old.as_of_date, source_timezone='Asia/Shanghai',
        amount_minor=200000, currency='CNY', cash_kind='PENDING_ALLOCATION', intended_asset_class='gold', operation='REVISE')
    with pytest.raises(ValueError, match='CORRECTION_ACCOUNT_CONTEXT_MISMATCH'):
        preview_snapshot_amendment(owner_id=e['owner'].pk, snapshot_id=s.pk,
            corrections=(AccountFact('cash_position', str(new.pk), 'amount_minor'),))


def test_report_correction_evidence_is_frozen_when_another_missing_month_arrives(history_env):
    from tests.history.test_reports import report
    from pam.history.amendments import preview_report_amendment, commit_report_amendment
    from pam.history.views import HistoryView
    e = history_env
    r = report(e).report
    snapshot(e, period='2026-09')
    p = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk, include_new_snapshots=True)
    a = commit_report_amendment(p, owner_id=e['owner'].pk, token=p.token)
    before = HistoryView(owner_id=e['owner'].pk).report(r.pk)
    assert before.integrity_status == 'VALID' and before.payload['present_snapshot_count'] == 1
    snapshot(e)
    after = HistoryView(owner_id=e['owner'].pk).report(r.pk)
    assert after.integrity_status == 'VALID'
    assert after.payload == before.payload and after.effective_hash == a.corrected_payload_hash
