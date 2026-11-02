"""Prevent latest account/strategy/pointer substitution into an older current run."""
from .test_asset_contracts import ROUTES, url


def test_new_account_revision_never_replaces_captured_revision(asset_publication, asset_browser):
    from tests.assessment_fixtures import revise_fund
    e = asset_publication
    newer = revise_fund(e, e['equity'], 900000000)
    for route in ('holdings', 'equity'):
        body = asset_browser.get(url(route)).json()['data']
        rows = body if route == 'holdings' else body['holdings']
        row = next(r for r in rows if r['module'] == 'equity')
        assert row['revision_id'] == str(e['equity'].pk) != str(newer.pk)
        assert row['units'] == '100'
        assert row['market_value']['value'] == '1000'


def test_new_strategy_never_replaces_run_strategy(asset_publication, asset_browser):
    from datetime import timedelta
    from tests.assessment_fixtures import controlled_strategy
    from pam.strategy.models import StrategyActivation
    from pam.core.transactions import run_short_write
    newer = controlled_strategy(asset_publication)
    previous = StrategyActivation.objects.first()
    run_short_write(lambda: StrategyActivation.objects.create(strategy_version=newer,
        previous_activation=previous, effective_at=previous.effective_at + timedelta(days=1)))
    for route in ROUTES:
        body = asset_browser.get(url(route)).json()
        assert body['strategy_version_id'] == str(asset_publication['strategy'].pk) != str(newer.pk)
    ranges = asset_browser.get(url('equity')).json()['data']['target_ranges']
    assert ranges['sp500']['lower'] == '0.35'
    assert ranges['sp500']['upper'] == '0.45'


def test_metric_context_integrity_failure_is_not_mixed_response(asset_publication, asset_browser, monkeypatch):
    from pam.calculation.publication import CurrentAssessmentView
    original = CurrentAssessmentView.get
    def changed(self):
        result = original(self)
        result['metrics'][0]['context_hash'] = 'f' * 64
        return result
    monkeypatch.setattr(CurrentAssessmentView, 'get', changed)
    response = asset_browser.get(url('overview'))
    assert response.status_code == 503
    assert response.json()['code'] == 'CURRENT_ASSESSMENT_UNAVAILABLE'


def test_current_context_load_always_holds_snapshot_transaction(asset_publication, asset_browser, monkeypatch):
    from django.db import connection
    from pam.calculation.publication import CurrentAssessmentView
    original = CurrentAssessmentView.get
    def checked(self):
        assert connection.in_atomic_block
        return original(self)
    monkeypatch.setattr(CurrentAssessmentView, 'get', checked)
    for route in ROUTES:
        assert asset_browser.get(url(route)).status_code == 200


def test_cash_denominator_and_pending_exposure_in_complete_persisted_run(publication_env):
    from django.db import transaction
    from pam.accounts.models import AccountConfirmation, CashPosition, CashPositionRevision
    from pam.core.transactions import run_short_write, bump_generation
    from tests.calculation.test_publication import calculate_publish
    from tests.collector.test_retention_foundation import NOW
    from pam.api.common import CurrentAssetReadContext
    from pam.api.overview import overview
    e = publication_env
    def seed():
        confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='cash')
        position = CashPosition.objects.create(owner=e['owner'], cash_kind='EMERGENCY')
        CashPositionRevision.objects.create(position=position, confirmation=confirmation,
            logical_entity_type='cash_position', logical_entity_id=position.pk, created_at=NOW,
            as_of_date=NOW.date(), source_timezone='Asia/Shanghai', amount_minor=300000,
            currency='CNY', cash_kind='EMERGENCY', operation='CREATE')
        bump_generation()
    run_short_write(seed)
    calculate_publish(e)
    with transaction.atomic():
        data, _ = overview.__wrapped__(CurrentAssetReadContext.load(e['owner'].pk), {})
    assert data['personal_total']['value'] == '4000'
    assert data['strategic_base']['value'] == '1000'
    assert data['bond']['value'] == data['equity']['value'] == data['gold']['value'] == '0'
    assert data['top_level_weights']['cash']['value'] == '1'


def test_new_nav_observation_never_replaces_exact_capture(asset_publication, asset_browser):
    from tests.collector.test_retention_foundation import add, NOW
    newer = add(asset_publication, NOW.date(), '20')
    row = asset_browser.get(url('equity')).json()['data']['holdings'][0]
    assert row['nav']['observation_id'] == str(asset_publication['nav'].pk) != str(newer.pk)
    assert row['nav']['value'] == '10' and row['market_value']['value'] == '1000'


def test_current_contract_is_not_used_to_fill_old_run_cashflows(asset_publication, asset_browser):
    from pam.accounts.models import AccountConfirmation, BondInstrument, BondHolding, BondHoldingRevision
    from pam.core.transactions import run_short_write, bump_generation
    from pam.market.bond_conventions import DOCUMENTS
    from tests.collector.test_bond_contracts import publish
    from tests.calculation.test_publication import calculate_publish
    from tests.collector.test_retention_foundation import NOW
    e = asset_publication
    contract = next(iter(DOCUMENTS.values()))
    def seed():
        confirmation = AccountConfirmation.objects.get(owner=e['owner'], module='bond')
        holding = BondHolding.objects.create(owner=e['owner'],
            instrument=BondInstrument.objects.create(bond_code=contract.code))
        BondHoldingRevision.objects.create(holding=holding, confirmation=confirmation,
            logical_entity_type='bond_holding', logical_entity_id=holding.pk, created_at=NOW,
            as_of_date=NOW.date(), source_timezone='Asia/Shanghai', face_amount_minor=100000,
            total_cost_minor=99000, quantity_basis='DIRECT_FACE_AMOUNT', operation='CREATE')
        bump_generation()
    run_short_write(seed)
    _, _, result = calculate_publish(e, observation_ids=(e['nav'].pk,))
    _, current_contract = publish(e, contract)
    response = asset_browser.get(url('bonds/cashflows') + '?instrument_code=' + contract.code)
    assert response.status_code == 200
    data = response.json()['data']
    assert data['coverage'] == 'NOT_EVALUATED' and data['reason'] == 'CASHFLOW_INPUT_UNAVAILABLE'
    assert data['contract_revisions'] == [] and data['cashflows'] == []
    assert data['run_id'] == str(result.run_id)
    assert str(current_contract.pk) not in response.content.decode()
