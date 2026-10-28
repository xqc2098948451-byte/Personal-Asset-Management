"""One literal oracle joins domain, stored rows, API and browser scratch DB."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from time import time

import pytest

from tests.api.conftest import asset_env, asset_browser
from tests.calculation.test_publication import publication_env
from tests.collector.test_retention_foundation import env, market_template


VECTORS = json.loads((Path(__file__).resolve().parents[3] /
    "docs/implementation/evidence/WU-041/rc02-cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda case: case["case_id"])
def test_export_rc02_http_browser_fixture(asset_env, asset_browser, tmp_path, case):
    from .browser_fixture import export_rc02_case
    target_root = Path(os.environ.get("PAM_RELEASE_FIXTURE_ROOT", tmp_path)).resolve()
    target_root.mkdir(parents=True, exist_ok=True)
    result = export_rc02_case(asset_env, case, target_root / case["case_id"])
    expected = case["expected"]
    # Password changes correctly revoke old session hashes; authenticate anew.
    asset_browser.force_login(asset_env['owner'])
    session = asset_browser.session
    session['_pam_started_at'] = session['_pam_last_seen'] = time()
    session.save()
    body = asset_browser.get("/api/v1/risk/")
    assert body.status_code == 200
    data = body.json()["data"]
    assert data["investment_risk_status"] == expected["risk"]
    assert data["worst_known_risk"] == expected["worst"]
    assert data["data_status"] == case["data_status"]
    assert data["reason"] == expected["reason"]
    assert [row["rule_id"] for row in data["known_findings"]] == expected["known_ids"]
    assert [row["level"] for row in data["known_findings"]] == expected["levels"]
    assert [row["rule_id"] for row in data["unknown_rules"]] == expected["unknown_ids"]
    for name, value in expected["coverage"].items(): assert data["evaluation_coverage"][name] == value
    rows = sorted(data["known_findings"] + data["unknown_rules"], key=lambda row: row["rule_id"])
    assert [row["reason"] for row in rows] == expected["rule_reasons"]
    assert {row["data_date"] for row in rows} == {"2026-10-12"}
    assert {day["as_of_date"] for row in rows for day in row["input_dates"]} == {"2026-10-12"}
    with sqlite3.connect(result["database"]) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT enabled FROM jobs_jobdefinition WHERE enabled=1").fetchall() == []
        assert db.execute("SELECT case_id, usage FROM release_synthetic_marker").fetchone() == (case["case_id"], "SYNTHETIC_RC02_ONLY")
        assert db.execute("SELECT investment_risk_status, data_status FROM calculation_riskassessment").fetchone() == (expected["risk"], case["data_status"])
    assert sha256(Path(result["database"]).read_bytes()).hexdigest() == result["database_sha256"]
    assert result["case_id"] == case["case_id"]
    assert result["expected"] == expected
    assert result["domain_status"] == expected["risk"]
    assert result["password"] and len(result["password"]) >= 24


@pytest.mark.parametrize("failure", ["non_synthetic", "enabled_job", "existing_target", "relative_target"])
def test_export_refuses_unsafe_or_ambiguous_fixture(asset_env, tmp_path, failure):
    from .browser_fixture import export_rc02_case
    from pam.jobs.models import JobDefinition
    from tests.collector.test_retention_foundation import NOW
    target = tmp_path / "new-case"
    if failure == "non_synthetic": asset_env["source"].identifier = "real-source"
    elif failure == "enabled_job":
        JobDefinition.objects.create(job_key="synthetic", handler_key="synthetic", start_at=NOW,
            interval_seconds=1, enabled=True)
    elif failure == "existing_target": target.mkdir()
    elif failure == "relative_target": target = Path("relative-not-scratch")
    with pytest.raises(ValueError): export_rc02_case(asset_env, VECTORS["cases"][0], target)
