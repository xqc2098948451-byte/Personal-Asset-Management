import importlib.util
from pathlib import Path


def test_extension_preserves_actual_waitress_loopback_arguments(monkeypatch):
    from waitress.runner import run
    import pkgutil
    path = Path(__file__).resolve().parents[3] / 'ops/server/bond_public_web.py'
    spec = importlib.util.spec_from_file_location('tested_bond_public_web', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    application = object()
    monkeypatch.setattr(pkgutil, 'resolve_name', lambda name: application)
    actual = {}
    def serve(app, **options):
        assert app is application
        actual.update(options)
    assert run(module.waitress_arguments(), _serve=serve) == 0
    assert actual['listen'].split() == ['127.0.0.1:18000']
    assert actual['trusted_proxy'] == '127.0.0.1'
    assert actual['trusted_proxy_headers'].split() == ['x-forwarded-proto']
