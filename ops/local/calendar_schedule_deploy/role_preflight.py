"""Future isolated native role preflights. Every DB connection is mode=ro.

The backup check verifies its loader/seal/scope chain only, without invoking
crypto, backup manage, restore or qualification. Does not start service roles.
"""
from contextlib import redirect_stdout
from datetime import datetime,timezone
from hashlib import sha256
import importlib.util
import ast
import io
import json
import os
from pathlib import Path
import shlex
import sqlite3
import sqlite3.dbapi2
import stat
import subprocess
import sys


HOME=Path(__file__).resolve().parent;ROOT=Path('/home/pamtest/pam-wu040')
DB=ROOT/'data/sqlite/pam-test.sqlite3';URI='file:'+str(DB)+'?mode=ro'
ENTRIES={'web':100,'scheduler':100,'storage_guard':100,'monitor':100,'backup_supervisor':100,'backup_worker':100,'intraday_reference':100}


def require(value,code):
    if not value:raise RuntimeError(code)


def checked(path):
    require(not any(p.is_symlink()for p in(path,*path.parents)),'PREFLIGHT_LINK')
    s=path.stat();require(stat.S_ISREG(s.st_mode)and s.st_uid==1006 and s.st_nlink==1 and not s.st_mode&0o077,'PREFLIGHT_PRIVATE')
    return path.read_bytes()



def bootstrap():
    """Read and seal the helper before executing any of its code."""
    import importlib.util
    require(len(sys.argv) in (3, 4, 5) and os.getuid() == 1006, 'CONTROL_ARGV_UID')
    raw = checked(HOME/'plan.json')
    require(sha256(raw).hexdigest() == sys.argv[1], 'PLAN_SHA')
    plan = json.loads(raw)
    review_raw = checked(HOME/'review.json')
    require(sha256(review_raw).hexdigest() == sys.argv[2], 'REVIEW_SHA')
    review = json.loads(review_raw)
    require(plan.get('operation') == 'CALENDAR_BOUND_SCHEDULE_CAPACITY_V1'
        and review.get('decision') == 'APPROVED_EXACT_CALENDAR_SCHEDULE'
        and review.get('plan_sha256') == sys.argv[1]
        and review.get('controls') == plan['controls'], 'CALENDAR_REVIEW_BINDING')
    require(plan['predecessor_source_commit'] == 'ec5171e7586b1a3e4c58c7bf9592cbd8b63bfc99'
        and plan['predecessor_manifest_sha256'] == '2b40c437dfc23c60fc94cf94b9bf82f327e2770b1e763be0c0f6555efb0fc46a'
        and plan['source_commit'] != plan['predecessor_source_commit'], 'PREDECESSOR_BINDING')
    path = HOME/'control_common.py'
    require(sha256(checked(path)).hexdigest() == plan['controls']['control_common.py'], 'COMMON_HELPER_SHA')
    spec = importlib.util.spec_from_file_location('_calendar_switch_common', path)
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    common.window(plan, HOME)
    common.contract = common.load("_schedule_contract", HOME/"deploy_contract.py")
    return common, plan


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def prefix_main(path, anchor, argv):
    """Run exact candidate loader AST only; never call a worker/manage callback."""
    tree=ast.parse(C.checked(path),filename=str(path))
    main=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='main')
    matches=[i for i,n in enumerate(main.body)if anchor in ast.unparse(n)]
    require(len(matches)==1,'ROLE_LOADER_EXACT_AST_BOUNDARY')
    main.body=main.body[:matches[0]]+[ast.Return(value=ast.Constant(value=0))]
    # Strip only the module's __main__ invocation; definitions/imports stay exact.
    tree.body=[n for n in tree.body if not isinstance(n,ast.If)]
    namespace={'__name__':'_reviewed_role_prefix','__file__':str(path)}
    exec(compile(ast.fix_missing_locations(tree),str(path),'exec'),namespace)
    sys.argv=argv
    require(namespace['main']()in(None,0),'ROLE_PREFIX_EXIT')


def cold_intraday_prefix(plan,release):
    """Prepare only pure policy paths; original prefix performs its first install."""
    def risk_absent():
        require(not any(name=='pam.risk'or name.startswith('pam.risk.')for name in sys.modules),'INTRADAY_GRAPH_MUST_START_COLD')
    risk_absent()
    runtime=load('_cold_intraday_verify',release/'runtime.py')
    manifest=runtime.verify(plan['manifest_sha256'])
    sys.path.insert(0,str(runtime.BASE/'backend'))
    for name,relative in(('pam.config','config'),('pam.market','market'),('pam.jobs','jobs')):
        package=importlib.import_module(name)
        if str(release/relative)not in package.__path__:package.__path__.insert(0,str(release/relative))
    from pam.jobs import calendar_collection_policy
    calendar_collection_policy.install_policy(manifest['calendar_collection_policy'])
    C.policy_binding(plan,manifest)
    risk_absent()
    prefix_main(release/'intraday_runtime.py','from pam.market.intraday_reference_worker import run_worker',['intraday',plan['manifest_sha256']])
    return runtime,manifest


def execute(entry,plan):
    connections=C.readonly_boundary()
    C.environment();release=Path(plan['release_root'])
    original_bytes=Path.read_bytes
    units=Path('/home/pamtest/.config/systemd/user')
    future={}
    for name,identity in plan['after_units'].items():
        path=units/name;raw=original_bytes(path)
        # Current old properties remain old until install. Only the seven exact
        # future reviewed bytes are presented to this prospective loader proof.
        require(sha256(raw).hexdigest()in(plan['before_units'][name],identity),'ROLE_ACTUAL_UNIT_SHA')
        drafted=C.checked(HOME/('new-'+name));require(sha256(drafted).hexdigest()==identity,'ROLE_FUTURE_UNIT_SHA')
        future[str(path)]=drafted
    def unit_bytes(path):return future[str(path)]if str(path)in future else original_bytes(path)
    Path.read_bytes=unit_bytes
    output=io.StringIO()
    with redirect_stdout(output):
        if entry=='intraday_reference':
            runtime,manifest=cold_intraday_prefix(plan,release)
        else:
            runtime,manifest=C.install_native(plan,calendar_required=True,readonly=True)
        from pam.config import trial_resource_policy
        require(trial_resource_policy.process_limits('storage_guard')['cpu_percent']==20,'PROSPECTIVE_GUARD_CPU20')
        require(trial_resource_policy.business_limits()['memory_mib']==2560 and trial_resource_policy.business_limits()['cpu_percent']==160,'PARENT_2560_160')
        from pam.jobs import collection_scope,calendar_collection_policy
        require(collection_scope._value['process_limits']['scheduler']==dict(memory_mib=1280,cpu_percent=120,tasks_max=160),'POOL_1280_120')
        require(calendar_collection_policy._value==plan['policy'],'ROLE_NEW_SCOPE')
        if entry in ('web','scheduler'):
            from pam.config import preflight
            sys.argv=['preflight','--release-root',str(runtime.BASE),'--config-root',str(ROOT/'config'),'--data-root',str(ROOT/'data'),'--test-root',str(ROOT)]
            require(preflight.main()in(None,0),'NATIVE_PREFLIGHT_EXIT')
            if entry=='scheduler':
                from pam.config.trial_profile import load_trial_profile
                from pam.jobs.models import JobDefinition
                profile=load_trial_profile(ROOT/'config',ROOT,require_observation=True)
                delegate=runtime.entry('scheduler',manifest,probe=True)
                provider,quote=delegate.load_extension(manifest['entries']['scheduler']['manifest_sha256'])
                handlers=delegate.build_handlers(profile,provider,quote)
                require(set(handlers)==set(JobDefinition.objects.filter(enabled=True).values_list('job_key',flat=True))and len(handlers)==12 and JobDefinition.objects.count()==13,'GRAPH_EXACT_12_HANDLERS_13_DEFINITIONS')
        elif entry in ('storage_guard','monitor'):
            mode='guard'if entry=='storage_guard'else'monitor'
            prefix_main(release/'observer_runtime.py',"if args.mode == 'guard':",['observer','--manifest-sha',plan['manifest_sha256'],mode])
        elif entry in ('backup_supervisor','backup_worker'):
            mode='bridge'if entry=='backup_supervisor'else'manage'
            prefix_main(release/'backup_runtime.py','original = prior.install_proof',['backup','--manifest-sha',plan['manifest_sha256'],mode])
        elif entry=='intraday_reference':
            pass  # Its original cold prefix above already performed one install.
        else:raise RuntimeError('PREFLIGHT_ENTRY')
    C.assert_readonly(connections)
    return dict(entry=entry,passed=True,stdout_sha256=sha256(output.getvalue().encode()).hexdigest(),source_http=0,live_db_writes=0,file_writes=0,crypto=False,prospective_units=True,limit='LOADER_SCOPE_GRAPH_ONLY_NO_ROLE_CALLBACK_NO_CRYPTO')


def main():
    global C
    C,plan=bootstrap()
    if len(sys.argv)==5:
        require(sys.argv[3]=='--entry'and sys.argv[4]in ENTRIES,'PREFLIGHT_ENTRY_ARGV')
        print(json.dumps(execute(sys.argv[4],plan),sort_keys=True));return
    results=[]
    for entry,seconds in ENTRIES.items():
        result=subprocess.run([sys.executable,'-I','-B',str(HOME/'role_preflight.py'),sys.argv[1],sys.argv[2],
            '--entry',entry],capture_output=True,timeout=seconds)
        if result.returncode!=0:
            sys.stderr.buffer.write(result.stderr[-8192:]);sys.stderr.buffer.flush()
            raise RuntimeError('PREFLIGHT_CHILD_'+entry.upper().replace('-','_'))
        lines=[line for line in result.stdout.splitlines()if line.strip()]
        require(bool(lines),'PREFLIGHT_CHILD_RECEIPT');value=json.loads(lines[-1])
        require(value['passed']is True and value['live_db_writes']==0,'PREFLIGHT_CHILD_PASS')
        results.append(value)
    print(json.dumps(dict(passed=True,checks=results,source_http=0,live_db_writes=0,
        crypto=False,backup_limit='LOADER_SEAL_SCOPE_ONLY_NO_CRYPTO_OR_MANAGE'),sort_keys=True))


if __name__=='__main__':main()
