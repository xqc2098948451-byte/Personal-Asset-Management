"""Native forward-release hooks; call after seal verification, before catalog use."""
from pathlib import Path


def install_resources(data_root):
    from . import gold_catalog
    root = Path(data_root).absolute()
    path = root / 'gold-otc-scope-v1.json'
    if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('GOLD_RESOURCE_PATH')
    if gold_catalog._resource_root not in (None, root):
        raise ValueError('GOLD_RESOURCE_REBIND')
    gold_catalog._resource_root = root
    gold_catalog._catalog.cache_clear()
    gold_catalog.catalog()  # exact built-in content digest, before any request


def load_scope(config_root, expected, database=None):
    from . import gold_scope
    gold_scope.load_from_config(config_root)
    if gold_scope._value != expected:
        raise ValueError('GOLD_SCOPE_FILE_BINDING')
    if database is not None:
        gold_scope.require_setting(database)
