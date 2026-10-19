"""Read-only integrity and scope verification of the EID-only ledger."""
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit,parse_qs
import csv, hashlib, io, json, re, subprocess, sys, unicodedata
from pypdf import PdfReader
from bs4 import BeautifulSoup

D=Path(__file__).resolve().parent;ROOT=D.parents[1];P='SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018'
BASE='5f208c4e0b0378fa6bf72f52b783c8dab241803b'
FIELDS={'LEGAL_IDENTITY','TARGET_INDEX','TARGET_ETF_RELATION','SHARE_CLASS','CURRENCY','MANAGER_IDENTITY','DIRECT_SALES_ELIGIBILITY','PURCHASE_STATUS','PURCHASE_LIMIT'}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(n):return json.loads((D/n).read_text('utf-8-sig'))
def table(n):return list(csv.DictReader((D/n).open(encoding='utf-8-sig')))
def git(*a):return subprocess.check_output(['git',*a],cwd=ROOT).decode('utf-8').strip()
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def provs(x):
    if isinstance(x,dict):
        if x.get('raw_path') and x.get('body_sha256'):yield x
        for y in x.values():yield from provs(y)
    elif isinstance(x,list):
        for y in x:yield from provs(y)

def verify():
    checks={};summary=read(P+'.json');coverage=table(P+'-field-coverage.csv');regs=table(P+'-field-registry.csv');gaps=table(P+'-gaps.csv');ids=table(P+'-identity-map.csv')
    subprocess.run([sys.executable,'-X','utf8',str(D/(P+'-regression-checks.py'))],check=True)
    checks['exact_share_class_and_currency_semantic_regressions']=True
    frozen=table('FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv');codes={r['share_code'] for r in frozen}
    assert len(codes)==79 and len(ids)==79
    assert len(coverage)==711 and {(r['share_code'],r['field_group']) for r in coverage}=={(c,f) for c in codes for f in FIELDS}
    formal={(r['share_code'],r['field_group']) for r in coverage if r['status']=='FORMAL_V1'}
    assert len(regs)==len(formal) and {(r['share_code'],r['field_group']) for r in regs}==formal
    assert {(r['share_code'],r['field_group']) for r in gaps}=={(r['share_code'],r['field_group']) for r in coverage if r['status']=='EID_ONLY_MISSING'}
    assert len(regs)+len(gaps)==711
    checks['cartesian_79_times_9_exact_partition']=True
    for f in FIELDS:assert summary['FIELD_GROUP_COVERAGE'][f]==str(sum(r['field_group']==f for r in regs))+'/79'
    mapped={r['share_code']:r for r in ids if r['mapping_status']=='EXACT'}
    assert all(r['share_code'] in mapped for r in regs)
    assert all(r['share_code'] in codes for r in ids)
    for r in ids:
        q=parse_qs(urlsplit(r['canonical_eid_detail_url']).query)
        assert set(q)=={'fundId'} and q['fundId']==[r['eid_fund_id']]
        if r['mapping_status']=='EXACT':
            p=json.loads(r['mapping_provenance']);assert p['share_code']==r['share_code'] and str(p['eid_fund_id'])==r['eid_fund_id']
    checks['fundId_plus_exact_code_mapping_no_rnd_key']=True
    bodies={};pdfs={};pages={};html_text={};quote_count=0;html_quote_count=0;seen_prov=set()
    for row in regs:
        assert row['source_id']==row['source_platform']=='CSRC_EID' and row['formal_status']=='FORMAL_V1'
        assert urlsplit(row['canonical_url']).hostname=='eid.csrc.gov.cn' and 'rnd' not in parse_qs(urlsplit(row['canonical_url']).query)
        assert row['disclosure_issuer']
        for p in provs(json.loads(row['provenance'])):
            key=(p['raw_path'],p['body_sha256'],str(p.get('physical_pdf_page')),p.get('quote',''))
            if key in seen_prov:continue
            seen_prov.add(key)
            assert urlsplit(p.get('source_url',p.get('canonical_url',''))).hostname=='eid.csrc.gov.cn'
            fp=ROOT/p['raw_path'];h=p['body_sha256']
            if h not in bodies:
                b=fp.read_bytes();assert sha(b)==h; bodies[h]=b
            b=bodies[h]
            quote=p.get('quote')
            if quote and p.get('quote_verified_against_raw_pdf'):
                if h not in pdfs:pdfs[h]=PdfReader(io.BytesIO(b))
                pn=int(p['physical_pdf_page']);k=(h,pn)
                if k not in pages:pages[k]=norm(pdfs[h].pages[pn-1].extract_text() or '')
                assert norm(quote) in pages[k],('PDF_QUOTE_NOT_FOUND',row['share_code'],row['field_group'],p.get('locator'),h)
                quote_count+=1
            elif quote and (b.lstrip().startswith((b'<',b'<!'))):
                if h not in html_text:html_text[h]=norm(BeautifulSoup(b,'html.parser').get_text(' ',strip=True))
                assert norm(quote) in html_text[h],('HTML_QUOTE_NOT_FOUND',row['share_code'],row['field_group'],p.get('locator'),h)
                html_quote_count+=1
    checks['formal_cells_eid_only_raw_hashes_and_quotes']=dict(unique_bodies=len(bodies),physical_pages=len(pages),verified_pdf_quotes=quote_count,verified_html_quotes=html_quote_count)
    receipts=[json.loads(x) for x in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines() if x]
    net=[r for r in receipts if r['network_request']]
    from datetime import datetime
    starts=[datetime.fromisoformat(r['started_at']).timestamp() for r in net]
    assert all(b-a>=5.1 for a,b in zip(starts,starts[1:]))
    assert len({r['canonical_url'] for r in net})==len(net)
    for r in receipts:
        assert urlsplit(r['url']).hostname=='eid.csrc.gov.cn'
        if r.get('raw_path'):assert sha((ROOT/r['raw_path']).read_bytes())==r['body_sha256']
    checks['serial_throttle_dedup_manifest_raw_integrity']=True
    downgrades=table('SOURCE02-MANAGER-SOURCE-DOWNGRADE-20261018.csv')
    assert all(r['current_role'] in ('HISTORICAL_EVIDENCE_ONLY','CORROBORATION_ONLY','MANUAL_REFERENCE') and r['eid_only_coverage_contribution']=='0' and r['production_dependency']=='NO' for r in downgrades)
    checks['manager_downgrade_excluded_from_coverage']=len(downgrades)
    # All tracked historical work-unit artifacts, including old registry and receipts, stay byte-identical in Git.
    oldpaths=git('ls-tree','-r','--name-only',BASE,'--','docs/work-units').splitlines()
    all_changed=set(git('diff','--name-only',BASE,'--','docs/work-units').splitlines())
    changed=sorted((set(oldpaths)&all_changed)-{'docs/work-units/.gitattributes'})
    assert not changed,changed
    for path in ('backend','frontend','ops','.gpt-codex'):
        assert not git('diff','--name-only',BASE,'--',path)
    for path in ('docs/implementation/DEPENDENCY_GRAPH.md','docs/implementation/REQUIREMENT_MAPPING.md'):
        assert git('hash-object','--path='+path,path)==git('rev-parse',BASE+':'+path)
    checks['historical_artifacts_runtime_state_dag_mapping_unchanged']=len(oldpaths)
    assert summary['EID']['EID_FORMAL_FIELD_CELLS']==len(regs) and summary['EID']['EID_MISSING_FIELD_CELLS']==len(gaps)
    assert summary['BUSINESS_FACTS_CHANGED']=='NO' and summary['WU014_RUNTIME_IMPLEMENTED']=='NO' and summary['WU016_STARTED']==summary['WU020_STARTED']=='NO'
    assert summary['CURRENT_SOURCE_USE_ADMITTED_FOR_V1']==('PASS' if len(regs)==711 and summary['INDEPENDENT_ACCURACY_REVIEW']=='PASS' else 'NOT_PASS')
    checks['summary_gate_and_stop_scope']=True
    subprocess.run(['git','diff','--check'],cwd=ROOT,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    report=dict(result='PASS',checks=checks,source_sha=BASE,total_cells=711,formal_cells=len(regs),missing_cells=len(gaps),independent_accuracy_review=summary['INDEPENDENT_ACCURACY_REVIEW'])
    (D/(P+'-verification.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8',newline='\n')
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':verify()
