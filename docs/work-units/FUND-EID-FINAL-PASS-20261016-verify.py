"""Read-only verification of final research artifacts; no network calls."""
from pathlib import Path
from urllib.parse import urlsplit
import argparse,collections,csv,hashlib,importlib.util,json
WORK=Path(r'D:\Asset Manage\PAM-fund-eid-final-pass-20261016');DOCS=WORK/'docs/work-units';P='FUND-EID-FINAL-PASS-20261016'
s=importlib.util.spec_from_file_location('eid_final',DOCS/(P+'-eid-final-pass.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def read_csv(suffix):return list(csv.DictReader((DOCS/(P+suffix+'.csv')).open(encoding='utf-8-sig',newline='')))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def verify(review=False):
    checks=[]
    def check(name,ok):assert ok,name;checks.append(name)
    d=m.Dataset();wanted=[d.decision(r['primary_code']) for r in d.rows];actual=read_csv('-results')
    check('INPUT_1715_EXACT_ORDER',[r['primary_code'] for r in actual]==[r['primary_code'] for r in d.rows])
    check('UNIQUE_TEXT_IDENTIFIERS',len({r['primary_code'] for r in actual})==1715 and all(len(r['primary_code'])==6 and r['primary_code'].isascii() and r['primary_code'].isdigit() for r in actual))
    def cell(v):return m.packed(v) if isinstance(v,(list,dict)) else 'TRUE' if v is True else 'FALSE' if v is False else '' if v is None else str(v)
    check('ALL_DECISIONS_REPLAY_EXACT',all(row=={k:cell(value[k]) for k in row} for row,value in zip(actual,wanted)))
    counts=collections.Counter(r['final_eid_status'] for r in actual);check('SEVEN_STATE_CONSERVATION',sum(counts.values())==1715 and set(counts)<=set(m.STATES))
    for suffix,states in (('targets',(m.SP,m.ND)),('non-targets',(m.NON,)),('insufficient',(m.INSUFF,)),('no-information',(m.NOINFO,)),('target-index-channel-unresolved',(m.CHANNEL,)),('technical-failures',(m.TECH,)),('manager-site-required',m.UNRESOLVED)):
        check('EXACT_SUBSET_'+suffix,read_csv('-'+suffix)==[r for r in actual if r['final_eid_status'] in states])
    summary=json.loads((DOCS/(P+'.json')).read_text('utf-8'))
    check('SUMMARY_COUNTS',summary['result_counts']=={s:counts[s] for s in m.STATES})
    _,ends,request_stats=m.request_audit();check('ACTUAL_REQUEST_STATISTICS',summary['requests']==request_stats)
    check('FRESH_EXACT_QUERY_EVERY_INPUT',all((c,'fund') in d.queries for c in d.bycode))
    check('FRESH_KNOWN39_QUERY',all((c,'fund') in d.queries for c in d.known39))
    check('POSITIVE_NON_TARGET_EVIDENCE',all(r['positive_proof'] and r['evidence_hash'] and r['evidence_type'] for r in wanted if r['final_eid_status']==m.NON))
    evidences=read_csv('-evidence');paths={}
    for row in evidences:
        check_domain=urlsplit(row['source_url']).hostname=='eid.csrc.gov.cn'
        assert check_domain,('NON_EID_SOURCE',row['source_url'])
        path=Path(row['raw_path'])
        if str(path) not in paths:paths[str(path)]=sha(path)
        assert paths[str(path)]==row['sha256'],('EVIDENCE_HASH_MISMATCH',str(path))
    check('ALL_RAW_EVIDENCE_HASHES_AND_DOMAIN',bool(evidences))
    controls=read_csv('-controls');known=[r for r in controls if r['control']=='KNOWN39'];negative=[r for r in controls if r['control']=='KNOWN159']
    check('CONTROL_SETS',len(known)==39 and len(negative)==159 and len({r['primary_code'] for r in controls})==198 and not set(d.bycode)&{r['primary_code'] for r in controls})
    check('KNOWN39_FALSE_NON_TARGET_ZERO',all(r['false_non_target']=='FALSE' for r in known))
    check('KNOWN159_FALSE_TARGET_ZERO',all(r['false_target']=='FALSE' for r in negative))
    manifest=DOCS/(P+'.sha256');bindings=[]
    for line in manifest.read_text('utf-8').splitlines():
        expected,path=line.split('  ',1);check_hash=sha(WORK/path);assert check_hash==expected,('ARTIFACT_HASH_MISMATCH',path);bindings.append(path)
    check('ARTIFACT_MANIFEST_NO_MISSING_OR_EXTRA',set(bindings)=={p.relative_to(WORK).as_posix() for p in DOCS.glob(P+'*') if p.is_file() and p.suffix!='.sha256'})
    if review:
        receipt=json.loads((DOCS/(P+'-accuracy-review.json')).read_text('utf-8'))
        check('FRESH_REVIEW_PASS',receipt['status']=='PASS' and len(receipt['checks'])>=15 and summary['independent_accuracy_review']=='PASS')
        for b in receipt['stable_artifact_bindings']:assert sha(WORK/b['path'])==b['sha256']
        check('REVIEW_STABLE_BYTES_UNCHANGED',True)
    result=dict(status='PASS',check_count=len(checks),checks=checks,rows=len(actual),status_counts=dict(counts),raw_files_verified=len(paths),requests=request_stats,review_required=review)
    print(json.dumps(result,ensure_ascii=False));return result
if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--review',action='store_true');a=cli.parse_args();verify(a.review)
