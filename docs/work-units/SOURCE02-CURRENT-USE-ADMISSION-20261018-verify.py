"""Offline evidence verification, not WU014 runtime tests or source admission."""
import csv
import hashlib
import json
import runpy
import subprocess
from datetime import datetime
from pathlib import Path

D=Path(__file__).resolve().parent
ROOT=D.parents[1]
P="SOURCE02-CURRENT-USE-ADMISSION-20261018"
BASE="feba59c7b3eb467db8b73e1f36db9e005baff22e"
csv.field_size_limit(8 * 1024 * 1024)


def main():
    count=0
    def check(condition, label):
        nonlocal count
        count+=1
        if not condition:
            raise AssertionError(label)
    def load(name):
        return json.loads((D/name).read_text(encoding='utf-8-sig'))
    def rows(name):
        with (D/name).open(encoding='utf-8-sig',newline='') as stream:
            return list(csv.DictReader(stream))
    for item in load(P+'-input-bindings.json'):
        raw=(D/item['path']).read_bytes()
        check(hashlib.sha256(raw).hexdigest()==item['sha256'],'source hash '+item['path'])
        tracked_path='docs/work-units/'+item['path']
        original=subprocess.check_output(['git','show',BASE+':'+tracked_path],cwd=ROOT)
        diff=subprocess.run(['git','diff','--exit-code',BASE,'--',tracked_path],cwd=ROOT,capture_output=True)
        check(diff.returncode==0 and raw.replace(b'\r\n',b'\n')==original.replace(b'\r\n',b'\n'),
              'unchanged accepted Git input, allowing only checkout CRLF '+item['path'])
    inventory=load(P+'-source-inventory.json')
    summary=load(P+'.json')
    check(summary['SOURCE_COUNT']==len(inventory),'inventory total')
    check(summary['CURRENT_ROLE_HOSTS']==sum(r['current_role_candidate'] for r in inventory),'current hosts')
    check(summary['SOURCE_COUNT']==summary['CURRENT_ROLE_HOSTS']+summary['ARCHIVAL_ONLY_HOSTS'],'host conservation')
    ids={r['source_id']:r for r in inventory}
    check(len(ids)==len(inventory),'unique derived source IDs')
    for suffix in ('-source-inventory.csv','-terms.csv','-capability-matrix.csv'):
        records=rows(P+suffix)
        check(len(records)==len(inventory),'all sources represented '+suffix)
        check({r['source_id'] for r in records}==set(ids),'source key conservation '+suffix)
    log=[json.loads(line) for line in (D/(P+'-request-manifest.jsonl')).read_text(encoding='utf-8').splitlines()]
    check(len({r['request_id'] for r in log})==len(log),'unique request IDs')
    http=[r for r in log if r['request_id'].startswith('CU')]
    browsers=[r for r in log if r['request_id'].startswith('CB')]
    check(len(http)==summary['NETWORK']['explicit_http_attempts'],'HTTP attempt total')
    check(len(browsers)==summary['NETWORK']['browser_top_level_navigations'],'browser navigation total')
    check(summary['NETWORK']['browser_subrequests']=='NOT_OBSERVED','do not invent browser HTTP count')
    for row in log:
        check(row['source_id'] in ids,'derived source identity '+row['request_id'])
        check(ids[row['source_id']]['official_host']==row['host'],'source host binding '+row['request_id'])
        check(not row['financial_login'] and not row['security_guard_bypass'],'no account/bypass '+row['request_id'])
        if row.get('raw_path'):
            digest=hashlib.sha256((D/row['raw_path']).read_bytes()).hexdigest()
            check(digest==row['sha256'],'retained raw/artifact hash '+row['request_id'])
        if row['request_id'].startswith('CU'):
            check(row['tls_verification'] and not row['environment_proxy'] and not row['cookies_reused'],'normal strict TLS client '+row['request_id'])
            check(row['retries']==0 and row['redirects_followed']==0,'no retry/redirect '+row['request_id'])
            if row['method']=='HEAD':
                check(row['purpose']=='CURRENT_OFFICIAL_CATALOG_RESOURCE_HEAD_NO_BODY' and row.get('bytes')==0,'no full catalog body re-fetch')
    byhost={}
    for row in http:
        if row['host'] in byhost:
            gap=(datetime.fromisoformat(row['started_at'])-datetime.fromisoformat(byhost[row['host']]['finished_at'])).total_seconds()
            check(gap>=5.05,'base host interval '+row['request_id'])
        byhost[row['host']]=row
    deviations=summary['NETWORK']['rate_deviations']
    check({r['request_id'] for r in deviations}=={'CU0044','CU0045'},'preserved two initial30s-rule deviations')
    corrected=[r for r in http if r['host']=='www.cifm.com' and r.get('enforced_minimum_host_interval_seconds',0)>=30]
    check(bool(corrected),'stricter robots interval correction used on later capture')
    members=rows('FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv')
    freeze=load('FUND-CURRENT-DIRECT-SALES-BUSINESS-FREEZE-20261018.json')
    for state,expected in freeze['FINAL_79'].items():
        check(sum(r['eligibility']==state for r in members)==expected,'accepted business state conservation '+state)
    check(len(members)==len({r['share_code'] for r in members})==freeze['CURRENT_SHARE_INPUT'],'accepted exact codes')
    check(len({r['parent_code'] for r in members})==summary['WU014']['TARGET_PARENT_COUNT'],'accepted parent conservation')
    nav=load('FUND-NAV-OWNER-REQUIRED-SCOPE-POLICY-20261018.json')
    check(summary['OWNER_NAV_SCOPE']['NAV_REQUIRED_CNY']==nav['NAV_REQUIRED_SHARES'],'Owner NAV policy unchanged')
    contract=load(P+'-adapter-contracts.json')
    check({r['source_id'] for r in contract['source_adapters']}==set(ids),'every source contract record')
    required={'share_code','share_class','currency','target_index','target_relation','eligibility','evidence_basis','source_evidence_refs','decision_authority'}
    check(required<=set(contract['common_contract']['normalized_member_fields']),'normalized identity/provenance boundary')
    assessments=load(P+'-assessment-records.json')['sources']
    for source in assessments:
        expected=set(source['source_role'])-{'FIXED_UNIVERSE_CLASSIFICATION_ARCHIVE'}
        check({r['source_role'] for r in source['role_admissions']}==expected,'each derived role explicitly assessed '+source['source_id'])
        for role in source['role_admissions']:
            if role['automatic_low_frequency_refresh_capable']=='YES':
                check(role['automated_field_recipe_count']>0,'no other-role or Owner-only capability promotion '+source['source_id']+'/'+role['source_role'])
                check(role['automated_recipe_covers_required_scope'],'recipe covers exact required role scope '+source['source_id']+'/'+role['source_role'])
            for receipt in role['retained_request_contracts']:
                check(hashlib.sha256((D/receipt['raw_path']).read_bytes()).hexdigest()==receipt['sha256'],'role method/recipe receipt '+receipt['request_id'])
    gt=next(r for r in assessments if r['official_host']=='e.gtfund.com')
    gt_direct=next(r for r in gt['role_admissions'] if r['source_role']=='MANAGER_OWN_DIRECT_ELIGIBILITY')
    check(gt_direct['automated_field_recipe_count']==0 and gt_direct['CURRENT_USE_ADMISSION']=='NOT_ADMITTED_CAPABILITY','GT Owner-only direct eligibility stays blocked')
    check(gt_direct['automatic_low_frequency_refresh_capable']=='PARTIAL' and gt_direct['dynamic_render_required']=='YES','GT dynamic direct field gap explicit')
    check(any(r['source_id']==gt['source_id'] and r['source_role']=='MANAGER_OWN_DIRECT_ELIGIBILITY' for r in summary['REQUIRED_ROLE_ADMISSION_GAPS']),'GT role present in exact blockers')
    gt_identity=next(r for r in gt['role_admissions'] if r['source_role']=='EXACT_SHARE_IDENTITY_CLASS_CURRENCY')
    check(gt_identity['exact_scope']=={'parents':['160213'],'shares':['160213']},'GT identity scope never expands to unrelated parent shares')
    for source in assessments:
        for role in source['role_admissions']:
            check(all(any(m['share_code']==share and m['parent_code'] in role['exact_scope']['parents'] for m in members) for share in role['exact_scope']['shares']),
                  'each role share belongs to its own accepted parent scope '+source['source_id']+'/'+role['source_role'])
    refresh=load(P+'-refresh-capability.json')
    check(len(refresh['change_detection'])==10,'ten required change cases')
    check(not refresh['SCHEDULER_ENABLED'] and not refresh['REFRESH_JOB_ENABLED'] and not refresh['CLEANUP_ENABLED'],'no job enabled')
    check(summary['WU014']['IMPLEMENTED']=='NO','runtime gated off')
    check(summary['SOURCE02_EXACT_CURRENT_SCOPE']=='NOT_PASS' and bool(summary['REQUIRED_ROLE_ADMISSION_GAPS']),'do not bypass known source gaps')
    check(not (ROOT/'backend/pam/market/adapters/fund_universe.py').exists(),'no premature source adapter runtime')
    check(not (ROOT/'backend/pam/market/universe.py').exists(),'no premature domain runtime')
    subprocess.run(['git','diff','--exit-code',BASE,'--','backend','frontend','ops','.gpt-codex','docs/architecture','docs/implementation','docs/changes','docs/DEVELOPMENT_STATUS.md'],cwd=ROOT,check=True,capture_output=True)
    count+=1
    build=runpy.run_path(str(D/(P+'-build.py')))
    outputs,_=build['derive']()
    for name,raw in outputs.items():
        check((D/name).read_bytes()==raw,'reproducible candidate '+name)
    result={'result':'PASS_ARTIFACT_INTEGRITY_ONLY','assertions':count,'failed':0,'source_gate':'NOT_PASS','http_attempts':len(http),'browser_top_level_navigations':len(browsers),'historical30s_rate_deviations_preserved':len(deviations),'runtime_tests':'NOT_RUN_NO_RUNTIME','full_backend':'NOT_RUN_NO_RUNTIME'}
    (D/(P+'-verification.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result))


if __name__=='__main__':main()
