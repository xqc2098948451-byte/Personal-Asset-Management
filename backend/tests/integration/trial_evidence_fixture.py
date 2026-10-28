"""Synthetic, genuine-shaped evidence for admission tests only. Never live proof."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
from uuid import UUID
import xml.etree.ElementTree as ET

from tests.integration.test_trial_profile import write_json

GATES = ('TRIAL_G1_RELEASE','TRIAL_G2_RUNTIME','TRIAL_G3_SOURCES','TRIAL_G4_PERSISTENCE',
    'TRIAL_G5_LOCAL_RESTORE','TRIAL_G6_UI','TRIAL_G7_FAULTS')
KINDS = ('RELEASE_QUALIFICATION','RUNTIME_ACCEPTANCE','SOURCE_CYCLE','PERSISTENCE_REHEARSAL',
    'LOCAL_ENCRYPTED_RESTORE','UI_WORKFLOWS','FAULT_RECOVERY')
CAPS = (('FULL_NATIVE_QUALIFICATION',),('RESOURCE_BUDGET','SINGLE_SCHEDULER','EXPIRY_STOP'),
    ('fund-nav-refresh','valuation-risk-refresh'),('PERSISTENCE_RESTART','FOREIGN_KEYS','BOUNDED_GC'),
    ('ENCRYPTED_LOCAL_BACKUP','NEW_DIRECTORY_RESTORE','BUSINESS_HASH_MATCH'),
    ('NINE_PAGES','AUTHENTICATION','CONFIRMATION','STRATEGY','HISTORY'),
    ('DB_LOCK','STORAGE_FULL','WORKER_FAILURE','DEGRADED_DISCLOSURE','SAFE_RECOVERY'))


def raw_file(root, name, raw):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw); path.chmod(0o600)
    return dict(path=name,sha256=sha256(raw).hexdigest(),size=len(raw))


def ref(root, name):
    raw=(root/name).read_bytes()
    return dict(path=name,sha256=sha256(raw).hexdigest(),size=len(raw))


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()


def policy(profile):
    spec=importlib.util.spec_from_file_location('test_only_release_policy',profile.release_root/'ops/server/test_release.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def release_evidence(profile, directory, start, end, execution_id, *, tiny=False):
    runner=policy(profile)
    seal=json.loads((profile.release_root/'rc-manifest.json').read_bytes())
    files={r['path']:r['sha256'] for r in seal['files']}
    source=dict(backend_commit=seal['source_commit'],frontend_commit=seal['source_commit'],backend_app_tree='c'*40,
        frontend_tree='d'*40,backend_lock_sha256=files['backend/requirements.lock'],frontend_lock_sha256='a'*64,
        migration_files_sha256={'backend/pam/config/__init__.py':files['backend/pam/config/__init__.py']},
        calculator_files_sha256={'backend/pam/config/__init__.py':files['backend/pam/config/__init__.py']},
        adapter_files_sha256={'backend/pam/config/__init__.py':files['backend/pam/config/__init__.py']},
        dist_files_sha256={'frontend/dist/index.html':files['frontend/dist/index.html']},
        operational_templates_sha256={k:v for k,v in files.items() if k.startswith('ops/server/')})
    supplied=dict(schema_version=1,kind='ReleaseCandidateManifest',environment='isolated_linux_test',recorded_at=start.isoformat(),
        source=source,runtime=dict(python='3.13',sqlite='3.49',django='5.2',drf='3.16',waitress='3.0',caddy='2.11.7',caddy_binary_sha256='b'*64),
        bindings=dict(backend_root=str(profile.release_root/'backend'),frontend_root=str(profile.release_root/'frontend'),
            data_root=str(profile.data_root),config_root=str(profile.config_root),origin=profile.https_origin,
            api_listener='127.0.0.1:18000',tls_listeners=['443'],rendered_config_sha256={'Caddyfile':'c'*64}),
        lifetime=dict(starts_at=start.isoformat(),expires_at=end.isoformat()),
        acceptance=dict(wu039_phase1_predecessor='SATISFIED',wu040_complete=True,formal_gate1='NOT_CLAIMED',gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False))
    write_json(directory/'supplied-release-candidate.json',supplied)
    inventory=dict(schema_version=1,suites={})
    requirements=json.loads((profile.release_root/'docs/implementation/evidence/WU-041/requirements-test-map.json').read_bytes())
    cases={case['case_id']:case for row in requirements['requirements'] for case in row['cases']}
    backend=sorted({case['node_id'] for case in cases.values() if case['suite']=='backend'} | runner.LINUX_EXCLUSIONS)
    if tiny:backend=['tests/test_admission.py::test_real',*sorted(runner.LINUX_EXCLUSIONS)]
    inventory['suites']['backend']=runner.parse_pytest_inventory('\n'.join(backend))
    vitest=[];playwright=dict(suites=[])
    if tiny:
        vitest=[dict(file=str(profile.release_root/'frontend/unit.test.ts'),name='actual assertion')]
        playwright['suites']=[dict(title='',specs=[dict(title='actual workflow',file='workflow.spec.ts',tests=[dict(projectName='chromium')])])]
    else:
        for node in sorted({case['node_id'] for case in cases.values() if case['suite']=='vitest'}):
            path,title=node.split('::',1);vitest.append(dict(file=str(profile.release_root/path),name=json.loads(title)))
        for node in sorted({case['node_id'] for case in cases.values() if case['suite']=='playwright'}):
            path,encoded=node.split('::',1);project,*titles=json.loads(encoded)
            leaf=dict(specs=[dict(title=titles[-1],file=path.removeprefix('frontend/tests/'),tests=[dict(projectName=project)])])
            for title in reversed(titles[:-1]):leaf=dict(suites=[dict(leaf,title=title)])
            playwright['suites'].append(leaf)
    inventory['suites']['vitest']=runner.parse_vitest_inventory(vitest,profile.release_root)
    inventory['suites']['playwright']=runner.parse_playwright_inventory(playwright)
    for rows in inventory['suites'].values():
        for row in rows:row['platform']='linux'
    write_json(directory/'inventory/normalized.json',inventory)
    write_json(directory/'inventory/vitest.native.json',vitest)
    authority=dict(governance_commit=seal['governance_commit'],frozen_files_sha256={'governance':'d'*64},profile='trial',formal_gate1='NOT_CLAIMED',gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False)
    snapshot=dict(source_commit=seal['source_commit'],source_tree=seal['source_tree'],files_sha256=files,source=source,
        test_lock_sha256=files['backend/requirements-test.lock'],test_profile_sha256='e'*64,tools={'python':'3.13'},
        synthetic_config=dict(environment='test',settings='pam.config.settings',canonical_db_root=str(directory),legacy_db='',jobs_enabled=False,cleanup_enabled=False,settings_sha256='f'*64),
        dependencies=dict(errors=[]),authority=authority,supplied_manifest_sha256=sha256(canonical(supplied)).hexdigest())
    snapshot['fingerprint']=sha256(json.dumps({k:v for k,v in snapshot.items() if k!='source'},sort_keys=True).encode()).hexdigest()
    snapshot.update(status='VERIFIED',errors=[])
    write_json(directory/'bindings.json',dict(before=snapshot,after=snapshot))
    host=dict(verified=True,actual=dict(uid=1006,default_route=False),attestation=dict(execution_id=execution_id,source_commit=seal['source_commit'],scratch_root=str(directory)),errors=[])
    binding=dict(profile='trial',formal_gate1='NOT_CLAIMED',gate5='BLOCKED_INDEPENDENT_COPY',production_authorized=False,
        status='VERIFIED',execution_id=execution_id,host_verified=True,host=host,before_sha256=snapshot['fingerprint'],after_sha256=snapshot['fingerprint'],
        authority=authority,started_at=start.isoformat(),platform_exclusions=[dict(suite='backend',node_id=n,platform='linux',reason='Windows PowerShell development entrypoint; native Linux qualification excludes this exact node') for n in sorted(runner.LINUX_EXCLUSIONS)])
    commands=[]
    for index,name in enumerate(('collect-backend','collect-vitest','collect-playwright','backend','typecheck','lint','build','vitest','playwright')):
        out=('\n'.join(backend) if name=='collect-backend' else json.dumps(playwright) if name=='collect-playwright' else 'native command completed\n').encode()
        if name=='backend':
            out='\n'.join(node+' '+('SKIPPED' if node in runner.LINUX_EXCLUSIONS else 'PASSED')+' [100%]'
                for node in backend).encode()
        raw_file(directory,'logs/'+name+'.stdout.log',out);raw_file(directory,'logs/'+name+'.stderr.log',b'')
        argv=([str(profile.release_root/'python'),'-m','pytest','--collect-only','-q','-p','no:cacheprovider'] if name=='collect-backend' else
            [str(profile.release_root/'python'),'-m','pytest','-vv','-p','no:cacheprovider','--basetemp='+str(directory/'pytest'),'--junitxml='+str(directory/'junit/backend.xml')] if name=='backend' else
            ['npm','run',name] if name in ('typecheck','lint','build') else
            ['node',str(profile.release_root/'frontend/node_modules/vitest/vitest.mjs'),'list','--staticParse=false','--maxWorkers=1','--no-file-parallelism','--json='+str(directory/'inventory/vitest.native.json')] if name=='collect-vitest' else
            ['node',str(profile.release_root/'frontend/node_modules/vitest/vitest.mjs'),'run','--maxWorkers=1','--no-file-parallelism','--reporter=junit','--outputFile='+str(directory/'junit/vitest.xml')] if name=='vitest' else
            ['node',str(profile.release_root/'frontend/node_modules/@playwright/test/cli.js'),'test','--list','--reporter=json'] if name=='collect-playwright' else
            ['node',str(profile.release_root/'frontend/node_modules/@playwright/test/cli.js'),'test','--reporter=junit','--output='+str(directory/'browser-artifacts')])
        command=dict(name=name,argv=argv,cwd=str(profile.release_root/('backend' if 'backend' in name else 'frontend')),
            execution_id=execution_id,started_at=(start+timedelta(seconds=index)).isoformat(),finished_at=(start+timedelta(seconds=index+1)).isoformat(),
            exit_code=0,signal=None,timeout=False,stdout=str(directory/'logs'/ (name+'.stdout.log')),stdout_sha256=sha256(out).hexdigest(),
            stderr=str(directory/'logs'/(name+'.stderr.log')),stderr_sha256=sha256(b'').hexdigest(),
            synthetic_env=dict(PAM_ENVIRONMENT='test',DJANGO_SETTINGS_MODULE='pam.config.settings',
                PAM_DB_PATH=str(directory/'default.scratch.sqlite3'),PAM_AUTH_DB_PATH='',
                PAM_RELEASE_FIXTURE_ROOT=str(directory/'fixtures'),PAM_TRANSPORT_MODE='loopback_http',
                PAM_TEST_AGE_BIN=None,PAM_TEST_AGE_KEYGEN=None))
        if not name.startswith('collect-'):command['tool_versions']=snapshot['tools']
        if name in ('backend','vitest','playwright'):
            xml=ET.Element('testsuite')
            for row in inventory['suites'][name]:
                classname,title=runner._native_identity(name,row)
                node=ET.SubElement(xml,'testcase',classname=classname,name=title,time='0.1')
                if row['node_id'] in runner.LINUX_EXCLUSIONS:ET.SubElement(node,'skipped',message='Windows-only')
            data=ET.tostring(xml)
            raw_file(directory,'junit/'+name+'.xml',data)
            command['junit']=dict(path=str(directory/'junit'/(name+'.xml')),sha256=sha256(data).hexdigest())
        commands.append(command)
    binding['collection_commands']=commands[:3]
    coverage=dict(status='COVERAGE_MAP_VALIDATED',requirements=79,retention_cases=20,errors=[],rc02=dict(status='COMPLETE',cases=list('ABCDEFG'),layers=['domain','api','component','e2e']),core_nodes=[dict(suite=c['suite'],node_id=c['node_id']) for c in cases.values() if c['core_retention']])
    results=runner.read_native_results(inventory,{s:directory/'junit'/(s+'.xml') for s in runner.SUITES},
        backend_stdout=directory/'logs/backend.stdout.log')
    results.update(commands=commands[3:],artifacts=[])
    report=runner.aggregate_trial_report(binding,inventory,results,coverage)
    report['started_at']=start.isoformat();report['finished_at']=end.isoformat()
    write_json(directory/'report.json',report)
    reseal_release(directory,execution_id)


def reseal_release(directory, execution_id=None):
    report=json.loads((directory/'report.json').read_bytes())
    entries=[]
    for path in sorted(directory.rglob('*')):
        name=path.relative_to(directory).as_posix()
        if path.is_file() and name not in ('report.json','artifact-index.json','supplied-release-candidate.json'):
            entries.append(dict(ref(directory,name),type='native-junit' if name.endswith('.xml') else 'json' if name.endswith('.json') else 'evidence'))
    report['artifacts']=entries
    write_json(directory/'report.json',report)
    write_json(directory/'artifact-index.json',dict(schema_version=1,execution_id=execution_id or report['execution_id'],files=[*entries,dict(ref(directory,'report.json'),type='TrialAutomatedTestReport')]))


def acceptance(root, profile, *, tiny=False):
    directory=root/'data/trial-qualification';directory.mkdir(parents=True,exist_ok=True)
    gates_root=root/'config/trial-evidence';gates_root.mkdir(exist_ok=True)
    beginning=datetime(2025,12,1,tzinfo=timezone.utc)
    results={}
    for index,(gate,kind,capabilities) in enumerate(zip(GATES,KINDS,CAPS)):
        start=beginning+timedelta(minutes=index*2);end=start+timedelta(minutes=1)
        identity=str(UUID(int=index+1))
        receipt=dict(schema_version=1,kind='PAMTrialGateReceipt',gate=gate,operation_kind=kind,operation_id=identity,
            scope_sha256=profile.scope_sha256,rc_manifest_sha256=profile.rc_manifest_sha256,result='PASS',
            started_at=start.isoformat(),finished_at=end.isoformat(),capabilities={},artifacts=[])
        if index==0:
            release_evidence(profile,directory/'release',start,end,identity,tiny=tiny)
            names=['release/'+n for n in ('report.json','bindings.json','artifact-index.json','supplied-release-candidate.json')]
            receipt['capabilities']={'FULL_NATIVE_QUALIFICATION':dict(result='PASS',artifact='release/report.json')}
        else:
            prefix='operations/'+gate+'/'
            receipt['capabilities']={name:dict(result='PASS',artifact=prefix+'stdout.log') for name in capabilities}
            operation={k:v for k,v in receipt.items() if k not in ('artifacts','kind')}
            operation.update(kind='PAMTrialExecutedOperation',executed=True,diagnostic=False,exit_code=0)
            write_json(directory/(prefix+'operation.json'),operation)
            raw_file(directory,prefix+'stdout.log',b'actual harness observation fixture\n')
            raw_file(directory,prefix+'stderr.log',b'')
            names=[prefix+n for n in ('operation.json','stdout.log','stderr.log')]
        receipt['artifacts']=[ref(directory,n) for n in names]
        results[gate]=dict(result='PASS',evidence_sha256=write_json(gates_root/(gate+'.json'),receipt))
    return dict(schema_version=1,kind='TrialAcceptanceEvidenceV1',scope_sha256=profile.scope_sha256,
        rc_manifest_sha256=profile.rc_manifest_sha256,owner_decision_sha256=profile.authority['owner_decision_sha256'],gates=results,
        formal_gate5='BLOCKED_INDEPENDENT_COPY',formal_gate6='NOT_FORMALLY_PASSED',formal_gate7='NOT_FORMALLY_PASSED',production_authorized=False)


def refresh_gate(root,evidence,gate):
    directory=root/'data/trial-qualification'
    gates_root=root/'config/trial-evidence'
    receipt=json.loads((gates_root/(gate+'.json')).read_bytes())
    receipt['artifacts']=[ref(directory,r['path']) for r in receipt['artifacts']]
    evidence['gates'][gate]['evidence_sha256']=write_json(gates_root/(gate+'.json'),receipt)


def producer_reseal_release(profile, evidence):
    """Exercise the real sealed producer, retaining raw fixture files untouched."""
    directory=profile.data_root/'trial-qualification/release'
    report=json.loads((directory/'report.json').read_bytes())
    report['artifacts']=policy(profile)._artifact_entries(directory)
    write_json(directory/'report.json',report)
    write_json(directory/'artifact-index.json',dict(schema_version=1,execution_id=report['execution_id'],
        files=[*report['artifacts'],dict(ref(directory,'report.json'),type='TrialAutomatedTestReport')]))
    refresh_gate(profile.test_root,evidence,'TRIAL_G1_RELEASE')
    return report['artifacts']
