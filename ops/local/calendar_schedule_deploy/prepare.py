"""LOCAL ONLY: freeze an exact candidate plan and controls for independent review.

No SSH, service, source HTTP, SQLite, migration, crypto, stage or launch occurs.
Requires a clean reviewed commit, real candidate package and fresh host metadata.
"""
from argparse import ArgumentParser
import ast
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import deploy_contract as D

HOME=Path(__file__).resolve().parent
DEPLOY=HOME.parent
OLD=Path('D:/Asset Manage/pam-calendar-auto-20261107/deploy/hotfix-r4')
WORK=Path('D:/PAMDIV')
CONTROL_NAMES=('controller.py','control_common.py','deploy_contract.py','role_preflight.py','probe_api.py','p2_probe.py','pdf_probe.py','policy_install.py')
STATIC_KEYS=frozenset(('fund-live-cny','calculation-closure-v1','daily-market-references-v2','fund-fee-references-v1','intraday-market-references-v1','fund-product-summaries-v1','independent-collection-v1','fund-return-comparison-v1','dividend-otc-nav-v1','dividend-report-deviation-v1','dividend-product-summaries-v1','official-calendars-v1'))

def regular(path):
 path=Path(path);D.require(path.is_file()and not any(p.is_symlink()for p in(path,*path.parents)),'LOCAL_REGULAR_REQUIRED');return path.read_bytes()
def create(path,raw):
 with path.open('xb')as stream:stream.write(raw)
def predecessor_result_sha(wrapper):
 # The audited predecessor controller writes a canonical JSON FILE plus LF.
 # This is a raw-file identity, deliberately distinct from JSON-value digest.
 return D.seal(D.canonical(wrapper['receipt'])+b'\n')

def validate_before(before,old,now):
 D.require(before['uid']==1006 and before['source_http']==before['writes']==0 and not before['controls']['STOP_REQUESTED']['exists']and not before['active_runs'],'FRESH_IDLE_BASELINE_REQUIRED')
 D.require(0<=(now-D.strict_aware(before['at'])).total_seconds()<=300,'FRESH_BEFORE_FIVE_MINUTES')
 D.require(len(before['definitions'])==13 and sum(row[2]for row in before['definitions'])==12 and before['definitions']==old['definitions_before'],'STATIC_13_12_UNCHANGED')
 D.require(before['migrations']==old['baseline_migrations']and ['market','0035_trading_calendars']in before['migrations'],'EXACT_SCHEMA35')
 D.require(before['controls']['Caddyfile']['sha256']==D.CADDY==old['caddy_after']and old['ui_root'].endswith(D.UI),'EXACT_UNCHANGED_UI_CADDY')
 ext=before['schedule_extension'];D.require(ext['policy_file_absent']is True and ext['policy_setting_absent']is True,'NEW_POLICY_MUST_BE_ABSENT')
 D.require({r['job_key']for r in ext['cursors']}==set(D.CURSOR_JOBS) and len(ext['cursors'])==3 and all(r['enabled']==1 for r in ext['cursors']),'EXACT_THREE_EXISTING_CURSORS')
 D.require(set(ext['fee_progress'])==set(D.FEE_KEYS) and set(before['scope_settings'])==STATIC_KEYS,'EXACT_SCOPE_FEE_HASHES')
 life=before['controls']['test-lifetime.json']['value'];D.require(life['starts_at']==old['original_S']and life['expires_at']==old['original_E'],'ORIGINAL_S_E')
 D.require(set(before['units'])==set(old['before_units']),'EXACT_EXISTING_UNIT_SET')
 for name,value in before['units'].items():
  D.require(value['sha256']==old['after_units'].get(name,old['before_units'][name]) and D.seal(value['text'].encode())==value['sha256'],'ACTUAL_BASELINE_UNIT_BYTES')
  D.require(value['state']['NeedDaemonReload']=='no' and not value['state']['DropInPaths'],'BASELINE_UNIT_OVERRIDES')
 for name,identity in old['fixed_configs'].items():D.require(before['config_hashes'][name]==identity,'FIXED_CONFIG_CHANGED')
 D.require(before['units']['pam-storage-guard.service']['state']['CPUQuotaPerSecUSec']=='50ms'and before['units']['pam-storage-guard.service']['state']['TimeoutStartUSec']=='3min','BASELINE_GUARD_5_PERCENT_180')
 D.require(before['units']['pam-trial.slice']['state']['MemoryMax']=='2684354560'and before['units']['pam-trial.slice']['state']['CPUQuotaPerSecUSec']=='1.600000s','PARENT_2560_160')

def main():
 p=ArgumentParser(description=__doc__)
 for flag in ('before','package'):p.add_argument('--'+flag,type=Path,required=True);p.add_argument('--confirm-'+flag+'-sha',required=True)
 p.add_argument('--confirm-source',required=True);p.add_argument('--confirm-manifest',required=True);p.add_argument('--deadline',required=True);p.add_argument('--native-change',action='append',required=True);p.add_argument('--output',type=Path,required=True)
 a=p.parse_args();now=datetime.now(timezone.utc);source=a.confirm_source;manifest_sha=a.confirm_manifest
 D.require(source!=D.FROM and __import__('re').fullmatch('[a-f0-9]{40}',source)and __import__('re').fullmatch('[a-f0-9]{64}',manifest_sha),'REVIEWED_DESTINATION_REQUIRED')
 def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,timeout=30).decode().strip()
 D.require(git('rev-parse','HEAD')==source and not git('status','--porcelain','--untracked-files=all','--','backend/pam','frontend'),'EXACT_CLEAN_REVIEWED_HEAD')
 subprocess.run(['git','merge-base','--is-ancestor',D.FROM,source],cwd=WORK,check=True,timeout=30)
 before_raw=regular(a.before);package_raw=regular(a.package)
 D.require(D.seal(before_raw)==a.confirm_before_sha and D.seal(package_raw)==a.confirm_package_sha,'INPUT_SHA')
 old_raw=regular(OLD/'plan.json');wrapper_raw=regular(OLD/'controller-result.json');old=json.loads(old_raw);wrapper=json.loads(wrapper_raw)
 D.require(D.seal(old_raw)==D.PREDECESSOR_PLAN and D.seal(wrapper_raw)==D.PREDECESSOR_WRAPPER and wrapper['exit_code']==0 and wrapper['receipt']['completed']is True and wrapper['receipt']['source_commit']==D.FROM and wrapper['receipt']['manifest_sha256']==D.FROM_MANIFEST,'ACTUAL_SUCCESSFUL_PREDECESSOR')
 before=json.loads(before_raw);validate_before(before,old,now)
 package=json.loads(package_raw);release=Path(package['local_release']);raw=regular(release/'manifest.json');manifest=json.loads(raw)
 D.require(package['source_commit']==source and package['manifest_sha256']==D.seal(raw)==manifest_sha and package['kind']==manifest['kind']==D.KIND and manifest['source_commit']==source,'EXACT_NATIVE_PACKAGE')
 D.require(('/home/pamtest/pam-wu040/releases/calendar-schedule-'+source)=='/home/pamtest/pam-wu040/releases/calendar-schedule-'+source,'EXACT_RELEASE_ROOT')
 prior_package=json.loads(regular(Path('D:/Asset Manage/pam-calendar-auto-20261107/deploy/candidate-r10/package.json')))
 prior=json.loads(regular(Path(prior_package['local_release'])/'manifest.json'))
 D.require(D.seal(regular(Path(prior_package['local_release'])/'manifest.json'))==D.FROM_MANIFEST,'PREDECESSOR_MANIFEST')
 D.require({k:v for k,v in manifest.items()if k not in('kind','files','source_commit','calendar_collection_policy')}=={k:v for k,v in prior.items()if k not in('kind','files','source_commit')},'OLD_MANIFEST_SCOPES_PRESERVED')
 delta={k for k in manifest['files']if manifest['files'][k]!=prior['files'].get(k)}
 D.require(set(prior['files'])<=set(manifest['files']) and delta==set(a.native_change)and len(a.native_change)==len(delta),'EXPLICIT_NATIVE_DELTA')
 for name,entry in manifest['files'].items():
  D.relative(name);body=regular(release/name);D.require(len(body)==entry['size']and D.seal(body)==entry['sha256'],'NATIVE_BODY_SEAL')
 policy=manifest['calendar_collection_policy'];D.require(policy==D.expected_policy(policy['effective_from_utc']),'POLICY_FULL_EXACT_EXPECTED_MANIFEST');D.require(package['calendar_collection_policy']==policy and policy['heavy_seconds']==3000 and policy['heavy_lanes']==['dividend-fees','dividend-returns','fund-fees','fund-returns']and policy['parent_memory_mib']==2560 and policy['parent_cpu_percent']==160 and policy['collection_memory_mib']==1280 and policy['collection_cpu_percent']==120 and policy['guard_cpu_percent']==20,'EXACT_REVIEWED_POLICY')
 items={name:regular(HOME/name).replace(b'@@SOURCE@@',source.encode()).replace(b'@@MANIFEST@@',manifest_sha.encode())for name in CONTROL_NAMES}
 after={}
 for name in sorted(D.ROLES):
  body=D.render_unit(name,before['units'][name]['text'].encode(),source,manifest_sha);items['new-'+name]=body;after[name]=D.seal(body)
 effective={name:{key:val for key,val in value['state'].items()if key in ('MemoryMax','CPUQuotaPerSecUSec','TasksMax','TimeoutStartUSec','RuntimeMaxUSec')}for name,value in before['units'].items()}
 after_effective={name:dict(value)for name,value in effective.items()};after_effective['pam-storage-guard.service']['CPUQuotaPerSecUSec']='200ms'
 plan=dict(old,operation=D.OPERATION,operation_revision=3,kind=D.KIND,source_commit=source,manifest_sha256=manifest_sha,predecessor_source_commit=D.FROM,predecessor_manifest_sha256=D.FROM_MANIFEST,predecessor_release_root=old['release_root'],release_root=('/home/pamtest/pam-wu040/releases/calendar-schedule-'+source),control_root='/home/pamtest/pam-wu040/config/trial-v2/calendar-schedule-'+source[:12]+'-v3',controller_unit='pam-calendar-schedule-'+source[:12]+'-r3.service',created_at=now.isoformat(),deadline=a.deadline,before_receipt_sha256=D.seal(before_raw),before_receipt_at=before['at'],before_units={k:v['sha256']for k,v in before['units'].items()},after_units=after,preserved_effective=effective,after_effective=after_effective,controls={n:D.seal(b)for n,b in items.items()},original_control_root=old['control_root'],original_plan_sha256=D.seal(old_raw),installed_predecessor_result_sha256=predecessor_result_sha(wrapper),historical_backup_state=before['historical_backup_state'],candidate_manifest_json=raw.decode(),native_delta=sorted(delta),local_release=str(release),package_sha256=D.seal(package_raw),scope_settings=before['scope_settings'],policy=policy,cursor_policy=dict(keys=D.CURSOR_JOBS,mode='FUTURE_ONLY_RUNTIME_CAS_NO_BACKFILL',minimum='max(now+1us,effective_from,original_start_at,latest_existing_run+1us)'),fee_progress_before_hashes=before['schedule_extension']['fee_progress'],migrations_run=0,scope_writes=1,controller_database_writes=4,source_http=0,crypto=False)
 plan['child_limits']=dict(plan['child_limits'],**{'role_preflight.py':780,'pdf_probe.py':30,'policy_install.py':100})
 D.validate_window(plan,now)
 for name in ('stage.py','launch.py'):items[name]=regular(HOME/name).replace(b'@@SOURCE@@',source.encode()).replace(b'@@MANIFEST@@',manifest_sha.encode())
 for name,body in items.items():
  if name.endswith('.py'):ast.parse(body,filename=name)
 output=a.output.resolve();D.require(output.parent==DEPLOY.resolve()and not output.exists()and not any(p.is_symlink()for p in(output,*output.parents)),'LOCAL_CREATE_ONLY_DEPLOY_CHILD')
 output.mkdir();items['plan.json']=D.canonical(plan)+b'\n'
 for name,body in items.items():create(output/name,body)
 meta=dict(state='LOCAL_FROZEN_REQUIRES_EXACT_INDEPENDENT_REVIEW',plan_sha256=D.seal(items['plan.json']),controls=plan['controls'],stage_sha256=D.seal(items['stage.py']),launcher_sha256=D.seal(items['launch.py']),source_commit=source,manifest_sha256=manifest_sha,before_sha256=D.seal(before_raw),host_operations=0,deadline=plan['deadline'])
 create(output/'freeze-meta.json',D.canonical(meta)+b'\n');print(json.dumps(meta,sort_keys=True))

if __name__=='__main__':main()
