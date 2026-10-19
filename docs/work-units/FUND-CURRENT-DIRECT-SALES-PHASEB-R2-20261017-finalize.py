"""Finalize review metadata and hash all deliverables, without changing business rows."""
import copy,hashlib,importlib.util,json,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent;P='FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(name):return json.loads((D/name).read_text('utf-8-sig'))
def main():
    review=read(P+'-accuracy-review.json');assert review['status']=='PASS',review['status']
    before=read(P+'.json');frozen=read(P+'-review-input-sha256.json')
    for name,h in frozen.items():assert sha(D/name)==h,(name,'changed after reviewer freeze')
    protected=[P+'-'+s+'.csv' for s in ['results','available','temporary-exclusion','ineligible','unresolved','limit-scope','evidence','manager-summary','targeted-audit']]+['FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv','FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv']
    business_hashes={f:sha(D/f) for f in protected};reviewed_json_sha=sha(D/(P+'.json'))
    subprocess.run([sys.executable,str(D/(P+'-build.py'))],check=True,stdout=subprocess.DEVNULL)
    assert all(sha(D/f)==h for f,h in business_hashes.items())
    after=read(P+'.json');assert before['results']==after['results']
    old_summary=copy.deepcopy(before['summary']);new_summary=copy.deepcopy(after['summary'])
    old_summary.pop('INDEPENDENT_ACCURACY_REVIEW');new_summary.pop('INDEPENDENT_ACCURACY_REVIEW');assert old_summary==new_summary
    artifacts=[P+'-'+s for s in ['results.csv','available.csv','temporary-exclusion.csv','ineligible.csv','unresolved.csv','limit-scope.csv','evidence.csv','manager-summary.csv','request-manifest.jsonl']]+[P+'.json',P+'.md','FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv','FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv',P+'-accuracy-review.json',P+'-accuracy-review.md',P+'-sha256.json']
    after['summary']['ARTIFACTS']=artifacts;after['summary']['SHA256_MANIFEST']=P+'-sha256.json'
    (D/(P+'.json')).write_text(json.dumps(after,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\r\n')
    plan=D/(P+'-plan.md');plan.write_text(plan.read_text('utf-8').replace('- [ ]','- [x]')+'\nFinal execution: all five plan stages completed. R2 offline checks and all original Phase B assertions passed; original path allowlist extended only in the separate regression wrapper. Fresh review PASS; business universe remains PARTIAL with29 unresolved. Keep local branch, no push/merge, as explicitly requested.\n',encoding='utf-8')
    delta=dict(reviewed_json_sha256=reviewed_json_sha,final_json_sha256=sha(D/(P+'.json')),business_csv_hashes_unchanged=business_hashes,results_canonical_sha256=hashlib.sha256(json.dumps(after['results'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),allowed_post_review_changes=['summary independent review status PENDING to PASS','artifact/hash manifest pointers','plan completion checkboxes and validation record','additional regression/discovery/finalization metadata only'],business_rows_changed=False)
    (D/(P+'-review-completion-delta.json')).write_text(json.dumps(delta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (D/(P+'.md')).open('a',encoding='utf-8') as out:
        out.write('\nIndependent fresh accuracy review: PASS. See accuracy-review.md/json and review-completion-delta.json. All reviewed business CSV bytes remain unchanged after review.\n\nArtifacts:\n'+''.join('- '+a+'\n' for a in artifacts))
    subprocess.run([sys.executable,str(D/(P+'-verify.py'))],check=True,stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable,str(D/(P+'-legacy-regression.py'))],check=True,stdout=subprocess.DEVNULL)
    files=[p for p in D.glob(P+'*') if p.is_file() and p.name!=P+'-sha256.json']+[D/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv',D/'FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv']+list((D/'evidence'/P).glob('*'))
    hashes={p.relative_to(D).as_posix():sha(p) for p in sorted(files) if p.is_file()}
    (D/(P+'-sha256.json')).write_text(json.dumps(dict(algorithm='SHA-256',scope='All R2 deliverables and raw evidence; this manifest excluded to avoid self-reference',files=hashes),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    assert all(sha(D/f)==h for f,h in hashes.items())
    print(json.dumps(dict(artifact_count=len(hashes),sha256_manifest=sha(D/(P+'-sha256.json')),results_sha256=sha(D/(P+'-results.csv')),eligible_sha256=sha(D/'FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv'),nav_sha256=sha(D/'FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv'),independent_review=review['status']),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
