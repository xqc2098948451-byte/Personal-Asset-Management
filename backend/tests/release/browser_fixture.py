"""Export only explicitly synthetic RC02 disk fixtures; never a business API.

Called by a pytest test body inside its normal migrated DB fixture. The export
uses SQLite backup and is closed before a browser-owned server opens it.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import sqlite3


def export_rc02_case(env: dict, case: dict, target: Path) -> dict:
    from django.contrib.auth import get_user_model
    from django.db import connection
    from pam.jobs.models import JobDefinition
    from tests.api.test_risk_goal_contracts import persist_synthetic_risk

    target = Path(target)
    if not target.is_absolute() or target.exists() or target.is_symlink():
        raise ValueError("fixture target must be a new absolute directory")
    if any(parent.is_symlink() for parent in target.parents):
        raise ValueError("fixture target cannot traverse a symlink")
    root = Path(os.environ.get("PAM_RELEASE_FIXTURE_ROOT", target.parent)).resolve(strict=True)
    if not target.resolve().is_relative_to(root):
        raise ValueError("fixture target escapes scratch root")
    database = Path(connection.settings_dict["NAME"]).resolve(strict=True)
    if (env.get("source") is None or env["source"].identifier != "fixture"
            or database != Path(env["db"]).resolve(strict=True)
            or not database.name.endswith(".scratch.sqlite3")
            or get_user_model().objects.count() != 1 or env["owner"].username != "owner"):
        raise ValueError("only migrated, single-owner synthetic fixture databases may be exported")
    if JobDefinition.objects.filter(enabled=True).exists():
        raise ValueError("enabled job prevents fixture export")
    password = "Synthetic-RC02-" + secrets.token_urlsafe(32)
    env["owner"].set_password(password)
    env["owner"].save(update_fields=["password"])
    # Existing test helper exercises real capture/calculate/prepare/persist;
    # expected values remain in the independently authored frozen vector file.
    domain, assessment = persist_synthetic_risk(env, tuple(case["values"]), case["data_status"])
    target.mkdir(mode=0o700)
    destination = target / "rc02.scratch.sqlite3"
    if connection.in_atomic_block:
        raise ValueError("fixture export requires a committed source database")
    connection.ensure_connection()
    with sqlite3.connect(destination) as exported:
        connection.connection.backup(exported)
        exported.execute("CREATE TABLE release_synthetic_marker (case_id TEXT NOT NULL, usage TEXT NOT NULL)")
        exported.execute("INSERT INTO release_synthetic_marker VALUES (?, ?)", (case["case_id"], "SYNTHETIC_RC02_ONLY"))
        exported.execute("DELETE FROM django_session")
        if exported.execute("PRAGMA integrity_check").fetchone() != ("ok",) or exported.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("exported fixture integrity failed")
        if exported.execute("SELECT 1 FROM jobs_jobdefinition WHERE enabled=1").fetchone():
            raise ValueError("exported fixture has enabled jobs")
    result = dict(schema_version=1, usage="SYNTHETIC_RC02_ONLY", case_id=case["case_id"],
        database=str(destination), database_sha256=sha256(destination.read_bytes()).hexdigest(),
        username="owner", password=password, expected=case["expected"], data_status=case["data_status"],
        valuation_date="2026-10-12", assessment_id=str(assessment.pk),
        domain_status=domain.investment_risk_status.value)
    manifest = target / "private-fixture.json"
    with manifest.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    manifest.chmod(0o600)
    destination.chmod(0o600)
    return result
