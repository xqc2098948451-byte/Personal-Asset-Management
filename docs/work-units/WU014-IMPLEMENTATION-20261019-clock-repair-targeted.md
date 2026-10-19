# WU014 full-suite prerequisite: deterministic audit-clock test repair

`result=PASS / passed=174 / exit_code=0` applies to the targeted run below. Complete backendR3 remains pending fresh review.

Root cause: this preexisting test used fixed `as_of=2026-10-14`, but its implicit `recorded_at` values came from real current UTC. On2026-10-19, the selector correctly filtered the failure audit as future relative to that as-of. Both old test and production adapter Git blobs matched BASE2604 before this repair; the two audit model definitions also match BASE by AST.

Only `test_wrong_identity_evidence_conflict_is_preserved_then_recovers` changed. Its local monkeypatch controls `recorded_at` Field.get_default for SourceValidationRecord/BondCollectionFailure: initialNOW, failureNOW+1s, recoveryNOW+2s. All five original conflict/readiness/recovery assertions and fixed as-of remain. Three additional assertions check exact audit values and strict ordering. No production filtering/runtime changed.

- RED: original single test `1 failed in 3.56s`, exit1; actual read-only investigation stdout preserved as [WU014-IMPLEMENTATION-20261019-clock-repair-red.txt](WU014-IMPLEMENTATION-20261019-clock-repair-red.txt).
- Single GREEN: `1 passed in 5.41s`, exit0; [WU014-IMPLEMENTATION-20261019-clock-repair-single-green.txt](WU014-IMPLEMENTATION-20261019-clock-repair-single-green.txt).
- Extended GREEN: `174 passed in 117.08s`, exit0; prior141 selections plus complete bond contracts file33 tests; [WU014-IMPLEMENTATION-20261019-clock-repair-green.txt](WU014-IMPLEMENTATION-20261019-clock-repair-green.txt).

Command (cwd `backend`):

```text
.venv-current/Scripts/python.exe -B -m pytest tests/collector/test_fund_universe.py tests/collector/test_retention_foundation.py tests/collector/test_fund_nav.py tests/collector/test_fund_nav_regressions.py tests/security/test_session.py::test_sqlite_auth_database_is_a_real_file_in_delete_mode tests/collector/test_bond_contracts.py -q
```

All nine original runtime files retain identical before/after SHA256. Original140 and141 targeted receipts remain unchanged. Only one backend file and one function changed; production bond adapter and SOURCE01 remain untouched.

FullR2 is preserved as a complete failing run:1975total /1974passed /1failed /0errors /0skipped, exit1, pytest1828.87seconds. Its sole failure was this test; original JSON/log/XML remain separate evidence and are not overwritten by the targeted success.

Exact hashes, commands, baseline Git blob proof and fullR2 references are in [WU014-IMPLEMENTATION-20261019-clock-repair-targeted.json](WU014-IMPLEMENTATION-20261019-clock-repair-targeted.json).

Parent gates still required: strict11-file code scope + new commit + new overlay → R3fresh independent review → exact-tree full backendR3. No commit or full suite was performed by this repair implementer.
