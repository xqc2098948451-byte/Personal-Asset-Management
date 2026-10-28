"""Bounded, stdlib-only admission of actual ordered trial evidence.

This checks machine-verifiable execution receipts. Independent review remains a
separate operator prerequisite; no receipt grants a formal gate or production.
"""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from types import ModuleType
from uuid import UUID

from . import trial_profile
from .trial_profile import closed, digest, private_bytes, strict_json

GATES = ('TRIAL_G1_RELEASE','TRIAL_G2_RUNTIME','TRIAL_G3_SOURCES','TRIAL_G4_PERSISTENCE',
         'TRIAL_G5_LOCAL_RESTORE','TRIAL_G6_UI','TRIAL_G7_FAULTS')
KINDS = ('RELEASE_QUALIFICATION','RUNTIME_ACCEPTANCE','SOURCE_CYCLE','PERSISTENCE_REHEARSAL',
         'LOCAL_ENCRYPTED_RESTORE','UI_WORKFLOWS','FAULT_RECOVERY')
CAPABILITIES = (('FULL_NATIVE_QUALIFICATION',),('RESOURCE_BUDGET','SINGLE_SCHEDULER','EXPIRY_STOP'),(),
    ('PERSISTENCE_RESTART','FOREIGN_KEYS','BOUNDED_GC'),
    ('ENCRYPTED_LOCAL_BACKUP','NEW_DIRECTORY_RESTORE','BUSINESS_HASH_MATCH'),
    ('NINE_PAGES','AUTHENTICATION','CONFIRMATION','STRATEGY','HISTORY'),
    ('DB_LOCK','STORAGE_FULL','WORKER_FAILURE','DEGRADED_DISCLOSURE','SAFE_RECOVERY'))
JSON_LIMIT = 16 * 1024 * 1024
RAW_LIMIT = 64 * 1024 * 1024
TOTAL_LIMIT = 1024 * 1024 * 1024
COMMANDS = ('backend','typecheck','lint','build','vitest','playwright')
COLLECTION = ('collect-backend','collect-vitest','collect-playwright')
RELEASE_INPUTS = ('report.json','bindings.json','artifact-index.json','supplied-release-candidate.json')
RECEIPT_KEYS = 'schema_version kind gate operation_kind operation_id scope_sha256 rc_manifest_sha256 result started_at finished_at capabilities artifacts'


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _time(value):
    try:
        result = datetime.fromisoformat(value)
        _require(result.utcoffset() is not None, 'Aware actual operation time required.')
        return result
    except (TypeError, OverflowError) as exc:
        raise ValueError('Invalid operation time.') from exc


def _relative(name):
    _require(isinstance(name,str) and 0 < len(name) <= 512 and '\\' not in name and ':' not in name
        and not PurePosixPath(name).is_absolute() and all(p not in ('','.','..') for p in name.split('/')),
        'Canonical evidence-relative path required.')
    return name


def _release_name(name):
    _relative(name)
    fixed = {*RELEASE_INPUTS,'inventory/normalized.json','inventory/vitest.native.json',
        *(f'junit/{suite}.xml' for suite in ('backend','vitest','playwright')),
        *(f'logs/{command}.{stream}.log' for command in (*COMMANDS,*COLLECTION) for stream in ('stdout','stderr')),
        *(f'fixtures/{case}/rc02.scratch.sqlite3' for case in 'ABCDEFG')}
    # pytest payloads deliberately include oversized files and executable tools.
    # They remain diagnostic scratch, never admitted qualification artifacts.
    browser = (name.startswith('browser-artifacts/')
        and PurePosixPath(name).name.casefold() not in ('private-fixture.json','identity','identity.txt'))
    _require(name in fixed or browser,
        'Artifact is outside fixed qualification paths.')
    return name


class EvidenceFiles:
    """Fixed private root; stream large artifacts once and account unique bytes."""
    def __init__(self, profile):
        self.root = profile.data_root / 'trial-qualification'
        self.seen = {}
        self.total = 0

    def path(self, name):
        _relative(name)
        if name.startswith('release/'):
            _release_name(name.removeprefix('release/'))
        else:
            _require(any(name == f'operations/{gate}/{leaf}' for gate in GATES[1:]
                for leaf in ('operation.json','stdout.log','stderr.log')), 'Unknown operation artifact.')
        return self.root / name

    def verify(self, reference):
        closed(reference,'path sha256 size')
        name=reference['path'];path=self.path(name);digest(reference['sha256'])
        limit=JSON_LIMIT if name.endswith('.json') else RAW_LIMIT
        _require(type(reference['size']) is int and 0 <= reference['size'] <= limit,'Artifact size limit exceeded.')
        _require(not any(p.is_symlink() for p in (path,*path.parents)), 'Evidence symlink rejected.')
        try:
            # O_NOFOLLOW closes the leaf replacement race on Linux. Parent/root
            # paths are fixed private directories, never caller-provided roots.
            fd=os.open(path,os.O_RDONLY | getattr(os,'O_NOFOLLOW',0))
            with os.fdopen(fd,'rb') as stream:
                info=os.fstat(stream.fileno())
                _require(stat.S_ISREG(info.st_mode) and info.st_size == reference['size'], 'Regular artifact size mismatch.')
                if os.name=='posix':
                    _require(info.st_uid==trial_profile.APPROVED_UID and stat.S_IMODE(info.st_mode)==0o600,
                        'Evidence requires approved UID and mode0600.')
                actual=sha256();count=0
                while chunk:=stream.read(1024*1024):
                    count+=len(chunk);_require(count<=limit,'Artifact grew beyond bound.');actual.update(chunk)
                _require(count==reference['size'] and actual.hexdigest()==reference['sha256'],'Raw evidence digest mismatch.')
        except OSError as exc:
            raise ValueError('Required raw evidence unavailable.') from exc
        if name not in self.seen:
            self.total+=count;_require(self.total<=TOTAL_LIMIT,'Aggregate evidence size limit exceeded.')
            self.seen[name]=dict(reference)
        else:
            _require(self.seen[name]==reference,'Conflicting artifact references.')
        return path

    def json(self,name):
        _require(name in self.seen,'Unverified JSON artifact.')
        return strict_json(private_bytes(self.path(name),max_bytes=JSON_LIMIT))

    def audit(self):
        for reference in tuple(self.seen.values()):
            self.verify(reference)


def _policy(profile, seal):
    name='ops/server/test_release.py'
    entries={entry['path']:entry['sha256'] for entry in seal['files']}
    _require(name in entries,'Qualification policy must be in code seal.')
    path=profile.release_root/name
    _require(not any(p.is_symlink() for p in (path,*path.parents)),'Policy symlink rejected.')
    raw=path.read_bytes()
    _require(len(raw)<=512*1024 and sha256(raw).hexdigest()==entries[name],'Qualification policy seal differs.')
    module=ModuleType('_pam_sealed_qualification_policy');module.__file__=str(path)
    exec(compile(raw,str(path),'exec'),module.__dict__)
    return module


def _command(command, expected, receipt, files, scratch, release):
    keys='name argv cwd execution_id started_at finished_at exit_code signal timeout stdout stdout_sha256 stderr stderr_sha256 synthetic_env'
    if expected in COMMANDS:keys+=' tool_versions'
    if expected in ('backend','vitest','playwright'):keys+=' junit'
    closed(command,keys)
    _require(command['name']==expected and command['execution_id']==receipt['operation_id']
        and type(command['exit_code']) is int and command['exit_code']==0 and command['signal'] is None
        and command['timeout'] is False, 'Unexecuted/failed/stale full command.')
    begin,end=_time(command['started_at']),_time(command['finished_at'])
    _require(_time(receipt['started_at'])<=begin<end<=_time(receipt['finished_at']), 'Command clock outside actual execution.')
    argv=command['argv']
    _require(isinstance(argv,list) and len(argv)>=2 and all(isinstance(a,str) and a for a in argv),'Actual native argv required.')
    frontend=release/'frontend'
    tails={
        'collect-backend':['-m','pytest','--collect-only','-q','-p','no:cacheprovider'],
        'backend':['-m','pytest','-vv','-p','no:cacheprovider','--basetemp='+str(scratch/'pytest'),'--junitxml='+str(scratch/'junit/backend.xml')],
        'collect-vitest':[str(frontend/'node_modules/vitest/vitest.mjs'),'list','--staticParse=false','--maxWorkers=1','--no-file-parallelism','--json='+str(scratch/'inventory/vitest.native.json')],
        'vitest':[str(frontend/'node_modules/vitest/vitest.mjs'),'run','--maxWorkers=1','--no-file-parallelism','--reporter=junit','--outputFile='+str(scratch/'junit/vitest.xml')],
        'collect-playwright':[str(frontend/'node_modules/@playwright/test/cli.js'),'test','--list','--reporter=json'],
        'playwright':[str(frontend/'node_modules/@playwright/test/cli.js'),'test','--reporter=junit','--output='+str(scratch/'browser-artifacts')]}
    if expected in tails:
        _require(argv[1:]==tails[expected],'Full native command argv differs.')
    else:
        _require((len(argv)==3 or len(argv)==4 and Path(argv[1]).name=='npm-cli.js')
            and argv[-2:]==['run',expected],'Full npm command argv differs.')
    _require(command['cwd']==str(release/('backend' if 'backend' in expected else 'frontend')),
        'Native command working directory differs.')
    env=command['synthetic_env']
    closed(env,'PAM_ENVIRONMENT DJANGO_SETTINGS_MODULE PAM_DB_PATH PAM_AUTH_DB_PATH PAM_RELEASE_FIXTURE_ROOT PAM_TRANSPORT_MODE PAM_TEST_AGE_BIN PAM_TEST_AGE_KEYGEN')
    expected_env=dict(PAM_ENVIRONMENT='test',DJANGO_SETTINGS_MODULE='pam.config.settings',
        PAM_DB_PATH=str(scratch/'default.scratch.sqlite3'),PAM_AUTH_DB_PATH='',
        PAM_RELEASE_FIXTURE_ROOT=str(scratch/'fixtures'),PAM_TRANSPORT_MODE='loopback_http')
    _require(all(env[key]==value for key,value in expected_env.items()),'Native execution must use bound synthetic configuration.')
    for stream in ('stdout','stderr'):
        name=f'release/logs/{expected}.{stream}.log'
        _require(command[stream]==str(scratch/f'logs/{expected}.{stream}.log')
            and command[stream+'_sha256']==files.seen[name]['sha256'],'Native log binding differs.')
    if 'junit' in command:
        closed(command['junit'],'path sha256');name=f'release/junit/{expected}.xml'
        _require(command['junit']==dict(path=str(scratch/f'junit/{expected}.xml'),sha256=files.seen[name]['sha256']),
            'Native JUnit binding differs.')
    return begin,end


def _coverage(profile, sealed, inventory, reported):
    """The sealed reviewed maps define membership; counts alone are not proof."""
    maps=[]
    for leaf in ('requirements-test-map.json','retention-test-map.json','rc02-cases.json'):
        name='docs/implementation/evidence/WU-041/'+leaf
        path=profile.release_root/name
        _require(not any(p.is_symlink() for p in (path,*path.parents)) and path.stat().st_size<=JSON_LIMIT,
            'Bounded sealed coverage map required.')
        raw=path.read_bytes()
        _require(sha256(raw).hexdigest()==sealed.get(name),'Coverage map seal differs.')
        maps.append(strict_json(raw))
    requirements,retention,vectors=maps
    rows=requirements['requirements']
    _require(len(rows)==79 and len({r['id'] for r in rows})==79,'Exact sealed 79 requirement set required.')
    native={(suite,row['node_id']) for suite,entries in inventory['suites'].items() for row in entries}
    cases={}
    for row in rows:
        for case in row['cases']:
            _require((case['suite'],case['node_id']) in native,'Mapped qualification node was not collected.')
            if case['case_id'] in cases:
                _require(cases[case['case_id']]==case,'Conflicting sealed case identity.')
            cases[case['case_id']]=case
        for polarity in ('positive','negative'):
            ids=row[polarity+'_case_ids']
            _require(ids and all(cid in cases and cases[cid]['polarity']==polarity for cid in ids),
                'Required positive/negative qualification missing.')
    _require(Counter(r['case'] for r in retention['retention'])==Counter('ABCDEFGHIJKLMNOPQRST'),
        'Exact A-T retention qualification required.')
    for row in retention['retention']:
        ids=row['core_case_ids']+row['supplemental_case_ids']
        _require(ids and all(cid in cases for cid in ids),'Retention mapped native evidence missing.')
    matrix=vectors['test_bindings']
    layers={'domain':{'unit','calculation','database'},'api':{'api'},'component':{'component'},'e2e':{'e2e'}}
    _require(Counter(r['case_id'] for r in matrix)==Counter('ABCDEFG'),'Exact RC02 A-G qualification required.')
    for row in matrix:
        _require(set(row['layers'])==set(layers),'RC02 four layers missing.')
        for layer,cid in row['layers'].items():
            _require(cid in cases and cases[cid]['layer'] in layers[layer],'RC02 mapped native layer missing.')
    expected=dict(status='COVERAGE_MAP_VALIDATED',requirements=79,retention_cases=20,errors=[],
        rc02=dict(status='COMPLETE',cases=[r['case_id'] for r in matrix],layers=list(layers)),
        core_nodes=[dict(suite=c['suite'],node_id=c['node_id']) for c in cases.values() if c['core_retention']])
    _require(reported==expected,'Coverage summary differs from sealed native mappings.')


def _release(profile, receipt, files):
    report=files.json('release/report.json');bindings=files.json('release/bindings.json')
    index=files.json('release/artifact-index.json');supplied=files.json('release/supplied-release-candidate.json')
    closed(index,'schema_version execution_id files')
    _require(type(index['schema_version']) is int and index['schema_version']==1 and index['execution_id']==receipt['operation_id']
        and type(index['files']) is list and 1<=len(index['files'])<=20000,'Actual artifact index required.')
    entries={}
    for item in index['files']:
        closed(item,'path sha256 size type');name=_release_name(item['path'])
        _require(name not in entries and name != 'artifact-index.json', 'Duplicate/self index entry.')
        expected_type='TrialAutomatedTestReport' if name=='report.json' else 'native-junit' if name.endswith('.xml') else 'json' if name.endswith('.json') else 'evidence'
        _require(item['type']==expected_type,'Artifact type mismatch.')
        entries[name]=item
        files.verify(dict(path='release/'+name,sha256=item['sha256'],size=item['size']))
    required={'report.json','bindings.json','inventory/normalized.json','inventory/vitest.native.json',
        *(f'junit/{suite}.xml' for suite in ('backend','vitest','playwright')),
        *(f'logs/{name}.{stream}.log' for name in (*COMMANDS,*COLLECTION) for stream in ('stdout','stderr'))}
    _require(required<=set(entries),'Required native artifact missing from index.')
    closed(report,'schema_version kind profile status execution_id authority bindings host started_at finished_at commands inventory results coverage skips xfails failures artifacts limitations formal_gate1 gate5 production_authorized')
    _require(type(report['schema_version']) is int and report['schema_version']==1 and report['kind']=='TrialAutomatedTestReport'
        and report['status']=='TRIAL_AUTOMATED_TESTS_PASS' and report['execution_id']==receipt['operation_id']
        and report['started_at']==receipt['started_at'] and report['finished_at']==receipt['finished_at'], 'Actual successful release report required.')
    _require(report['artifacts']==[item for item in index['files'] if item['path']!='report.json'],'Report/index artifacts disagree.')
    seal=strict_json(private_bytes(profile.release_root/'rc-manifest.json',max_bytes=512*1024))
    _require(sha256(private_bytes(profile.release_root/'rc-manifest.json',max_bytes=512*1024)).hexdigest()==profile.rc_manifest_sha256,'Running code seal mismatch.')
    runner=_policy(profile,seal)
    schema_name='ops/server/release-candidate.schema.json'
    sealed={item['path']:item['sha256'] for item in seal['files']}
    schema_raw=(profile.release_root/schema_name).read_bytes()
    _require(sha256(schema_raw).hexdigest()==sealed.get(schema_name),'RC schema seal mismatch.')
    _require(not runner._schema_errors(supplied,strict_json(schema_raw)),'Supplied RC schema mismatch.')
    closed(bindings,'before after');before,after=bindings['before'],bindings['after']
    snapshot_keys='source_commit source_tree files_sha256 source test_lock_sha256 test_profile_sha256 tools synthetic_config dependencies authority supplied_manifest_sha256 fingerprint status errors'
    for snapshot in (before,after):
        closed(snapshot,snapshot_keys)
        expected=sha256(json.dumps({k:v for k,v in snapshot.items() if k not in ('source','fingerprint','status','errors')},sort_keys=True).encode()).hexdigest()
        _require(snapshot['status']=='VERIFIED' and snapshot['errors']==[] and snapshot['fingerprint']==expected
            and snapshot['source_commit']==seal['source_commit'] and snapshot['source_tree']==seal['source_tree'], 'Unverified/stale source binding.')
        _require(snapshot['supplied_manifest_sha256']==sha256(json.dumps(supplied,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            and snapshot['source']==supplied['source'], 'Supplied RC binding differs.')
    _require(before['fingerprint']==after['fingerprint'],'Source/tool/environment changed during qualification.')
    source=supplied['source']
    _require(source['backend_commit']==source['frontend_commit']==seal['source_commit']
        and source['backend_lock_sha256']==sealed.get('backend/requirements.lock')
        and before['test_lock_sha256']==sealed.get('backend/requirements-test.lock'),'RC commit/lock binding differs.')
    for name,expected in sealed.items():
        actual=source['dist_files_sha256'].get(name) if name.startswith('frontend/dist/') else before['files_sha256'].get(name)
        _require(actual==expected,'Qualified bytes differ from deployed code seal.')
    _require({k:v for k,v in sealed.items() if k.startswith('frontend/dist/')}==source['dist_files_sha256'],'Exact deployed frontend dist differs.')
    for category in ('migration_files_sha256','calculator_files_sha256','adapter_files_sha256','operational_templates_sha256'):
        for name,expected in source[category].items():
            _require(sealed.get(name)==expected,'Supplied RC source category differs from deployed seal.')
    bound=report['bindings']
    closed(bound,'profile formal_gate1 gate5 production_authorized status execution_id host_verified host before_sha256 authority started_at platform_exclusions collection_commands after_sha256')
    _require(bound['before_sha256']==before['fingerprint']==bound['after_sha256'] and bound['authority']==before['authority']==report['authority']
        and bound['started_at']==report['started_at'] and bound['execution_id']==receipt['operation_id'], 'Report bindings disagree.')
    authority=before['authority']
    _require(authority.get('governance_commit')==seal['governance_commit'] and authority.get('profile')=='trial'
        and authority.get('formal_gate1')=='NOT_CLAIMED' and authority.get('gate5')=='BLOCKED_INDEPENDENT_COPY'
        and authority.get('production_authorized') is False,'Qualification authority exceeds trial.')
    host=bound['host'];closed(host,'verified actual attestation errors')
    scratch=files.root/'release'
    _require(host==report['host'] and host['verified'] is True and host['errors']==[]
        and host['attestation'].get('execution_id')==receipt['operation_id'] and host['attestation'].get('source_commit')==seal['source_commit']
        and host['attestation'].get('scratch_root')==str(scratch) and host['actual'].get('default_route') is False
        and type(host['actual'].get('uid')) is int and host['actual']['uid']!=0,'Unverified actual qualification host.')
    _require(before['synthetic_config'].get('canonical_db_root')==str(scratch),'Qualification scratch binding differs.')
    commands=bound['collection_commands']+report['commands']
    _require([c.get('name') for c in commands]==list((*COLLECTION,*COMMANDS)),'Exact collection and six full commands required.')
    last=_time(receipt['started_at'])
    for command,name in zip(commands,(*COLLECTION,*COMMANDS)):
        begin,end=_command(command,name,receipt,files,scratch,profile.release_root)
        _require(begin>=last,'Native command order differs.');last=end
        if name in COMMANDS:
            _require(command['tool_versions']==before['tools'],'Native command tools differ from verified binding.')
    inventory=report['inventory'];closed(inventory,'schema_version suites')
    _require(inventory==files.json('release/inventory/normalized.json') and inventory['schema_version']==1
        and set(inventory['suites'])==set(runner.SUITES),'Native inventory binding differs.')
    for rows in inventory['suites'].values():
        for row in rows:
            closed(row,'node_id path symbol title_path parameter_id platform')
            _require(row['platform']=='linux','Final native qualification must run on Linux.')
    _coverage(profile,sealed,inventory,report['coverage'])
    # Collection evidence is parsed again, separately from reported inventories.
    backend=runner.parse_pytest_inventory(private_bytes(scratch/'logs/collect-backend.stdout.log',max_bytes=RAW_LIMIT).decode())
    vitest=runner.parse_vitest_inventory(files.json('release/inventory/vitest.native.json'),profile.release_root)
    playwright=runner.parse_playwright_inventory(strict_json(private_bytes(scratch/'logs/collect-playwright.stdout.log',max_bytes=JSON_LIMIT)))
    for suite,rows in zip(runner.SUITES,(backend,vitest,playwright)):
        for row in rows:row['platform']='linux'
        _require(rows==inventory['suites'][suite],'Native collection differs from inventory.')
    native=runner.read_native_results(inventory,{suite:scratch/f'junit/{suite}.xml' for suite in runner.SUITES},
        backend_stdout=scratch/'logs/backend.stdout.log')
    _require(native['status']=='COMPLETE' and native['failures']==[] and native['nodes']==report['results'],'Raw JUnit differs from claimed native results.')
    exclusions=bound['platform_exclusions']
    _require(len(exclusions)==3 and {r.get('node_id') for r in exclusions}==runner.LINUX_EXCLUSIONS,'Exactly three fixed Linux/Windows exclusions required.')
    native.update(commands=report['commands'],artifacts=report['artifacts'])
    aggregate=runner.aggregate_trial_report(bound,inventory,native,report['coverage'])
    for key in ('status','profile','skips','xfails','failures','formal_gate1','gate5','production_authorized'):
        _require(report[key]==aggregate[key],'Qualification summary contradicts native evidence.')
    _require(aggregate['status']=='TRIAL_AUTOMATED_TESTS_PASS','Native qualification incomplete.')


def validate_gate_receipts(profile, gates, *, now):
    """Read fixed Gate JSONs and actual artifacts; return only after all checks."""
    _require(now.utcoffset() is not None,'Aware admission clock required.')
    files=EvidenceFiles(profile);last=None;identities=set()
    for index,(gate,kind) in enumerate(zip(GATES,KINDS)):
        item=gates[gate];closed(item,'result evidence_sha256');digest(item['evidence_sha256'])
        raw=private_bytes(profile.config_root/'trial-evidence'/(gate+'.json'))
        _require(item['result']=='PASS' and sha256(raw).hexdigest()==item['evidence_sha256'],'Gate receipt digest mismatch.')
        receipt=strict_json(raw);closed(receipt,RECEIPT_KEYS)
        identity=receipt['operation_id']
        try:_require(str(UUID(identity))==identity,'Canonical actual operation UUID required.')
        except (ValueError,TypeError,AttributeError) as exc:raise ValueError('Invalid actual operation identity.') from exc
        _require(identity not in identities,'Gate operation identity reused.');identities.add(identity)
        _require(type(receipt['schema_version']) is int and receipt['schema_version']==1 and receipt['kind']=='PAMTrialGateReceipt'
            and receipt['gate']==gate and receipt['operation_kind']==kind and receipt['result']=='PASS'
            and receipt['scope_sha256']==profile.scope_sha256 and receipt['rc_manifest_sha256']==profile.rc_manifest_sha256,'Closed actual gate binding differs.')
        begin,end=_time(receipt['started_at']),_time(receipt['finished_at'])
        _require(begin<end<=now and (last is None or begin>=last),'Required G1 to G7 execution order violated.')
        last=end
        names=['release/'+n for n in RELEASE_INPUTS] if index==0 else [f'operations/{gate}/{n}' for n in ('operation.json','stdout.log','stderr.log')]
        _require(type(receipt['artifacts']) is list and len(receipt['artifacts'])==len(names)
            and [r.get('path') for r in receipt['artifacts']]==names,'Exact gate artifact references required.')
        for reference in receipt['artifacts']:files.verify(reference)
        required=CAPABILITIES[index] if index!=2 else tuple(j['key'] for j in profile.jobs if j['required_for_trial'])
        capabilities=receipt['capabilities']
        _require(type(capabilities) is dict and set(capabilities)==set(required) and bool(required),'Mandatory typed capability results required.')
        for value in capabilities.values():
            closed(value,'result artifact')
            target='release/report.json' if index==0 else f'operations/{gate}/stdout.log'
            _require(value['result']=='PASS' and value['artifact']==target and files.seen[target]['size']>0,'Executed capability evidence missing.')
        if index==0:_release(profile,receipt,files)
        else:
            operation=files.json(f'operations/{gate}/operation.json')
            closed(operation,RECEIPT_KEYS.replace(' artifacts','')+' executed diagnostic exit_code')
            expected={k:v for k,v in receipt.items() if k not in ('kind','artifacts')}
            _require(all(operation[k]==v for k,v in expected.items()) and operation['kind']=='PAMTrialExecutedOperation'
                and operation['executed'] is True and operation['diagnostic'] is False
                and type(operation['exit_code']) is int and operation['exit_code']==0,'Actual executed operation differs or is diagnostic.')
    files.audit()
