"""Independent R2 identity classifier: original 78 are conservation inputs, never the universe ceiling.

No direct-sales, purchase, limit, NAV or fee determination is performed.
"""
import importlib.util
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('r2_research', HERE/'FUND-CURRENT-SHARE-VECTOR-R2-20261017-research.py')
U = importlib.util.module_from_spec(spec)
spec.loader.exec_module(U)

def classify():
    R = U.records()
    prior = U.rows('FUND-FINAL-OTC-TARGET-SHARES-20261017.csv')
    parent_codes = sorted({s['parent_primary_code'] for s in prior})
    index = U.document_index(R)
    # These roles describe actual downloaded prospectuses, not a candidate's conclusion.
    legal = {r['parents'][0]:r for r in R.values() if r['role'] in
             ['LATEST_EID_PROSPECTUS_VIEW','CURRENT_DIRECTORY_LATEST_PROSPECTUS','CURRENT_FULL_PROSPECTUS']}
    legal['018966'] = R['A0046']
    assert set(legal) == set(parent_codes)

    # Re-discover the code union from each current official XBRL class directory.
    directories = {r['parents'][0]:r for r in R.values() if r['role']=='LATEST_LEGAL_LIST'}
    directory_codes = {p:sorted({str(x['classificationCode']) for x in U.data(r).get('aaData', [])
                               if re.fullmatch(r'\d{6}',str(x.get('classificationCode','')))})
                       for p,r in directories.items()}
    known = {s['share_code'] for s in prior}
    discoveries = [{'parent_code':p,'share_code':c,'request_id':directories[p]['request_id']}
                   for p,codes in directory_codes.items() for c in codes if c not in known]

    current_names = {}
    current_proofs = {}
    def bind(code, name, record, locator):
        assert name and (code in U.text(record) or code.encode() in (U.D/record['raw_path']).read_bytes()), (record['request_id'],code)
        current_names[code] = name.strip()
        current_proofs[code] = U.proof(record, locator, 'Exact current code and official share label; identity only')

    # EID current own-code headings explicitly bind the label to a dated current observation.
    for r in R.values():
        if r['role'] not in ['EID_PUBLIC_DISCOVERY','EID_CURRENT_DETAIL_AND_LAW_NAVIGATION']:
            continue
        for m in re.finditer(r'净值日报([^\n]+)\((\d{6})\)', U.text(r)):
            bind(m[2],m[1],r,m[0]+'; publication dates October 2026 (no NAV values consumed)')

    product_roles = {'EXACT_CURRENT_SHARE_PRODUCT','EXACT_CURRENT_BOSERA_IDENTITY_NAME',
                     'EXACT_CURRENT_HUAAN_USD_IDENTITY','CURRENT_CLASS_COMMENCEMENT'}
    product_ids = {'A0007','A0008','A0019','A0020','A0101','A0187','A0188','A0189','A0002','A0003'}
    for r in R.values():
        if r.get('HTTP_status') != 200 or (r['role'] not in product_roles and r['request_id'] not in product_ids):
            continue
        m = re.search(r'/(?:fund|funds)/(\d{6})',r['url'])
        if not m:
            continue
        code=m[1];t=U.text(r);name=''
        if 'bosera.com' in r['url']:
            name=t.splitlines()[0].removeprefix('博时基金-')
        elif 'efunds.com.cn' in r['url']:
            n=re.search(r'基金简称[:：]\s*([^\n]+)',t);name=n[1] if n else ''
        elif 'huaan.com.cn' in r['url']:
            n=re.search(r'基金简称\n([^\n]+)',t);name=n[1] if n else ''
        else:
            name=t.splitlines()[0].split('基金行情')[0]
        if name:
            bind(code,name,r,'Exact product URL/code and official title / 基金简称')

    r=R['A0108'];xml=ET.fromstring((U.D/r['raw_path']).read_bytes())
    for code in {s['share_code'] for s in prior if s['parent_primary_code'] in ['017641','019172']}:
        entry=max((x for x in xml.findall('.//Fund') if x.get('FundCode')==code),key=lambda x:x.get('FundDate',''))
        # Raw XML attributes, rather than flattened text, are the exact binding.
        current_names[code]=entry.get('FundName')
        current_proofs[code]=U.proof(r,f"Fund[@FundCode='{code}'][@FundDate='{entry.get('FundDate')}']/@FundName",'Exact current XML code/name; identity only')

    for r in R.values():
        if r['request_id'] not in ['A0234','A0235','A0182'] and r['role']!='CURRENT_CODE_SUMMARY_HTML':
            continue
        m=re.search(r'下属1级基金的基金简称\n([^\n]+)\n下属1级基金的交易代码\n(\d{6})',U.text(r))
        if m:
            bind(m[2],m[1],r,'Own subordinate share name / exact transaction code / 交易币种')
    r=R['A0021']
    for a in r.get('links',[]):
        m=re.search(r'/pofund/(\d{6})/',a['url'])
        if m and '汇添富纳斯达克100ETF发起式联接' in a['text']:
            bind(m[1],a['text'],r,'Official catalog anchor '+a['url'])
    r=R['A0001']
    for code in [s['share_code'] for s in prior if s['parent_primary_code']=='019441']:
        m=re.search(r'"fundcode"\s*:\s*"'+code+r'"(?:(?!"fundcode").)*?"fundFullName"\s*:\s*"([^"]+)"',U.text(r),re.S)
        assert m
        bind(code,m[1],r,'Official public product object fundcode='+code+' / fundFullName')
    # The exact five-column table is retained, with its explicit column binding.
    for code,label in [('270042','人民币A'),('006479','人民币C'),('021778','人民币F'),('000055','美元A'),('006480','美元C')]:
        bind(code,'广发纳指100ETF联接（QDII）'+label,R['A0223'],'PDF physical page 1 aligned subordinate-name/transaction-code column: '+code+'='+label)
    r=R['A0185'];raw=(U.D/r['raw_path']).read_text('utf-8')
    start=raw.index('{"code":"160213"')
    entry,_=json.JSONDecoder().raw_decode(raw[start:])
    assert entry['code']=='160213' and entry['liquidated'] is False
    current_names['160213']=entry['name']
    current_proofs['160213']=U.proof(r,'Embedded public gtOptions product object code=160213 / name / liquidated=false; October dated identity','Current exact catalog identity; purchase fields are not evaluated')

    facts=U.read(U.P+'-research-facts.json')
    result=[]
    candidates = [dict(s) for s in prior]
    for found in discoveries:
        code=found['share_code'];p=found['parent_code']
        assert code in facts['discovered_exact_share_attributes'], code
        candidates.append(dict(parent_primary_code=p,share_code=code,**facts['discovered_exact_share_attributes'][code]))
    for candidate in candidates:
        code=candidate['share_code'];p=candidate['parent_primary_code']
        assert code in current_names and code in current_proofs, (p,code)
        current=facts['exact_share_reconciliation'][code]
        assert current['share_class'] and current['currency'] in ['CNY','USD']
        assert code in directory_codes[p] or code in current_proofs
        source_old=next((s for s in prior if s['share_code']==code),None)
        result.append(dict(parent_code=p,share_code=code,official_share_name=current_names[code],
                           share_class=current['share_class'],currency=current['currency'],currency_form=current['currency_form'],
                           prior_known_share=source_old is not None,prior_share_code=code if source_old else '',
                           historical_identity_at_2026_06_30={'source_freeze':U.BASE,'prior_share_record':source_old,
                               'note':'Preserved source record; current observations do not rewrite its historical evidence.'},
                           current_status='CURRENT_ACTIVE_SHARE',current_active=True,
                           share_existence_status='SHARE_EXISTENCE_PROVEN',share_code_status='SHARE_CODE_PROVEN',
                           identity_evidence=[current_proofs[code],U.proof(legal[p],'Own current share-category section; see parent proof for exact quote','Current legal class/currency corroboration, read with exact own-code identity')],
                           **facts['effective_dates'][code]))
    out=dict(source_freeze=U.BASE,rejected_r1_reference=U.REJECTED,original_parent_set=parent_codes,
             directory_discoveries=discoveries,current_legal_documents={p:r['request_id'] for p,r in legal.items()},
             shares=result,additional_legal_share_records=facts['additional_legal_share_records'],
             parent_research=facts['parents'],date_semantics=facts['date_semantics'])
    (U.D/(U.P+'-classified.json')).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf-8')
    return out

if __name__=='__main__':
    out=classify()
    print(json.dumps({'parents':len(out['original_parent_set']),'current_exact_identity_records':len(out['shares']),
                      'new_directory_discoveries':out['directory_discoveries'],
                      'additional_legal_records':len(out['additional_legal_share_records'])},ensure_ascii=False))
