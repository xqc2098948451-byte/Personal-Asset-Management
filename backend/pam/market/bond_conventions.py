"""Admitted dated venue facts; legal effectivity/conventions are never inferred."""
from dataclasses import dataclass,asdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
from html.parser import HTMLParser
from importlib.resources import files
from types import MappingProxyType
import json,re
from .contracts import canonical
from .registry import SourceSpec

PARSER_VERSION='CFETS_LISTING_DATED_FACTS_V1'
SOURCE_REVIEW='29196aafaef688dfb7d95dedc97bb832497ec080658c8201a438906e66c6b7ed'
SOURCE_CANDIDATE='ac5cea57cf603e4a5acf08d9c9ea039398796ab7'
ROLE='VENUE_REPORTED_DATED_LISTING_FACT'
CATEGORIES=('TREASURY','LOCAL_GOVERNMENT','CDB','ADBC','EXIMBANK')
ISSUERS={'中华人民共和国财政部':'TREASURY','国家开发银行':'CDB',
 '国家开发银行(原:国家开发银行股份有限公司)':'CDB','中国农业发展银行':'ADBC','中国进出口银行':'EXIMBANK'}
PROVINCES='北京 天津 河北 山西 内蒙古 辽宁 吉林 黑龙江 上海 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 广东 广西 海南 重庆 四川 贵州 云南 西藏 陕西 甘肃 青海 宁夏 新疆 深圳 大连 青岛 宁波 厦门'.split()
LABELS=('证券名称','证券简称','证券代码','面值（元）','发行人','发行价格（元/百元）',
 '续发行价格（元/百元）','续发行发行日','续发行上市流通日','票面利率/浮动债首次票面利率(%)',
 '计息方式','付息频率','计息基准','发行日','上市流通日','起息日','交易流通终止日','兑付日')
EVENT_LABELS=('发行价格（元/百元）','发行日','上市流通日','续发行价格（元/百元）','续发行发行日','续发行上市流通日')
REQUIRED_CALCULATION_FIELDS=('currency','redemption_per_100','complete_cashflow_schedule','day_count_variant',
 'settlement_days','payment_calendar','business_day_convention','yield_compounding','yield_frequency','ex_coupon',
 'include_settlement_date_flows','irregular_reference_periods','current_contract_effectivity')

@dataclass(frozen=True)
class DocumentContract:
    url:str
    code:str
    legal_name:str
    issuer:str
    category:str
    spec:SourceSpec

    @property
    def digest(self):return sha256(canonical(asdict(self)).encode()).hexdigest()

_data=json.loads(files('pam.market').joinpath('data/source06-v1.json').read_bytes())
if sha256(canonical(_data).encode()).hexdigest()!='f883fcc0cf12199a35a79025c90ed46fbfd7bafdc4f616dc10d18deaad415eb3':
    raise ValueError('SOURCE06 resource changed without independent admission.')
assert (_data['review_sha256'],_data['reviewed_candidate'],_data['role'])==(SOURCE_REVIEW,SOURCE_CANDIDATE,ROLE)
_documents={}
for item in _data['documents']:
    host,_,path=item['url'].removeprefix('https://').partition('/')
    spec=SourceSpec('cfets-bond-'+sha256(item['url'].encode()).hexdigest()[:16],_data['version'],host,('/'+path,),
      ('text/html',),8*1024*1024,_data['terms'],5,'STATIC_DATED_DISCLOSURE_NO_FRESHNESS_CALENDAR','Asia/Shanghai')
    contract=DocumentContract(**item,spec=spec);_documents[spec.identifier]=contract
DOCUMENTS=MappingProxyType(_documents)
_DIGESTS=MappingProxyType({key:c.digest for key,c in DOCUMENTS.items()})
# Only dedicated, completely published WU017 identities qualify. A tuple alone
# never admits a generic Observation or upgrades a SOURCE06 financial contract.
ADMITTED_ABC_QUOTE_SOURCES=frozenset({('SOURCE05','2','S05-REAL-OBSERVED-STRICT-v2','WU017_SOURCE05_V2')})

class IdentityMismatch(ValueError):
    """An official response contradicts the admitted exact instrument."""

def require_contract(contract):
    if not isinstance(contract,DocumentContract) or _DIGESTS.get(contract.spec.identifier)!=contract.digest:
        raise ValueError('Unreviewed/modified bond document contract.')
    return contract

def validate_code(code):
    if not isinstance(code,str) or re.fullmatch(r'\d{6,9}',code) is None:
        raise ValueError('Exact bounded bond code required.')
    return code

def category(issuer):
    if issuer in ISSUERS:return ISSUERS[issuer]
    if any(issuer in (p+'省政府',p+'市政府',p+'自治区政府',p+'省人民政府',p+'市人民政府',p+'自治区人民政府') for p in PROVINCES):
        return 'LOCAL_GOVERNMENT'
    return 'UNRESOLVED'

class Cells(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.cells=[];self.parts=None
    def handle_starttag(self,tag,attrs):
        if tag=='td':
            if self.parts is not None:raise ValueError('Ambiguous nested listing cell.')
            self.parts=[]
    def handle_data(self,text):
        if self.parts is not None:self.parts.append(text)
    def handle_endtag(self,tag):
        if tag=='td' and self.parts is not None:
            self.cells.append(re.sub(r'\s+','', ''.join(self.parts)));self.parts=None

def parse_listing(contract,body,*,observed_on):
    require_contract(contract)
    if type(observed_on) is not date or not isinstance(body,bytes) or not 0<len(body)<=contract.spec.max_bytes:
        raise ValueError('Explicit date and bounded exact HTML bytes required.')
    try:text=body.decode('utf-8')
    except UnicodeError:raise ValueError('Invalid listing encoding.') from None
    if '中国外汇交易中心' not in text:raise ValueError('Missing venue attribution.')
    dates=re.findall(r'<span>\s*(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}\s*</span>',text)
    if len(dates)!=1 or date.fromisoformat(dates[0])>observed_on:raise ValueError('Unknown/future disclosure date.')
    p=Cells();p.feed(text)
    if p.parts is not None:raise ValueError('Unclosed listing cell.')
    digest=sha256(body).hexdigest();fields={}
    for label in LABELS:
        indexes=[i for i,c in enumerate(p.cells) if c==label]
        if not indexes and label in EVENT_LABELS:continue
        if len(indexes)!=1 or indexes[0]+1>=len(p.cells):raise ValueError('Missing/ambiguous '+label)
        i=indexes[0];value=p.cells[i+1]
        if not value or len(value)>2048:raise ValueError('Invalid bounded field '+label)
        fields[label]=dict(value=value,provider='CFETS',role=ROLE,source_url=contract.url,body_sha256=digest,
          parser_version=PARSER_VERSION,locator=f'HTML td[{i+1}] label={label} / td[{i+2}]',document_date=dates[0],
          current_contract_effectivity='UNKNOWN')
    if (fields['证券代码']['value'],fields['证券名称']['value'],fields['发行人']['value'])!=(contract.code,contract.legal_name,contract.issuer):
        raise IdentityMismatch('Same-instrument code/legal name/issuer mismatch.')
    actual_category=category(fields['发行人']['value'])
    if actual_category!=contract.category:raise ValueError('Admitted issuer classification mismatch.')
    if (('发行价格（元/百元）' in fields)==('续发行价格（元/百元）' in fields)):
        raise ValueError('One exact initial or reissue event required.')
    event=EVENT_LABELS[:3] if '发行价格（元/百元）' in fields else EVENT_LABELS[3:]
    if not all(label in fields for label in event):raise ValueError('Incomplete issue event labels.')
    for label in ('面值（元）','发行价格（元/百元）','续发行价格（元/百元）'):
        if label in fields and (re.fullmatch(r'\d+(?:\.\d+)?',fields[label]['value']) is None or not 0<Decimal(fields[label]['value'])<=Decimal('1e9')):
            raise ValueError('Invalid numeric '+label)
    coupon=fields['票面利率/浮动债首次票面利率(%)']['value']
    if not (coupon=='/' and fields['计息方式']['value']=='贴现') and coupon not in ('--','-') and (re.fullmatch(r'\d+(?:\.\d+)?',coupon) is None or Decimal(coupon)>100):
        raise ValueError('Unsupported explicit coupon field.')
    for label in ('发行日','上市流通日','续发行发行日','续发行上市流通日','起息日','交易流通终止日','兑付日'):
        if label in fields:date.fromisoformat(fields[label]['value'])
    if date.fromisoformat(fields['起息日']['value'])>=date.fromisoformat(fields['兑付日']['value']):
        raise ValueError('Accrual/maturity order invalid.')
    return dict(code=contract.code,name=fields['证券简称']['value'],legal_name=contract.legal_name,issuer=contract.issuer,
      category=actual_category,document_date=dates[0],revision_id=digest,retention_class='C',fields=fields,
      effectivity='DATED_DISCLOSURE_ONLY_CURRENT_CONTRACT_UNKNOWN')

def select_facts(revisions,as_of):
    if type(as_of) is not date:raise ValueError('Explicit as-of date required.')
    matches=[r for r in revisions if date.fromisoformat(r['document_date'])<=as_of]
    if not matches:return dict(status='MISSING',reason='NO_APPROVED_SAME_INSTRUMENT_DOCUMENT',selected=[],revisions=[])
    identities={(r['code'],r['legal_name'],r['issuer'],r['category']) for r in matches}
    if len(identities)!=1:return dict(status='CONFLICT',reason='SAME_INSTRUMENT_IDENTITY_CONFLICT',selected=[],revisions=matches)
    kind=matches[0]['category']
    if kind=='UNRESOLVED':return dict(status='MISSING',reason='UNRESOLVED_INSTRUMENT_CATEGORY',selected=[],revisions=matches)
    if kind not in CATEGORIES:return dict(status='EXCLUDED',reason='BOND002_OUT_OF_SCOPE',selected=[],revisions=matches)
    latest=max(r['document_date'] for r in matches);selected=[r for r in matches if r['document_date']==latest]
    conflicts=[label for label in LABELS if len({r['fields'].get(label,{}).get('value') for r in selected})>1]
    return dict(status='CONFLICT' if conflicts else 'PARTIAL_DATED_FACT_REVISION',reason='FIELD_CONFLICT' if conflicts else 'CURRENT_LEGAL_EFFECTIVITY_UNKNOWN',
      selected=[] if conflicts else [r['revision_id'] for r in selected],revisions=matches,field_conflicts=conflicts,current_contract_revision=None)

def calculation_readiness(revisions,as_of,*,quote=None):
    selection=select_facts(revisions,as_of)
    # Listing field role cannot certify current issuer legal effectivity, complete
    # cashflows or conventions. Never let BondTerms defaults close these gaps.
    missing=list(REQUIRED_CALCULATION_FIELDS)
    if selection['status']=='PARTIAL_DATED_FACT_REVISION':
        for revision in selection['revisions']:
            if revision['revision_id'] not in selection['selected']:continue
            if '发行日' not in revision['fields'] and 'initial_issue_date' not in missing:missing.append('initial_issue_date')
            if revision['fields']['计息方式']['value']!='固定利率' and 'supported_coupon_type' not in missing:missing.append('supported_coupon_type')
    if selection['status']!='PARTIAL_DATED_FACT_REVISION':missing.insert(0,selection['reason'])
    return dict(status='NOT_EVALUATED',input=None,missing=missing,quote=quote,selection=selection,quantlib_calls=0,
      metrics={k:dict(status='NOT_EVALUATED',missing=missing) for k in ('ytm','duration','dv01','cashflow')})
