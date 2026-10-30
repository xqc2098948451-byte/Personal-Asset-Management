import importlib.util
from pathlib import Path


def test_failure_categories_remain_closed_and_navigation_is_distinct():
    path = Path(__file__).resolve().parents[3] / 'ops/server/source05_navigation_runtime.py'
    spec = importlib.util.spec_from_file_location('tested_source05_runtime', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    assert module.failure_category(dict(reason='CDP_TIMEOUT', last_cdp_method='Page.navigate')) == 'SOURCE05_NAV_TIMEOUT'
    assert module.failure_category(dict(reason='CDP_TIMEOUT', last_cdp_method='IO.read')) == 'SOURCE05_CDP_TIMEOUT'
    assert module.failure_category(dict(reason='CLOSE_UNKNOWN', last_cdp_method=None)) == 'SOURCE05_CLOSE_UNKNOWN'
    assert module.failure_category(dict(reason='untrusted upstream body', last_cdp_method=None)) is None
