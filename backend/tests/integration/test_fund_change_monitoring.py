from datetime import timedelta
from tests.integration.test_fund_product_summary_collection import active,env,market_template,run,Wire,parts,AT
from pam.jobs.collection_context import worker_context


def test_evening_summary_slots_keep_old_debt_and_reuse_business_snapshot(active):
    _,clock=active
    _,_,Attempt,_,Snapshot,Result=parts()
    from pam.jobs.models import SystemSetting
    from pam.jobs.collection_inputs import GENERATION_KEY
    SystemSetting.objects.create(key=GENERATION_KEY,version=1,value={'generation':0})
    wire=Wire(clock)
    run(active,wire)  # Original daily opportunity continues to count.
    generation=SystemSetting.objects.get(pk=GENERATION_KEY).value['generation']
    assert generation>0
    clock[0]=AT.replace(hour=10)
    for n in range(4):
        slot=clock[0]
        with worker_context('fund-fees',slot,slot+timedelta(minutes=15),lambda:None):
            value=run(active,wire)
            assert value['succeeded']==1
            assert run(active,wire)['attempted']==0
        clock[0]+=timedelta(hours=1)
    with worker_context('fund-fees',clock[0],clock[0]+timedelta(minutes=15),lambda:None):
        assert run(active,wire)['attempted']==0
    assert Attempt.objects.count()==Result.objects.count()==5
    assert Snapshot.objects.count()==1
    assert Result.objects.filter(reason='EID_SUMMARY_UNCHANGED').count()==4
    assert wire.requests.count('document')==1
    assert SystemSetting.objects.get(pk=GENERATION_KEY).value['generation']==generation
