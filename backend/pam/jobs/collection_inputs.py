"""Business-change token, separate from raw-check/archival generations."""
from hashlib import sha256
import json
from .models import SystemSetting

GENERATION_KEY='collection-business-generation-v1'


def token(config):
    row=SystemSetting.objects.filter(pk=GENERATION_KEY).first()
    if row is None or type(row.value)is not dict or set(row.value)!={'generation'} or type(row.value['generation'])is not int or not 0<=row.value['generation']<2**63:
        raise ValueError('COLLECTION_BUSINESS_GENERATION')
    value={k:v for k,v in config.items()if k not in ('valuation_at','expected_market_generation')}
    value['business_generation']=row.value['generation']
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),default=str,allow_nan=False).encode()).hexdigest()


def same(config):
    from pam.calculation.models import CurrentAssessment
    pointer=CurrentAssessment.objects.filter(owner_id=config['owner_id']).first()
    record=SystemSetting.objects.filter(pk='collection-valuation-token:'+str(config['owner_id'])).first()
    return bool(pointer and record and record.value=={'token':token(config),'assessment_id':str(pointer.assessment_id)})


def remember(owner_id,expected):
    from pam.calculation.models import CurrentAssessment
    pointer=CurrentAssessment.objects.get(owner_id=owner_id)
    key='collection-valuation-token:'+str(owner_id)
    row=SystemSetting.objects.filter(pk=key).first()
    value={'token':expected,'assessment_id':str(pointer.assessment_id)}
    if row:SystemSetting.objects.filter(pk=key,version=row.version).update(version=row.version+1,value=value)
    else:SystemSetting.objects.create(key=key,version=1,value=value)
