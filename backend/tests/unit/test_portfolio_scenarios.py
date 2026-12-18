from copy import deepcopy
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from pam.calculation import portfolio_scenarios as s
from pam.calculation.bonds.market_metrics import ContractualBond
from pam.market.bond_calculation_terms import term_payload

DAY = date(2024, 2, 29)


def event(day, salary=0, dca=0, payment=0, bond=0):
    return dict(date=day, opening_minor=500, fixed_reserve_minor=0, dca_reserve_minor=dca,
                payment_minor=payment, salary_minor=salary, net_bond_minor=bond)


def test_filtered_events_and_remaining_reserves():
    timeline = dict(state='PARTIAL', reason='DCA_CALENDAR_BUDGET_UNKNOWN', first_unknown_month='2024-10',
                    steps=[event(str(DAY), dca=50, bond=80), event('2024-08-29', salary=300, dca=100),
                           event('2024-08-30', salary=300, payment=600)])
    end = s.add_months(DAY, 6)
    normal, rows = s.replay(timeline, DAY, end, True)
    assert rows[0]['closing_minor'] == 530
    assert rows[-1]['closing_minor'] == 130
    assert normal['earliest_shortfall_minor'] == 170 and normal['lowest_intraday_minor'] == -170
    paused, rows = s.replay(timeline, DAY, end, True, True)
    assert rows[0]['closing_minor'] == 580
    assert rows[-1]['closing_minor'] == 280
    assert paused['max_shortfall_minor'] == 20 and paused['first_unknown_month'] == '2024-10'
    assert s.replay(timeline, DAY, end)[0]['max_shortfall_minor'] == 0
    today = dict(timeline, steps=[event(str(DAY), salary=300)])
    assert s.replay(today, DAY, end, True)[1][0]['closing_minor'] == 500


def test_equity_positions_exclude_plan_revisions():
    entity = dict(module='equity', fund_code='A')
    holding = dict(reference=dict(id='f', entity_type='holding_revision'), entity=entity)
    plan = dict(reference=dict(id='p', entity_type='dca_plan_revision'), entity=entity)
    assert s.equity_positions(dict(accounts=[holding])) == {'f': 'A'}
    assert s.equity_positions(dict(accounts=[holding, plan])) == {'f': 'A'}
    assert s.equity_positions(dict(accounts=[plan])) == {}


def test_combined_shock_and_unique_positions(monkeypatch):
    end = date(2024, 8, 29)
    terms = ContractualBond('X', DAY, end, D(0), 0, (DAY, end), D(100))
    quote = dict(identity='q', model='bond_quote_side', business_date=str(DAY),
                 data=dict(instrument_code='X', side='CLIENT_SELL', price_basis='DIRTY', price='100'))
    payload = dict(status='READY', terms=term_payload(terms), quote_date=str(DAY),
                   quote_id='q', price='100', code='X', side='CLIENT_SELL')
    leaves = [quote, dict(model='bond_metric_snapshot', data=dict(quote_id='q', payload=payload))]
    bond = dict(reference=dict(id='b', entity_type='bond_holding_revision'), entity=dict(bond_code='X'),
                data=dict(face_amount_minor=10000))
    fund = dict(reference=dict(id='f', entity_type='holding_revision'), entity=dict(module='equity', fund_code='A'))
    plan = dict(reference=dict(id='p', entity_type='dca_plan_revision'), entity=dict(module='equity', fund_code='A'))
    p = dict(accounts=[fund, bond, plan], market=leaves, cash_bridge=dict(available_minor=500),
             financial_state=dict(payload=dict(liabilities_confirmed=True, liabilities=[])),
             strategy_configuration=dict(parameters={'survival.short_bond_max_days': dict(value=365)}),
             dca_deduction_effects=dict(funds={'A': dict(module='equity', bucket='sp500', manual_holding=False,
                 confirmed_ref=dict(id='f'), fund_code='A')}))
    ctx = SimpleNamespace(manifest=p, assessment=dict(financial=dict(capital=dict(floor=dict(shortfall_minor=0)))),
                          metrics={'fund.f.market_value': dict(state='EVALUATED', value='50')}, valuation_date=str(DAY))
    monkeypatch.setattr(s, 'coverage_timeline', lambda *_: dict(state='READY', reason=None, steps=[]))
    amounts = dict(cash_total=D(5), bond=D(100), equity=D(50), personal_total=D(155), strategic_base=D(50),
                   pending_investment=D(0), gold=D(0))
    floor = dict(eligible=10000, requirements=dict(day=DAY, fixed=1750, liabilities=[], tier1=0, tier2=6))
    original = deepcopy(p)
    result = s.scenarios(ctx, amounts, floor, False)
    assert result['baseline_parity_ok'] and p == original
    base, income, rate, equity, both, paused = result['scenarios']
    expected = s.minor(D(100)/(1+D('.015')*182/366))
    assert rate['eligible_bond_minor'] == expected
    assert rate['floor_shortfall_minor'] == 10000-expected
    assert equity['personal_total_minor'] == 13500
    assert both['net_assets_minor'] == paused['personal_total_minor'] == 3500+expected
    assert all(row['cash_available_minor'] == 500 for row in result['scenarios'])
    assert s.reprice(bond, [], DAY, 365)[0]['reason'] == 'SELL_QUOTE_UNAVAILABLE'
    assert s.reprice(bond, [quote], DAY, 365)[0]['reason'] == 'BOND_TERMS_UNAVAILABLE'
    monkeypatch.setattr(s, 'price_at_yield', lambda *_: D(99))
    assert s.reprice(bond, leaves, DAY, 365)[0]['reason'] == 'ROUNDTRIP_FAILED'
