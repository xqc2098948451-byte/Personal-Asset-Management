from datetime import datetime
from zoneinfo import ZoneInfo

from tests.account_fixtures import post
from tests.unit.test_liabilities import state


def test_finance_state_exposes_retained_fx_and_accepts_annual_usd(strategy_browser, strategy_owner, monkeypatch):
    from pam.core.transactions import read_generation
    from pam.market import fx_rates

    day = datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()
    rate = dict(pair='USD/CNY', rate='6.7075', as_of_date=day, published_at=f'{day} 9:15', stale=False)
    monkeypatch.setattr(fx_rates, 'latest_fx_rate', lambda **_: rate)
    budget = dict(month=day[:7], items=[dict(id='annual', name='annual', amount_minor=700,
        cadence='ANNUAL', due_month=11, currency='USD', original_amount_minor=100)])
    payload = state(as_of=day, expense_budget=budget)
    result = post(strategy_browser, '/api/v1/finance/state/', dict(payload=payload,
        base_revision=None, base_generation=read_generation()), 'annual-usd')
    assert result.status_code == 200, result.content
    result = strategy_browser.get('/api/v1/finance/state/').json()
    assert result['fx_rate'] == rate
    assert result['data']['payload']['expense_budget']['items'][0]['currency'] == 'USD'


def test_frozen_assessment_uses_smoothed_fx_expense_for_coverage(strategy_owner, tmp_path):
    from datetime import timedelta, timezone
    from decimal import Decimal
    import json
    from pam.accounts.cashflow import record_cashflow
    from pam.accounts.financial_state import save_financial_state
    from pam.calculation.amount_audit import audit_amounts
    from pam.calculation.assessment import calculate
    from pam.calculation.inputs import capture_inputs
    from pam.core.transactions import read_generation
    from pam.market.evidence import BodyStore
    from pam.market.fx_rates import collect_fx_rate
    from pam.market.retention import OwnerRegistry, Policy, configure_policy
    from pam.strategy.models import StrategyVersion
    from tests.database.test_cashflow_book import command
    from tests.unit.test_fx_rates import response

    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
    store = BodyStore(tmp_path / 'cfets')

    def collect(days_ago, rate):
        day = today - timedelta(days=days_ago)
        instant = datetime(day.year, day.month, day.day, 2, tzinfo=timezone.utc)
        collect_fx_rate(store, day=day, guard=lambda: None, write_guard=lambda: None, clock=lambda: instant,
            transport=lambda *_: dict(status=200, mime='application/json',
                body=json.dumps(response(day.isoformat(), rate)).encode()))

    configure_policy(Policy(version='unit-cfets-retention'))
    collect(2, '5.0000')
    record_cashflow(owner=strategy_owner, value=command(as_of_date=today.isoformat()))
    budget = dict(month=today.isoformat()[:7], items=[
        dict(id='monthly', name='monthly', amount_minor=5000, cadence='MONTHLY'),
        dict(id='annual', name='annual', amount_minor=84000, cadence='ANNUAL', due_month=today.month % 12 + 1,
            currency='USD', original_amount_minor=12000),
    ])
    save_financial_state(strategy_owner, state(as_of=today.isoformat(), expense_budget=budget), None,
        read_generation(), 'phase1-assessment')
    capture = capture_inputs(owner_id=strategy_owner.pk, strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        owners=OwnerRegistry(), valuation_date=today, valuation_at=datetime.now(timezone.utc), data_status='FRESH',
        calculation_closure_enabled=True, financial_state_enabled=True)
    collect(1, '6.0000')
    calculated = calculate(capture)
    inputs = json.loads(capture.manifest)
    expense = json.loads(calculated.financial_manifest)['cash_budget']
    assert inputs['fx_rate']['rate'] == expense['fx_rate']['rate'] == '5'
    assert expense['annual_total_minor'] == 60000 and expense['total_minor'] == 5000
    assert expense['coverage_monthly_minor'] == 10000
    metrics = dict(calculated.metrics)
    assert metrics['allocation.monthly_fixed_expense'].value == Decimal(100)
    assert metrics['goal.cash_coverage_months'].value == Decimal(10)
    batch = dict(run_id=str(capture.pk), context_manifest=capture.context_manifest, context_hash=capture.context_hash,
        input_hash=capture.input_hash, valuation_date=today.isoformat())
    result = audit_amounts(inputs, {name: dict(run_id=str(capture.pk), context_hash=capture.context_hash, unit=metric.unit,
        value=str(metric.value), state='EVALUATED' if metric.value is not None else 'NOT_EVALUATED')
        for name, metric in metrics.items()}, valuation_date=today.isoformat(), batch=batch)
    checked = {entry['check']: entry['status'] for entry in result['checks']}
    assert checked['allocation.monthly_fixed_expense'] == checked['goal.cash_coverage_months'] == 'PASS'
