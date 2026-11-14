from decimal import Decimal, localcontext
from hashlib import sha256
import json

import pytest


CONTEXT='{"valuation_date":"2026-11-08"}'
RUN='00000000000000000000000000000001'


def audit_amounts(capture,metrics,*,valuation_date):
    from pam.calculation.amount_audit import audit_amounts as audit
    canonical=json.dumps(capture,sort_keys=True,separators=(',',':'),ensure_ascii=True)
    return audit(capture,metrics,valuation_date=valuation_date,batch=dict(run_id=RUN,
        input_hash=sha256(canonical.encode('ascii')).hexdigest(),context_manifest=CONTEXT,
        context_hash=sha256(CONTEXT.encode('ascii')).hexdigest(),valuation_date='2026-11-08'))


def fixture():
    capture={'confirmations':[{'module':x} for x in ('equity','gold','bond','cash')],
        'strategy_configuration':{'parameters':{'cash.emergency.include_in_strategic_denominator':{'value':False}},
            'goal':{'enabled':True,'target_assets':'2000'}},
        'accounts':[], 'market':[], 'selected_observation_ids':['nav-a','nav-b'],
        'context_hash':sha256(CONTEXT.encode('ascii')).hexdigest()}
    for id,module,code,units,cost in [('a','equity','000001',100000000,15000),('b','gold','000002',10000000,2000)]:
        capture['accounts'].append({'reference':{'entity_type':'holding_revision','id':id},
            'entity':{'module':module,'fund_code':code,'bucket':'sp500' if module=='equity' else None},
            'data':{'units_scaled':units,'total_cost_minor':cost,'pending_kind':'NONE'}})
        capture['market'].append({'model':'observation','identity':'nav-'+id,'conflicted':False,
            'data':{'kind':'nav','payload':{'instrument':code,'currency':'CNY','unit_nav':'2' if id=='a' else '3'}}})
    capture['accounts'] += [dict(reference={'entity_type':'bond_holding_revision','id':'c'},
        entity={'bond_code':'250001'},data={'face_amount_minor':10000,'total_cost_minor':9900}),
        dict(reference={'entity_type':'cash_position_revision','id':'expense'},entity={},
            data={'cash_kind':'FIXED_EXPENSE','amount_minor':500})]
    capture['market'].append({'model':'bond_quote_side','data':{'instrument_code':'250001','side':'CLIENT_SELL','price_basis':'DIRTY','price':'101'}})
    capture['cashflow']={'events':[{'id':'base','kind':'BASELINE','amount_minor':5000,'as_of_date':'2026-11-01'},
        {'id':'income','kind':'INCOME','amount_minor':1000,'as_of_date':'2026-11-02'},
        {'id':'expense','kind':'EXPENSE','amount_minor':500,'as_of_date':'2026-11-03'}]}
    values={'fund.a.market_value':'200','fund.a.unrealized_pl':'50','fund.a.unrealized_return':Decimal(50)/150,
        'fund.b.market_value':'30','fund.b.unrealized_pl':'10','fund.b.unrealized_return':'.5',
        'equity.total_cost':'150','equity.unrealized_pl':'50','equity.unrealized_return':Decimal(50)/150,
        'gold.total_cost':'20','gold.units':'10','gold.unrealized_pl':'10','gold.unrealized_return':'.5',
        'bond.c.market_value':'101','bond.c.unrealized_pl':'2','bond.c.unrealized_return':Decimal(2)/99,
        'bond_portfolio.face_amount':'100','bond_portfolio.total_cost':'99',
        'allocation.equity':'200','allocation.gold':'30','allocation.bond':'101','allocation.cash_total':'55',
        'allocation.personal_total':'386','allocation.strategic_base':'331',
        'allocation.monthly_fixed_expense':'5','allocation.pending_investment':'0',
        'cashflow.balance':'55','cashflow.pending_investment':'0','cashflow.monthly_income':'10','cashflow.monthly_expense':'5',
        'weight.equity':Decimal(200)/331,'weight.bond':Decimal(101)/331,'weight.gold':Decimal(30)/331,'weight.cash':'0',
        'goal.cash_coverage_months':'11','goal.current_assets':'386','goal.completion':'.193'}
    units=lambda key: 'fraction' if 'return' in key or key.startswith('weight.') or key=='goal.completion' else 'fund_units' if key=='gold.units' else 'months' if key=='goal.cash_coverage_months' else 'CNY_PER_MONTH' if key=='allocation.monthly_fixed_expense' else 'CNY'
    return capture,{k:dict(state='EVALUATED',value=str(v),unit=units(k),
        run_id=RUN,context_hash=capture['context_hash']) for k,v in values.items()}


def test_independent_amount_audit_covers_cash_and_raw_holdings_without_disclosing_values():
    with localcontext() as ctx:
        ctx.prec=50
        capture,metrics=fixture()
        report=audit_amounts(capture,metrics,valuation_date='2026-11-08')
    assert report['status']=='PASS'
    assert report['checked']>=30
    assert all(set(row)=={'check','status','reason'} for row in report['checks'])
    assert not any('value' in row for row in report['checks'])



def test_amount_audit_uses_scoped_zero_valuation_only_for_new_captures():
    capture, metrics = fixture()
    capture['accounts'][0]['data'].update(units_scaled=0, total_cost_minor=0)
    capture['selected_observation_ids'].remove('nav-a')
    for metric in ('fund.a.market_value', 'fund.a.unrealized_pl'):
        metrics[metric]['value'] = '0'

    old = audit_amounts(capture, metrics, valuation_date='2026-11-08')
    capture['active_nav_only'] = True
    new = audit_amounts(capture, metrics, valuation_date='2026-11-08')

    assert next(row for row in old['checks'] if row['check'] == 'fund.a.market_value')['status'] == 'UNVERIFIED'
    for metric in ('fund.a.market_value', 'fund.a.unrealized_pl'):
        assert next(row for row in new['checks'] if row['check'] == metric)['status'] == 'PASS'


def test_amount_audit_catches_wrong_summary_and_does_not_accept_average_returns():
    with localcontext() as ctx:
        ctx.prec=50
        capture,metrics=fixture()
        metrics['equity.total_cost']['value']='149'
        report=audit_amounts(capture,metrics,valuation_date='2026-11-08')
    assert report['status']=='MISMATCH'
    assert any(r['check']=='equity.total_cost' and r['status']=='MISMATCH' for r in report['checks'])


def test_unset_cash_does_not_become_zero_or_pass_total():
    capture,metrics=fixture()
    capture['cashflow']['events']=[]
    report=audit_amounts(capture,metrics,valuation_date='2026-11-08')
    assert any(r['check']=='allocation.personal_total' and r['status']=='UNVERIFIED' for r in report['checks'])


@pytest.mark.parametrize('value',['NaN','Infinity','-Infinity'])
def test_invalid_decimal_is_a_redacted_failure(value):
    capture,metrics=fixture()
    metrics['gold.total_cost']['value']=value
    report=audit_amounts(capture,metrics,valuation_date='2026-11-08')
    assert report['status']=='MISMATCH'
    assert any(r['reason']=='INVALID_METRIC' for r in report['checks'])


@pytest.mark.parametrize('fault',['context','run','date'])
def test_rejects_cross_batch_or_cross_date_even_with_equal_amounts(fault):
    capture,metrics=fixture()
    if fault=='context':metrics['gold.total_cost']['context_hash']='f'*64
    if fault=='run':metrics['gold.total_cost']['run_id']='00000000000000000000000000000002'
    result=audit_amounts(capture,metrics,valuation_date='2026-11-09' if fault=='date' else '2026-11-08')
    assert result['status']=='MISMATCH' and result['checked']==0


def test_missing_actual_revision_keeps_pending_and_allocation_unverified():
    capture,metrics=fixture()
    capture['cashflow']['events'] += [dict(id='s',kind='SIMULATED_INVESTMENT',amount_minor=100,as_of_date='2026-11-04'),
        dict(id='r',kind='RECONCILE_INVESTMENT',simulation_id='s',actual_revision_id='not-captured',
            amount_minor=100,as_of_date='2026-11-05')]
    result=audit_amounts(capture,metrics,valuation_date='2026-11-08')
    for name in ('cashflow.pending_investment','allocation.personal_total'):
        assert next(r for r in result['checks'] if r['check']==name)['status']=='UNVERIFIED'


def test_unconfirmed_module_does_not_report_correct_unknown_cash_as_mismatch():
    capture,metrics=fixture()
    capture['confirmations']=[c for c in capture['confirmations'] if c['module']!='gold']
    metrics['allocation.cash_total'].update(state='NOT_EVALUATED',value=None)
    result=audit_amounts(capture,metrics,valuation_date='2026-11-08')
    assert next(r for r in result['checks'] if r['check']=='allocation.cash_total')['status']=='UNVERIFIED'
