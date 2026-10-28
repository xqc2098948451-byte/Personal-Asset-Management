"""Static governance evidence: preserve published authority, never infer human gates."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from .test_frozen_requirements import release_module

REPO = Path(__file__).resolve().parents[3]
SEAL = REPO / 'docs/implementation/evidence/WU-041/frozen-governance.json'


def test_published_manual_governance_and_archived_framework_are_unchanged():
    seal = json.loads(SEAL.read_text(encoding='utf-8'))
    checked = release_module().validate_governance_evidence(seal, REPO)
    assert checked['errors'] == []
    assert checked['governance_mode'] == 'MANUAL_GIT_GOVERNANCE'
    assert checked['framework_role'] == 'ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE'
    assert checked['research_role'] == 'EVOLVING_RESEARCH_KNOWLEDGE_BASE'
    assert checked['formal_gate1'] == 'NOT_CLAIMED'
    assert checked['human_gates'] == {'gate5': 'BLOCKED_INDEPENDENT_COPY', 'gate8': 'NOT_CLAIMED', 'gate9': 'NOT_CLAIMED'}


@pytest.mark.parametrize('field,value', [
    ('governance_mode', 'FRAMEWORK_AUTHORIZED'),
    ('framework_role', 'SYNCED_AUTHORIZED_COMPLETE'),
    ('research_role', 'PRODUCT_REQUIREMENTS_AUTHORITY'),
    ('formal_gate1', 'PASS'),
    ('human_gates', {'gate5': 'PASS', 'gate8': 'PASS', 'gate9': 'PASS'}),
])
def test_no_automatic_or_human_gate_authority_can_be_forged(field, value):
    seal = json.loads(SEAL.read_text(encoding='utf-8'))
    seal[field] = value
    checked = release_module().validate_governance_evidence(seal, REPO)
    assert checked['errors']
    assert checked['status'] == 'FAIL'


@pytest.mark.parametrize('path', ['docs/BUSINESS_BASELINE.md', 'docs/FRONTEND_BASELINE.md',
    'docs/PROJECT_GOVERNANCE.md', 'docs/INVESTMENT_RESEARCH.md', '.gpt-codex/STATE.md'])
def test_unpublished_baseline_research_or_archived_evidence_change_is_rejected(tmp_path, path):
    # This is a disposable checker input, never a change to repository authority.
    source = tmp_path / path
    source.parent.mkdir(parents=True, exist_ok=True)
    original = b'reviewed-frozen-authority\n'
    source.write_bytes(original + b'UNREVIEWED_CHANGE')
    seal = json.loads(SEAL.read_text(encoding='utf-8'))
    seal['files_sha256'] = {path: sha256(original).hexdigest()}
    checked = release_module().validate_governance_evidence(seal, tmp_path)
    assert checked['status'] == 'FAIL'
    assert checked['errors']


@pytest.fixture
def publication_copy(tmp_path, monkeypatch):
    module=release_module()
    seal=json.loads(SEAL.read_text(encoding='utf-8'))
    for relative in seal['files_sha256']:
        target=tmp_path/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(REPO/relative,target)
    original=module._published_governance_blob
    monkeypatch.setattr(module,'_published_governance_blob',lambda repo,commit,path:original(REPO,commit,path))
    return module,seal,tmp_path


@pytest.mark.parametrize('progress,first,second', [('40/44','INTEGRATED_COMPLETE_TRIAL_PROFILE','PENDING'),
    ('41/44','INTEGRATED_COMPLETE_TRIAL_PROFILE','INTEGRATED_COMPLETE_TRIAL_PROFILE')])
def test_legitimate_trial_progress_publication_preserves_normative_authority(publication_copy,progress,first,second):
    module,seal,repo=publication_copy
    mma=repo/'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml'
    data=json.loads(mma.read_text(encoding='utf-8'))
    data['wu041_wu042_trial_completion_publication']=dict(kind='TRIAL_COMPLETION_PUBLICATION',profile='trial',
        progress=progress,WU041=first,WU042=second,formal_gate1='NOT_CLAIMED',formal_gate5='BLOCKED_INDEPENDENT_COPY',
        gate8='OWNER_ONLY_UNCLAIMED',gate9='PRODUCTION_NOT_AUTHORIZED',production_authorized=False,
        baselines=dict(product=11,architecture=25,plan=22,frontend=4))
    mma.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    for relative in ('docs/implementation/IMPLEMENTATION_MANIFEST.md','docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md'):
        path=repo/relative
        original=path.read_text(encoding='utf-8')
        path.write_text(f'## WU041/WU042 trial publication/status\n\n当前 trial 进度 {progress}；formal_gate1=NOT_CLAIMED，Gate5=BLOCKED_INDEPENDENT_COPY，Gate8/9仍未授予。\n\n'+original,encoding='utf-8')
    checked=module.validate_governance_evidence(seal,repo)
    assert checked['errors']==[]
    assert checked['status']=='STATIC_GOVERNANCE_EVIDENCE_VALIDATED'


@pytest.mark.parametrize('fault',['unknown_key','duplicate_key','changed_schema','rewritten_normative','wrong_version','formal_gate_pass','nested_formal_gate_pass','wrong_top_level_type','wrong_count','count_without_completion'])
def test_current_publication_cannot_smuggle_unpublished_rules_or_fake_gates(publication_copy,fault):
    module,seal,repo=publication_copy
    path=repo/'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml'
    data=json.loads(path.read_text(encoding='utf-8'))
    if fault=='unknown_key':data['unreviewed_extra_authority']={}
    elif fault=='changed_schema':data['contract_schema']['additional_top_level_keys_allowed']=True
    elif fault=='rewritten_normative':data['authority']={'mode':'FRAMEWORK_AUTHORIZED'}
    else:
        overlay=dict(progress='40/44',WU041='INTEGRATED_COMPLETE_TRIAL_PROFILE',WU042='PENDING',formal_gate5='BLOCKED_INDEPENDENT_COPY')
        if fault=='wrong_version':overlay['baselines']=dict(product=999,architecture=25,plan=22,frontend=4)
        if fault=='formal_gate_pass':overlay['formal_gate5']='PASS'
        if fault=='nested_formal_gate_pass':overlay['trial_gates']={'formal_gate5':'PASS'}
        if fault=='wrong_count':overlay['progress']='44/44'
        if fault=='count_without_completion':overlay['WU041']='PENDING'
        data['wu041_wu042_trial_completion_publication']=overlay
    raw=json.dumps(data,ensure_ascii=False)
    if fault=='duplicate_key':raw=raw[:-1]+',"authority":{}}'
    if fault=='wrong_top_level_type':raw='[]'
    path.write_text(raw,encoding='utf-8')
    checked=module.validate_governance_evidence(seal,repo)
    assert checked['status']=='FAIL'
    assert checked['errors']


@pytest.mark.parametrize('field',['formal_gate6_7','formal_gate6','formal_gate7','MMA_PREDEPLOY'])
def test_trial_local_acceptance_does_not_grant_formal_ui_fault_or_predeploy_gates(field):
    assert release_module()._trial_metadata_errors({field:'PASS'})
