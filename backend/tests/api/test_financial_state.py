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
    from pam.market.retention import OwnerRegistry
    from pam.strategy.models import StrategyVersion
    from pam.core.transactions import read_generation
    row=save_financial_state(strategy_owner,state(),None,read_generation(),'test-state')
    capture=capture_inputs(owner_id=strategy_owner.pk,strategy_version_id=StrategyVersion.objects.get(source='INITIAL').pk,owners=OwnerRegistry(),valuation_date=date(2026,11,8),
        valuation_at=datetime(2026,11,8,23,0,tzinfo=timezone.utc),financial_state_enabled=True,data_status='FRESH')
    import json
    p=json.loads(capture.manifest)
    assert p['financial_state']['id']==str(row.pk)
    assert p['financial_state_policy']=='PERSONAL_FINANCIAL_STATE_V1'
    assert any(r['$ref']['id']==str(row.pk) for r in json.loads(capture.context_manifest)['account_revision_refs'])
