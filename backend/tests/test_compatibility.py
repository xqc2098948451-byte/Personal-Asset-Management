"""Native compatibility probes only; temporary data is unrelated to assets."""

import importlib.metadata
import json
from pathlib import Path
import platform
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from decimal import Decimal

import argon2
from argon2.exceptions import VerifyMismatchError
import apscheduler
import django
from django.contrib.auth.hashers import check_password, make_password
import httpx
import pytest
import QuantLib as ql
import rest_framework
from waitress import create_server
from waitress.wasyncore import close_all

from pam.config.wsgi import application


def test_frozen_runtime_imports_and_argon2_round_trip():
    assert sys.version_info[:2] == (3, 13)
    assert django.VERSION[:2] == (5, 2)
    assert rest_framework.VERSION.startswith("3.")
    assert apscheduler.version.startswith("3.11.")
    for name in [
        "Django", "djangorestframework", "waitress", "httpx", "APScheduler",
        "argon2-cffi", "QuantLib", "pytest", "pytest-django",
    ]:
        print(f"{name}=={importlib.metadata.version(name)}")
    print(f"Python={platform.python_version()} architecture={platform.machine()}")
    hashed = make_password("temporary-smoke-value")
    assert hashed.startswith("argon2$")
    assert check_password("temporary-smoke-value", hashed)
    assert not check_password("different-smoke-value", hashed)
    raw_hasher = argon2.PasswordHasher()
    raw_hash = raw_hasher.hash("temporary-smoke-value")
    assert raw_hasher.verify(raw_hash, "temporary-smoke-value")
    with pytest.raises(VerifyMismatchError):
        raw_hasher.verify(raw_hash, "different-smoke-value")


def test_quantlib_native_date_operation_restores_evaluation_date():
    settings = ql.Settings.instance()
    original = settings.evaluationDate
    try:
        settings.evaluationDate = ql.Date(12, 10, 2026)
        assert settings.evaluationDate.ISO() == "2026-10-12"
        assert (settings.evaluationDate + 1).ISO() == "2026-10-13"
        assert ql.Period(1, ql.Months).length() == 1
        print(f"QuantLib={ql.__version__} evaluationDate={settings.evaluationDate.ISO()}")
    finally:
        settings.evaluationDate = original
    assert settings.evaluationDate == original


def test_sqlite_file_decimal_lock_backup_and_process_reopen(tmp_path):
    scratch = tmp_path / "scratch directory with spaces"
    scratch.mkdir()
    database = scratch / "original.scratch.sqlite3"
    backup_path = scratch / "copy.scratch.sqlite3"
    first = sqlite3.connect(database, timeout=0.2)
    second = sqlite3.connect(database, timeout=0.2)
    try:
        for connection in (first, second):
            assert connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=200")
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 200
        first.executescript(
            "CREATE TABLE scratch_parent(id INTEGER PRIMARY KEY);"
            "CREATE TABLE scratch_value("
            "id INTEGER PRIMARY KEY REFERENCES scratch_parent(id),"
            "decimal_text TEXT NOT NULL, scaled INTEGER NOT NULL);"
            "INSERT INTO scratch_parent VALUES(1);"
        )
        amount = Decimal("1234.5678")
        first.execute("INSERT INTO scratch_value VALUES(?,?,?)", (1, str(amount), 12345678))
        first.commit()
        text, scaled = second.execute("SELECT decimal_text,scaled FROM scratch_value").fetchone()
        assert Decimal(text) == amount
        assert scaled == 12345678
        assert Decimal(scaled) / Decimal(10000) == amount
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            second.execute("INSERT INTO scratch_value VALUES(99,'0.0000',0)")
        second.rollback()

        first.execute("BEGIN IMMEDIATE")
        first.execute("UPDATE scratch_value SET scaled=12345679 WHERE id=1")
        started = time.monotonic()
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            second.execute("UPDATE scratch_value SET scaled=0 WHERE id=1")
        elapsed = time.monotonic() - started
        assert 0.15 <= elapsed < 2.0
        second.rollback()
        first.rollback()
        second.execute("UPDATE scratch_value SET scaled=12345678 WHERE id=1")
        second.commit()
        with sqlite3.connect(backup_path) as destination:
            first.backup(destination)
            assert destination.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert destination.execute("PRAGMA foreign_key_check").fetchall() == []
        destination.close()
        print(f"SQLite={sqlite3.sqlite_version} journal=DELETE foreign_keys=ON "
              f"busy_timeout=200ms bounded_lock_failure={elapsed:.3f}s OnlineBackup=PASS")
    finally:
        first.close()
        second.close()
    # A fresh process opens both files after all writer connections have closed.
    code = (
        "import json,sqlite3,sys; c=sqlite3.connect(sys.argv[1]); "
        "print(json.dumps(c.execute('SELECT decimal_text,scaled FROM scratch_value').fetchone())); "
        "c.close()"
    )
    for path in (database, backup_path):
        result = subprocess.run(
            [sys.executable, "-c", code, str(path)], text=True,
            capture_output=True, check=True, timeout=10,
        )
        assert json.loads(result.stdout) == ["1234.5678", 12345678]


def test_sqlite_reopens_after_the_writer_process_exits(tmp_path):
    database = tmp_path / "writer process scratch.scratch.sqlite3"
    writer = (
        "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); "
        "c.execute('PRAGMA journal_mode=DELETE'); "
        "c.execute('CREATE TABLE scratch(value TEXT)'); "
        "c.execute(\"INSERT INTO scratch VALUES('1234.5678')\"); c.commit(); c.close()"
    )
    subprocess.run([sys.executable, "-c", writer, str(database)], check=True, timeout=10)
    reader = (
        "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); "
        "print(c.execute('SELECT value FROM scratch').fetchone()[0]); c.close()"
    )
    result = subprocess.run(
        [sys.executable, "-c", reader, str(database)], check=True,
        capture_output=True, text=True, timeout=10,
    )
    assert result.stdout.strip() == "1234.5678"
    print("SQLite writer-process exit / fresh-reader persistence=PASS")


def test_waitress_serves_real_loopback_http_and_closes_cleanly():
    socket_map = {}
    server = create_server(
        application, host="127.0.0.1", port=0, threads=2,
        map=socket_map, expose_tracebacks=False,
    )
    assert server.socket.getsockname()[0] == "127.0.0.1"
    port = int(server.effective_port)
    worker = threading.Thread(target=server.run, name="waitress-smoke")
    worker.start()
    try:
        with httpx.Client(trust_env=False, timeout=5) as client:
            response = client.get(f"http://127.0.0.1:{port}/alive/")
            assert response.status_code == 200
            assert response.json() == {"status": "alive"}
            assert response.headers["cache-control"] == "no-store"
            assert client.post(f"http://127.0.0.1:{port}/alive/").status_code == 405
        print(f"Waitress={importlib.metadata.version('waitress')} "
              f"bound=127.0.0.1 actual_HTTP=200 cwd={Path.cwd()}")
    finally:
        server.close()
        close_all(map=socket_map)
        server.task_dispatcher.shutdown(timeout=2)
        worker.join(timeout=3)
    assert not worker.is_alive()
    assert not socket_map
    with socket.socket() as probe:
        probe.settimeout(0.2)
        assert probe.connect_ex(("127.0.0.1", port)) != 0
    print("Waitress clean shutdown=PASS")
