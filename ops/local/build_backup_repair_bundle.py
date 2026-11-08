"""Create-only local bundle; retains every admitted source/scope and UI pin."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess

PRIOR_SOURCE='ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc'
PRIOR_SHA='90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc'
PRIOR=Path('D:/Asset Manage/pam-gold-otc-20261107/publication/source-ebb9b3b-r4/release')
WORK=Path(__file__).resolve().parents[2]
ALLOWED=frozenset(('backup/trial.py','backup/trial_v2.py','config/trial_backup_bridge.py',
    'config/trial_backup_finish.py','config/trial_backup_outcome.py','calculation/amount_audit.py',
    'backup/split_market.py','backup/split_restore.py'))


def encoded(value):
    return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)+'\n').encode()


def build(output):
    def git(*args):return subprocess.check_output(['git',*args],cwd=WORK,timeout=40)
    if output.exists() or output.is_symlink():raise ValueError('CREATE_ONLY_OUTPUT')
    if git('status','--porcelain','--','backend/pam').strip():raise ValueError('DIRTY_PRODUCT_SOURCE')
    source=git('rev-parse','HEAD').decode().strip()
    raw=(PRIOR/'manifest.json').read_bytes()
    if sha256(raw).hexdigest()!=PRIOR_SHA:raise ValueError('PRIOR_MANIFEST')
    prior=json.loads(raw)
    if prior['source_commit']!=PRIOR_SOURCE:raise ValueError('PRIOR_SOURCE')
    files={}
    for name,info in prior['files'].items():
        path=Path(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name:raise ValueError('BUNDLE_PATH')
        body=(PRIOR/name).read_bytes()
        if len(body)!=info['size'] or sha256(body).hexdigest()!=info['sha256']:raise ValueError('PRIOR_FILE')
        files[name]=body
    delta=[]
    for row in git('diff','--name-status','--no-renames',PRIOR_SOURCE+'..'+source,'--','backend/pam').decode().splitlines():
        action,path=row.split('\t');name=path.removeprefix('backend/pam/')
        if action not in ('A','M') or name not in ALLOWED:raise ValueError('UNREVIEWED_PRODUCT_DELTA')
        files[name]=git('show',source+':'+path);delta.append(name)
    if set(delta)!=ALLOWED:raise ValueError('EXACT_REPAIR_DELTA')
    observer=files['observer_runtime.py'].decode()
    old="        finish_backup(os.environ.get('SERVICE_RESULT'));return 0"
    new="        return 0 if finish_backup(os.environ.get('SERVICE_RESULT'), exit_status=os.environ.get('EXIT_STATUS'), invocation=os.environ.get('INVOCATION_ID')) else 1"
    if observer.count(old)!=1:raise ValueError('OBSERVER_FINISH_BOUNDARY')
    files['observer_runtime.py']=observer.replace(old,new).encode()
    runtime=files['runtime.py'].decode();tree=ast.parse(runtime)
    node=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FILES' for t in n.targets))
    lines=runtime.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno]=['FILES=frozenset('+repr(tuple(sorted(files)))+')\n']
    files['runtime.py']=''.join(lines).encode()
    for name,body in files.items():
        if name.endswith('.py'):compile(body,name,'exec')
    manifest={**prior,'source_commit':source,'files':{n:dict(size=len(b),sha256=sha256(b).hexdigest()) for n,b in files.items()}}
    # No scope, effective date, source budget, resource or expiry change.
    if {k:v for k,v in manifest.items() if k not in ('source_commit','files')} != {k:v for k,v in prior.items() if k not in ('source_commit','files')}:
        raise ValueError('SCOPE_CHANGED')
    output.mkdir(parents=True)
    for name,body in {**files,'manifest.json':encoded(manifest)}.items():
        path=output/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body)
    result=dict(source_commit=source,manifest_sha256=sha256(encoded(manifest)).hexdigest(),
        prior_source=PRIOR_SOURCE,prior_manifest_sha256=PRIOR_SHA,changed_files=sorted(delta),
        entry_changes=['runtime.py:FILES','observer_runtime.py:backup-finish'],
        release_root='/home/pamtest/pam-wu040/releases/gold-funds-'+source,server_writes=0,
        source_http=0,crypto=False,scope_and_budget_unchanged=True)
    (output.parent/'candidate.json').write_bytes(encoded(result))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    print(json.dumps(build(parser.parse_args().output),sort_keys=True))
