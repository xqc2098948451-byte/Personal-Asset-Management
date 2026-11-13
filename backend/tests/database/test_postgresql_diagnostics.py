import json
import subprocess
from uuid import UUID

import pytest


def test_structured_postgresql_diagnostic_excludes_exception_text(capsys):
    from pam.core.postgresql_diagnostics import Diagnostic

    class DatabaseFailure(Exception):
        sqlstate = "55P03"

    log = Diagnostic("preflight", "web")
    with pytest.raises(DatabaseFailure), log.stage("server_identity"):
        raise DatabaseFailure("password=private, SQL parameters and body")

    started, failed = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    assert started["state"] == "START" and failed["state"] == "FAILED"
    assert failed["phase"] == "server_identity"
    assert failed["sqlstate"] == "55P03" and failed["reason"] == "LOCK_TIMEOUT"
    assert UUID(started["operation_id"]) == UUID(failed["operation_id"])
    assert "private" not in json.dumps(failed)


def test_diagnostics_keeps_exception_and_success_when_sink_fails(monkeypatch):
    from pam.core import postgresql_diagnostics as diagnostics

    class Unavailable:
        def write(self, value):
            raise OSError("unavailable")

    monkeypatch.setattr(diagnostics.sys, "stderr", Unavailable())
    log = diagnostics.Diagnostic("preflight", "web")
    with log.stage("server_identity"):
        pass
    error = ValueError("original")
    with pytest.raises(ValueError) as result, log.stage("server_identity"):
        raise error
    assert result.value is error


def test_wrapped_tool_error_does_not_log_command_or_output(capsys):
    from pam.core.postgresql_diagnostics import Diagnostic

    log = Diagnostic("restore", "backup")
    with pytest.raises(RuntimeError), log.stage("restore_database"):
        try:
            raise subprocess.CalledProcessError(5, ["pg_restore", "private"], stderr="private")
        except subprocess.CalledProcessError as error:
            raise RuntimeError("private") from error
    event = json.loads(capsys.readouterr().err.splitlines()[-1])
    assert event["reason"] == "SUBPROCESS_EXIT" and event["exit_code"] == 5
    assert "private" not in json.dumps(event)


def test_collection_run_correlation_uses_only_the_uuid(capsys, monkeypatch):
    from pam.core import postgresql_diagnostics as diagnostics

    run_id = "dc216c95-e491-4765-9ecb-ff53cae9a30d"
    monkeypatch.setenv("PAM_COLLECTION_RUN", json.dumps(dict(run_id=run_id, owner="private")))
    diagnostics.Diagnostic("scheduler", "collection_worker").emit("admission", "OK")
    line = capsys.readouterr().err
    assert json.loads(line)["run_id"] == run_id and "private" not in line


@pytest.mark.parametrize(("sqlstate", "reason"), [
    ("40P01", "DEADLOCK"), ("40001", "SERIALIZATION_FAILURE"),
    ("23514", "CONSTRAINT_REJECTED"), ("28P01", "AUTHENTICATION_REJECTED"),
    ("42501", "INSUFFICIENT_PRIVILEGE"), ("53100", "DISK_FULL"),
    ("57014", "QUERY_CANCELLED"), ("08006", "CONNECTION_FAILURE"),
])
def test_sqlstate_classification(sqlstate, reason):
    from pam.core.postgresql_diagnostics import database_reason

    assert database_reason(sqlstate) == reason
