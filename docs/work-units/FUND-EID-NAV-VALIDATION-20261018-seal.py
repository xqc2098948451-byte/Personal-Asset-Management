"""Local byte-level package sealing and verification. No network."""
from pathlib import Path
import hashlib,json,subprocess,sys
DOCS=Path(__file__).resolve().parent;ROOT=DOCS.parents[1]
P='FUND-EID-NAV-VALIDATION-20261018';MANIFEST=DOCS/(P+'-sha256.json')
BASE='50a77fb7d42ba7a32cf25a04785de28b6cdc26d8'
def sha(b):return hashlib.sha256(b).hexdigest()
def paths():
    def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf-8').splitlines()
    changed=set(git('diff','--name-only',BASE))|set(git('ls-files','--others','--exclude-standard'))
    return sorted(p for p in changed if p!=str(MANIFEST.relative_to(ROOT)).replace('\\','/'))
if '--write' in sys.argv:
    entries=[]
    for p in paths():
        b=(ROOT/p).read_bytes();entries.append(dict(path=p,bytes=len(b),sha256=sha(b)))
    m=dict(algorithm='SHA256',hash_scope='Actual complete file bytes, preserved by scoped Git -text attributes',
        self_reference='This manifest intentionally excludes itself; its SHA256 is returned in the final owner handoff.',
        source_business_freeze_sha=BASE,file_count=len(entries),files=entries)
    MANIFEST.write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n','utf-8')
else:
    m=json.loads(MANIFEST.read_text('utf-8'))
    assert sorted(x['path'] for x in m['files'])==paths(),'Package changed: regenerate seal only after all author/reviewer edits are final'
    for e in m['files']:
        b=(ROOT/e['path']).read_bytes();assert len(b)==e['bytes'] and sha(b)==e['sha256'],e['path']
        if '--git-index' in sys.argv:
            staged=subprocess.check_output(['git','show',':'+e['path']],cwd=ROOT)
            assert sha(staged)==e['sha256'],'Git index bytes differ: '+e['path']
        if '--commit' in sys.argv:
            committed=subprocess.check_output(['git','show','HEAD:'+e['path']],cwd=ROOT)
            assert sha(committed)==e['sha256'],'Committed bytes differ: '+e['path']
print(json.dumps({'status':'PASS','mode':'WRITE' if '--write' in sys.argv else 'VERIFY','files':m['file_count'],'manifest_sha256':sha(MANIFEST.read_bytes())}))
