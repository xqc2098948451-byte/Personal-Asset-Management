from types import SimpleNamespace

from tests.account_fixtures import post
from tests.calculation.test_portfolio_trial import data,request


def test_trial_post_is_owner_csrf_read_only_and_binds_context(strategy_owner,strategy_browser,monkeypatch):
    from pam.api import bond_trial
    from pam.core.transactions import read_generation
    monkeypatch.setattr(bond_trial,'_materialize',lambda ctx:data())
    monkeypatch.setattr(bond_trial.CurrentAssetReadContext,'load',lambda owner:SimpleNamespace(run_id='synthetic',manifest={}))
    before=read_generation()
    body=dict(context_hash=bond_trial.fingerprint(data(),'synthetic'),trial=request('EMPTY'))
    result=post(strategy_browser,'/api/v1/bonds/trial/',body,'no-mutation')
    assert result.status_code==200,result.content
    assert result.json()['data']['purchase_total']=='100.5'
    assert read_generation()==before
    body['context_hash']='wrong'
    assert post(strategy_browser,'/api/v1/bonds/trial/',body,'unused').status_code==409
    strategy_browser.logout()
    assert strategy_browser.get('/api/v1/bonds/trial/context/').status_code==403


def test_materialization_reads_accepted_sides_and_persisted_terms(all_sources):
    from tests.integration.test_bond_metric_snapshot import publish
    from pam.api.bond_trial import _materialize
    publish(all_sources)
    result=_materialize(SimpleNamespace(run_id='synthetic',manifest=dict(market=[],accounts=[],confirmations=[])))
    assert len(result['instruments'])==1
    item=next(iter(result['instruments'].values()))
    assert item['buy']>0 and item['sell']>0 and item['terms'].code==item['code']


from tests.integration.test_all_source_market_backup import all_sources,env,market_template,history_env
