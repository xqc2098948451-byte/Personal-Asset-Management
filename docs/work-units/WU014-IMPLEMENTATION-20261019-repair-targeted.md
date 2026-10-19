# WU014 security schema-inventory repair evidence

`result=PASS / passed=141 / exit_code=0` applies to this targeted repair run. Full backend remains pending a fresh review and round2.

Root cause: `test_sqlite_auth_database_is_a_real_file_in_delete_mode` precisely matched the pre-WU014 table set. Migration0011 legitimately adds seven WU014 tables. The real-file, DELETE journal mode and FK assertions passed before the inventory assertion failed.

Minimal repair: only `backend/tests/security/test_session.py`, four added lines containing the seven explicit table names; no removed lines. Exact `==` and all prior assertions remain unchanged. All nine original runtime file hashes match their pre-repair bytes. Original140-targeted receipts were not edited.

- RED: same individual security test, `1 failed in 2.93s`, exit1. [WU014-IMPLEMENTATION-20261019-repair-red.txt](WU014-IMPLEMENTATION-20261019-repair-red.txt).
- GREEN: original four files plus that individual security test, `141 passed in 114.36s`, exit0. [WU014-IMPLEMENTATION-20261019-repair-green.txt](WU014-IMPLEMENTATION-20261019-repair-green.txt).

Command (cwd `backend`):

```text
.venv-current/Scripts/python.exe -B -m pytest tests/collector/test_fund_universe.py tests/collector/test_retention_foundation.py tests/collector/test_fund_nav.py tests/collector/test_fund_nav_regressions.py tests/security/test_session.py::test_sqlite_auth_database_is_a_real_file_in_delete_mode -q
```

Full R1 preservation: original round stopped after the confirmed schema-inventory failure, exit4294967295, no JUnit or complete summary. Its stored count0 values mean unavailable summary counts, not zero observed failures. The original R1 receipt/log remain unchanged by this repair.

Other inventory search found no further affected full-schema hardcoding: accounts/core checks use prefix/subset boundaries, and upgrade snapshots compare dynamic inventories.

Machine-checkable commands, log SHA256 values, repaired file hash and before/after hashes of all nine runtime files are in [WU014-IMPLEMENTATION-20261019-repair-targeted.json](WU014-IMPLEMENTATION-20261019-repair-targeted.json).

Next parent gates: new code commit + updated overlay → fresh independent code review → complete backend round2. Implementer made no commit and ran no full suite.
