"""Official prospectus fallback for explicit zero subscription clauses only."""
from datetime import date, timedelta
from hashlib import sha256
from .fund_return_parsers import compact

REVISION='EID_FEE_PARSE_V2'


def parse_subscription(code,text,*,catalog_parent=None):
    import re
    from .fund_return_contracts import catalog_data
    data=catalog_data();identity=data['shares'].get(code)
    if not identity or identity['currency']!='CNY':raise ValueError('EID_SUMMARY_SCOPE')
    s=compact(text)
    codes=set(re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])',text))
    if code not in codes or identity['parent_code'] not in codes:
        legal_name=data['parents'][identity['parent_code']]['detail']['fields']['sp_fundName']
        if catalog_parent!=identity['parent_code'] or compact(legal_name) not in compact(text[:5000]):
            raise ValueError('EID_SUMMARY_PROSPECTUS_IDENTITY')
    # Only the reviewed class/currency definition is removable. Client/channel
    # restrictions in parentheses must never become an unconditional zero fee.
    currency_share = r'[ACDI]类(?:人民币|美元)(?:基金)?份额'
    cleaned = re.sub(r'\(包含' + currency_share + r'(?:、' + currency_share + r')*,下同\)', '', s)
    token=r'[ACDI]类(?:基金份额)?'
    # A zero prefix of a positive rate or range is not an explicit zero.
    pattern = (r'(' + token + r'(?:[、和及与,，]' + token + r'){0,3})(?:基金份额)?'
               r'(?:不收取申购费(?:用)?|申购费率为0(?:\.0+)?%?$)')
    clauses=[]
    for sentence in re.split(r'[。；;]',cleaned):
        if re.search(r'养老金|特定|指定|机构|优惠|直销|渠道|网上|金额|大于|小于|不满|仅限|除外|不包括',sentence):continue
        clauses.extend(m[0] for m in re.finditer(pattern,sentence) if identity['share_class']+'类' in m[1])
    if not clauses:raise ValueError('EID_SUMMARY_SUBSCRIPTION_CLAUSE_UNSUPPORTED')
    if any('A类' in clause for clause in clauses):raise ValueError('EID_SUMMARY_SUBSCRIPTION_CLAUSE_UNSUPPORTED')
    return dict(lower='0',upper=None,kind='RATE',value='0')


def supplement(payload,*,client,guard,observed_on,extract=None):
    """Use the existing fee worker/host gate and spend its existing wire budget."""
    from .eid_product_transport import ProductSummaryRequest
    from .eid_product_summaries import catalog_page,document_url
    from .fund_return_contracts import catalog_data
    from .fund_prospectus_pdf import extract_prospectus
    extract=extract or extract_prospectus
    if payload.get('subscription'):return payload
    code=payload['code'];parent=catalog_data()['shares'][code]['parent_code']
    rows=[];total=None
    for offset in range(0,400,20):
        guard();request=ProductSummaryRequest('prospectus',parent,observed_on-timedelta(days=366),observed_on,offset)
        response=client.get(request,guard=guard)
        count,page=catalog_page(parent,response.body,observed_on=observed_on,report_types={'FA010010','FA010020','FA010030','FA010040'})
        if total is not None and total!=count or not page and offset<count:
            raise ValueError('EID_SUMMARY_CATALOG_CHANGED_OR_INCOMPLETE')
        total=count;rows.extend(page)
        if len(rows)>=total:break
    if len(rows)!=total or len({r['uploadInfoId'] for r in rows})!=total:
        raise ValueError('EID_SUMMARY_CATALOG_INCOMPLETE')
    rows=[r for r in rows if r['reportCode'] in ('FA010010','FA010030') and '摘要' not in r['reportName']]
    if not rows:
        payload['subscription_reason']='EID_SUMMARY_PROSPECTUS_NOT_DISCLOSED';return payload
    # An unreadable or ambiguous newest prospectus is never bypassed with an older one.
    newest=max(r['reportSendDate'] for r in rows)
    current=[r for r in rows if r['reportSendDate']==newest]
    if len(current)!=1:raise ValueError('EID_SUMMARY_PROSPECTUS_AMBIGUOUS')
    row=current[0];guard()
    response=client.get(ProductSummaryRequest('document',parent,offset=row['uploadInfoId']),guard=guard)
    guard();tier=parse_subscription(code,extract(response.body),catalog_parent=parent);guard()
    payload['subscription']=[tier];payload['subscription_reason']=None
    payload['subscription_evidence']=dict(source_url=document_url(str(row['uploadInfoId'])),
        body_sha256=sha256(response.body).hexdigest(),publication_date=row['reportSendDate'],
        title=row['reportName'],method='EXPLICIT_PROSPECTUS_ZERO_V1')
    return payload
