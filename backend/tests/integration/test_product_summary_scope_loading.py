"""Every new native process discovers the independent scope via the real loader."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tests.integration.test_trial_profile import trial_layout, write_json
from tests.collector.test_retention_foundation import env,market_template


CHILD = r'''
from hashlib import sha256
import json,os,sys
from pathlib import Path
from pam.config import trial_profile as trial
from pam.market import fund_product_summary_scope as scope
root=Path(sys.argv[1]);mode=sys.argv[2];config=root/'config'
raw=(config/'trial-profile.json').read_bytes();data=json.loads(raw)
# Match the existing synthetic, fully sealed fixture without replacing its
# profile loader or installing the new scope by hand in this process.
trial.APPROVED_ROOT=str(root);trial.RUNNING_RELEASE=Path(data['binding']['release_root'])
trial.APPROVED_ORIGIN=data['binding']['https_origin'];trial.APPROVED_UID=os.getuid() if hasattr(os,'getuid') else 0
trial.APPROVED_AUTHORITY={k:v for k,v in json.loads((config/'trial-authority.json').read_bytes()).items() if k!='scope_sha256'}
if mode!='profile_mismatch':
    scope.BASE_PROFILE=sha256(raw).hexdigest();scope.BASE_RC=data['binding']['rc_manifest_sha256']
assert not scope.enabled()
if mode in ('invalid','profile_mismatch'):
    try:trial.load_trial_profile(config,root)
    except ValueError:pass
    else:raise AssertionError('invalid independent scope was accepted')
    assert not scope.enabled()
else:
    profile=trial.load_trial_profile(config,root)
    assert scope.enabled(profile)==(mode!='missing')
    assert len(scope.effective_jobs(profile))==len(profile.jobs)+(mode!='missing')
    if mode in ('deleted','changed'):
        path=config/'fund-product-summaries-v1.json'
        if mode=='deleted':path.unlink()
        else:path.write_bytes(path.read_bytes()+b' ')
        try:trial.load_trial_profile(config,root)
        except ValueError:pass
        else:raise AssertionError('installed independent scope changed silently')
print('scope-loader-ok')
'''


@pytest.mark.parametrize('case',['present','missing','deleted','changed','duplicate','oversize','directory','symlink','profile_mismatch'])
def test_real_profile_loader_discovers_and_fences_scope_in_fresh_process(trial_layout,monkeypatch,case):
    from pam.market import fund_product_summary_scope as scope
    root,profile=trial_layout
    if case!='profile_mismatch':
        monkeypatch.setattr(scope,'BASE_PROFILE',sha256((root/'config/trial-profile.json').read_bytes()).hexdigest())
        monkeypatch.setattr(scope,'BASE_RC',profile['binding']['rc_manifest_sha256'])
    path=root/'config/fund-product-summaries-v1.json'
    if case!='missing':write_json(path,scope.expected_manifest())
    if case=='duplicate':path.write_text('{"kind":"PAMFundProductSummariesV1",'+path.read_text(encoding='utf-8')[1:],encoding='utf-8')
    if case=='oversize':path.write_bytes(b' '*65537)
    if case=='directory':path.unlink();path.mkdir()
    if case=='symlink':
        target=path.with_name('reviewed-scope.json');path.rename(target)
        try:path.symlink_to(target)
        except OSError:pytest.skip('temporary symlink creation is unavailable')
    mode='invalid' if case in ('duplicate','oversize','directory','symlink') else case
    result=subprocess.run([sys.executable,'-c',CHILD,str(root),mode],cwd=Path(__file__).resolve().parents[2],
        capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stdout+result.stderr
    assert result.stdout.strip()=='scope-loader-ok'


def test_first_health_call_loads_scope_before_reading_sources(env,trial_layout,monkeypatch):
    from types import SimpleNamespace
    from pam.api import system_health
    from pam.config.trial_profile import load_trial_profile
    from pam.jobs.models import SystemSetting
    from pam.market import fund_product_summary_scope as scope
    root,profile=trial_layout
    monkeypatch.setattr(scope,'_sealed',None);monkeypatch.setattr(scope,'_config_binding',None)
    monkeypatch.setattr(scope,'BASE_PROFILE',sha256((root/'config/trial-profile.json').read_bytes()).hexdigest())
    monkeypatch.setattr(scope,'BASE_RC',profile['binding']['rc_manifest_sha256'])
    write_json(root/'config/fund-product-summaries-v1.json',scope.expected_manifest())
    SystemSetting.objects.create(key=scope.SETTING_KEY,version=1,value=scope.expected_manifest())
    def collection():
        load_trial_profile(root/'config',root)
        return None
    monkeypatch.setattr(system_health,'_confirmed_collection',collection)
    monkeypatch.setattr(system_health.job_health,'read_health',lambda:SimpleNamespace(database='HEALTHY',database_bytes=0,write_elapsed_ms=0))
    for name in ('_scheduler','_confirmations','_snapshot','backup_health','storage_health'):
        monkeypatch.setattr(system_health,name,lambda *args:{})
    for name in ('maintenance','retention_health'):
        monkeypatch.setattr(system_health,name,lambda:{})
    monkeypatch.setattr('pam.api.yield_health.read_yield_health',lambda:{})
    assert not scope.enabled()
    result=system_health.read_system_health(1)
    assert scope.enabled()
    assert any(row['identifier']=='EID_PRODUCT_SUMMARIES' for row in result['collectors']['sources'])
