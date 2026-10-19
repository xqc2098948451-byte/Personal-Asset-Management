"""Run the full backend only after independent review of this exact code tree."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
import argparse

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "docs/work-units"
P = "WU014-IMPLEMENTATION-20261019"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8").strip()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round", type=int, default=1)
    args = parser.parse_args()
    assert 1 <= args.round <= 99
    review_path = D / (P + "-code-review.json")
    review = json.loads(review_path.read_text("utf-8-sig"))
    assert review["result"] == "PASS" and review["material_finding_count"] == 0
    assert review["material_findings"] == []
    reviewed_work = review["reviewed_source_work_sha"]
    tree = git("rev-parse", "HEAD:backend")
    assert git("rev-parse", reviewed_work + ":backend") == tree
    assert review["reviewed_backend_tree"] == tree
    assert not git("status", "--porcelain", "--untracked-files=normal", "--", "backend")
    stem = P + "-full-backend-r" + str(args.round)
    log = D / (stem + ".log")
    junit = D / (stem + ".xml")
    round_record = D / (stem + ".json")
    assert not any(p.exists() for p in (log, junit, round_record)), "Never overwrite a completed/failed test round."
    command = [sys.executable, "-X", "utf8", "-m", "pytest", "-q", "--tb=short", "--durations=10", "--junitxml=" + str(junit)]
    started = datetime.now(timezone.utc)
    with log.open("w", encoding="utf-8", newline="\n") as stream:
        process = subprocess.Popen(command, cwd=ROOT / "backend", stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        for line in process.stdout:
            stream.write(line)
            stream.flush()
            print(line, end="", flush=True)
        exit_code = process.wait()
    finished = datetime.now(timezone.utc)
    counts = dict(tests=0, failures=0, errors=0, skipped=0)
    if junit.exists():
        suites = ET.parse(junit).getroot()
        for suite in suites.iter("testsuite"):
            for key in counts:
                counts[key] += int(suite.attrib.get(key, "0"))
    unchanged = git("rev-parse", "HEAD:backend") == tree and not git(
        "status", "--porcelain", "--untracked-files=normal", "--", "backend")
    passed = exit_code == 0 and counts["tests"] > 0 and counts["failures"] == counts["errors"] == 0 and unchanged
    record = dict(schema_version=1, test_round=args.round, result="PASS" if passed else "FAIL", exit_code=exit_code,
                  started_at=started.isoformat(), finished_at=finished.isoformat(),
                  duration_seconds=(finished-started).total_seconds(), command=command,
                  scope="COMPLETE_BACKEND_SUITE_NO_SELECTION_FILTER", git_head=git("rev-parse", "HEAD"),
                  reviewed_source_work_sha=reviewed_work, backend_tree=tree,
                  exact_reviewed_backend_tree_unchanged=bool(unchanged), independent_code_review="PASS",
                  code_review_sha256=sha(review_path), python=sys.version, platform=platform.platform(),
                  counts=counts, passed=counts["tests"]-counts["failures"]-counts["errors"]-counts["skipped"],
                  stdout_log=log.relative_to(ROOT).as_posix(), stdout_sha256=sha(log),
                  junit_path=junit.relative_to(ROOT).as_posix(), junit_sha256=sha(junit) if junit.exists() else None,
                  scheduler_activation=False, cleanup_activation=False)
    encoded = json.dumps(record, ensure_ascii=False, indent=2)+"\n"
    round_record.write_text(encoded, "utf-8", newline="\n")
    if passed:
        (D / (P + "-full-backend.json")).write_text(encoded, "utf-8", newline="\n")
    print(json.dumps(record, ensure_ascii=False), flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
