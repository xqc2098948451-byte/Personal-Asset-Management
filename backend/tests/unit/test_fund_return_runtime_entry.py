from types import SimpleNamespace
from datetime import datetime,timezone,timedelta
import pytest
from pam.market import fund_return_scope as scope


def test_cached_original_profile_loader_sees_return_scope_before_validating_jobs(monkeypatch,tmp_path):
    from pam.market import fund_product_summary_entry as entry
    from pam.jobs import collection_scope
    calls=[]
    monkeypatch.setattr(collection_scope,'load_from_config',lambda root:calls.append('collection'))
    monkeypatch.setattr(scope,'load_from_config',lambda root:calls.append('returns'))
    monkeypatch.setattr(entry.scope,'load_from_config',lambda root,profile:calls.append('products'))
    def old(*args):
        assert calls==['collection','returns']
        calls.append('original');return object()
    module=SimpleNamespace(load_trial_profile=old)
    entry.install_profile_loader(module)(tmp_path,tmp_path)
    assert calls==['collection','returns','original','products']


def test_new_report_hosts_are_only_available_in_approved_report_worker(monkeypatch):
    from pam.market.host_admission import _key
    from pam.jobs.collection_context import worker_context
    monkeypatch.setattr(scope,'_value',None)
    hosts=['workplace.vanguard.com','personal1.vanguard.com','www.invesco.com',
           'dng-api.invesco.com','www.safe.gov.cn']
    for host in hosts:
        with pytest.raises(ValueError):_key(host)
    scope.install_scope(scope.expected_manifest())
    at=datetime.now(timezone.utc)
    with worker_context('fund-returns',at,at+timedelta(minutes=15),lambda:None):
        for host in hosts:assert _key(host)=='collection-host:'+host
        with pytest.raises(ValueError):_key('attacker.invalid')
    for host in hosts:
        with pytest.raises(ValueError):_key(host)
