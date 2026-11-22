from datetime import datetime,timezone
from uuid import uuid4
import pytest
from pam.jobs import collection_scope as scope
from pam.jobs.collection_schedule import slots


def baseline():
    keys=['fund-nav-refresh','fund-universe-refresh','purchase-constraint-refresh','bond-quote-refresh',
        'bond-contract-refresh','valuation-risk-refresh','fund-product-summary-refresh']
    return sorted([dict(id=str(uuid4()),job_key=k,handler_key=k,enabled=True,config_version=2,config={},
        version_bindings={'trial-runtime':1},start_at='2026-10-29T02:28:25.531503+00:00',
        interval_seconds=300 if k=='valuation-risk-refresh'else 3600,missed_policy='LATEST',
        misfire_grace_seconds=120 if k=='valuation-risk-refresh'else 900,max_attempts=1)for k in keys],key=lambda r:r['job_key'])


def test_scope_preserves_original_valuation_and_forward_only_source_versions(monkeypatch):
    before=baseline();value=scope.expected_manifest(before)
    monkeypatch.setattr(scope,'_value',None)
    scope.install_scope(value)
    after={r['job_key']:r for r in scope.expected_rows()}
    assert after['valuation-risk-refresh']==next(r for r in before if r['job_key']=='valuation-risk-refresh')
    assert after['bond-contract-refresh']['enabled']is False
    assert after['fund-nav-refresh']['config_version']==3
    assert after['fund-nav-refresh']['version_bindings'][scope.KEY]==1
    assert after['fund-product-summary-refresh']['interval_seconds']==3600
    assert after['yield-curve-refresh']['enabled']is True
    bad={**value,'slot_end_minutes':60}
    with pytest.raises(ValueError):scope.install_scope(bad)


def test_old_definition_preimage_is_not_mutated(monkeypatch):
    before=baseline();value=scope.expected_manifest(before);monkeypatch.setattr(scope,'_value',None)
    scope.install_scope(value);before[0]['enabled']=False
    assert next(r for r in scope.expected_rows()if r['job_key']=='fund-nav-refresh')['enabled']is True


def test_valuation_keeps_original_anchor():
    at=datetime(2026,11,6,10,3,25,531503,tzinfo=timezone.utc)
    assert at in slots('valuation',at.astimezone(scope.SHANGHAI).date())


def test_optional_dividend_jobs_extend_existing_definitions(monkeypatch):
    from pam.market import dividend_live_scope, dividend_return_scope, dividend_fee_scope

    monkeypatch.setattr(scope, '_value', None)
    monkeypatch.setattr(dividend_live_scope, '_value', None)
    monkeypatch.setattr(dividend_return_scope, '_value', None)
    monkeypatch.setattr(dividend_fee_scope, '_value', None)
    scope.install_scope(scope.expected_manifest(baseline()))
    dividend_live_scope.install_scope(dividend_live_scope.expected_manifest())
    dividend_return_scope.install_scope(dividend_return_scope.expected_manifest())
    dividend_fee_scope.install_scope(dividend_fee_scope.expected_manifest())
    after = {row['job_key']: row for row in scope.expected_rows()}
    assert set(after) >= {'dividend-nav-refresh', 'dividend-return-refresh','dividend-fee-refresh'}
    assert after['valuation-risk-refresh']['interval_seconds'] == 300
    assert after['dividend-nav-refresh']['interval_seconds'] == 3600
    assert after['dividend-return-refresh']['interval_seconds'] == 3600
    assert after['dividend-fee-refresh']['interval_seconds'] == 3600

def test_dividend_catalog_extension_preserves_original_scope_and_rejects_changed_binding(tmp_path, monkeypatch):
    import json
    from pam.market import dividend_fee_scope as scope
    monkeypatch.setattr(scope, '_value', None)
    monkeypatch.setattr(scope, '_binding', None)
    monkeypatch.setattr(scope, '_extension', None, raising=False)
    monkeypatch.setattr(scope, '_extension_binding', None, raising=False)
    def write(key, value):
        path = tmp_path / (key + '.json')
        path.write_text(json.dumps(value), encoding='utf-8')
        path.chmod(0o600)
    write(scope.KEY, scope.expected_manifest())
    scope.load_from_config(tmp_path)
    assert scope.catalog_extension() is None
    with pytest.raises(ValueError):
        scope.expected_catalog_extension(['999999'])
    write(scope.EXTENSION_KEY, scope.expected_catalog_extension(['009052']))
    scope.load_from_config(tmp_path)
    assert scope.catalog_extension()['recheck_shares'] == ['009052']
    write(scope.EXTENSION_KEY, scope.expected_catalog_extension(['009051']))
    with pytest.raises(ValueError, match='CHANGED'):
        scope.recheck_config()
