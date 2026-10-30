from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from types import SimpleNamespace
import pytest


def encode(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':')).encode()


@pytest.fixture
def amended(tmp_path):
    from pam.config.trial_sources import POLICY, OWNER_INSTRUCTION_SHA256
    config=tmp_path/'config'; records=config/'records'; history=config/'trial-source-history'
    records.mkdir(parents=True);history.mkdir()
    def save(root,name,value):
        p=root/name;raw=encode(value);p.write_bytes(raw);return dict(path=p.relative_to(config).as_posix(),sha256=sha256(raw).hexdigest(),size=len(raw))
    from pam.config.trial_v2 import scope_sha256,contract_sha256
    predecessor=dict(schema_version=2,kind='PAMTrialProfileV2',phase='observation',binding={'rc_manifest_sha256':'3'*64},data={},jobs=[],sources={},providers={},backup={},monitor={},limits={},admission={'policy':'NON_PRODUCTION_STAGED_TRIAL_V2'},carry={})
    prior_scope=scope_sha256(predecessor);predecessor['authority']={'scope_sha256':prior_scope}
    prior_contract=contract_sha256(predecessor)
    event=dict(schema_version=3,profile='TRIAL_MONTH_V2',test_root='/home/pamtest/pam-wu040',profile_sha256='1'*64,scope_sha256=prior_scope,rc_manifest_sha256='3'*64,acceptance_evidence_sha256='4'*64,owner_decision_sha256='5'*64,starts_at='2026-10-29T16:08:51.590327+00:00',expires_at='2026-11-29T16:08:51.590327+00:00',timezone='Asia/Shanghai',state='RUNNING',contract_sha256=prior_contract)
    start=save(config,'trial-start.json',event);lifetime=save(config,'test-lifetime.json',event)
    acceptance=save(config,'trial-acceptance.json',{'old':True})
    old_profile=save(history,'base-profile.json',predecessor)
    carry=dict(report_sha256='7'*64,scope_sha256=prior_scope,contract_sha256=prior_contract,rc_manifest_sha256='3'*64,profile_sha256=old_profile['sha256'],current_revision_sha256='8'*64,personal_backup_id='00000000-0000-4000-8000-000000000001',market_backup_id='00000000-0000-4000-8000-000000000002',snapshot_id='00000000-0000-4000-8000-000000000003',source_snapshot_sha256='9'*64,personal_hash='a'*64,market_hash='b'*64)
    manifest=dict(schema_version=1,kind='PAMTrialConfirmedSourcesAmendment',owner_instruction_sha256=OWNER_INSTRUCTION_SHA256,catalog_sha256=__import__('pam.config.trial_sources',fromlist=['CATALOG_SHA256']).CATALOG_SHA256,new_rc_manifest_sha256='d'*64,base=dict(scope_sha256=prior_scope,contract_sha256=prior_contract,rc_manifest_sha256='3'*64,profile_sha256=old_profile['sha256'],profile=old_profile,start=start,lifetime=lifetime,acceptance=acceptance),backup_carry=carry,cadence=dict(timezone='Asia/Shanghai',start_hour=8,end_hour=19,max_opportunities_per_day=12,grace_seconds=900))
    path=records/'source-activation-manifest.json';raw=encode(manifest);path.write_bytes(raw)
    profile=SimpleNamespace(config_root=config,scope_sha256='e'*64,contract_sha256='f'*64,rc_manifest_sha256='d'*64,admission=dict(policy=POLICY,records_root=str(records),source_activation=dict(path='source-activation-manifest.json',sha256=sha256(raw).hexdigest(),size=len(raw))))
    return profile,manifest,path


def rewrite(profile,path,value):
    raw=encode(value);path.write_bytes(raw);profile.admission['source_activation'].update(sha256=sha256(raw).hexdigest(),size=len(raw))


def test_scope_amendment_keeps_original_month_and_backup_binding(amended):
    from pam.config.trial_sources import source_amendment,validated_backup_carry,amended_lifetime_window
    p,m,_=amended
    assert source_amendment(p)['base']==m['base']
    assert validated_backup_carry(p)==m['backup_carry']
    event=json.loads((p.config_root/'test-lifetime.json').read_bytes());window=amended_lifetime_window(p,event)
    assert window.starts_at==datetime(2026,10,29,16,8,51,590327,tzinfo=timezone.utc)
    assert window.expires_at==datetime(2026,11,29,16,8,51,590327,tzinfo=timezone.utc)


def test_amendment_rejects_even_semantically_equal_rewritten_start(amended):
    from pam.config.trial_sources import source_amendment
    p,_,_=amended;f=p.config_root/'trial-start.json';f.write_bytes(f.read_bytes()+b'\n')
    with pytest.raises(ValueError):source_amendment(p)


def test_amendment_rejects_changed_month_even_when_both_refs_resealed(amended):
    from pam.config.trial_sources import source_amendment
    p,m,path=amended;event=json.loads((p.config_root/'trial-start.json').read_bytes());event['expires_at']='2026-12-29T16:08:51.590327+00:00'
    for key,name in [('start','trial-start.json'),('lifetime','test-lifetime.json')]:
        raw=encode(event);(p.config_root/name).write_bytes(raw);m['base'][key].update(sha256=sha256(raw).hexdigest(),size=len(raw))
    rewrite(p,path,m)
    with pytest.raises(ValueError):source_amendment(p)


@pytest.mark.parametrize('field', ['new_rc_manifest_sha256','owner_instruction_sha256'])
def test_amendment_rejects_wrong_authority_or_new_code(amended,field):
    from pam.config.trial_sources import source_amendment
    p,m,path=amended;m[field]='0'*64;rewrite(p,path,m)
    with pytest.raises(ValueError):source_amendment(p)


def test_backup_carry_requires_all_exact_fields(amended):
    from pam.config.trial_sources import validated_backup_carry
    p,m,path=amended;del m['backup_carry']['market_hash'];rewrite(p,path,m)
    with pytest.raises(ValueError):validated_backup_carry(p)


def test_legacy_profile_has_no_source_backup_carry():
    from pam.config.trial_sources import validated_backup_carry
    assert validated_backup_carry(SimpleNamespace(admission={'policy':'NON_PRODUCTION_STAGED_TRIAL_V2'})) is None
