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
    monkeypatch.setattr(pkgutil, 'resolve_name', lambda name: lambda: application)
    actual = {}
    def serve(app, **options):
        assert app is application
        actual.update(options)
    assert run(module.waitress_arguments(), _serve=serve) == 0
    assert actual['listen'].split() == ['127.0.0.1:18000']
    assert actual['trusted_proxy'] == '127.0.0.1'
    assert actual['trusted_proxy_headers'].split() == ['x-forwarded-proto']


def test_only_exact_new_route_uses_request_urlconf(monkeypatch, settings):
    from types import SimpleNamespace
    from django.core.handlers.wsgi import WSGIHandler
    path = Path(__file__).resolve().parents[3] / 'ops/server/bond_public_wsgi.py'
    spec = importlib.util.spec_from_file_location('tested_bond_public_wsgi', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    original = settings.ROOT_URLCONF
    handler = object.__new__(module.BondPublicHandler)
    monkeypatch.setattr(WSGIHandler, 'resolve_request', lambda self, request: getattr(request, 'urlconf', None))
    assert handler.resolve_request(SimpleNamespace(path_info='/api/v1/bonds/market-data/')) == 'bond_public_urls'
    assert handler.resolve_request(SimpleNamespace(path_info='/api/v1/bonds/')) is None
    assert handler.resolve_request(SimpleNamespace(path_info='/auth/login/')) is None
    assert handler.resolve_request(SimpleNamespace(path_info='/api/v1/bonds/market-data/extra/')) is None
    assert settings.ROOT_URLCONF == original


def test_factory_keeps_production_settings_module(monkeypatch):
    import os
    path = Path(__file__).resolve().parents[3] / 'ops/server/bond_public_wsgi.py'
    spec = importlib.util.spec_from_file_location('tested_bond_wsgi_factory', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    monkeypatch.setenv('DJANGO_SETTINGS_MODULE', 'pam.config.production')
    calls = []
    monkeypatch.setattr(module.django, 'setup', lambda **kw: calls.append(kw))
    application = object()
    monkeypatch.setattr(module, 'BondPublicHandler', lambda: application)
    assert module.create_application() is application
    assert calls == [dict(set_prefix=False)]
    assert os.environ['DJANGO_SETTINGS_MODULE'] == 'pam.config.production'
