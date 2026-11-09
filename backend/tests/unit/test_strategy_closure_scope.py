"""Runtime scope JSON and DB version form one exact reviewed contract."""
import json
import sqlite3
import pytest

from pam.market import calculation_closure_scope as scope


def test_scope_requires_version_two_and_exact_strategy_policy(monkeypatch):
    monkeypatch.setattr(scope, '_sealed', None)
    manifest=scope.expected_manifest()
    assert manifest['setting_version'] == 2
    scope.install_scope(manifest)
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE jobs_systemsetting(key TEXT,version INTEGER,value TEXT)')
        db.execute('INSERT INTO jobs_systemsetting VALUES(?,?,?)',(scope.SETTING_KEY,1,json.dumps(manifest)))
        with pytest.raises(ValueError,match='SETTING_MISMATCH'):scope.require_setting(db)
        db.execute('UPDATE jobs_systemsetting SET version=2')
        scope.require_setting(db)
        legacy=dict(manifest);legacy.pop('setting_version');legacy.pop('strategy_weight_schema')
        db.execute('UPDATE jobs_systemsetting SET value=?',(json.dumps(legacy),))
        with pytest.raises(ValueError,match='SETTING_MISMATCH'):scope.require_setting(db)
        with pytest.raises(ValueError,match='UNREVIEWED'):scope.install_scope(legacy)


def test_live_scope_requires_same_exact_version_two(strategy_disk,monkeypatch):
    from pam.jobs.scheduler import set_setting
    monkeypatch.setattr(scope,'_sealed',None)
    manifest=scope.expected_manifest();scope.install_scope(manifest)
    set_setting(scope.SETTING_KEY,manifest)
    with pytest.raises(ValueError,match='SETTING_MISMATCH'):scope.require_live_setting()
    set_setting(scope.SETTING_KEY,manifest,expected_version=1)
    scope.require_live_setting()

