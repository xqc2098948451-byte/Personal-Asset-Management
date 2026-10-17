"""Offline final byte/set/lineage gates; never downloads or changes evidence."""
from pathlib import Path
from collections import Counter
import csv,hashlib,io,json,subprocess

D=Path(__file__).resolve().parent;R=D.parents[1]
P='FUND-MANAGER-SITE-CLOSURE-20261017';U='FUND-FINAL-UNIVERSE-20260630'
EID='28e6e40d740eb5aade77d880af5e51a7ab3533b4'
def read(p):return json.loads(p.read_text('utf-8-sig'))
def csvrows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def git(*a):return subprocess.check_output(['git',*a],cwd=R)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def codes(rows):return {r['primary_code'] for r in rows}

def main():
    summary=read(D/(P+'.json'));review=read(D/(P+'-accuracy-review.json'))
    assert summary['result']=='FUND_MANAGER_SITE_FINAL_CLOSURE_COMPLETE'
    assert summary['independent_accuracy_review']==review['result']=='PASS'
    bindings={n:sha(D/n) for n in summary['reviewed_artifact_sha256']}
    assert review['reviewed_artifact_sha256']==summary['reviewed_artifact_sha256']==bindings
    inp=list(csv.DictReader(io.StringIO(git('show',EID+':docs/work-units/FUND-EID-FINAL-PASS-20261016-manager-site-required.csv').decode('utf-8-sig'))))
    fixed=list(csv.DictReader(io.StringIO(git('show',EID+':docs/work-units/FUND-TARGET-CLOSURE-20261016-fixed-coverage.csv').decode('utf-8-sig'))))
    rows=csvrows(D/(P+'-results.csv'));full=csvrows(D/(U+'.csv'))
    assert len(rows)==len(codes(rows))==283 and codes(rows)==codes(inp)
    assert dict(Counter(r['decision_reason'] for r in inp))==summary['input_reason_counts']
    assert len(full)==len(codes(full))==14170 and codes(full)==codes(fixed)
    assert all(len(r['primary_code'])==6 and r['primary_code'].isdigit() for r in rows+full)
    assert all(r['final_status'] in ('TARGET_SP500_OTC','TARGET_NASDAQ100_OTC','TARGET_INDEX_BUT_NOT_OTC','NON_TARGET_PROVEN','OFFICIAL_PUBLIC_DATA_UNRESOLVED') for r in rows)
    partitions=[]
    for label,predicate in [('targets',lambda r:r['final_status'].startswith('TARGET_')),('non-targets',lambda r:r['final_status']=='NON_TARGET_PROVEN'),('unresolved',lambda r:r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED')]:
        part=csvrows(D/(P+'-'+label+'.csv'));assert codes(part)==codes([r for r in rows if predicate(r)])
        partitions.extend(part)
    assert len(partitions)==len(codes(partitions))==283
    unresolved=[r for r in rows if r['final_status']=='OFFICIAL_PUBLIC_DATA_UNRESOLVED']
    bounds=read(D/(P+'-bounded-review.json'))
    assert codes(bounds)==codes(unresolved)=={'027125','027506','023234','159193','000824'}
    assert all(r['reasonable_paths_reviewed'] and not r['unattempted_observed_necessary_url'] for r in bounds)
    closed=[r for r in rows if r['final_status']!='OFFICIAL_PUBLIC_DATA_UNRESOLVED']
    for key in ('final_legal_name','fund_manager_name','resolved_index_identity','source_url','sha256','retrieved_at','page_or_anchor'):
        assert all(r[key] for r in closed),key
    assert len(closed)==278 and all(r['manager_site_identity_found']=='true' for r in closed)
    targets={k:sum(r['is_sp500' if k=='SP500' else 'is_nasdaq100']=='true' for r in full) for k in ('SP500','NASDAQ100')}
    otc={k:sum(r['is_otc_target']=='true' and r['is_sp500' if k=='SP500' else 'is_nasdaq100']=='true' for r in full) for k in targets}
    assert targets=={'SP500':10,'NASDAQ100':29} and otc=={'SP500':6,'NASDAQ100':17}
    assert not any(r['is_sp500']=='true' and r['is_nasdaq100']=='true' for r in full)
    assert Counter(r['final_business_status'] for r in full)==Counter({'NON_TARGET_PROVEN':14126,'OFFICIAL_PUBLIC_DATA_UNRESOLVED':5,'TARGET_NASDAQ100_OTC':17,'TARGET_SP500_OTC':6,'TARGET_INDEX_BUT_NOT_OTC':16})
    managers=csvrows(D/(P+'-manager-summary.csv'))
    assert len(managers)==71 and sum(int(m['fund_count']) for m in managers)==283
    assert sum(int(m['resolved_count']) for m in managers)==278 and sum(int(m['unresolved_count']) for m in managers)==5
    evidence=csvrows(D/(P+'-evidence.csv'));manifest=[json.loads(s) for s in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').split('\n') if s.strip()]
    raw={}
    for e in evidence+manifest:
        if not e.get('raw_path') or not e.get('sha256'):continue
        path=Path(e['raw_path']);assert path.exists(),str(path)
        if path not in raw:raw[path]=sha(path)
        assert raw[path]==e['sha256'],str(path)
    assert summary['requests']['TOTAL']==len(manifest)
    assert summary['requests']['TOTAL']==sum(summary['requests'][k] for k in ('SUCCESS','FAILURES','REDIRECTS'))
    # Staged/committed changes relative to the immutable input may only add this
    # research prefix and the requested universe outputs. Historical/production
    # edits would fail even if working-tree status later appeared clean.
    changes=git('diff','--name-status',EID).decode('utf-8').strip().split('\n')
    for line in changes:
        if not line:continue
        status,rel=line.split('\t',1)
        assert status=='A' and rel.startswith('docs/work-units/') and (Path(rel).name.startswith(P) or Path(rel).name.startswith(U+'.')),(status,rel)
    # Core bytes must be the bytes Git will commit, not line-ending-transformed
    # versions whose independent review hashes describe a different artifact.
    for name,h in bindings.items():
        blob=git('show',':docs/work-units/'+name)
        assert hashlib.sha256(blob).hexdigest()==h,('STAGED_BYTES_DIFFER',name)
    report=dict(result='PASS',reviewed_core_artifacts=len(bindings),manager_rows=283,manager_unique=283,full_rows=14170,full_unique=14170,duplicates=0,missing=0,extra=0,new_non_target=278,bounded_unresolved_codes=sorted(codes(unresolved)),all_channel_index_targets=targets,otc_targets=otc,raw_files_rehashed=len(raw),evidence_references=len(evidence),manifest_events=len(manifest),historical_and_production_changes=0,core_git_blob_bytes_match_review=True,input_reason_counts=dict(Counter(r['decision_reason'] for r in inp)),known39_false_non_target=summary['known39_false_non_target'],known159_false_target=summary['known159_false_target'])
    (D/(P+'-final-validation.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
