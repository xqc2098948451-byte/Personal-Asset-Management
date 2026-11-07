"""Local prepare; then one independently reviewed stage and start-only hotfix."""
import argparse
import ast
import base64
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import shlex
import subprocess

HOME=Path(__file__).resolve().parent


def require(value,code):
    if not value:raise ValueError(code)


def seal(body):return sha256(body).hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'
def create(path,body):
    with path.open('xb')as stream:stream.write(body)


def prepare(review_sha):
    names=('plan.json','review.json')
    plan_raw=(HOME/'plan.json').read_bytes();plan=json.loads(plan_raw)
    review_raw=(HOME/'review.json').read_bytes();review=json.loads(review_raw)
    require(seal(review_raw)==review_sha and review.get('decision')=='APPROVED_EXACT_CALENDAR_SCHEDULE'
        and review.get('plan_sha256')==seal(plan_raw)and review.get('controls')==plan['controls'],'HOTFIX_REVIEW_BINDING')
    files={plan['control_root']+'/'+name:(HOME/name).read_bytes()for name in(*plan['controls'],'plan.json','review.json')}
    release=Path(plan['local_release']);manifest_raw=(release/'manifest.json').read_bytes()
    require(seal(manifest_raw)==plan['manifest_sha256'],'HOTFIX_LOCAL_MANIFEST_SHA')
    manifest=json.loads(manifest_raw)
    for name in(*manifest['files'],'manifest.json'):files[plan['release_root']+'/'+name]=(release/name).read_bytes()
    body=canonical({'files':{name:dict(size=len(raw),sha256=seal(raw),body=base64.b64encode(raw).decode())for name,raw in files.items()}})
    for name in('controller.py','role_preflight.py','probe_api.py','p2_probe.py','control_common.py','deploy_contract.py','pdf_probe.py','policy_install.py','stage.py','launch.py'):ast.parse((HOME/name).read_bytes())
    stage=(HOME/'stage.py').read_bytes();namespace={'__name__':'_local_hotfix_stage_parser'}
    exec(compile(stage,'<local-hotfix-stage-parser>','exec'),namespace)
    namespace['validate'](body,seal(body),now=datetime.now(timezone.utc))
    meta=dict(plan_sha256=seal(plan_raw),review_sha256=review_sha,payload_sha256=seal(body),
        stage_sha256=seal(stage),launcher_sha256=seal((HOME/'launch.py').read_bytes()),
        deadline=plan['deadline'],control_root=plan['control_root'],unit=plan['controller_unit'],files=len(files),
        resource_limits=dict(memory='64M',cpu='5%',tasks=24,runtime=1600,timeout_stop=15,outer_timeout=1660),
        stage_executed=False,controller_executed=False,host_operations=0)
    require(not(HOME/'payload.json').exists()and not(HOME/'metadata.json').exists(),'HOTFIX_CREATE_ONLY_LOCAL_ARTIFACTS')
    create(HOME/'payload.json',body);create(HOME/'metadata.json',canonical(meta))
    print(json.dumps(dict(local_prepared=True,metadata_sha256=seal((HOME/'metadata.json').read_bytes()),**meta),sort_keys=True))


def launch(args):
    raw=(HOME/'metadata.json').read_bytes();require(seal(raw)==args.metadata_sha,'HOTFIX_METADATA_SHA')
    meta=json.loads(raw)
    for name,key in(('payload.json','payload_sha256'),('stage.py','stage_sha256'),('launch.py','launcher_sha256'),
        ('plan.json','plan_sha256'),('review.json','review_sha256')):
        require(seal((HOME/name).read_bytes())==meta[key],'HOTFIX_LAUNCH_SEAL')
    review_raw=Path(args.execution_review).read_bytes()
    require(seal(review_raw)==args.execution_review_sha,'HOTFIX_EXECUTION_REVIEW_SHA')
    review=json.loads(review_raw)
    require(review.get('decision')=='APPROVED_EXACT_SCHEDULE_STAGE_AND_LAUNCH'and
        review.get('metadata_sha256')==args.metadata_sha,'HOTFIX_EXECUTION_REVIEW_BINDING')
    require(datetime.now(timezone.utc)<datetime.fromisoformat(meta['deadline']),'HOTFIX_DEADLINE')
    coord=json.loads(Path('D:/Asset Manage/pam-parallel-deployment-20261101/coordination.json').read_bytes())
    require(coord.get('root_active')is True and coord.get('backend_operation')=='CALENDAR_SCHEDULE_CAPACITY_20261107'
        and not coord.get('frontend_controller_in_flight'),'SERIAL_COORDINATION')
    if args.mode=='controller':
        prior=json.loads((HOME/'stage-result.json').read_bytes())
        require(prior['exit_code']==0 and prior['receipt']['hotfix_staged']is True and
            prior['receipt']['plan_sha256']==meta['plan_sha256']and
            prior['receipt']['payload_sha256']==meta['payload_sha256'],'ACTUAL_HOTFIX_STAGE_REQUIRED')
    create(HOME/(args.mode+'-intent.json'),canonical(dict(mode=args.mode,at=datetime.now(timezone.utc).isoformat(),
        metadata_sha256=args.metadata_sha,execution_review_sha256=args.execution_review_sha)))
    env=['env','XDG_RUNTIME_DIR=/run/user/1006','DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1006/bus']
    if args.mode=='stage':
        script=(HOME/'stage.py').read_bytes()
        code='import base64;exec(compile(base64.b64decode('+repr(base64.b64encode(script).decode())+"),'<reviewed-hotfix-stage>','exec'))"
        remote=shlex.join([*env,'python3','-I','-B','-c',code,meta['payload_sha256']])
        payload=(HOME/'payload.json').read_bytes();timeout=120
    else:
        remote=shlex.join([*env,'systemd-run','--user','--wait','--pipe','--collect','--service-type=exec',
            '--unit='+meta['unit'],'-p','Slice=pam-trial.slice','-p','MemoryMax=64M','-p','CPUQuota=5%',
            '-p','TasksMax=24','-p','RuntimeMaxSec=1600','-p','TimeoutStopSec=15','-p','KillMode=control-group',
            '-p','NoNewPrivileges=yes','-p','UMask=0077','/home/pamtest/pam-wu040/runtime/venv/bin/python',
            '-I','-B',meta['control_root']+'/controller.py',meta['plan_sha256'],meta['review_sha256']])
        payload=None;timeout=1660
    result=subprocess.run(['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=10','tencent-pam',remote],
        input=payload,capture_output=True,timeout=timeout)
    receipt=None
    for suffix,body in(('stdout',result.stdout),('stderr',result.stderr)):create(HOME/(args.mode+'-'+suffix+'.txt'),body)
    for line in result.stdout.splitlines():
        try:item=json.loads(line)
        except(ValueError,TypeError):continue
        if type(item)is dict:receipt=item
    outcome=dict(at=datetime.now(timezone.utc).isoformat(),exit_code=result.returncode,receipt=receipt,
        metadata_sha256=args.metadata_sha,execution_review_sha256=args.execution_review_sha,
        stdout_sha256=seal(result.stdout),stderr_sha256=seal(result.stderr))
    create(HOME/(args.mode+'-result.json'),canonical(outcome));print(json.dumps(outcome,sort_keys=True))
    require(result.returncode==0 and receipt and(receipt.get('hotfix_staged')is True if args.mode=='stage'
        else receipt.get('completed')is True),'HOTFIX_ATTEMPT_FAILED_DO_NOT_REPLAY')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('prepare','stage','controller'))
    parser.add_argument('--review-sha')
    parser.add_argument('--metadata-sha')
    parser.add_argument('--execution-review')
    parser.add_argument('--execution-review-sha')
    args=parser.parse_args()
    if args.mode=='prepare':
        require(args.review_sha,'HOTFIX_REVIEW_REQUIRED');prepare(args.review_sha)
    else:
        require(all((args.metadata_sha,args.execution_review,args.execution_review_sha)),'EXECUTION_REVIEW_REQUIRED')
        launch(args)


if __name__=='__main__':main()
