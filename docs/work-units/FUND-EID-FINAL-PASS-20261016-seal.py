"""Seal only this research work-unit's scripts, bindings and checksums."""
from pathlib import Path
import argparse,hashlib,json,subprocess
ROOT=Path(__file__).parent
WORK=Path(r'D:\Asset Manage\PAM-fund-eid-final-pass-20261016')
DOCS=WORK/'docs/work-units';P='FUND-EID-FINAL-PASS-20261016'
PARENT='d03bedef805655e271788a38545c2941b22cac3f'
def sha(b):return hashlib.sha256(b).hexdigest()
def seal(review=False):
    for source,suffix in [('collect.py','-collector.py'),('followup.py','-followup.py'),('verify.py','-verify.py'),('seal.py','-seal.py')]:
        (DOCS/(P+suffix)).write_bytes((ROOT/source).read_bytes())
    sources=[]
    for name in ['FUND-FINAL-IDENTIFICATION-INPUT-20261016.csv','FUND-EID-METADATA-20261016-normalized-metadata.csv','FUND-EID-METADATA-20261016-raw-manifest.jsonl','FUND-CANDIDATE264-20261016-cases.json','FUND-TARGET-CLOSURE-20261016-relation-graph.json','FUND-TARGET-CLOSURE-20261016-legal-classifications.json','FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016-classifier.py']:
        path='docs/work-units/'+name;b=subprocess.check_output(['git','show',PARENT+':'+path],cwd=WORK)
        sources.append(dict(source_sha=PARENT,path=path,sha256=sha(b),bytes=len(b)))
    external=[]
    paths=[ROOT/'network-authorization.json',ROOT/'collect.py',ROOT/'followup.py',ROOT/'seal.py',ROOT/'verify.py']+sorted((ROOT/'collector-versions').glob('*.py'))+sorted((ROOT/'worker-versions').glob('*.py'))
    for name in ['additional-metadata.jsonl','recursive-results.jsonl']:
        if (ROOT/name).exists():paths.append(ROOT/name)
    for path in paths:
        b=path.read_bytes();external.append(dict(path=str(path),sha256=sha(b),bytes=len(b)))
    bindings=dict(schema_version='EID_FINAL_PASS_SOURCE_BINDINGS_V1',git_inputs=sources,external_research_bindings=external,
        raw_body_bindings='Per exact-code response in evidence.csv and request-manifest.jsonl; original absolute raw paths retained locally',
        source_only_domain='eid.csrc.gov.cn',historical_evidence_rewritten=False)
    (DOCS/(P+'-source-bindings.json')).write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if review:
        path=DOCS/(P+'-accuracy-review.json');receipt=json.loads(path.read_text('utf-8'))
        assert receipt['status']=='PASS' and len(receipt['checks'])>=15
        for binding in receipt['stable_artifact_bindings']:
            assert sha((WORK/binding['path']).read_bytes())==binding['sha256']
        summary_path=DOCS/(P+'.json');summary=json.loads(summary_path.read_text('utf-8'))
        if summary['eid_pass_completion_eligible']:summary['result']='FUND_EID_FINAL_PASS_COMPLETE'
        summary['independent_accuracy_review']='PASS';summary['independent_review_binding']={'path':str(path),'sha256':sha(path.read_bytes()),'reviewed_candidate_commit':receipt['reviewed_candidate_commit']}
        summary_path.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        report_path=DOCS/(P+'.md');text=report_path.read_text('utf-8')
        text=text.replace('独立accuracy review待对精确候选完成。',f"独立accuracy review = PASS；{len(receipt['checks'])}项检查。")
        if summary['eid_pass_completion_eligible']:text=text.replace('RESULT = FUND_EID_FINAL_PASS_CANDIDATE_REVIEW_REQUIRED','RESULT = FUND_EID_FINAL_PASS_COMPLETE')
        report_path.write_text(text,encoding='utf-8')
    files=sorted(p for p in DOCS.glob(P+'*') if p.is_file() and p.suffix!='.sha256')
    manifest=''.join(sha(p.read_bytes())+'  '+p.relative_to(WORK).as_posix()+'\n' for p in files)
    path=DOCS/(P+'.sha256');path.write_text(manifest,encoding='utf-8')
    print(json.dumps(dict(artifacts=len(files)+1,manifest_sha256=sha(path.read_bytes()),manifest_path=str(path),review_sealed=review)))
if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--review',action='store_true');args=cli.parse_args();seal(args.review)
