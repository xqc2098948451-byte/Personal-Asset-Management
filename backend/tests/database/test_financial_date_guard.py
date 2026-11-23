"""Exercise the financial date guard through migrated SQLite, including archived schema replay."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connection, IntegrityError, transaction

from tests.strategy_conftest import strategy_disk, strategy_owner
from tests.api.test_financial_state import state


@pytest.mark.parametrize('strategy_disk', [('accounts', '0020_financial_date_correction')], indirect=True)
def test_old_and_new_financial_guard_schema_and_archive_replay(strategy_owner, strategy_disk, tmp_path):
    from pam.accounts.financial_state import digest, normalize_financial_state
    from pam.backup import split_contract, split_export
    from pam.backup.models import BackupRecord
    from pam.backup.split_restore import restore_personal

    packages, restores = tmp_path / 'packages', tmp_path / 'restores'
    packages.mkdir(mode=0o700)
    restores.mkdir(mode=0o700)
    recorded = datetime(2026, 11, 21, 16, 1, tzinfo=timezone.utc)  # Beijing 22nd.
    def insert(prior, day, generation):
        payload = normalize_financial_state(state(as_of=day, expense_budget={'month': day[:7], 'items': []}))
        rid = uuid4()
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("""INSERT INTO accounts_financialstaterevision
                (id, owner_id, previous_revision_id, as_of_date, payload, content_hash, published_generation,
                 created_at, idempotency_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                [rid.hex, strategy_owner.pk, prior, day, json.dumps(payload), digest(payload), generation,
                 recorded.replace(tzinfo=None).isoformat(sep=' '), str(rid)])
        return rid.hex

    def archive_then_restore(label):
        row = BackupRecord.objects.create(owner=strategy_owner, status='READY', snapshot_at=recorded)
        row.package_name = row.pk.hex
        with sqlite3.connect(strategy_disk) as raw:
            tables = split_contract.projection(raw, omit_sessions=True)
            migrations = split_contract.migrations(raw)
            schema = split_contract.schema_hash(raw)
        data, manifest = split_export._personal_package(tables, migrations, schema, '0' * 64, row)
        package = packages / row.package_name
        package.mkdir(mode=0o700)
        (package / 'personal.json').write_bytes(data)
        seal = split_contract.canonical(manifest)
        (package / 'manifest.json').write_bytes(seal)
        row.manifest_sha256 = sha256(seal).hexdigest()
        row.save(update_fields=['manifest_sha256', 'package_name'])
        receipt = restore_personal(row, packages, restores, label, owner=strategy_owner)
        assert receipt.status == 'PASS'
        with sqlite3.connect(restores / label / 'database.sqlite3') as restored:
            assert split_contract.schema_hash(restored) == schema
            facts = []
            for day, contents in restored.execute('SELECT as_of_date,payload FROM accounts_financialstaterevision ORDER BY published_generation'):
                assert json.loads(contents)['expense_budget']['month'] == day[:7]
                facts.append(day)
        return schema, facts

    # Set the synthetic generation to cover the three raw facts in each archive.
    with connection.cursor() as cursor:
        cursor.execute('UPDATE core_systemstate SET data_generation=data_generation+5')
    call_command('migrate', 'accounts', '0019', verbosity=0)
    first = insert(None, '2026-11-10', 1)
    wrong = insert(first, '2027-01-01', 2)
    with pytest.raises(IntegrityError, match='financial state chain differs'):
        insert(wrong, '2026-11-22', 3)
    old_hash, old_facts = archive_then_restore('before-correction')
    assert old_facts == ['2026-11-10', '2027-01-01']
    call_command('migrate', 'accounts', '0020', verbosity=0)
    call_command('migrate', 'accounts', '0019', verbosity=0)
    with sqlite3.connect(strategy_disk) as rolled_back:
        assert split_contract.schema_hash(rolled_back) == old_hash
    call_command('migrate', 'accounts', '0020', verbosity=0)
    for day in ('2026-11-09', '2026-11-23'):
        with pytest.raises(IntegrityError, match='financial state chain differs'):
            insert(wrong, day, 3)
    insert(wrong, '2026-11-22', 3)
    new_hash, new_facts = archive_then_restore('after-correction')
    assert new_hash != old_hash and new_facts == [*old_facts, '2026-11-22']
    with pytest.raises(ValueError, match='after a correction'):
        call_command('migrate', 'accounts', '0019', verbosity=0)
