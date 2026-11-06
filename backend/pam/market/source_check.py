"""Pure response comparison; no network, implied success or publication."""
from dataclasses import dataclass
from .contracts import canonical


@dataclass(frozen=True)
class CheckDecision:
    status:str
    business:dict|None=None
    reason:str=''


def semantic(value):
    """Only acquisition metadata is ignored; dates/terms/prices remain inputs."""
    return {k:v for k,v in value.items()if k not in
        ('body_sha256','captured_at','verified_on','catalog_sha256s','catalog_sha256')}


def compare(previous,response,parse):
    if response.get('status')==304:
        return CheckDecision('UNCHANGED',previous['business'])if previous else CheckDecision('UNKNOWN',reason='NO_BASELINE')
    if response.get('status')!=200:return CheckDecision('FAILED',reason='HTTP_FAILED')
    if previous and previous.get('raw_sha256') and previous.get('raw_sha256')==response.get('raw_sha256'):
        return CheckDecision('UNCHANGED',previous['business'])
    try:
        value=parse(response.get('body'))
        if type(value)is not dict:raise ValueError('BUSINESS_SHAPE')
        if previous:
            before=previous['business']
            for field in ('source_date','publication_date','as_of_date'):
                if value.get(field)and before.get(field)and value[field]<before[field]:
                    return CheckDecision('FAILED',reason='SOURCE_REGRESSION')
            if canonical(semantic(value))==canonical(semantic(before)):
                return CheckDecision('UNCHANGED',before)
        return CheckDecision('CHANGED',value)
    except (ValueError,KeyError,TypeError,UnicodeError):return CheckDecision('FAILED',reason='PARSE_FAILED')
