from pam.jobs.models import SystemSetting
from pam.jobs.collection_inputs import token,GENERATION_KEY


def test_operational_market_generation_does_not_invalidate_business_token(strategy_disk):
    SystemSetting.objects.create(key=GENERATION_KEY,version=1,value={'generation':0})
    config={'owner_id':1,'valuation_date':'2026-11-06','valuation_at':'first',
        'expected_generation':8,'expected_market_generation':10,'observation_ids':['nav1']}
    first=token(config)
    assert token({**config,'valuation_at':'later','expected_market_generation':11})==first
    assert token({**config,'expected_generation':9})!=first
    assert token({**config,'observation_ids':['corrected-nav']})!=first
    SystemSetting.objects.filter(pk=GENERATION_KEY).update(value={'generation':1},version=2)
    assert token(config)!=first
