"""ORM and SQLite guards, including inserts bypassing model validation."""
from uuid import uuid4

import pytest
from django.db import connection, IntegrityError

from tests.history.helpers import env, market_template, history_env
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report


def history_records(e):
    from pam.history.amendments import commit_snapshot_amendment, preview_report_amendment, commit_report_amendment
    s = prepared(e)
    r = report(e).report
    p = fact_preview(e, s)
    a = commit_snapshot_amendment(p, owner_id=e['owner'].pk, token=p.token)
    rp = preview_report_amendment(owner_id=e['owner'].pk, report_id=r.pk, snapshot_amendment_ids=(a.pk,))
    ra = commit_report_amendment(rp, owner_id=e['owner'].pk, token=rp.token)
    return [s, s.items.first(), r, r.items.first(), a.correction_run, a, ra.correction_run, ra]


def test_history_originals_items_runs_and_amendments_immutable_in_orm_and_sql(history_env):
    from pam.core.errors import ImmutableRecord
    for row in history_records(history_env):
        for operation in (row.save, row.delete, lambda: type(row).objects.filter(pk=row.pk).delete(),
                lambda: type(row).objects.filter(pk=row.pk).update(reason='bad')):
            with pytest.raises(ImmutableRecord):
                operation()
        table = row._meta.db_table
        for sql in (f'UPDATE {table} SET id=id WHERE id=%s', f'DELETE FROM {table} WHERE id=%s',
                f'INSERT OR REPLACE INTO {table} SELECT * FROM {table} WHERE id=%s'):
            with pytest.raises(IntegrityError), connection.cursor() as c:
                c.execute(sql, [row.pk.hex])


def test_database_prevents_cross_owner_and_cross_artifact_amendment(history_env):
    records = history_records(history_env)
    a = records[5]
    table = a._meta.db_table
    for assignments in ({'owner_id': history_env['owner'].pk + 100}, {'original_snapshot_id': uuid4().hex},
            {'previous_amendment_id': uuid4().hex}, {'original_value_hash': 'f'*64}):
        columns = [f.column for f in a._meta.concrete_fields]
        values = {'id': uuid4().hex} | assignments
        select = ','.join('%s' if name in values else name for name in columns)
        params = [values[name] for name in columns if name in values] + [a.pk.hex]
        with pytest.raises(IntegrityError), connection.cursor() as c:
            c.execute(f'INSERT INTO {table} ({",".join(columns)}) SELECT {select} FROM {table} WHERE id=%s', params)


def test_report_item_cannot_bind_other_owner_snapshot(history_env):
    records = history_records(history_env)
    item = records[3]
    with pytest.raises(IntegrityError), connection.cursor() as c:
        c.execute('INSERT INTO history_historicalreportitem (id, report_id, period, snapshot_id, summary, leaf_digest) '
            'SELECT %s,report_id,%s,snapshot_id,summary,leaf_digest FROM history_historicalreportitem WHERE id=%s',
            [uuid4().hex, '2026-09', item.pk.hex])
