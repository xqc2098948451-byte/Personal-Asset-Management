"""Fresh schema and exact WU022 upgrade, in isolated scratch databases only."""
from datetime import datetime, timezone
import json

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.parametrize('upgrade', [False, True])
def test_history_report_fresh_and_exact_wu022_upgrade(tmp_path, django_db_blocker, upgrade):
    from pam.history.snapshots import capture_snapshot, validate_snapshot_integrity
    from pam.history.reports import publish_report
    from pam.history.amendments import preview_report_amendment, commit_report_amendment, commit_snapshot_amendment
    from pam.history.views import HistoryView
    from pam.market.retention import OwnerRegistry
    from tests.history.helpers import cash, confirmations, CAPTURED
    from tests.history.test_amendments import fact_preview
    previous_name = connection.settings_dict['NAME']
    connection.close()
    connection.settings_dict['NAME'] = str(tmp_path / 'wu023-migration.scratch.sqlite3')
    with django_db_blocker.unblock():
        try:
            executor = MigrationExecutor(connection)
            leaves = executor.loader.graph.leaf_nodes()
            if upgrade:
                executor.migrate([n for n in leaves if n[0] != 'history'] + [('history', '0002_immutable_guards')])
            else:
                executor.migrate(leaves)
            owner = get_user_model().objects.create(username='synthetic-wu023-upgrade')
            e = dict(owner=owner, owners=OwnerRegistry())
            e['confirmations'] = confirmations(e)
            e['cash_revision'] = cash(e)
            s = capture_snapshot(owner_id=owner.pk, period='2026-10', owners=e['owners'], clock=lambda: CAPTURED).snapshot
            frozen = (s.payload, s.input_manifest, s.payload_hash, s.manifest_hash, s.input_root)
            with connection.cursor() as c:
                c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' "
                    "AND name NOT LIKE 'history_%' AND tbl_name NOT LIKE 'history_%' ORDER BY name")
                schema = c.fetchall()
            if upgrade:
                executor = MigrationExecutor(connection)
                executor.migrate(leaves)
            s.refresh_from_db()
            assert frozen == (s.payload, s.input_manifest, s.payload_hash, s.manifest_hash, s.input_root)
            assert validate_snapshot_integrity(s, owner_id=owner.pk)
            r = publish_report(owner_id=owner.pk, report_kind='SEMIANNUAL', report_start_period='2026-05', report_end_period='2026-10').report
            p = fact_preview(e, s)
            a = commit_snapshot_amendment(p, owner_id=owner.pk, token=p.token)
            rp = preview_report_amendment(owner_id=owner.pk, report_id=r.pk, snapshot_amendment_ids=(a.pk,))
            ra = commit_report_amendment(rp, owner_id=owner.pk, token=rp.token)
            connections.close_all()
            view = HistoryView(owner_id=owner.pk)
            assert view.snapshot(s.pk).effective_hash == a.corrected_payload_hash
            assert view.report(r.pk).effective_hash == ra.corrected_payload_hash
            assert view.report(r.pk, mode='ORIGINAL').payload == json.loads(r.payload)
            with connection.cursor() as c:
                c.execute('PRAGMA foreign_key_check')
                assert c.fetchall() == []
                c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' "
                    "AND name NOT LIKE 'history_%' AND tbl_name NOT LIKE 'history_%' ORDER BY name")
                assert c.fetchall() == schema
                c.execute("SELECT name FROM sqlite_master WHERE name LIKE 'history_%_no_delete'")
                assert len(c.fetchall()) == 9
        finally:
            connections.close_all()
            connection.settings_dict['NAME'] = previous_name
