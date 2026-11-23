"""Account confirmation behavior, not trades or market facts."""

import pytest
from uuid import uuid4
from tests.account_fixtures import accept, candidate, commit_body, money, post, preview, revise


@pytest.mark.parametrize("module", ["equity", "gold"])
def test_report_only_confirmation_preserves_cost_and_originals(strategy_browser, module):
    from pam.accounts.models import FundCalculationCheck

    value = candidate(module, dca=False)
    for step in ("create", "revise"):
        bases = None
        if step == "revise":
            value, bases = revise(accepted)
        report = dict(market_value=money("102.34"), unrealized_pl=money("-0.01"), nav_date=value["as_of"])
        change = value["changes"][0]
        del change["total_cost"]
        change["reported"] = report
        accepted, binding = accept(strategy_browser, value, bases, key=f"report-{step}")
        assert binding["candidate"]["changes"][0]["total_cost"] == money("102.35")
        revision = accepted["holdings"][0]
        assert revision["total_cost"] == money("102.35")
        check = FundCalculationCheck.objects.get(holding_revision_id=revision["revision_id"])
        assert check.payload["reported"] == report
        assert check.payload["comparison"]["total_cost"]["reported"] == "102.35"
        replay = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), f"report-{step}")
        assert replay.json()["data"]["id"] == accepted["id"]
    assert FundCalculationCheck.objects.count() == 2


@pytest.mark.parametrize('module', ['equity', 'gold'])
def test_workday_cadence_is_confirmed_and_persisted(module, strategy_browser):
    from pam.accounts.models import DCAPlanRevision

    value = candidate(module, code='017641' if module == 'equity' else '000307')
    value['dca_changes'][0]['frequency'] = {'schema_version': 1, 'kind': 'WORKDAY'}
    accepted, _ = accept(strategy_browser, value)

    assert accepted['dca_plans'][0]['frequency'] == {'schema_version': 1, 'kind': 'WORKDAY'}
    assert DCAPlanRevision.objects.get().frequency_kind == 'WORKDAY'


@pytest.mark.parametrize("module", ["equity", "gold"])
def test_dca_for_unheld_fund_is_independent_of_holding(strategy_browser, module):
    from pam.accounts.models import DCAPlan, Holding
    from pam.calculation.inputs import account_inputs

    plan_id = str(uuid4())
    value = candidate(module, code="SYNTH-UNHELD", dca=False)
    value["changes"] = []
    value["dca_changes"] = [{"operation": "CREATE", "plan_id": plan_id, "fund_code": "SYNTH-UNHELD",
        "amount": {"value": "80", "unit": "CNY", "scale": 2},
        "frequency": {"schema_version": 1, "kind": "MONTHLY"}, "active": True,
        "effective_date": "2026-09-01"}]
    first, _ = accept(strategy_browser, value, key=f"unheld-{module}")
    assert Holding.objects.count() == 0
    assert DCAPlan.objects.get(pk=plan_id).holding_id is None
    assert first["dca_plans"][0]["fund_code"] == "SYNTH-UNHELD"
    context = strategy_browser.get(f"/api/v1/manual-confirmations/context/?module={module}&period=2026-10").json()["data"]
    assert context["dca_plans"][0]["plan_id"] == plan_id
    assert context["base_revisions"][plan_id] == {"holding_revision": None,
        "dca_revision": first["dca_plans"][0]["revision_id"]}
    second = {**value, "period": "2026-10", "as_of": "2026-10-01", "dca_changes": [
        {"operation": "REVISE", "plan_id": plan_id, "amount": {"value": "95", "unit": "CNY", "scale": 2},
         "frequency": {"schema_version": 1, "kind": "WEEKLY"}, "active": True,
         "effective_date": "2026-10-01"}]}
    updated, _ = accept(strategy_browser, second, {plan_id: context["base_revisions"][plan_id]}, key=f"unheld-edit-{module}")
    assert updated["dca_plans"][0]["amount"]["value"] == "95"
    captured = account_inputs(DCAPlan.objects.get(pk=plan_id).owner_id)
    assert len(captured) == 1 and captured[0]["entity"]["fund_code"] == "SYNTH-UNHELD"
    from types import SimpleNamespace
    from pam.api.holdings import dca_facts
    rows = dca_facts(SimpleNamespace(manifest={"accounts": captured},
        confirmations={updated["id"]: updated}), module)
    assert len(rows) == 1 and rows[0]["fund_code"] == "SYNTH-UNHELD"
    duplicate = {**value, "dca_changes": [{**value["dca_changes"][0], "plan_id": str(uuid4())}]}
    assert preview(strategy_browser, duplicate).status_code == 409
    accept(strategy_browser, candidate(module, code="SYNTH-UNHELD", dca=False), key=f"held-later-{module}")
    assert DCAPlan.objects.get(pk=plan_id).holding_id is None
    assert Holding.objects.count() == 1


def test_empty_context_is_read_only_and_module_specific(strategy_browser):
    from pam.core.transactions import read_generation
    before = read_generation()
    for module in ("equity", "gold"):
        response = strategy_browser.get(f"/api/v1/manual-confirmations/context/?module={module}&period=2026-09")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["holdings"] == [] and data["dca_plans"] == [] and data["last_confirmation"] is None
    assert read_generation() == before


@pytest.mark.parametrize(('module', 'linked'), [('equity', True), ('gold', False)])
def test_remove_dca_preserves_history_and_hides_current_plan(strategy_browser, module, linked):
    from datetime import date, datetime
    from pam.accounts.models import DCAPlan, DCAPlanRevision
    from pam.calculation.inputs import account_inputs
    from pam.history.provenance import account_at

    value = candidate(module, code='SYNTH-REMOVAL')
    create = value['dca_changes'][0]
    create['purchase_terms'] = {'schema_version': 1, 'channel': 'MANAGER_OWN_DIRECT', 'fee_amount': '0'}
    if not linked:
        value['changes'] = []
        del create['holding_id']
        create.update(plan_id=str(uuid4()), fund_code='SYNTH-REMOVAL')
    first, _ = accept(strategy_browser, value)
    old = first['dca_plans'][0]
    plan_id = old['plan_id']
    old_base = {plan_id: {'holding_revision': None, 'dca_revision': old['revision_id']}}
    removal = {**value, 'period': '2026-10', 'as_of': '2026-10-01', 'changes': [],
        'dca_changes': [{'operation': 'REMOVE', 'plan_id': plan_id}]}
    accepted, binding = accept(strategy_browser, removal, old_base, key='remove-plan')
    removed = accepted['dca_plans'][0]
    assert removed['removed'] is True and removed['active'] is False
    assert removed['previous_revision'] == old['revision_id']
    assert removed['purchase_terms'] == old['purchase_terms']
    assert binding['change_summary']['dca_plans'][0]['operation'] == 'REMOVE'
    assert DCAPlanRevision.objects.filter(plan_id=plan_id).count() == 2
    replay = post(strategy_browser, '/api/v1/manual-confirmations/commit/', commit_body(binding), 'remove-plan')
    assert replay.json()['data']['id'] == accepted['id']

    context = strategy_browser.get(f'/api/v1/manual-confirmations/context/?module={module}&period=2026-10').json()['data']
    assert context['dca_plans'] == []
    owner = DCAPlan.objects.get(pk=plan_id).owner_id
    assert not any(row['reference']['entity_type'] == 'dca_plan_revision' for row in account_inputs(owner))
    at = datetime.fromisoformat(accepted['confirmed_at'])
    previous = account_at(owner, date(2026, 9, 30), at)[1]
    assert old['revision_id'] in {row['reference']['id'] for row in previous}
    current = account_at(owner, date(2026, 10, 1), at)[1]
    assert not any(row['reference']['entity_type'] == 'dca_plan_revision' for row in current)

    recreate = {**removal, 'dca_changes': [{**create, 'amount': money('60')}]}
    del recreate['dca_changes'][0]['purchase_terms']
    identity = old['holding_id'] or plan_id
    latest_base = {identity: context['base_revisions'][identity]}
    edit_removed = {**recreate, 'dca_changes': [{**recreate['dca_changes'][0], 'operation': 'REVISE'}]}
    edit_removed['dca_changes'][0].pop('fund_code', None)
    assert preview(strategy_browser, edit_removed, latest_base).json()['code'] == 'DCA_PLAN_REMOVED'
    recreated, _ = accept(strategy_browser, recreate, latest_base, key='recreate-plan')
    assert recreated['dca_plans'][0]['plan_id'] == plan_id
    assert recreated['dca_plans'][0]['previous_revision'] == removed['revision_id']
    assert recreated['dca_plans'][0]['amount'] == money('60')
    assert not {'removed', 'purchase_terms'} & recreated['dca_plans'][0].keys()


def test_create_exact_facts_and_independent_module_dates(strategy_browser):
    from pam.accounts.models import AccountConfirmation, HoldingRevision, DCAPlanRevision
    from pam.core.models import CoreAudit
    from pam.core.transactions import read_generation
    first, binding = accept(strategy_browser, candidate())
    assert binding["high_impact"] == [] and binding["challenge"] is None
    assert first["published_generation"] == 1
    revision = HoldingRevision.objects.get(pk=first["holdings"][0]["revision_id"])
    assert revision.units_scaled == 12345678 and revision.total_cost_minor == 100025
    assert DCAPlanRevision.objects.get().amount_minor == 5025
    gold, _ = accept(strategy_browser, candidate("gold", code="SYNTH-G"), key="gold-create")
    assert read_generation() == 2 and CoreAudit.objects.count() == 4
    assert AccountConfirmation.objects.get(pk=first["id"]).confirmed_at.isoformat().replace("+00:00", "Z") == first["confirmed_at"]
    assert gold["module"] == "gold" and gold["holdings"][0]["bucket"] is None
    context = strategy_browser.get("/api/v1/manual-confirmations/context/?module=equity&period=2026-10").json()["data"]
    assert context["last_confirmation"]["id"] == first["id"]
    assert context["previous_period_facts"][0]["revision_id"] == str(revision.pk)
    assert len(context["carry_forward_candidates"]) == 1


def test_preview_does_not_persist_business_facts(strategy_browser):
    from pam.accounts.models import AccountConfirmation, Holding, DCAPlan
    from pam.core.transactions import read_generation
    response = preview(strategy_browser, candidate())
    assert response.status_code == 200
    assert Holding.objects.count() == DCAPlan.objects.count() == AccountConfirmation.objects.count() == 0
    assert read_generation() == 0


def test_omitted_holding_remains_unchanged(strategy_browser):
    from pam.accounts.models import HoldingRevision
    first, _ = accept(strategy_browser, candidate(code="SYNTH-A", dca=False))
    accept(strategy_browser, candidate(code="SYNTH-B", dca=False), key="second")
    assert HoldingRevision.objects.filter(holding_id=first["holdings"][0]["holding_id"]).count() == 1
    context = strategy_browser.get("/api/v1/manual-confirmations/context/?module=equity&period=2026-09").json()["data"]
    assert len(context["holdings"]) == 2


def test_explicit_carry_same_values_creates_new_confirmation_and_revisions(strategy_browser):
    from pam.accounts.models import AccountConfirmation, HoldingRevision, DCAPlanRevision
    from pam.core.transactions import read_generation
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first)
    value["changes"] = []
    value["carry_forward"] = [{"holding_id": first["holdings"][0]["holding_id"],
        "confirmation_id": first["id"], "include_dca": True}]
    binding = preview(strategy_browser, value, bases).json()["data"]
    assert AccountConfirmation.objects.count() == HoldingRevision.objects.count() == DCAPlanRevision.objects.count() == 1
    assert read_generation() == 1
    response = post(strategy_browser, "/api/v1/manual-confirmations/commit/", commit_body(binding), "carry")
    assert response.status_code == 201, response.content
    second = AccountConfirmation.objects.get(pk=response.json()["data"]["id"])
    assert second.source_kind == "USER_CARRY_FORWARD_CONFIRMATION" and str(second.carry_from_id) == first["id"]
    assert HoldingRevision.objects.count() == DCAPlanRevision.objects.count() == 2 and read_generation() == 2


@pytest.mark.parametrize("bucket", ["sp500", "nasdaq100", "china_low_vol_dividend"])
def test_each_equity_bucket_accepts_multiple_execution_products(strategy_browser, bucket):
    accept(strategy_browser, candidate(bucket=bucket, dca=False, code="SYNTH-A"))
    accept(strategy_browser, candidate(bucket=bucket, dca=False, code="SYNTH-C"), key="second-product")
    from pam.accounts.models import Holding
    assert Holding.objects.filter(bucket=bucket).count() == 2


def test_carry_multiple_previous_confirmations_retains_each_source_via_protected_chain(strategy_browser):
    from pam.accounts.models import AccountConfirmation, HoldingRevision, DCAPlanRevision
    one, _ = accept(strategy_browser, candidate(code="SYNTH-A"))
    two, _ = accept(strategy_browser, candidate(code="SYNTH-B"), key="second")
    accept(strategy_browser, candidate(code="SYNTH-UNSELECTED"), key="unselected")
    accept(strategy_browser, candidate("gold", code="SYNTH-G"), key="unrelated-module")
    value, one_base = revise(one)
    _, two_base = revise(two)
    value["changes"] = []
    value["carry_forward"] = [{"holding_id": item["holdings"][0]["holding_id"],
        "confirmation_id": item["id"], "include_dca": True} for item in (two, one)]
    third, _ = accept(strategy_browser, value, one_base | two_base, key="carry-both")
    selected = AccountConfirmation.objects.filter(pk__in=(one["id"], two["id"]))
    expected_parent = selected.order_by("-published_generation").first()
    assert third["source_kind"] == "USER_CARRY_FORWARD_CONFIRMATION"
    assert third["carry_from"] in {one["id"], two["id"]}
    assert third["carry_from"] == str(expected_parent.pk) == two["id"]
    assert len(third["holdings"]) == len(third["dca_plans"]) == 2
    sources = {str(r.previous_revision.confirmation_id) for r in HoldingRevision.objects.filter(confirmation_id=third["id"])}
    assert sources == {one["id"], two["id"]}
    dca_sources = {str(r.previous_revision.confirmation_id) for r in DCAPlanRevision.objects.filter(confirmation_id=third["id"])}
    assert dca_sources == sources


def test_gold_first_then_equity_keeps_all_gold_dates_and_revisions_unchanged(strategy_browser):
    from pam.accounts.models import AccountConfirmation, HoldingRevision, DCAPlanRevision
    gold, _ = accept(strategy_browser, candidate("gold", code="SYNTH-G"))
    before = list(HoldingRevision.objects.filter(holding__module="gold").values())
    dca_before = list(DCAPlanRevision.objects.filter(plan__holding__module="gold").values())
    accept(strategy_browser, candidate(code="SYNTH-E"), key="equity")
    assert list(HoldingRevision.objects.filter(holding__module="gold").values()) == before
    assert list(DCAPlanRevision.objects.filter(plan__holding__module="gold").values()) == dca_before
    assert AccountConfirmation.objects.filter(module="gold").count() == 1
    record = AccountConfirmation.objects.get(pk=gold["id"])
    assert record.as_of_date.isoformat() == "2026-09-30" and record.period == "2026-09"


def test_dca_only_change_does_not_refresh_holding_revision(strategy_browser):
    from pam.accounts.models import HoldingRevision, DCAPlanRevision
    first, _ = accept(strategy_browser, candidate())
    value, bases = revise(first, dca=True)
    value["changes"] = []
    second, _ = accept(strategy_browser, value, bases, key="dca-only")
    assert second["holdings"] == [] and len(second["dca_plans"]) == 1
    assert HoldingRevision.objects.count() == 1 and DCAPlanRevision.objects.count() == 2


def test_period_as_of_and_server_confirmation_timestamp_are_independent(strategy_browser):
    data = candidate()
    data["as_of"] = "2026-10-01"
    result, _ = accept(strategy_browser, data)
    assert result["period"] == "2026-09" and result["as_of_date"] == "2026-10-01"
    assert result["confirmed_at"].endswith("Z")


def test_nav_targets_follow_current_holdings_and_unheld_plan_revisions(strategy_browser):
    from pam.market.nav_collection_scope import active_nav_codes

    assert active_nav_codes() == set()
    holding, _ = accept(strategy_browser, candidate('gold', code='000307', dca=False), key='nav-gold')
    value = candidate(code='017641')
    value['changes'] = []
    plan = value['dca_changes'][0]
    plan_id = str(uuid4())
    plan.pop('holding_id')
    plan.update(plan_id=plan_id, fund_code='017641')
    accepted, _ = accept(strategy_browser, value, key='nav-unheld')
    assert active_nav_codes() == {'000307', '017641'}

    value.update(period='2026-10', as_of='2026-10-01', dca_changes=[
        {'operation': 'REVISE', 'plan_id': plan_id, 'amount': plan['amount'],
         'frequency': plan['frequency'], 'active': False, 'effective_date': '2026-10-01'}])
    accept(strategy_browser, value, {plan_id: {'holding_revision': None,
        'dca_revision': accepted['dca_plans'][0]['revision_id']}}, key='nav-disabled')
    assert active_nav_codes() == {'000307'}

    value, bases = revise(holding, units='0', cost='0')
    accept(strategy_browser, value, bases, key='nav-cleared')
    assert active_nav_codes() == set()


def test_collection_scope_selects_only_requested_books_and_effective_plans(strategy_browser):
    from datetime import datetime, timedelta, timezone
    from pam.authentication.owner import get_owner
    from pam.market.nav_collection_scope import collection_nav_codes
    from django.contrib.auth import get_user_model

    owner = get_owner()
    value = candidate(code='017641')
    value['changes'] = []
    plan = value['dca_changes'][0]
    plan.pop('holding_id')
    plan.update(plan_id=str(uuid4()), fund_code='017641', effective_date='2026-11-25')
    accept(strategy_browser, value, key='future-nav-plan')
    other = get_user_model().objects.create(username='another-book')
    start = datetime(2026,11,24,16,tzinfo=timezone.utc)
    assert collection_nav_codes(owner_ids=(owner.pk,),at=start - timedelta(seconds=1)) == set()
    assert collection_nav_codes(owner_ids=(other.pk,),at=start) == set()
    assert collection_nav_codes(owner_ids=(owner.pk,other.pk),at=start) == {'017641'}


def test_public_share_union_survives_each_book_exit_and_excludes_other_book(strategy_browser,monkeypatch):
    from datetime import datetime,timezone
    from django.contrib.auth import get_user_model
    from pam.accounts import confirmation,challenge
    from pam.authentication.owner import get_owner
    from pam.core.transactions import read_generation
    from pam.market.nav_collection_scope import active_nav_codes,collection_nav_codes
    first=get_owner()
    second=get_user_model().objects.create(username='synthetic-nav-second')
    third=get_user_model().objects.create(username='synthetic-nav-outside')
    actors=(first,second,third)
    for module in (confirmation,challenge):
        monkeypatch.setattr(module,'is_owner',lambda actor:actor in actors)
    def publish(actor,value,bases=None):
        session=dict(actor=actor,session_key='synthetic-book-'+str(actor.pk))
        binding=confirmation.preview(candidate=value,base_revisions=bases or {},base_generation=read_generation(),**session)
        result=confirmation.commit(**commit_body(binding),idempotency_key=str(uuid4()),**session)
        return confirmation.serialize_confirmation(result.confirmation)
    a=publish(first,candidate(code='017641',dca=False))
    b=publish(second,candidate(code='017641',dca=False))
    publish(second,candidate(code='019172',dca=False))
    publish(third,candidate(code='SYNTH-PRIVATE-C',dca=False))
    at=datetime(2026,11,23,10,tzinfo=timezone.utc)
    def shared():return collection_nav_codes(owner_ids=(first.pk,second.pk),at=at)
    assert shared()=={'017641','019172'} and active_nav_codes(owner_id=first.pk,at=at)=={'017641'}
    publish(first,*revise(a,units='0',cost='0'))
    assert shared()=={'017641','019172'} and active_nav_codes(owner_id=first.pk,at=at)==set()
    publish(second,*revise(b,units='0',cost='0'))
    assert shared()=={'019172'}
