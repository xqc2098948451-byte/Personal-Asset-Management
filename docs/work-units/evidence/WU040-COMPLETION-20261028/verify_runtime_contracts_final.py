"""Validate every keyword used by the two local, closed operator schemas."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,subprocess

REPO=Path('D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028')
EV=Path('D:/Asset Manage/wu040-completion-20261028')

def validate(value,s,path='$'):
    known={'$schema','$id','type','additionalProperties','required','properties','items','minItems','minProperties','minLength','pattern','format','const','enum','minimum','maximum'}
    assert set(s)<=known,(path,'unsupported keyword',set(s)-known)
    if 'const' in s:assert value==s['const'] and (not isinstance(value,bool) or isinstance(s['const'],bool)),path
    if 'enum' in s:assert value in s['enum'],path
    if 'type' in s:
        kind=s['type'];expected={'object':dict,'array':list,'string':str,'integer':int,'boolean':bool}[kind]
        assert isinstance(value,expected) and not (kind=='integer' and isinstance(value,bool)),path
    if isinstance(value,dict):
        assert set(s.get('required',[]))<=set(value),path
        assert len(value)>=s.get('minProperties',0),path
        for k,v in value.items():
            if k in s.get('properties',{}):validate(v,s['properties'][k],path+'.'+k)
            else:
                rule=s.get('additionalProperties',True);assert rule is not False,(path,k)
                if isinstance(rule,dict):validate(v,rule,path+'.'+k)
    if isinstance(value,list):
        assert len(value)>=s.get('minItems',0),path
        for i,v in enumerate(value):validate(v,s['items'],f'{path}[{i}]')
    if isinstance(value,str):
        assert len(value)>=s.get('minLength',0),path
        if 'pattern' in s:assert re.search(s['pattern'],value),path
        if s.get('format')=='date-time':assert datetime.fromisoformat(value).tzinfo is not None,path
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        assert value>=s.get('minimum',float('-inf')) and value<=s.get('maximum',float('inf')),path

for name,schema in [('ReleaseCandidateManifest.json','release-candidate.schema.json'),('LinuxTestRuntimeStatus.json','linux-test-runtime-status.schema.json')]:
    validate(json.loads((EV/name).read_text()),json.loads(subprocess.check_output(['git','show','7465882:ops/server/'+schema],cwd=REPO)))
rc=json.loads((EV/'ReleaseCandidateManifest.json').read_text());status=json.loads((EV/'LinuxTestRuntimeStatus.json').read_text())
assert status['release_manifest_sha256']==hashlib.sha256((EV/'ReleaseCandidateManifest.json').read_bytes()).hexdigest()
assert rc['source']['dist_files_sha256']==json.loads(Path('D:/Asset Manage/frontend-compact-sections-20261028/static-manifest.json').read_text())['files']
assert rc['source']['backend_app_tree']==subprocess.check_output(['git','rev-parse','HEAD:backend/pam'],cwd=REPO,text=True).strip()
assert rc['source']['frontend_tree']==subprocess.check_output(['git','rev-parse','HEAD:frontend'],cwd=REPO,text=True).strip()
assert rc['lifetime']=={'starts_at':'2026-10-28T01:10:56+00:00','expires_at':'2026-11-04T01:10:56+00:00'}
assert rc['acceptance']['wu040_complete'] is False and status['wu040_complete'] is False
result=dict(status='PASS',validation='Every keyword used by these two schemas checked; no general-purpose JSON Schema conformance claim',contracts=2,
  release_sha256=status['release_manifest_sha256'],static_dist_exactly_matches_prior_reviewed_520dd56=True,app_frontend_trees_equal_current_candidate=True,lifetime_unchanged=True,
  schema_hash_provenance='canonical Git 7465882 ops/server bytes, equal actual deployed template files', previous_local_worktree_schema_hashes=json.loads((EV/'contracts-validation.json').read_text())['schemas_sha256'], schemas_sha256={p:hashlib.sha256(subprocess.check_output(['git','show','7465882:ops/server/'+p],cwd=REPO)).hexdigest() for p in ('release-candidate.schema.json','linux-test-runtime-status.schema.json')})
(EV/'contracts-validation-final.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
