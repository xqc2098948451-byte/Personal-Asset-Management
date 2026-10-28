from pathlib import Path
import ast,hashlib,json,re,subprocess
from datetime import datetime

R=Path.cwd();E=R/'docs/work-units/evidence/WU040-ACCEPTANCE-20261028'
BASE='d62c151a146e9e8e443712721761e299c573c2c2'
def raw(ref,path):return subprocess.check_output(['git','show',ref+':'+path],cwd=R)
# Reuse only the approved pure validator definition; do not execute its old operator main.
source=raw(BASE,'docs/work-units/evidence/WU040-COMPLETION-20261028/verify_runtime_contracts_final.py').decode('utf-8')
definition=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='validate')
exec(compile(ast.Module(body=[definition],type_ignores=[]),'<approved-pure-schema-validator>','exec'))
for name,schema in [('ReleaseCandidateManifest.json','release-candidate.schema.json'),('LinuxTestRuntimeStatus.json','linux-test-runtime-status.schema.json')]:
 validate(json.loads((E/name).read_text(encoding='utf-8')),json.loads(raw(BASE,'ops/server/'+schema)))
rc=json.loads((E/'ReleaseCandidateManifest.json').read_text(encoding='utf-8'))
status=json.loads((E/'LinuxTestRuntimeStatus.json').read_text(encoding='utf-8'))
owner=json.loads((E/'OwnerManualAcceptance.json').read_text(encoding='utf-8'))
assert owner['owner_message_exact']=='验证完毕' and owner['status']=='PASS_OWNER_CONFIRMED'
assert owner['performed_at']=='NOT_PROVIDED_BY_OWNER' and owner['codex_independently_executed_literal_desktop_close'] is False
assert rc['acceptance']['wu040_complete'] is True and status['wu040_complete'] is True
assert status['independence']['literal_codex_desktop_close']=='OWNER_CONFIRMED'
assert status['release_manifest_sha256']==hashlib.sha256((E/'ReleaseCandidateManifest.json').read_bytes()).hexdigest()
old_rc=json.loads(raw(BASE,'docs/work-units/evidence/WU040-COMPLETION-20261028/ReleaseCandidateManifest.json'))
assert rc['source']==old_rc['source'] and rc['bindings']==old_rc['bindings'] and rc['runtime']==old_rc['runtime'] and rc['lifetime']==old_rc['lifetime']
for x in [rc['acceptance'],status]:assert x['gate5']=='BLOCKED_INDEPENDENT_COPY' and x['production_authorized'] is False
assert rc['acceptance']['formal_gate1']=='NOT_CLAIMED'
prior=json.loads(raw(BASE,'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml'))
current=json.loads((R/'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml').read_text(encoding='utf-8'))
assert set(prior)==set(current) and all(prior[k]==current[k] for k in prior if k!='wu040_completion_publication')
pub=current['wu040_completion_publication'];assert pub['previous_engineering_publication']==prior['wu040_completion_publication']
assert pub['wu040_complete'] is True and pub['formal_progress']=='39/44' and pub['literal_codex_close']=='OWNER_CONFIRMED'
assert set(current)<=set(current['contract_schema']['allowed_top_level_keys']) and not current['contract_schema']['additional_top_level_keys_allowed']
index=json.loads((E/'evidence-index.json').read_text(encoding='utf-8'))
assert index['completed_work_units']==[f'WU{i:03d}' for i in range(1,39)]+['WU040']
for row in index['files']:
 body=(E/row['path']).read_bytes();assert len(body)==row['bytes'] and hashlib.sha256(body).hexdigest()==row['sha256'],row['path']
assert not subprocess.check_output(['git','diff',BASE,'--','backend','frontend','ops'],cwd=R)
assert not subprocess.check_output(['git','diff',BASE,'--','docs/BASELINE_MANIFEST.md','docs/architecture/ARCHITECTURE_MANIFEST.md','docs/implementation/IMPLEMENTATION_MANIFEST.md','docs/PRODUCT_BOUNDARIES.md','docs/REQUIREMENTS_TRACEABILITY.md','docs/implementation/WORK_UNITS.md','docs/implementation/DEPENDENCY_GRAPH.md','docs/implementation/TEST_GATES.md'],cwd=R)
out={'status':'PASS','scope':'Metadata-only WU040 acceptance closure','contracts_validated':2,'owner_report_bound':True,'completed_units':39,'excluded_unit':'WU039','prior_mma_objects_unchanged_except_current_publication':len(prior)-1,'prior_publication_preserved_as_history':True,'closed_mma_schema_preserved':True,'runtime_code_config_and_frozen_governance_unchanged':True,'full_tests_rerun':False,'formal_gate1':'NOT_CLAIMED','gate5':'BLOCKED_INDEPENDENT_COPY','gate8':'OWNER_ONLY_UNCLAIMED','gate9':'PRODUCTION_NOT_AUTHORIZED','source_main':BASE,'indexed_inputs_verified':len(index['files'])}
print(json.dumps(out))
