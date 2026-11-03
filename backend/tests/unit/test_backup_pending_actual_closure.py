"""Archive-local pending investment closure, with all database execution blocked."""
from datetime import date, datetime, timezone
import json
from uuid import UUID

import pytest

from pam.backup import split_contract as personal
from pam.backup.calculation_closure import POLICY, validate_personal_closure
from pam.backup.restore import RestoreInvalid


def _id(number):
    return UUID(int=number)


def archive(*, changed=True, change_generation=4, declared_pending=True, unavailable=True):
    """R3 has the same cost/units as R2; only R2 may reveal an actual purchase."""
    from pam.accounts.cashflow import project_cashflow
    from pam.calculation.assessment import packed

    tables = {table: dict(columns=list(columns), rows=[]) for table, columns in personal.TABLES.items()}
    def put(table, **values):
        tables[table]['rows'].append([values.get(column) for column in personal.TABLES[table]])

    owner = 7
    timestamp = datetime(2026, 11, 3, 10, tzinfo=timezone.utc).isoformat()
    fund, holding, plan, plan_revision = (_id(number) for number in (10, 11, 12, 13))
    revisions = [_id(number) for number in (21, 22, 23)]
    confirmations = [_id(number) for number in (31, 32, 33)]
    put('auth_user', id=owner)
    put('core_systemstate', id=1, data_generation=5)
    put('accounts_dcaplan', id=plan.hex, owner_id=owner, holding_id=holding.hex,
        fund_id=fund.hex, module='equity')
    put('accounts_dcaplanrevision', revision_id=plan_revision.hex, plan_id=plan.hex)
    put('accounts_holding', id=holding.hex, owner_id=owner, fund_id=fund.hex, module='equity')
    for index, (revision, confirmation, generation) in enumerate(zip(revisions, confirmations, (1, change_generation, 5))):
        put('accounts_accountconfirmation', id=confirmation.hex, owner_id=owner, published_generation=generation)
        put('accounts_holdingrevision', revision_id=revision.hex, holding_id=holding.hex,
            previous_revision_id=revisions[index - 1].hex if index else None, confirmation_id=confirmation.hex,
            as_of_date='2026-11-03', units_scaled=2000000 if changed and index else 1000000,
            total_cost_minor=20000 if changed and index else 10000)

    events = []
    for number, kind, amount, generation in ((41, 'BASELINE', 100000, 1),
            (42, 'SIMULATION_PLAN', 10000, 2), (43, 'SIMULATED_INVESTMENT', 10000, 3)):
        row = dict(id=str(_id(number)), kind=kind, as_of_date='2026-11-03', amount_minor=amount,
            label=None, simulation_id=None, actual_revision_id=None,
            plan_id=str(plan) if number != 41 else None,
            plan_revision_id=str(plan_revision) if number != 41 else None, generation=generation)
        events.append(row)
        put('accounts_cashflowevent', **{key: value for key, value in row.items() if key not in
            ('id', 'plan_id', 'plan_revision_id', 'generation')}, id=_id(number).hex, owner_id=owner,
            plan_id=plan.hex if number != 41 else None, plan_revision_id=plan_revision.hex if number != 41 else None,
            published_generation=generation, idempotency_key=f'backup-pending-{number}', request_hash='a' * 64,
            created_at=timestamp)
    snapshot = dict(schema_version='cashflow-v1', events=events)
    account = dict(reference=dict(entity_type='holding_revision', id=str(revisions[-1]), version=None),
        entity=dict(id=str(holding), owner_id=owner, fund_id=str(fund), module='equity'),
        data=dict(revision_id=str(revisions[-1]), confirmation_id=str(confirmations[-1]),
            previous_revision_id=str(revisions[-2]), units_scaled=2000000 if changed else 1000000,
            total_cost_minor=20000 if changed else 10000))
    manifest = dict(calculation_closure_policy=POLICY, cashflow=snapshot, cashflow_actual_revisions=[],
        cashflow_pending_actual_changes=[events[-1]['id']] if declared_pending else [], accounts=[account], market=[])
    context = dict(account_revision_refs=[{'$ref': dict(entity_type='cashflow_event_revision', id=row['id'], version=1)}
        for row in events], market_observation_refs=[])
    capture_id, strategy_id = _id(51), _id(52)
    manifest_text, context_text = personal.canonical(manifest).decode(), personal.canonical(context).decode()
    put('calculation_inputcapture', id=capture_id.hex, owner_id=owner, strategy_version_id=strategy_id.hex,
        generation=5, valuation_date='2026-11-03', valuation_at=timestamp,
        manifest=manifest_text, input_hash=personal.digest(manifest), context_manifest=context_text,
        context_hash=personal.digest(context))
    projection = project_cashflow(snapshot, date(2026, 11, 3))
    if unavailable:
        projection = {**projection, 'state': 'UNAVAILABLE',
            'missing_reasons': ['CASH_PENDING_ACTUAL_CONFIRMATION_REQUIRED']}
    compact = dict(cashflow=packed(projection))
    put('calculation_valuationrun', id=_id(53).hex, owner_id=owner, strategy_version_id=strategy_id.hex,
        capture_id=capture_id.hex, valuation_date='2026-11-03', valuation_at=timestamp, data_generation=5,
        input_manifest=manifest_text, input_hash=personal.digest(manifest), context_manifest=context_text,
        context_hash=personal.digest(context), compact_manifest=personal.canonical(compact).decode(),
        compact_hash=personal.digest(compact))
    return tables


def test_legitimate_unavailable_capture_keeps_earlier_actual_change_behind_unchanged_latest_revision(django_db_blocker):
    tables = archive()
    with django_db_blocker.block():
        validate_personal_closure(tables)


@pytest.mark.parametrize('changed,declared_pending,unavailable', [(True, False, False),
    (False, True, False), (True, False, True)])
def test_pending_vector_is_rebuilt_from_archived_facts_and_cannot_be_forged(changed, declared_pending, unavailable, django_db_blocker):
    tables = archive(changed=changed, declared_pending=declared_pending, unavailable=unavailable)
    with django_db_blocker.block(), pytest.raises(RestoreInvalid, match='cashflow|closure'):
        validate_personal_closure(tables)


@pytest.mark.parametrize('changed,change_generation', [(False, 4), (True, 2)])
def test_archive_without_post_simulation_change_keeps_ready_projection(changed, change_generation, django_db_blocker):
    tables = archive(changed=changed, change_generation=change_generation, declared_pending=False, unavailable=False)
    with django_db_blocker.block():
        validate_personal_closure(tables)
