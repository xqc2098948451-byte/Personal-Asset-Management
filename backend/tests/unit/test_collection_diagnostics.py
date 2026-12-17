import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from pam.jobs import collection_diagnostics as diagnostics


SLOT = datetime(2026, 11, 12, 10, tzinfo=timezone.utc)


def test_failure_is_queryable_without_sqlite_and_retains_request_identity(tmp_path):
    run_id = uuid4()
    with diagnostics.collection_trace(tmp_path, "yield-curve", SLOT, run_id, 1):
        with diagnostics.request_item("CYCC021"):
            diagnostics.record("budget", "OK")
            diagnostics.record("receive", "FAILED", code="HTTP_STATUS", http_status=503)
        diagnostics.record("publish", "PARTIAL", count=2)

    rows = diagnostics.read_events(tmp_path, SLOT.date(), run_id=run_id, failures=True)
    assert [(r["phase"], r.get("item")) for r in rows] == [
        ("receive", "CYCC021"), ("publish", None),
    ]
    assert rows[0]["http_status"] == 503


def test_unapproved_values_and_torn_lines_do_not_escape(tmp_path):
    with diagnostics.collection_trace(tmp_path, "fund-nav", SLOT, uuid4(), 1):
        with diagnostics.request_item("https://example.com/?token=secret"):
            diagnostics.record("parse", "FAILED", code="arbitrary upstream error: secret")
    file = next(tmp_path.rglob("*.jsonl"))
    with file.open("ab") as stream:
        stream.write(b'{"phase":[],"state":"FAILED","at":"ignored"}\n')
        stream.write(b'{"partial":')
    assert b"secret" not in file.read_bytes()
    rows = diagnostics.read_events(tmp_path, SLOT.date(), failures=True)
    assert len(rows) == 1
    assert "item" not in rows[0]
    assert json.loads(json.dumps(rows[0]))["code"] == "UNCLASSIFIED"


def test_diagnostic_write_failure_does_not_interrupt_collection(tmp_path):
    root = tmp_path / "file"
    root.write_text("not a directory")
    with diagnostics.collection_trace(root, "gold-nav", SLOT, uuid4(), 1):
        assert diagnostics.record("parse", "FAILED", code="VALIDATION") is None


def test_failed_diagnostic_sink_emits_bounded_sanitized_journal(tmp_path, monkeypatch):
    from errno import ENOSPC
    from unittest.mock import Mock

    run_id = uuid4()
    journal = Mock()
    monkeypatch.setattr(diagnostics, '_send_journal', journal, raising=False)

    def full(*args):
        raise OSError(ENOSPC, 'private path')

    monkeypatch.setattr(diagnostics, '_append', full)
    with diagnostics.collection_trace(tmp_path, 'gold-fees', SLOT, run_id, 1):
        for _ in range(100):
            diagnostics.record('persist', 'FAILED', code='DB_LOCKED')
        diagnostics.record('finish', 'FAILED', code='RECEIPT_WRITE')
    assert 1 < journal.call_count <= 33
    first = journal.call_args_list[0].args[0]
    assert first['run_id'] == str(run_id) and first['code'] == 'DB_LOCKED'
    assert first['diagnostic_errno'] == ENOSPC and 'private path' not in str(first)
    assert journal.call_args.args[0]['phase'] == 'finish'


def test_progress_quota_preserves_failure_capacity_and_matches_local_slot(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "MAX_FILE_BYTES", 4096)
    run_id = uuid4()
    with diagnostics.collection_trace(tmp_path, "fund-nav", SLOT, run_id, 1):
        for _ in range(100):
            diagnostics.record("send", "OK")
        diagnostics.record("worker", "INTERRUPTED", code="SCHEDULER_STOP")
    local_slot = SLOT.astimezone(ZoneInfo("Asia/Shanghai"))
    rows = diagnostics.read_events(tmp_path, local_slot.date(), slot=local_slot, failures=True)
    assert [row["code"] for row in rows] == ["EVIDENCE_LIMIT", "SCHEDULER_STOP"]
    assert rows[1]["systemd_unit"] == f"pam-collection-fund-nav-{run_id.hex}.service"


def test_real_sqlite_begin_lock_has_independent_evidence(strategy_disk, tmp_path):
    from django.db import connection
    from pam.core.errors import PersistenceBusy
    from pam.core.transactions import run_short_write

    connection.ensure_connection()
    connection.connection.execute("PRAGMA busy_timeout=10")
    blocker = sqlite3.connect(connection.settings_dict["NAME"])
    try:
        blocker.execute("BEGIN IMMEDIATE")
        with diagnostics.collection_trace(tmp_path, "yield-curve", SLOT, uuid4(), 1):
            with diagnostics.request_item("CYCC021"), diagnostics.stage("budget"):
                with pytest.raises(PersistenceBusy):
                    run_short_write(lambda: None)
        rows = diagnostics.read_events(tmp_path, SLOT.date(), failures=True)
        assert [(row["phase"], row["operation"], row["code"], row["sqlite_code"], row["item"])
                for row in rows] == [("transaction_begin", "budget", "DB_LOCKED", sqlite3.SQLITE_BUSY, "CYCC021")]
    finally:
        blocker.close()
        connection.connection.execute("PRAGMA busy_timeout=5000")


def test_sqlstate_is_available_in_collection_query(tmp_path):
    run_id = uuid4()
    with diagnostics.collection_trace(tmp_path, "fund-nav", SLOT, run_id, 1):
        diagnostics.record("transaction_begin", "FAILED", code="DB_LOCKED", sqlstate="55P03")
        diagnostics.record("transaction_write", "FAILED", sqlstate="secret parameter")
    rows = diagnostics.read_events(tmp_path, SLOT.astimezone(diagnostics.SHANGHAI).date(), run_id=run_id)
    assert [row.get("sqlstate") for row in rows] == ["55P03", None]


def test_collection_lock_retry_does_not_run_past_worker_window(strategy_disk, monkeypatch):
    from datetime import timedelta
    from django.db import connection
    from pam.core import transactions
    from pam.core.errors import PersistenceBusy
    from pam.jobs.collection_context import worker_context
    from unittest.mock import Mock

    connection.ensure_connection()
    connection.connection.execute('PRAGMA busy_timeout=10')
    blocker = sqlite3.connect(connection.settings_dict['NAME'])
    waiting = Mock()
    monkeypatch.setattr(transactions.time, 'sleep', waiting)
    try:
        blocker.execute('BEGIN IMMEDIATE')
        now = datetime.now(timezone.utc)
        with worker_context('yield-curve', now, now + timedelta(seconds=1), lambda: None):
            with pytest.raises(PersistenceBusy):
                transactions.run_short_write(lambda: None, idempotent=True, max_attempts=3)
        waiting.assert_not_called()
    finally:
        blocker.close()
        connection.connection.execute('PRAGMA busy_timeout=5000')


def test_guard_bootstrap_logs_safe_phase_and_preserves_stop_error(capsys, monkeypatch):
    from pam.config.storage_guard import guard_bootstrap

    monkeypatch.delenv("INVOCATION_ID", raising=False)
    error = sqlite3.OperationalError("private path")
    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
    with pytest.raises(sqlite3.OperationalError) as raised:
        with guard_bootstrap("gold_scope_read"):
            raise error
    assert raised.value is error
    assert json.loads(capsys.readouterr().out) == {
        "allowed": False, "reason": "GUARD_BOOTSTRAP_FAILED",
        "phase": "gold_scope_read", "error_code": "DB_LOCKED",
        "action": "LOG_ONLY", "invocation_id": None,
    }


def test_read_only_startup_probe_retries_only_sqlite_contention(monkeypatch):
    from pam.config import sqlite_probe
    from unittest.mock import Mock

    lock = sqlite3.OperationalError('private path')
    lock.sqlite_errorcode = sqlite3.SQLITE_BUSY
    read = Mock(side_effect=[lock, 42])
    wait = Mock()
    monkeypatch.setattr(sqlite_probe, 'sleep', wait)
    assert sqlite_probe.retry_read_probe(read, phase='test_probe') == 42
    assert read.call_count == 2 and wait.call_count == 1
    read.reset_mock(side_effect=True)
    read.side_effect = ValueError('identity mismatch')
    with pytest.raises(ValueError, match='identity mismatch'):
        sqlite_probe.retry_read_probe(read, phase='test_probe')
    assert read.call_count == 1


def test_dispatch_launch_code_survives_io_error(tmp_path):
    slot = datetime.now(timezone.utc)
    with diagnostics.collection_trace(tmp_path, 'fund-nav', slot, origin='scheduler'):
        with pytest.raises(OSError), diagnostics.stage('dispatch', default_error='WORKER_LAUNCH'):
            raise OSError('private stderr /private/path password=secret')
    rows, status = diagnostics.read_events_with_status(tmp_path, slot.astimezone(diagnostics.SHANGHAI).date(),
                                                       lane='fund-nav')
    assert status == 'OK' and rows[-1]['code'] == 'WORKER_LAUNCH'
    assert all(b'private' not in path.read_bytes() for path in tmp_path.rglob('*.jsonl'))
