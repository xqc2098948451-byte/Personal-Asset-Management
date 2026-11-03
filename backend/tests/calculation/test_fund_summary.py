"""Captured fund summary outputs, with no live account or market fallback."""
from datetime import date, timedelta
from dataclasses import replace
from decimal import Decimal, localcontext, ROUND_UP
import json
from uuid import UUID, uuid4

import pytest
from django.contrib.auth import get_user_model

from tests.calculation.test_publication import publication_env, capture
from tests.collector.test_retention_foundation import env, market_template, NOW


SUMMARY_KEYS = ('equity.total_cost', 'equity.unrealized_pl', 'equity.unrealized_return',
    'gold.units', 'gold.total_cost', 'gold.unrealized_pl', 'gold.unrealized_return')


def summary_confirmation():
    from pam.calculation.context import InputDate
    from tests.calculation.helpers import DAY, ref
    return InputDate('account_confirmation', ref('account_confirmation', 30), DAY)


def summary_context():
    from tests.calculation.helpers import context
    ctx = context()
    return replace(ctx, account_revision_refs=(*ctx.account_revision_refs, summary_confirmation().reference))


@pytest.mark.parametrize('kind, version', [('account_confirmation', 2), ('holding', 1), ('nav_observation', 1)])
def test_confirmation_support_does_not_admit_other_account_entity_types(kind, version):
    from pam.core.references import EntityRef
    from tests.calculation.helpers import context
    with pytest.raises(TypeError, match='Account revisions'):
        context(account_revision_refs=(EntityRef(kind, UUID(int=30), version),))


def holding(e, code, module, units, cost, *, day=None, **pending):
    from pam.accounts.models import AccountConfirmation, FundInstrument, Holding, HoldingRevision
    from pam.core.transactions import bump_generation
    instrument = FundInstrument.objects.create(fund_code=code)
    account = Holding.objects.create(owner=e['owner'], fund=instrument, module=module,
        bucket='sp500' if module == 'equity' else None)
    day = day or NOW.date()
    confirmation = AccountConfirmation.objects.filter(owner=e['owner'], module=module, as_of_date=day).first()
    if confirmation is None:
        confirmation = AccountConfirmation.objects.create(owner=e['owner'], module=module, period='2026-10',
            as_of_date=day, confirmed_at=NOW, source_kind='USER_MANUAL', content_hash='1' * 64,
            preview_id=uuid4(), idempotency_key='summary-' + str(uuid4()), request_hash='2' * 64,
            published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')
    result = HoldingRevision.objects.create(holding=account, confirmation=confirmation,
        logical_entity_type='holding', logical_entity_id=account.pk, as_of_date=day,
        created_at=NOW, source_timezone='Asia/Shanghai', units_scaled=units,
        total_cost_minor=cost, conflict_status='CLEAR', operation='CREATE',
        **({'pending_kind': 'NONE'} | pending))
    bump_generation()
    return result


def nav(e, code, value, *, day=None, currency='CNY'):
    day = day or NOW.date() - timedelta(days=1)
    evidence = e['e'].archive(e['source'], e['store'], ('fixture-' + code + value).encode(),
        fetched_at=NOW - timedelta(hours=1), mime_type='text/xml', request_path='/fixture',
        parser_version='fixture-v1', as_of_date=day)
    return e['o'].accept(e['source'], evidence,
        e['c'].NAV(code, 'A', currency, day, Decimal(value)), observed_on=NOW.date())


def test_complete_summaries_are_exact_and_persist_with_their_own_dependencies(publication_env):
    from pam.calculation.publication import calculate, publish, CurrentAssessmentView
    from pam.calculation.inputs import context_from
    from pam.calculation.context import InputDate
    from pam.core.references import EntityRef, SourceRef
    e = publication_env
    older = NOW.date() - timedelta(days=2)
    eq = (holding(e, 'E1', 'equity', 3500000, 500, day=older),
        holding(e, 'E2', 'equity', 2000000, 300))
    gold = (holding(e, 'G1', 'gold', 4250000, 800), holding(e, 'G2', 'gold', 750000, 200))
    observations = tuple(nav(e, code, value) for code, value in
        (('E1', '2'), ('E2', '2.5'), ('G1', '4'), ('G2', '4')))
    saved = capture(e, observation_ids=tuple(row.pk for row in observations))
    with localcontext() as ambient:
        ambient.prec = 3
        ambient.rounding = ROUND_UP
        result = calculate(saved)
    metrics = dict(result.metrics)
    expected = {'equity.total_cost': '8', 'equity.unrealized_pl': '4',
        'equity.unrealized_return': '0.5', 'gold.units': '5', 'gold.total_cost': '10',
        'gold.unrealized_pl': '10', 'gold.unrealized_return': '1'}
    for key, value in expected.items():
        assert metrics[key].value == Decimal(value)
        assert metrics[key].context == context_from(saved)
    for module, members, rows in (('equity', eq, observations[:2]), ('gold', gold, observations[2:])):
        account_refs = {member.reference for member in members}
        confirmation = next(item for item in json.loads(saved.manifest)['confirmations'] if item['module'] == module)
        confirmation_ref = EntityRef('account_confirmation', UUID(confirmation['id']), 1)
        assert set(metrics[module + '.total_cost'].provenance) == {
            e['strategy'].reference, *account_refs, confirmation_ref}
        assert set(metrics[module + '.total_cost'].input_dates) == {
            *(InputDate('account', member.reference, member.as_of_date) for member in members),
            InputDate('account_confirmation', confirmation_ref, date.fromisoformat(confirmation['as_of_date']))}
        profit = metrics[module + '.unrealized_pl']
        assert set(profit.provenance) == {e['strategy'].reference, *account_refs, confirmation_ref,
            *(EntityRef('nav_observation', row.pk, 1) for row in rows),
            SourceRef('market_source', e['source'].pk, 1)}
        assert profit.as_of_date == (older if module == 'equity' else NOW.date() - timedelta(days=1))
    assert metrics['gold.units'].unit == 'fund_units'
    assert metrics['equity.unrealized_return'].unit == 'fraction'
    published = publish(result, owners=e['owners'])
    view = CurrentAssessmentView(e['owner'].pk).get()
    persisted = {row['metric_key']: row for row in view['metrics']}
    assert view['run_id'] == str(published.run_id)
    for key, value in expected.items():
        assert persisted[key]['value'] == value
        assert persisted[key]['context_hash'] == saved.context_hash
    # A later account revision or observation must not alter a captured summary.
    from tests.assessment_fixtures import revise_fund
    revise_fund(e, eq[0], 9000000)
    nav(e, 'E1', '9', day=NOW.date())
    assert calculate(saved) == result


@pytest.mark.parametrize('module', ['equity', 'gold'])
def test_one_missing_nav_blocks_all_summary_profit_but_preserves_cost_and_units(publication_env, module):
    from pam.calculation.publication import calculate
    e = publication_env
    holding(e, 'A', module, 1250000, 100)
    holding(e, 'B', module, 2500000, 200)
    row = nav(e, 'A', '2')
    metrics = dict(calculate(capture(e, observation_ids=(row.pk,))).metrics)
    assert metrics[module + '.total_cost'].value == Decimal('3')
    if module == 'gold':
        assert metrics['gold.units'].value == Decimal('3.75')
    for name in ('unrealized_pl', 'unrealized_return'):
        metric = metrics[module + '.' + name]
        assert metric.value is None
        assert metric.not_evaluated_reason == 'NAV_MISSING'


@pytest.mark.parametrize('confirmed', [False, True])
def test_empty_confirmed_module_is_zero_while_missing_confirmation_is_unknown(publication_env, confirmed):
    from pam.calculation.publication import calculate
    e = publication_env
    if not confirmed:
        e = dict(e, owner=get_user_model().objects.create(username='unconfirmed-summary-owner'))
    metrics = dict(calculate(capture(e)).metrics)
    for key in SUMMARY_KEYS:
        metric = metrics[key]
        if confirmed and not key.endswith('unrealized_return'):
            assert metric.value == 0
        else:
            assert metric.value is None
            assert metric.not_evaluated_reason == ('COST_ZERO' if confirmed else 'HISTORY_INCOMPLETE')


@pytest.mark.parametrize('future', [False, True])
def test_empty_summary_retains_confirmation_identity_and_rejects_future_confirmation(publication_env, future):
    from pam.accounts.models import AccountConfirmation
    from pam.calculation.publication import calculate
    from pam.calculation.context import InputDate
    e = publication_env
    saved = capture(e, valuation_date=NOW.date() - timedelta(days=1) if future else NOW.date())
    metrics = dict(calculate(saved).metrics)
    for key in SUMMARY_KEYS:
        confirmation = AccountConfirmation.objects.get(owner=e['owner'], module=key.split('.')[0])
        metric = metrics[key]
        if future:
            assert metric.value is None
            assert metric.not_evaluated_reason == 'INPUT_AFTER_VALUATION'
        else:
            assert metric.value == (None if key.endswith('unrealized_return') else 0)
        assert metric.as_of_date == confirmation.as_of_date
        assert metric.input_dates == (InputDate('account_confirmation', confirmation.reference,
            confirmation.as_of_date),)
        assert set(metric.provenance) == {e['strategy'].reference, confirmation.reference}


def test_summary_requires_only_its_own_confirmed_module(publication_env):
    from pam.accounts.models import AccountConfirmation
    from pam.calculation.publication import calculate
    from pam.core.transactions import bump_generation
    e = dict(publication_env, owner=get_user_model().objects.create(username='gold-only-summary-owner'))
    AccountConfirmation.objects.create(owner=e['owner'], module='gold', period='2026-10',
        as_of_date=NOW.date(), confirmed_at=NOW, source_kind='USER_MANUAL', content_hash='1' * 64,
        preview_id=uuid4(), idempotency_key='gold-only', request_hash='2' * 64,
        published_generation=bump_generation(), purpose='MANUAL_CONFIRMATION_V1')
    holding(e, 'G', 'gold', 1000000, 100)
    row = nav(e, 'G', '2')
    metrics = dict(calculate(capture(e, observation_ids=(row.pk,))).metrics)
    assert metrics['gold.total_cost'].value == Decimal('1')
    assert metrics['gold.unrealized_pl'].value == Decimal('1')
    assert metrics['gold.unrealized_return'].value == Decimal('1')
    assert metrics['equity.total_cost'].value is None
    assert metrics['equity.total_cost'].not_evaluated_reason == 'HISTORY_INCOMPLETE'
    assert metrics['allocation.personal_total'].value is None


@pytest.mark.parametrize('module', ['equity', 'gold'])
def test_zero_cost_has_profit_but_never_divides_for_return(publication_env, module):
    from pam.calculation.publication import calculate
    e = publication_env
    holding(e, 'Z', module, 1000000, 0)
    row = nav(e, 'Z', '2')
    metrics = dict(calculate(capture(e, observation_ids=(row.pk,))).metrics)
    assert metrics[module + '.total_cost'].value == 0
    assert metrics[module + '.unrealized_pl'].value == 2
    assert metrics[module + '.unrealized_return'].value is None
    assert metrics[module + '.unrealized_return'].not_evaluated_reason == 'COST_ZERO'


def test_new_policy_does_not_change_legacy_capture_outputs_or_idempotent_publication(publication_env, monkeypatch):
    from pam.calculation import inputs
    from pam.calculation.publication import calculate, publish
    from pam.calculation.models import ValuationRun
    e = publication_env
    # Reproduce the pre-policy capture wire format, including its profile hash.
    original = inputs.json_text
    def legacy_json(value):
        if isinstance(value, dict):
            value = {key: item for key, item in value.items() if key != 'fund_summary_policy'}
        return original(value)
    with monkeypatch.context() as patch:
        patch.setattr(inputs, 'json_text', legacy_json)
        patch.setattr(inputs, 'FUND_SUMMARY_POLICY', None)
        saved = capture(e)
    assert 'fund_summary_policy' not in json.loads(saved.manifest)
    old_context = inputs.context_from(saved)
    assert old_context.input_hash == saved.context_hash
    assert all(ref.entity_type != 'account_confirmation' for ref in old_context.account_revision_refs)
    legacy_result = calculate(saved)
    assert not set(SUMMARY_KEYS) & dict(legacy_result.metrics).keys()
    first = publish(legacy_result, owners=e['owners'])
    before = ValuationRun.objects.get(pk=first.run_id)
    preimage = (before.compact_manifest, before.compact_hash, before.input_manifest)
    replay = publish(calculate(saved), owners=e['owners'])
    assert replay.replayed and replay.run_id == first.run_id
    fresh = capture(e)
    assert fresh.context_hash != saved.context_hash
    new = publish(calculate(fresh), owners=e['owners'])
    assert not new.replayed and new.run_id != first.run_id
    before.refresh_from_db()
    assert (before.compact_manifest, before.compact_hash, before.input_manifest) == preimage


def test_summary_retains_pending_owner_dependency_used_for_aggregate_eligibility():
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.helpers import CASH, NAV, SOURCE
    from tests.calculation.test_valuation import holding as fund_input, pending
    ctx = summary_context()
    item = fund_input(in_transit=pending())
    summary = summarize_funds(ctx, 'equity', ((item, value_fund(ctx, item)),), summary_confirmation())
    assert summary['unrealized_pl'].value == Decimal('5')
    for name in ('unrealized_pl', 'unrealized_return'):
        assert {CASH, NAV, SOURCE} <= set(summary[name].provenance)
    assert CASH not in summary['total_cost'].provenance


@pytest.mark.parametrize('changes, cost, profit_reason', [
    ({'official_unit_nav': None}, '20', 'NAV_MISSING'),
    ({'nav_currency': 'USD'}, '20', 'FX_MISSING'),
    ({'confirmed_total_cost': None}, None, 'COST_MISSING'),
])
def test_summary_preserves_existing_valuation_gaps_without_losing_account_facts(changes, cost, profit_reason):
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.test_valuation import holding as fund_input
    ctx = summary_context()
    item = fund_input(asset_class='gold', equity_bucket=None, **changes)
    summary = summarize_funds(ctx, 'gold', ((item, value_fund(ctx, item)),), summary_confirmation())
    assert summary['units'].value == Decimal('10')
    assert summary['total_cost'].value == (None if cost is None else Decimal(cost))
    for name in ('unrealized_pl', 'unrealized_return'):
        assert summary[name].value is None
        assert summary[name].not_evaluated_reason == profit_reason


@pytest.mark.parametrize('pending_changes, cost, reason', [
    ({'included_in_total_cost': 'YES'}, None, 'COST_BASIS_UNRESOLVED'),
    ({'attribution': 'UNKNOWN'}, '20', 'IN_TRANSIT_UNRESOLVED'),
])
def test_pending_facts_cannot_fabricate_summary_profit(pending_changes, cost, reason):
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.test_valuation import holding as fund_input, pending
    ctx = summary_context()
    item = fund_input(asset_class='gold', equity_bucket=None, in_transit=pending(**pending_changes))
    summary = summarize_funds(ctx, 'gold', ((item, value_fund(ctx, item)),), summary_confirmation())
    assert summary['units'].value == Decimal('10')
    assert summary['total_cost'].value == (None if cost is None else Decimal(cost))
    assert summary['unrealized_pl'].value is None
    assert summary['unrealized_pl'].not_evaluated_reason == reason


def test_summary_return_uses_total_cost_and_includes_zero_cost_fund_profit():
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.helpers import ref
    from tests.calculation.test_valuation import holding as fund_input
    second_ref = ref('holding_revision', 20)
    ctx = summary_context()
    ctx = replace(ctx, account_revision_refs=(*ctx.account_revision_refs, second_ref))
    items = (fund_input(confirmed_total_cost=Decimal('0')),
        fund_input(holding_revision_ref=second_ref))
    summary = summarize_funds(ctx, 'equity', tuple((item, value_fund(ctx, item)) for item in items), summary_confirmation())
    assert summary['total_cost'].value == Decimal('20')
    assert summary['unrealized_pl'].value == Decimal('30')
    assert summary['unrealized_return'].value == Decimal('1.5')


@pytest.mark.parametrize('change, unavailable', [
    ({'nav_as_of_date': NOW.date()}, ('unrealized_pl', 'unrealized_return')),
    ({'account_as_of_date': NOW.date()}, ('units', 'total_cost', 'unrealized_pl', 'unrealized_return')),
])
def test_only_actual_future_dependencies_invalidate_summary_fields(change, unavailable):
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.test_valuation import holding as fund_input
    ctx = summary_context()
    item = fund_input(asset_class='gold', equity_bucket=None, **change)
    summary = summarize_funds(ctx, 'gold', ((item, value_fund(ctx, item)),), summary_confirmation())
    for name in unavailable:
        assert summary[name].value is None
        assert summary[name].not_evaluated_reason == 'INPUT_AFTER_VALUATION'
    if 'units' not in unavailable:
        assert summary['units'].value == Decimal('10')
        assert summary['total_cost'].value == Decimal('20')


@pytest.mark.parametrize('unavailable, reason', [('duplicate', 'DUPLICATE_COMPONENT'),
    ('unconfirmed', 'HISTORY_INCOMPLETE'), ('numeric', 'NUMERIC_RANGE')])
def test_incomplete_or_duplicate_members_cannot_become_partial_summary(unavailable, reason):
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.test_valuation import holding as fund_input
    ctx = summary_context()
    item = fund_input(asset_class='gold', equity_bucket=None)
    members = ((item, None if unavailable == 'numeric' else value_fund(ctx, item)),)
    if unavailable == 'duplicate':
        members *= 2
    summary = summarize_funds(ctx, 'gold', members, None if unavailable == 'unconfirmed' else summary_confirmation())
    fields = ('unrealized_pl', 'unrealized_return') if unavailable == 'numeric' else tuple(summary)
    for name in fields:
        assert summary[name].value is None
        assert summary[name].not_evaluated_reason == reason
    if unavailable == 'numeric':
        assert summary['units'].value == Decimal('10')
        assert summary['total_cost'].value == Decimal('20')


def test_summary_reuses_foreign_valuation_dates_and_rejects_cross_context_members():
    from pam.calculation.fund_summary import summarize_funds
    from pam.calculation.valuation import value_fund
    from tests.calculation.helpers import FX, SOURCE, STRATEGY, ACCOUNT, NAV
    from tests.calculation.test_valuation import holding as fund_input, fx
    ctx = summary_context()
    item = fund_input(nav_currency='USD', fx=fx())
    summary = summarize_funds(ctx, 'equity', ((item, value_fund(ctx, item)),), summary_confirmation())
    assert summary['unrealized_pl'].value == Decimal('155')
    assert summary['unrealized_return'].value == Decimal('7.75')
    assert set(summary['unrealized_pl'].provenance) == {
        FX, SOURCE, STRATEGY, ACCOUNT, NAV, summary_confirmation().reference}
    assert summary['unrealized_pl'].as_of_date.isoformat() == '2026-01-07'
    with pytest.raises(ValueError, match='context'):
        summarize_funds(replace(ctx, calculator_version='other'), 'equity',
            ((item, value_fund(ctx, item)),), summary_confirmation())
