from types import SimpleNamespace
from tests.collector.test_retention_foundation import env, market_template
from tests.integration.test_all_source_market_backup import quote_metadata_fixture
from tests.integration.test_bond_metric_snapshot import publish
from tests.bond_fixtures import candidate, direct, revise
from tests.database.test_account_atomicity import service_commit, service_preview
from django.contrib.auth import get_user_model

def test_archived_bond_is_excluded_from_next_metric_capture(env, monkeypatch, settings):
    from pam.calculation.inputs import register_owners, capture_inputs, account_inputs
    from pam.config import trial_sources
    from pam.accounts.confirmation import ARCHIVE, serialize_confirmation
    from pam.jobs.trial_runtime import accepted_input_config
    from pam.accounts.models import BondHolding
    from django.utils import timezone as djtz
    settings.PAM_AUTH_KEY_CONFIGURED=True
    owner=get_user_model().objects.create(username='owner')
    quote_metadata_fixture(env)
    sell=next(r for r in publish(env) if r.quote.side=='CLIENT_SELL')
    holding=service_commit(owner,service_preview(owner,candidate(code=sell.quote.instrument_code, cost='0')))
    profile=SimpleNamespace(synthetic_owner_id=owner.pk,sources={'source01_codes':[]})
    monkeypatch.setattr(trial_sources,'is_all_confirmed',lambda *_:True)
    register_owners(env['owners'])
    stamp=djtz.now()
    before=accepted_input_config(profile,None,at=stamp)
    cap=capture_inputs(**before,owners=env['owners'])
    assert cap is not None and before['bond_metric_ids']==(sell.pk,)
    clear,bases=revise(serialize_confirmation(holding.confirmation), quantity=direct("0"), cost="0")
    cleared=service_commit(owner,service_preview(owner,clear,bases),'clear')
    value,bases=revise(serialize_confirmation(cleared.confirmation))
    identity=value['changes'][0]['holding_id']
    value['changes']=[{'operation':'ARCHIVE','holding_id':identity}]
    service_commit(owner,service_preview(owner,value,bases,ARCHIVE),'archive',ARCHIVE)
    assert BondHolding.objects.get().archived_at is not None
    assert not [h for h in account_inputs(owner.pk) if h['reference']['entity_type']=='bond_holding_revision']
    after=accepted_input_config(profile,None,at=djtz.now())
    assert after['bond_metric_ids'] == ()
    assert after['bond_quote_ids'] == ()
    assert capture_inputs(**after, owners=env['owners']) is not None
