"""Fresh reviewer: independently rehash and extract original bytes; no writes to candidate."""
from pathlib import Path
import csv,json,hashlib,subprocess,re,io,collections,zipfile,importlib.util
from urllib.parse import urlsplit
from lxml import html,etree
from pypdf import PdfReader
D=Path(__file__).resolve().parent
R=D.parents[1]
P='FUND-MANAGER-SITE-CLOSURE-20261017'
EID='28e6e40d740eb5aade77d880af5e51a7ab3533b4'
def js(p):return json.loads(Path(p).read_text('utf-8-sig'))
def csvr(p):return list(csv.DictReader(Path(p).open(encoding='utf-8-sig',newline='')))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(s):return re.sub(r'\s+','',str(s).replace('\\n','\n').replace('\\t','\t')).replace('\u3000','')
def flatten(x):
    if isinstance(x,dict):return '\n'.join(flatten(v) for v in x.values())
    if isinstance(x,list):return '\n'.join(flatten(v) for v in x)
    return str(x)
def extract(p):
    raw=Path(p).read_bytes()
    if raw[:4]==b'%PDF':
        pdf=PdfReader(io.BytesIO(raw),strict=False)
        pages=[q.extract_text() or '' for q in pdf.pages]
        return dict(format='PDF',pages=pages,text='\n'.join(pages))
    if raw[:2]==b'PK':
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            tree=etree.fromstring(z.read('word/document.xml'))
            text='\n'.join(''.join(p.itertext()) for p in tree.xpath('//*[local-name()="p"]'))
        return dict(format='DOCX',text=text)
    text=None
    for enc in ('utf-8-sig','gb18030','utf-16'):
        try:text=raw.decode(enc);break
        except UnicodeError:pass
    text=text or raw.decode('utf-8',errors='replace')
    if '<html' in text.lower() or '<table' in text.lower():
        tree=html.fromstring(text)
        for s in tree.xpath('//script|//style'):s.drop_tree()
        return dict(format='HTML',text=tree.text_content(),html=text)
    try:plain=flatten(json.loads(text))
    except Exception:plain=text
    return dict(format='TEXT',text=plain)
def main():
    summary=js(D/(P+'.json'))
    bindings={name:sha(D/name) for name in summary['reviewed_artifact_sha256']}
    assert bindings==summary['reviewed_artifact_sha256']
    inputs=csvr(D/'FUND-EID-FINAL-PASS-20261016-manager-site-required.csv')
    rows=csvr(D/(P+'-results.csv'));ev=csvr(D/(P+'-evidence.csv'));full=csvr(D/'FUND-FINAL-UNIVERSE-20260630.csv')
    blob=subprocess.check_output(['git','show',EID+':docs/work-units/FUND-EID-FINAL-PASS-20261016-manager-site-required.csv'],cwd=R)
    frozen=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))
    assert inputs==frozen
    assert {x['primary_code'] for x in rows}=={x['primary_code'] for x in frozen}
    assert len(rows)==len({x['primary_code'] for x in rows})==283
    fixed=subprocess.check_output(['git','show',EID+':docs/work-units/FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv'],cwd=R)
    fixed=list(csv.DictReader(io.StringIO(fixed.decode('utf-8-sig'))))
    assert len(full)==len({x['primary_code'] for x in full})==14170
    assert {x['primary_code'] for x in full}=={x['primary_code'] for x in fixed}
    manifest=[json.loads(s) for s in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').split('\n') if s.strip()]
    evidence_hashes={x['sha256']:x['raw_path'] for x in ev}
    allhash={x['raw_path']:x['sha256'] for x in ev}
    allhash.update({x['raw_path']:x['sha256'] for x in manifest if x.get('raw_path') and x.get('sha256')})
    errors=[]
    for p,h in allhash.items():
        if sha(p)!=h:errors.append(['raw_hash',p,h])
    cache={};ex_errors=[]
    for h,p in evidence_hashes.items():
        try:cache[h]=extract(p)
        except Exception as exc:ex_errors.append([h,p,repr(exc)])
    misses=[];page_misses=[];stats=collections.Counter()
    for x in ev:
        doc=cache.get(x['sha256'])
        if not doc:continue
        stats[doc['format']]+=1
        q=norm(x['quote']);text=norm(doc['text'])
        found=q in text
        if not found:misses.append(dict(code=x['primary_code'],id=x['evidence_id'],sha256=x['sha256'],format=doc['format'],locator=x['page_or_anchor'],quote=x['quote'],url=x['source_url']))
        if doc['format']=='PDF':
            loc=x['page_or_anchor']
            match=re.search(r'(?:physical\s*pages?|物理页?|[Pp](?:ages?)?\.?)\s*(\d+)(?:\s*[–—\-至~]\s*(\d+))?',loc)
            if match:
                a,b=int(match.group(1)),int(match.group(2) or match.group(1))
                if a<1 or b>len(doc['pages']) or q not in norm('\n'.join(doc['pages'][a-1:b])):
                    page_misses.append(dict(id=x['evidence_id'],code=x['primary_code'],locator=loc,quote=x['quote'],sha256=x['sha256']))
                else:stats['pdf_physical_locators_verified']+=1
    nav={x['code']:x for x in js(D/(P+'-navigation-input.json'))['funds']}
    mhash=collections.defaultdict(list)
    for m in manifest:
        if m.get('sha256'):mhash[m['sha256']].append(m)
    domains=[]
    for e in ev:
        host=urlsplit(e['source_url']).hostname
        if host=='eid.csrc.gov.cn':continue
        root=nav[e['primary_code']]['domains'][0].removeprefix('www.')
        if host!=root and not host.endswith('.'+root):
            candidates=mhash[e['sha256']]
            domains.append(dict(code=e['primary_code'],url=e['source_url'],mapping_root=root,manifest=candidates))
    controlspec=importlib.util.spec_from_file_location('review_frozen_eid',D/'FUND-EID-FINAL-PASS-20261016-eid-final-pass.py')
    module=importlib.util.module_from_spec(controlspec);controlspec.loader.exec_module(module)
    ds=module.Dataset();control_rows,control_ev,controlstats=module.controls(ds)
    audit=dict(reviewed_artifact_sha256=bindings,raw_files_hashed=len(allhash),raw_hash_errors=errors,extraction_unique_files=len(cache),extraction_errors=ex_errors,quote_stats=dict(stats),quote_misses=misses,pdf_page_misses=page_misses,external_cdn_evidence=domains,controls=controlstats,control_rows=control_rows,counts=dict(collections.Counter(x['final_status'] for x in rows)),full_counts=dict(collections.Counter(x['final_business_status'] for x in full)))
    out=D/(P+'-independent-final-audit-data.json')
    out.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:v for k,v in audit.items() if k not in ('control_rows','external_cdn_evidence','quote_misses','pdf_page_misses','reviewed_artifact_sha256')},ensure_ascii=False))
    print('quote_misses',len(misses),'page_misses',len(page_misses),'external_domains',len(domains))
if __name__=='__main__':main()
