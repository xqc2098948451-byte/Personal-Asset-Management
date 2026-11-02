from copy import deepcopy
from types import SimpleNamespace
import importlib

import pytest


def scope():return importlib.import_module('pam.market.fund_live_scope')


def profile():
    from pam.config.trial_sources import confirmed_nav_codes
    mod=scope()
    return SimpleNamespace(profile_sha256=mod.BASE_PROFILE,rc_manifest_sha256=mod.BASE_RC,
        sources={'source01_codes':list(confirmed_nav_codes())})


def test_amendment_has_exact_cny_scope_and_cannot_change_month_or_other_sources():
    mod=scope(); value=mod.expected_manifest()
    assert len(value['nav_codes'])==58 and value['excluded_usd_count']==24
    assert value['source_jobs']==['fund-nav-refresh','fund-universe-refresh','purchase-constraint-refresh']
    for key in ('profile_sha256','month_sha256','nav_config_version','nav_codes','owner_request_sha256'):
        changed=deepcopy(value);changed[key]='FORGED'
        with pytest.raises(ValueError):mod.install_scope(changed)


def test_uninstalled_scope_preserves_old_job_then_exact_forward_amendment_only_changes_nav(monkeypatch):
    mod=scope();monkeypatch.setattr(mod,'_sealed',None)
    p=profile()
    original=dict(key='fund-nav-refresh',config_version=3,config={'codes':p.sources['source01_codes']},
        version_bindings={'trial-runtime':1,'source-activation':1},start_at='unchanged')
    assert mod.effective_job(p,original)==original
    mod.install_scope(mod.expected_manifest())
    changed=mod.effective_job(p,original)
    assert changed['config_version']==4 and len(changed['config']['codes'])==58
    assert changed['start_at']=='unchanged'and original['config_version']==3
    other=dict(original,key='bond-contract-refresh')
    assert mod.effective_job(p,other)==other
    p.profile_sha256='f'*64
    assert mod.effective_job(p,original)==original
