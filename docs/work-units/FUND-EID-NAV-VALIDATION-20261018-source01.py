"""Offline SOURCE01 evidence extraction; zero manager network requests."""
from pathlib import Path
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import csv, hashlib, json, shutil, xml.etree.ElementTree as ET
import xlrd

DOCS=Path(__file__).resolve().parent
ROOT=DOCS.parents[1]
PREFIX='FUND-EID-NAV-VALIDATION-20261018'
EVID=DOCS/'evidence'/PREFIX

def sha(b):return hashlib.sha256(b).hexdigest()
def compare(eid,manager,eid_currency,manager_currency,display_precision_proven=False):
    """Decimal exact first. Rounding only when explicit display precision is proven."""
    a,b=Decimal(eid),Decimal(manager)
    if eid_currency!=manager_currency:return 'CURRENCY_MISMATCH',abs(a-b),abs(a-b)/abs(b)
    if a==b:return 'EXACT_MATCH',Decimal(0),Decimal(0)
    if display_precision_proven and a.as_tuple().exponent!=b.as_tuple().exponent:
        quantum=Decimal(1).scaleb(max(a.as_tuple().exponent,b.as_tuple().exponent))
        if a.quantize(quantum,rounding=ROUND_HALF_UP)==b.quantize(quantum,rounding=ROUND_HALF_UP):
            return 'ROUNDING_COMPATIBLE',abs(a-b),abs(a-b)/abs(b)
    return 'MISMATCH',abs(a-b),abs(a-b)/abs(b)

def acquire():
    # Logical acquisition reads: contract, source receipt, prior semantic evidence, two raw bodies = 5.
    contracts_path=ROOT/'backend/pam/market/data/source01-v1.json'
    contracts=json.loads(contracts_path.read_text('utf-8'))['funds']
    input_path=DOCS/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-CLOSED.csv'
    eligible=list(csv.DictReader(input_path.open(encoding='utf-8-sig')))
    overlap=sorted({r['share_code'] for r in eligible}&{r['code'] for r in contracts})
    receipt_path=DOCS/'FUND-OFFICIAL-SOURCE-CHANNEL-20261017-network.json'
    receipt=json.loads(receipt_path.read_text('utf-8'))
    semantic_path=DOCS/'SOURCE01-pass-candidate-20261014.json'
    semantic=json.loads(semantic_path.read_text('utf-8'))
    assert all(next(x for x in semantic['funds'] if x['code']==c)['unresolved_blocking_fields']==[] for c in overlap)
    urls={r['source_url'] for r in contracts if r['code'] in overlap}
    raw_manifest=[];samples=[]
    for url in sorted(urls):
        rec=next(x for x in receipt['records'] if x['url']==url and x['status_code']==200)
        original=ROOT/rec['body_path'];body=original.read_bytes();assert sha(body)==rec['sha256']
        target=EVID/'raw'/(sha(body)+'.body');target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():target.write_bytes(body)
        raw_manifest.append(dict(source_url=url,body_sha256=sha(body),raw_path=str(target.relative_to(ROOT)).replace('\\','/'),
            original_raw_path=rec['body_path'],retrieved_at=rec['finished_at'],inherited_receipt=rec,
            receipt_source=str(receipt_path.relative_to(ROOT)).replace('\\','/'),receipt_source_sha256=sha(receipt_path.read_bytes())))
        if 'nffund.com' in url:
            sheet=xlrd.open_workbook(file_contents=body).sheet_by_index(0)
            headers=sheet.row_values(0)
            assert headers[:3]==['截止时间','份额净值(元)','份额累计净值(元)']
            for i in range(1,sheet.nrows):
                date,unit,cumulative=sheet.row_values(i)[:3]
                date=datetime.strptime(str(date),'%Y%m%d').date().isoformat()
                if date<'2026-09-18' or date>'2026-10-18':continue
                assert isinstance(unit,str) and isinstance(cumulative,str)
                samples.append(dict(share_code='016452',nav_date=date,unit_nav=unit,cumulative_nav=cumulative,currency='CNY',
                    source_url=url,body_sha256=sha(body),locator=f'sheet0 row0={i}; labelled columns 截止时间/份额净值(元)/份额累计净值(元)',retrieved_at=rec['finished_at']))
        else:
            root=ET.fromstring(body)
            for i,f in enumerate(root.iter('Fund')):
                code=f.get('FundCode')
                if code not in overlap:continue
                samples.append(dict(share_code=code,nav_date=f.get('FundDate'),unit_nav=f.get('NetValue'),cumulative_nav=f.get('TotalNetValue'),currency=next(c['currency'] for c in contracts if c['code']==code),
                    source_url=url,body_sha256=sha(body),locator=f'Fund ordinal0={i} [@FundCode={code}]/@FundDate,@NetValue,@TotalNetValue; currency from exact admitted SOURCE01 contract',retrieved_at=rec['finished_at']))
    result=dict(total_contracts=len(contracts),eligible_overlap=overlap,source01_local_reads=5,source01_validation_requests=0,
        manager_new_network_requests=0,manager_new_nav_discovery_requests=0,raw_evidence=raw_manifest,samples=samples,
        local_reads_definition='Five logical acquisition inputs: SOURCE01 contract, network receipt, prior semantic evidence, two original raw bodies; verifier/rebuild IO excluded.',
        inputs=[{'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p.read_bytes())} for p in (contracts_path,receipt_path,semantic_path)])
    (EVID/'source01-local-evidence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    return result

if __name__=='__main__':
    r=acquire();print(json.dumps({'total_contracts':r['total_contracts'],'eligible_overlap':r['eligible_overlap'],'local_nav_rows':len(r['samples']),'network_requests':0},ensure_ascii=False))
