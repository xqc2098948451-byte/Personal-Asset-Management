"""Regression for Django's mandatory migration-package reload boundary."""
import importlib
from pathlib import Path
import shutil
import sys
from django.db.migrations.loader import MigrationLoader
from django.test import override_settings


def test_additive_package_keeps_new_migration_after_loader_and_explicit_reloads(tmp_path,monkeypatch):
    # Exercise the exact deployed initializer. The isolated first path holds a
    # complete test graph; the native probe separately binds the sealed base.
    repo=Path(__file__).resolve().parents[3]
    migrations=tmp_path/'market/migrations';migrations.mkdir(parents=True)
    for source in (repo/'backend/pam/market/migrations').glob('*.py'):
        shutil.copyfile(source,migrations/source.name)
    package=tmp_path/'pam_bond_reference_migrations';package.mkdir()
    shutil.copyfile(repo/'ops/server/bond_reference_migrations.py',package/'__init__.py')
    monkeypatch.syspath_prepend(str(tmp_path))
    prefix='pam_bond_reference_migrations'
    assert prefix not in sys.modules
    try:
        with override_settings(MIGRATION_MODULES={'market':prefix}):
            new=('market','0021_bond_reference_snapshot')
            first=MigrationLoader(None)
            assert new in first.disk_migrations and new in first.graph.nodes
            expected=set(first.disk_migrations)
            for attempt in range(3):
                importlib.reload(importlib.import_module(prefix))
                loader=MigrationLoader(None)
                assert new in loader.disk_migrations and new in loader.graph.nodes
                assert set(loader.disk_migrations)==expected
                assert str(migrations) in importlib.import_module(prefix).__path__
    finally:
        for name in tuple(sys.modules):
            if name==prefix or name.startswith(prefix+'.'):sys.modules.pop(name)
