import importlib.util
from pathlib import Path
from types import SimpleNamespace
import pytest


def runtime_module():
    path = Path(__file__).resolve().parents[3] / 'ops/server/eid_public_runtime.py'
    spec = importlib.util.spec_from_file_location('tested_eid_runtime', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


@pytest.mark.django_db
def test_overlay_assembles_same_guarded_fund_collector_with_explicit_public_transport(tmp_path):
    module = runtime_module()
    handlers = module.fund_handlers(SimpleNamespace(data_root=tmp_path))
    assert set(handlers) == set(module.FUND_KEYS)
    collector = handlers['fund-nav-refresh'].__self__
    assert all(h.__self__ is collector for h in handlers.values())
    assert collector.client.scheme == 'http'
    assert collector.manager._validation_mode == 'NORMAL_V2'


def test_overlay_preserves_contract_and_valuation_and_existing_quote_provider(monkeypatch):
    from pam.jobs import trial_runtime
    module = runtime_module()
    original = {k:object() for k in (*module.FUND_KEYS, 'bond-quote-refresh', 'bond-contract-refresh', 'valuation-risk-refresh')}
    monkeypatch.setattr(trial_runtime, 'build_trial_handlers', lambda _: original.copy())
    replacements = {k:object() for k in module.FUND_KEYS}
    monkeypatch.setattr(module, 'fund_handlers', lambda _: replacements)
    quote, profile, capture = object(), object(), object()
    def quote_handler(p, q):
        assert p is profile and q is capture
        return quote
    result = module.build_handlers(profile, SimpleNamespace(quote_handler=quote_handler), capture)
    assert all(result[k] is replacements[k] for k in module.FUND_KEYS)
    assert result['bond-quote-refresh'] is quote
    assert result['bond-contract-refresh'] is original['bond-contract-refresh']
    assert result['valuation-risk-refresh'] is original['valuation-risk-refresh']
