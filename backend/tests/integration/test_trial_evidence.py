"""Admission consumes executed raw evidence, never a PASS label alone."""
from datetime import datetime, timezone
from hashlib import sha256
import json

import pytest

from tests.integration.test_trial_profile import trial_layout, write_json


@pytest.mark.parametrize('contradictory', [False, True])
def test_empty_pass_wrappers_cannot_write_start(trial_layout, contradictory):
    from pam.config.trial_lifecycle import REQUIRED_GATES, commit_trial_start
    from pam.config.trial_profile import load_trial_profile
    root, _ = trial_layout
    p = load_trial_profile(root / 'config', root)
    gates = {}
    for gate in REQUIRED_GATES:
        record = dict(gate=gate, scope_sha256=p.scope_sha256,
                      rc_manifest_sha256=p.rc_manifest_sha256, result='PASS')
        if contradictory and gate == 'TRIAL_G1_RELEASE':
            record.update(status='NOT_RUN', execution_id=None, report={'status':'FAIL'}, artifacts=[])
        gates[gate] = dict(result='PASS', evidence_sha256=write_json(
            root / 'config/trial-evidence' / (gate + '.json'), record))
    evidence = dict(schema_version=1, kind='TrialAcceptanceEvidenceV1', scope_sha256=p.scope_sha256,
        rc_manifest_sha256=p.rc_manifest_sha256, owner_decision_sha256=p.authority['owner_decision_sha256'],
        gates=gates, formal_gate5='BLOCKED_INDEPENDENT_COPY', formal_gate6='NOT_FORMALLY_PASSED',
        formal_gate7='NOT_FORMALLY_PASSED', production_authorized=False)
    with pytest.raises(ValueError):
        commit_trial_start(p, evidence, clock=lambda: datetime(2026,10,28,tzinfo=timezone.utc))
    assert not (root / 'config/trial-start.json').exists()
    assert not (root / 'config/test-lifetime.json').exists()


def test_complete_bound_evidence_and_replay_keep_same_start(trial_layout):
    from pam.config.trial_lifecycle import commit_trial_start
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    now=datetime(2026,10,28,tzinfo=timezone.utc)
    first=commit_trial_start(p,e,clock=lambda:now)
    assert first==commit_trial_start(p,e,clock=lambda:now)
    target=root/'data/trial-qualification/release/logs/backend.stdout.log'
    target.write_bytes(b'changed after acceptance')
    with pytest.raises(ValueError):commit_trial_start(p,e,clock=lambda:now)


@pytest.mark.parametrize('fault', ['not_run','fail','execution','host','fingerprint','source','tree','supplied',
    'missing_command','failed_command','extra_command','missing_node','extra_node','skip','coverage','rc02',
    'empty_capability','wrong_operation','diagnostic','not_executed','future','naive','reorder','unknown_key'])
def test_relabelled_or_incomplete_actual_evidence_rejects_before_start(trial_layout,fault):
    from pam.config.trial_lifecycle import commit_trial_start
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,refresh_gate,reseal_release
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    base=root/'data/trial-qualification';gates_root=root/'config/trial-evidence';g1='TRIAL_G1_RELEASE';g2='TRIAL_G2_RUNTIME'
    report=json.loads((base/'release/report.json').read_bytes())
    if fault=='not_run':report['status']='NOT_RUN'
    elif fault=='fail':report['status']='FAIL'
    elif fault=='execution':report['execution_id']='00000000-0000-0000-0000-000000000009'
    elif fault=='host':report['bindings']['host_verified']=False
    elif fault=='fingerprint':report['bindings']['after_sha256']='a'*64
    elif fault in ('source','tree','supplied'):
        path=base/'release/bindings.json';binding=json.loads(path.read_bytes())
        binding['before'][{'source':'source_commit','tree':'source_tree','supplied':'supplied_manifest_sha256'}[fault]]='0'*(64 if fault=='supplied' else 40)
        write_json(path,binding)
    elif fault=='missing_command':report['commands'].pop()
    elif fault=='failed_command':report['commands'][0]['exit_code']=1
    elif fault=='extra_command':report['commands'].append(report['commands'][0])
    elif fault=='missing_node':report['results'].pop()
    elif fault=='extra_node':report['results'].append(report['results'][0])
    elif fault=='skip':report['results'][0]['outcome']='skipped'
    elif fault=='coverage':report['coverage']['requirements']=78
    elif fault=='rc02':report['coverage']['rc02']['cases'].pop()
    else:
        path=gates_root/(g2+'.json');receipt=json.loads(path.read_bytes())
        if fault=='empty_capability':receipt['capabilities']={}
        elif fault=='wrong_operation':receipt['operation_kind']='SOURCE_CYCLE'
        elif fault=='future':receipt['finished_at']='2099-01-01T00:00:00+00:00'
        elif fault=='naive':receipt['started_at']='2025-12-01T00:02:00'
        elif fault=='reorder':receipt['started_at']='2025-12-01T00:00:30+00:00'
        elif fault=='unknown_key':receipt['status']='NOT_RUN'
        else:
            op=base/'operations'/g2/'operation.json';data=json.loads(op.read_bytes())
            data['diagnostic' if fault=='diagnostic' else 'executed']=fault=='diagnostic';write_json(op,data)
        write_json(path,receipt);refresh_gate(root,e,g2)
    write_json(base/'release/report.json',report);reseal_release(base/'release');refresh_gate(root,e,g1)
    with pytest.raises(ValueError):commit_trial_start(p,e,clock=lambda:datetime(2026,10,28,tzinfo=timezone.utc))
    assert not (root/'config/trial-start.json').exists()


@pytest.mark.parametrize('name',['report.json','bindings.json','artifact-index.json','logs/backend.stdout.log','junit/backend.xml'])
@pytest.mark.parametrize('action',['mutate','missing'])
def test_raw_artifact_bytes_are_required(trial_layout,name,action):
    from pam.config.trial_lifecycle import commit_trial_start
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    path=root/'data/trial-qualification/release'/name
    if action=='mutate':path.write_bytes(b'changed')
    else:path.unlink()
    with pytest.raises(ValueError):commit_trial_start(p,e,clock=lambda:datetime(2026,10,28,tzinfo=timezone.utc))
    assert not (root/'config/trial-start.json').exists()


def test_selected_command_cannot_claim_full_execution(trial_layout):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,reseal_release,refresh_gate
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    path=root/'data/trial-qualification/release/report.json';r=json.loads(path.read_bytes())
    r['commands'][0]['argv']=['python','-m','pytest','tests/test_one.py']
    write_json(path,r);reseal_release(path.parent);refresh_gate(root,e,'TRIAL_G1_RELEASE')
    with pytest.raises(ValueError):_acceptance_hash(p,e)


def test_coverage_counts_cannot_replace_mapped_native_cases(trial_layout):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p,tiny=True)
    # The old tiny fixture asserted 79/A-T/RC02 but had only six native cases.
    report=json.loads((root/'data/trial-qualification/release/report.json').read_bytes())
    assert len(report['results']) < 10
    with pytest.raises(ValueError):_acceptance_hash(p,e)


def test_profile_requires_sealed_qualification_maps(trial_layout):
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.test_trial_profile import seal_profile
    root,raw=trial_layout
    path=root/'releases/rc/rc-manifest.json';seal=json.loads(path.read_bytes())
    seal['files']=[r for r in seal['files'] if not r['path'].startswith('docs/')]
    raw['binding']['rc_manifest_sha256']=write_json(path,seal);seal_profile(root,raw)
    with pytest.raises(ValueError):load_trial_profile(root/'config',root)


@pytest.mark.parametrize('fault',['traversal','duplicate_index','unknown_index','duplicate_json','oversize_json','oversize_raw','aggregate_limit','empty_raw','wrong_scope','wrong_rc','native_skip','native_extra','native_missing','wrong_permissions','symlink'])
def test_private_bounded_native_evidence_rejects_unsafe_inputs(trial_layout,monkeypatch,fault):
    from pam.config import trial_evidence as module
    from pam.config.trial_lifecycle import commit_trial_start
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,reseal_release,refresh_gate
    from pathlib import Path
    import os
    from types import SimpleNamespace
    import xml.etree.ElementTree as ET
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    data=root/'data/trial-qualification';g1='TRIAL_G1_RELEASE';g2='TRIAL_G2_RUNTIME'
    gate=root/'config/trial-evidence'/(g1+'.json')
    index_path=data/'release/artifact-index.json';index=json.loads(index_path.read_bytes())
    if fault in ('traversal','duplicate_index','unknown_index'):
        if fault=='traversal':index['files'][0]['path']='../report.json'
        elif fault=='duplicate_index':index['files'].append(index['files'][0])
        else:index['extra']='PASS'
        write_json(index_path,index);refresh_gate(root,e,g1)
    elif fault=='duplicate_json':
        raw=gate.read_bytes().replace(b'"schema_version": 1',b'"schema_version": 1, "schema_version": 1')
        gate.write_bytes(raw);e['gates'][g1]['evidence_sha256']=sha256(raw).hexdigest()
    elif fault in ('oversize_json','oversize_raw'):
        path=data/('release/report.json' if fault=='oversize_json' else 'operations/'+g2+'/stdout.log')
        with path.open('r+b') as stream:stream.truncate((module.JSON_LIMIT if fault=='oversize_json' else module.RAW_LIMIT)+1)
        target=g1 if fault=='oversize_json' else g2
        receipt_path=root/'config/trial-evidence'/(target+'.json');r=json.loads(receipt_path.read_bytes())
        for item in r['artifacts']:
            if item['path']==path.relative_to(data).as_posix():item['size']=path.stat().st_size
        e['gates'][target]['evidence_sha256']=write_json(receipt_path,r)
    elif fault=='aggregate_limit':monkeypatch.setattr(module,'TOTAL_LIMIT',32)
    elif fault=='empty_raw':
        (data/'operations'/g2/'stdout.log').write_bytes(b'');refresh_gate(root,e,g2)
    elif fault in ('wrong_scope','wrong_rc'):
        r=json.loads(gate.read_bytes());r['scope_sha256' if fault=='wrong_scope' else 'rc_manifest_sha256']='0'*64
        e['gates'][g1]['evidence_sha256']=write_json(gate,r)
    elif fault.startswith('native_'):
        path=data/'release/junit/backend.xml';xml=ET.fromstring(path.read_bytes());node=next(xml.iter('testcase'))
        if fault=='native_skip':ET.SubElement(node,'skipped',message='not allowed')
        elif fault=='native_extra':ET.SubElement(xml,'testcase',classname='unknown',name='test_extra')
        else:xml.remove(node)
        path.write_bytes(ET.tostring(xml));reseal_release(data/'release');refresh_gate(root,e,g1)
    elif fault=='wrong_permissions':
        monkeypatch.setattr(module,'os',SimpleNamespace(name='posix',O_RDONLY=os.O_RDONLY,O_NOFOLLOW=getattr(os,'O_NOFOLLOW',0),
            open=os.open,fdopen=os.fdopen,fstat=lambda fd:SimpleNamespace(st_mode=0o100644,st_size=os.fstat(fd).st_size,st_uid=0)))
    else:
        original=Path.is_symlink;bad=data/'release/report.json'
        monkeypatch.setattr(Path,'is_symlink',lambda self:self==bad or original(self))
    with pytest.raises(ValueError):commit_trial_start(p,e,clock=lambda:datetime(2026,10,28,tzinfo=timezone.utc))
    assert not (root/'config/trial-start.json').exists()


def test_large_real_shape_report_is_bounded_but_not_limited_to_64k(trial_layout):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    assert (root/'data/trial-qualification/release/report.json').stat().st_size>65536
    assert len(_acceptance_hash(p,e))==64


@pytest.mark.parametrize('fault',['tools','environment'])
def test_native_command_context_cannot_contradict_verified_binding(trial_layout,fault):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,reseal_release,refresh_gate
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    path=root/'data/trial-qualification/release/report.json';r=json.loads(path.read_bytes())
    if fault=='tools':r['commands'][0]['tool_versions']={'python':'unverified'}
    else:r['commands'][0]['synthetic_env']['PAM_ENVIRONMENT']='production'
    write_json(path,r);reseal_release(path.parent);refresh_gate(root,e,'TRIAL_G1_RELEASE')
    with pytest.raises(ValueError):_acceptance_hash(p,e)


def test_supplied_manifest_may_itself_be_indexed_by_actual_runner(trial_layout):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,refresh_gate,ref
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    directory=root/'data/trial-qualification/release';path=directory/'report.json'
    report=json.loads(path.read_bytes())
    report['artifacts'].append(dict(ref(directory,'supplied-release-candidate.json'),type='json'))
    write_json(path,report)
    write_json(directory/'artifact-index.json',dict(schema_version=1,execution_id=report['execution_id'],
        files=[*report['artifacts'],dict(ref(directory,'report.json'),type='TrialAutomatedTestReport')]))
    refresh_gate(root,e,'TRIAL_G1_RELEASE')
    assert len(_acceptance_hash(p,e))==64


def test_actual_producer_consumer_preserves_unindexed_debug_payloads(trial_layout):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,producer_reseal_release,raw_file
    import os
    import stat
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    release=p.data_root/'trial-qualification/release'
    debug=release/'pytest/retained-negative-payloads';debug.mkdir(parents=True)
    large=debug/'oversize.log'
    with large.open('wb') as stream:stream.truncate(64*1024*1024+1)
    large.chmod(0o600)
    for name,mode in [('test-tool-0700',0o700),('test-tool-0755',0o755)]:
        path=debug/name;path.write_bytes(b'#!/bin/sh\nexit 0\n');path.chmod(mode)
        if os.name=='posix':assert stat.S_IMODE(path.stat().st_mode)==mode
    def snapshot():
        result={}
        for path in debug.iterdir():
            with path.open('rb') as stream:
                value=sha256()
                while chunk:=stream.read(1024*1024):value.update(chunk)
            result[path.name]=(path.stat().st_size,stat.S_IMODE(path.stat().st_mode),value.hexdigest())
        return result
    before=snapshot()
    for case in 'ABCDEFG':raw_file(release,f'fixtures/{case}/rc02.scratch.sqlite3',b'synthetic fixture DB bytes '+case.encode())
    raw_file(release,'browser-artifacts/.last-run.json',b'{"status":"passed"}')
    raw_file(release,'fixtures/A/private-fixture.json',b'{"password":"test-only-private"}')
    artifacts=producer_reseal_release(p,e)
    assert len(_acceptance_hash(p,e))==64
    names={entry['path'] for entry in artifacts}
    assert not any(name.startswith('pytest/') for name in names)
    assert not any(name.endswith('private-fixture.json') for name in names)
    assert {f'fixtures/{case}/rc02.scratch.sqlite3' for case in 'ABCDEFG'}<=names
    assert 'browser-artifacts/.last-run.json' in names
    assert snapshot()==before


@pytest.mark.parametrize('name',['pytest/negative-payload.bin','default.scratch.sqlite3','fixtures/A/private-fixture.json','fixtures/H/rc02.scratch.sqlite3','browser-artifacts/identity.txt','browser-artifacts/IDENTITY','browser-artifacts/Identity.TxT','browser-artifacts/PRIVATE-FIXTURE.JSON'])
def test_consumer_refuses_nonqualification_index_members(trial_layout,name):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,raw_file,refresh_gate,ref
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    release=p.data_root/'trial-qualification/release'
    extra=raw_file(release,name,b'unrelated debug payload')
    path=release/'report.json';report=json.loads(path.read_bytes())
    report['artifacts'].append(dict(extra,type='json' if name.endswith('.json') else 'evidence'))
    write_json(path,report)
    write_json(release/'artifact-index.json',dict(schema_version=1,execution_id=report['execution_id'],
        files=[*report['artifacts'],dict(ref(release,'report.json'),type='TrialAutomatedTestReport')]))
    refresh_gate(root,e,'TRIAL_G1_RELEASE')
    with pytest.raises(ValueError,match='qualification'):_acceptance_hash(p,e)


@pytest.mark.parametrize('name',['logs/backend.stdout.log','junit/backend.xml'])
@pytest.mark.parametrize('fault',['missing','mutated','duplicate_index'])
def test_actual_producer_does_not_relax_required_native_artifacts(trial_layout,name,fault):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance,producer_reseal_release,refresh_gate
    root,_=trial_layout;p=load_trial_profile(root/'config',root);e=acceptance(root,p)
    release=p.data_root/'trial-qualification/release'
    producer_reseal_release(p,e)
    assert len(_acceptance_hash(p,e))==64
    if fault=='missing':(release/name).unlink()
    elif fault=='mutated':(release/name).write_bytes(b'changed native artifact')
    else:
        path=release/'artifact-index.json';index=json.loads(path.read_bytes())
        index['files'].append(next(entry for entry in index['files'] if entry['path']==name))
        write_json(path,index);refresh_gate(root,e,'TRIAL_G1_RELEASE')
    with pytest.raises(ValueError):_acceptance_hash(p,e)


@pytest.mark.parametrize('fault', ['xpass', 'missing', 'duplicate', 'extra'])
def test_bound_native_terminal_status_is_rechecked_at_admission(trial_layout, fault):
    from pam.config.trial_lifecycle import _acceptance_hash
    from pam.config.trial_profile import load_trial_profile
    from tests.integration.trial_evidence_fixture import acceptance, reseal_release, refresh_gate
    root, _ = trial_layout
    profile = load_trial_profile(root / 'config', root)
    evidence = acceptance(root, profile)
    directory = root / 'data/trial-qualification/release'
    path = directory / 'logs/backend.stdout.log'
    lines = path.read_text(encoding='utf-8').splitlines()
    index = next(i for i, line in enumerate(lines) if ' PASSED ' in line)
    if fault == 'xpass': lines[index] = lines[index].replace(' PASSED ', ' XPASS ', 1)
    elif fault == 'missing': lines.pop(index)
    elif fault == 'duplicate': lines.append(lines[index])
    else: lines.append('tests/alien.py::test_extra PASSED [100%]')
    raw = ('\n'.join(lines) + '\n').encode('utf-8')
    path.write_bytes(raw)
    report = json.loads((directory / 'report.json').read_bytes())
    report['commands'][0]['stdout_sha256'] = sha256(raw).hexdigest()
    write_json(directory / 'report.json', report)
    reseal_release(directory); refresh_gate(root, evidence, 'TRIAL_G1_RELEASE')
    with pytest.raises(ValueError, match='Raw JUnit differs'):
        _acceptance_hash(profile, evidence)
    assert not (root / 'config/trial-start.json').exists()
