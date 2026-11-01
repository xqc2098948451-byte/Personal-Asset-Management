"""Historical archive state follows accepted revisions, never current identity flags."""
import json
from datetime import date, timedelta
from uuid import uuid4

import pytest

from tests.history.helpers import (env, market_template, history_env, confirmations,
    historical_run, snapshot, END, CONFIRMED)


def holding(e, with_dca):
    from pam.accounts.models import Holding, HoldingRevision, FundInstrument, DCAPlan, DCAPlanRevision
    from pam.core.transactions import run_short_write
    c = next(c for c in e['confirmations'] if c.module == 'equity')
    def write():
        h = Holding.objects.create(owner=e['owner'], fund=FundInstrument.objects.create(fund_code='SYNTH-ARCHIVE'),
            module='equity', bucket='sp500')
        revision = HoldingRevision.objects.create(holding=h, confirmation=c, logical_entity_type='holding',
            logical_entity_id=h.pk, created_at=c.confirmed_at, as_of_date=END, source_timezone='Asia/Shanghai',
            units_scaled=0, total_cost_minor=0, pending_kind='NONE', conflict_status='CLEAR', operation='CREATE')
        dca = None
        if with_dca:
            plan = DCAPlan.objects.create(holding=h, owner=h.owner, module=h.module, fund=h.fund)
            dca = DCAPlanRevision.objects.create(plan=plan, confirmation=c, logical_entity_type='dca_plan',
                logical_entity_id=plan.pk, created_at=c.confirmed_at, as_of_date=END, source_timezone='Asia/Shanghai',
                amount_minor=10000, frequency_kind='MONTHLY', active=True, effective_date=END)
        return revision, dca
    return run_short_write(write)


def archive(e, revision, dca, *, day=END):
    from pam.accounts.models import AccountConfirmation, Holding, HoldingRevision, DCAPlanRevision
    from pam.core.transactions import bump_generation, run_short_write
    def write():
        c = AccountConfirmation.objects.create(owner=e['owner'], module='equity', period=day.strftime('%Y-%m'),
            as_of_date=day, confirmed_at=CONFIRMED+timedelta(hours=1), source_kind='USER_MANUAL', content_hash='1'*64,
            preview_id=uuid4(), idempotency_key=str(uuid4()), request_hash='2'*64,
            published_generation=bump_generation(), purpose='HOLDING_ARCHIVE_V1')
        HoldingRevision.objects.create(holding=revision.holding, confirmation=c, logical_entity_type='holding',
            logical_entity_id=revision.holding_id, previous_revision=revision, created_at=c.confirmed_at,
            as_of_date=day, source_timezone='Asia/Shanghai', units_scaled=0, total_cost_minor=0,
            pending_kind='NONE', conflict_status='CLEAR', operation='ARCHIVE')
        if dca:
            DCAPlanRevision.objects.create(plan=dca.plan, confirmation=c, logical_entity_type='dca_plan',
                logical_entity_id=dca.plan_id, previous_revision=dca, created_at=c.confirmed_at,
                as_of_date=day, source_timezone='Asia/Shanghai', amount_minor=10000,
                frequency_kind='MONTHLY', active=False, effective_date=END)
        Holding.objects.filter(pk=revision.holding_id).update(archived_at=c.confirmed_at)
    run_short_write(write)


@pytest.mark.parametrize('with_dca', [False, True])
def test_cutoff_archive_confirmation_and_child_dca_match_legal_wu021_run(history_env, with_dca):
    e = history_env
    revision, dca = holding(e, with_dca)
    archive(e, revision, dca)
    if with_dca:
        confirmations(e, when=CONFIRMED+timedelta(hours=2), modules=('equity',))
    run = historical_run(e, valuation_at=CONFIRMED+timedelta(hours=3))
    assert json.loads(run.input_manifest)['accounts'] == []
    row = snapshot(e).snapshot
    assert row.valuation_run_id == run.pk


def test_current_archive_after_cutoff_cannot_remove_historical_holding_or_dca(history_env):
    e = history_env
    revision, dca = holding(e, True)
    run = historical_run(e)
    archive(e, revision, dca, day=date(2026, 11, 1))
    row = snapshot(e).snapshot
    assert row.valuation_run_id == run.pk
    accounts = json.loads(row.payload)['accounts']
    assert {a['reference']['id'] for a in accounts} == {str(revision.pk), str(dca.pk)}
