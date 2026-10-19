"""Seal research inputs separately from post-review presentation metadata."""
from pathlib import Path
import hashlib,json,sys

D=Path(__file__).resolve().parent;ROOT=D.parents[1];P='SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018';E=D/'evidence'/P
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n','utf-8',newline='\n')
def seal():
    mutable={P+'.json',P+'.md',P+'-verification.json',P+'-review-inputs.json',P+'-sha256.json',P+'-independent-review.json',P+'-independent-review.md'}
    artifacts=set(D.glob(P+'*'))|set(E.rglob('*'))|{D/'SOURCE02-MANAGER-SOURCE-DOWNGRADE-20261018.csv'}
    # Exploratory local text caches are not parser inputs; raw bodies are authoritative.
    artifacts={p for p in artifacts if p.is_file() and not p.is_relative_to(E/'texts')}
    receipts=[json.loads(s) for s in (D/(P+'-request-manifest.jsonl')).read_text('utf-8').splitlines() if s]
    raw_paths={ROOT/r['raw_path'] for r in receipts if r.get('raw_path')}
    source_inputs=(artifacts|raw_paths|{D/'.gitattributes'})-{p for p in artifacts if p.name in mutable or p.name.startswith(P+'-independent-review')}
    rows=[dict(path=p.relative_to(ROOT).as_posix(),sha256=sha(p.read_bytes()),bytes=p.stat().st_size) for p in sorted(source_inputs)]
    manifest=dict(schema_version=1,scope='WU014_SOURCE02_EID_ONLY_FIELD_CAPABILITY_NOT_RUNTIME',source_sha='5f208c4e0b0378fa6bf72f52b783c8dab241803b',request_manifest_sha256=sha((D/(P+'-request-manifest.jsonl')).read_bytes()),input_artifacts=rows,
        mutable_review_presentation_only=sorted(mutable)+[P+'-independent-review*'],note='Fresh review binds these exact bytes and its immutable source Work commit; post-review summary may only reflect the review verdict without changing coverage inputs. All immutable review-round receipts remain in the overall SHA256 index, separately from the reviewed source inputs.')
    mp=D/(P+'-review-inputs.json')
    if '--verify-inputs' in sys.argv:
        old=json.loads(mp.read_text('utf-8'));assert old==manifest,'SEALED_SOURCE_INPUT_BYTES_CHANGED';print(json.dumps({'result':'PASS','sealed_inputs':len(rows),'review_inputs_sha256':sha(mp.read_bytes())}));return
    save(mp,manifest);artifacts.add(mp)
    sp=D/(P+'.json');summary=json.loads(sp.read_text('utf-8'));summary['ARTIFACTS']=sorted(p.relative_to(ROOT).as_posix() for p in artifacts if p.name!=P+'-sha256.json');summary['SHA256']=P+'-sha256.json';summary['REVIEW_INPUT_MANIFEST_SHA256']=sha(mp.read_bytes());save(sp,summary)
    artifacts.add(sp)
    index=dict(schema_version=1,algorithm='SHA256',artifacts=[dict(path=p.relative_to(ROOT).as_posix(),sha256=sha(p.read_bytes()),bytes=p.stat().st_size) for p in sorted(artifacts) if p.name!=P+'-sha256.json'],
        self_hash='Returned independently in final report; no recursive self reference',reused_raw_evidence=[dict(path=p.relative_to(ROOT).as_posix(),sha256=sha(p.read_bytes())) for p in sorted(raw_paths) if p not in artifacts])
    hp=D/(P+'-sha256.json');save(hp,index)
    print(json.dumps({'sealed_inputs':len(rows),'review_inputs_sha256':sha(mp.read_bytes()),'sha256_index':hp.name,'sha256_index_sha256':sha(hp.read_bytes())}))
if __name__=='__main__':seal()
