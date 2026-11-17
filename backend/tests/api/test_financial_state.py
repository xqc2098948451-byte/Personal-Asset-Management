from datetime import date, datetime, timezone
from copy import deepcopy

from tests.account_fixtures import post
from tests.unit.test_liabilities import state, debt


def test_personal_state_is_cas_idempotent_owner_only_and_never_changes_cash(strategy_browser,strategy_owner):
    from pam.accounts.models import CashflowEvent, FinancialStateRevision
    from pam.core.transactions import read_generation
    value=dict(payload=state(liabilities=[debt()]),base_revision=None,base_generation=read_generation())
    response=post(strategy_browser,'/api/v1/finance/state/',value,'finance-1')
    assert response.status_code==200,response.content
    saved=response.json()['data']
    assert saved['payload']==value['payload'] and saved['id']
    assert CashflowEvent.objects.count()==0
    assert post(strategy_browser,'/api/v1/finance/state/',value,'finance-1').json()['data']['id']==saved['id']
    assert FinancialStateRevision.objects.count()==1
    assert post(strategy_browser,'/api/v1/finance/state/',value,'finance-other').status_code==409
    bad=deepcopy(value);bad['payload']['salary_minor']+=1
    assert post(strategy_browser,'/api/v1/finance/state/',bad,'finance-1').status_code==409
    strategy_browser.logout()
    assert strategy_browser.get('/api/v1/finance/state/').status_code==403


def test_financial_state_capture_is_opt_in_and_immutable_at_valuation_cutoff(strategy_owner):
    from pam.accounts.financial_state import save_financial_state
    from pam.calculation.inputs import capture_inputs
    from pam.calculation.liabilities import POLICY as LIABILITY_FORECAST_POLICY
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from pam.core.transactions import read_generation
    row=save_financial_state(strategy_owner,state(),None,read_generation(),'test-state')
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,owners=OwnerRegistry(),valuation_date=date(2026,11,8),
        valuation_at=datetime.now(timezone.utc),financial_state_enabled=True,data_status='FRESH')
    import json
    p=json.loads(capture.manifest)
    assert p['financial_state']['id']==str(row.pk)
    assert p['financial_state_policy']=='PERSONAL_FINANCIAL_STATE_V1'
    assert p['liability_forecast_policy'] == LIABILITY_FORECAST_POLICY
    assert any(r['$ref']['id']==str(row.pk) for r in json.loads(capture.context_manifest)['account_revision_refs'])


def test_real_coupon_capture_and_archive_bind_the_settled_bond_code(strategy_owner,strategy_browser):
    from tests.api.test_investment_settlement import baseline,trade
    from tests.account_fixtures import commit_body,money
    from pam.calculation.inputs import capture_inputs
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from pam.backup import split_contract
    from pam.backup.financial_state import validate_financial_state
    from pam.backup.restore import RestoreInvalid
    from django.db import connection
    import json,pytest,sqlite3
    baseline(strategy_owner)
    buying=trade(module='bond',instrument_code='250420',bucket=None,
        quantity={'value':'1','unit':'bond_units','scale':6},amount=money('100'))
    binding=post(strategy_browser,'/api/v1/investments/preview/',buying).json()['data']
    saved=post(strategy_browser,'/api/v1/manual-confirmations/commit/',commit_body(binding),'coupon-buy').json()['data']
    receiving=trade('COUPON',module='bond',holding_id=saved['holdings'][0]['holding_id'],instrument_code=None,bucket=None,
        quantity={'value':'0','unit':'bond_units','scale':6},amount=money('2'),base_generation=2)
    binding=post(strategy_browser,'/api/v1/investments/preview/',receiving).json()['data']
    result=post(strategy_browser,'/api/v1/manual-confirmations/commit/',commit_body(binding),'coupon-received')
    assert result.status_code==201,result.content
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,
        owners=OwnerRegistry(),valuation_date=date(2026,11,3),valuation_at=datetime.now(timezone.utc),
        data_status='FRESH',calculation_closure_enabled=True,financial_state_enabled=True)
    manifest=json.loads(capture.manifest)
    assert manifest['settled_bond_coupons'][0]['code']=='250420'
    assert manifest['settled_bond_coupons'][0]['amount_minor']==200
    with sqlite3.connect(connection.settings_dict['NAME']) as native:
        tables=split_contract.projection(native)
    validate_financial_state(tables)
    columns=tables['calculation_inputcapture']['columns'];row=tables['calculation_inputcapture']['rows'][0]
    altered=json.loads(row[columns.index('manifest')]);altered['settled_bond_coupons'][0]['code']='WRONG'
    row[columns.index('manifest')]=json.dumps(altered)
    with pytest.raises(RestoreInvalid):validate_financial_state(tables)
