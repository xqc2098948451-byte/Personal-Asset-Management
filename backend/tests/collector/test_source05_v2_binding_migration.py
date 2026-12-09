"""Only the exact source/validator insert binding changes on 0017 upgrade."""
from importlib import import_module

from django.core.management import call_command
from django.db import connection, connections

from tests.collector.test_retention_foundation import env, market_template


def triggers():
    with connection.cursor() as cursor:
        cursor.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        return dict(cursor.fetchall())


def test_binding_upgrade_only_one_guard_and_no_history_rewrite(env, tmp_path, monkeypatch):
    from pam.market import models
    from tests.collector.test_raw_evidence_spec import raw_spec, evidence
    saved = connection.settings_dict['NAME']
    connections.close_all()
    connection.settings_dict['NAME'] = str(tmp_path / 'binding-upgrade.scratch.sqlite3')
    try:
        call_command('migrate', 'market', '0017', interactive=False, verbosity=0)
        src = models.MarketSource.objects.create(identifier='SOURCE05', version='1', spec=raw_spec())
        old = evidence(env, src)
        before_source = models.MarketSource.objects.values().get(pk=src.pk)
        before_evidence = models.RawMarketEvidence.objects.values().get(pk=old.pk)
        before = triggers()
        # This historical assertion owns 0017 -> 0018, not future WU schemas.
        call_command('migrate', 'market', '0018', interactive=False, verbosity=0)
        after = triggers()
        name = 'market_rawbodywriteintent_insert_guard'
        assert set(after) == set(before)
        assert {key: value for key, value in before.items() if key != name} == {
            key: value for key, value in after.items() if key != name}
        assert before[name] != after[name]
        old.refresh_from_db(); old.clean(); src.refresh_from_db(); src.clean()
        assert models.MarketSource.objects.values().get(pk=src.pk) == before_source
        assert models.RawMarketEvidence.objects.values().get(pk=old.pk) == before_evidence
        assert models.RawBodyWriteIntent.objects.count() == 0
        # Assert the complete trigger text changes only the reviewed binding
        # predicate; no lifecycle, write authority or publication clause changes.
        migration = import_module('pam.market.migrations.0018_source05_strict_v2_binding')
        assert after[name] == before[name].replace(migration.OLD_BINDING, migration.NEW_BINDING)
        call_command('migrate', 'market', '0037', interactive=False, verbosity=0)
        current = triggers()
        assert all(current[key] == sql for key, sql in after.items())
        call_command('migrate', 'market', interactive=False, verbosity=0)
        final = triggers()
        from pam.core.postgresql_guards import BOND_BANK_GUARDS
        assert all(final[key] == sql for key, sql in after.items() if key not in BOND_BANK_GUARDS)
        assert models.MarketSource.objects.values().get(pk=src.pk) == before_source
        assert models.RawMarketEvidence.objects.values().get(pk=old.pk) == before_evidence
        call_command('makemigrations', 'market', check=True, dry_run=True, verbosity=0)
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA foreign_key_check')
            assert cursor.fetchall() == []
    finally:
        connections.close_all()
        connection.settings_dict['NAME'] = saved
