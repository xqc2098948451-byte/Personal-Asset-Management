# WU-011 / WU-012 / WU-019 isolated integration evidence

This ordinary implementation audit does not change frozen baselines, the DAG,
requirement ownership, user decisions or Gate authorization. It describes the
combined candidate before its final full backend regression; it does not claim
main integration or a release Gate pass.

## Reviewed inputs and ordinary merge history

- Stable main base: `22a0fc0e9cd4070c783393d5ff4223f73b25b7dc`.
- WU-012: `3e4b0fb23be526bb3142def0390a408b7a6d53c8`, branch
  `wu-012-public-market-foundation`; ordinary merge
  `bbc237f196346b282a989de9db316c628d90dbd3`.
- WU-019: `57b593bc7069266486f8da1b9edbe6ea619900ec`, branch
  `wu-019-scheduler-foundation`; ordinary merge
  `10edcbf7b84306e14c8b170fa8d31796e292813c`.
- WU-011: `5b202bc9fda4d4e3ba6aba40acfed0dc2585b648`, branch
  `wu-011-bond-portfolio-metrics`; conflict-free ordinary merge
  `51475692cfb7130fc17e2e96f50ded6aff0329a2`.
- Combined branch: `integration-wu-011-012-019`, isolated checkout
  `D:/Asset Manage/Personal-Asset-Management-integration-011-012-019`.

All inputs had independent review before their merges. The WU-012 five minimal
retention repairs followed the user's explicit affected-scope resumption.
Production cleanup remains disabled; this work used isolated test databases and
does not implement WU-020 source or retention jobs.

## Merge resolution scope

The WU-019 merge resolved three shared files only:

1. `backend/pam/config/settings.py`: retain both `MarketConfig` and `JobsConfig`
   in `INSTALLED_APPS`.
2. `backend/tests/security/test_session.py`: preserve exact schema equality,
   combining the original 27 tables, 13 market tables and 8 job tables. Real-file,
   DELETE journal mode and FK assertions remain intact.
3. `backend/tests/database/test_core_persistence.py`: exclude both later apps
   when constructing the legacy WU-002 file. The upgrade still enables all
   current apps; original owner, session, rate-limit, generation and file
   assertions remain intact.

The market production directory and collector tests match reviewed WU-012;
jobs production and scheduler tests match reviewed WU-019; portfolio production
and tests match reviewed WU-011. No business calculation, protection resolver,
scheduler transition or numerical expectation was changed during integration.

## Verification completed before this audit commit

Commands use this checkout's `backend/.venv-current`, based on Python 3.13.16,
with hash-locked binary dependencies. No global-runtime substitution was used.

- WU-011 sealed `5b202bc`: full backend regression, **1180 passed in 1526.96s**,
  exit 0. Evidence: WU-011 `.venv/wu011-5b202bc-full.log` and `.exit`.
- WU-019 sealed `1881f0e1edf7521f61a820407eff561f4d71b995`: full backend
  regression, **1178 passed in 1719.53s**, exit 0. The subsequent `57b593bc`
  legacy-fixture/audit-only supplement independently passed five affected
  tests in 19.15s; production blobs were unchanged.
- WU-012 sealed `fb53de3d29ae77a0bae7537fa3d371aee6a9a745`: full backend
  regression, **1209 passed / 1 failed in 1591.11s**, exit 1. The failure was
  the legacy fixture's missing `MarketConfig` exclusion. Supplement `3e4b0fb`
  preserves all upgrade assertions and changes no production code; its 78
  affected tests passed, with independent review and a fresh failed-test
  reproduction passing. The original failed full log remains failed evidence.
- First isolated market integration: **78 passed in 23.72s**.
- Market/jobs merge seam: exact schema, legacy upgrade and three development
  entrypoints, **5 passed in 16.66s**.
- Combined `51475692`: **154 passed in 193.47s**, exit 0, using:

  ```text
  python -m pytest -q tests/collector \
    tests/integration/test_scheduler_lifecycle.py \
    tests/calculation/test_bond_portfolio.py \
    tests/security/test_session.py::test_sqlite_auth_database_is_a_real_file_in_delete_mode \
    tests/database/test_core_persistence.py::test_upgrade_existing_wu002_file_keeps_auth_sessions_and_rate_limits \
    tests/test_dev_entrypoint.py
  ```

  Ignored evidence: `.venv/integration-514-target.log` and `.log.exit`.
- Independent seam review of `51475692`: no finding; two fresh upgrade/schema
  tests passed in 8.39s. A separately created temporary database migrated to
  **48 tables / 176 triggers**, including 81 market and 13 job guards;
  `protection_complete` defaults to False, generation remains 0, and FK/integrity
  checks passed.
- Frozen authority comparison: product **5/5**, architecture **24/24**, plan
  **9/9** MATCH; archived framework/research trees unchanged; diff check passed.

## Remaining integration checks

This audit-only commit requires final independent binding review. Then run one
full backend regression against the sealed combined commit without source
changes. Main integration requires that run to pass, clean trees, closed review
findings and a fresh authority check. The combined full result is not yet known
at the time of this record.

No source-validation checkpoint, production runtime acceptance, user acceptance
or server deployment authorization is asserted here. WU-013/014/015/017/018
implementation must consume WU-012 only after reviewed stable main integration.

## Final sealed regression and reviewed main integration

The preceding pending checks describe the original audit commit. They have now
been completed against sealed `72926267994b074c97f8bfbfba52889173263a4c`.

- Full backend: **1294 passed in 1674.83s (27:54)**, exit 0, completed
  `2026-10-12T17:26:30.8386874Z`. The source SHA and clean state were unchanged
  throughout the run. Runtime remained own Python 3.13.16 and Node 24.21.0.
- Exact ignored evidence at the integration checkout root:
  `.venv/integration-729-full.log`, `.log.exit`, `.log.preflight.json` and
  `.log.completion.json`. Independent readonly final log/source binding: PASS.
- Reviewed main ordinary merge:
  `0e20c1a6e8a336e7ddd1d3e3132489b5e5133531`. Its complete tracked tree exactly
  matches the fully tested integration seal; no additional source changes were
  made. Main's own runtime then passed the two schema/legacy tests and three
  development entrypoints: **5 passed in 12.05s**, exit 0.
- Fresh product 5/5, architecture 24/24, plan 9/9 and protected-tree comparison
  passed. The original WU-012 failed full log remains failed historical evidence;
  the corrected fixture is covered by the new combined full result.

This closes the implementation/review/integration checks for WU-011, WU-012 and
WU-019. Source checkpoints, production cleanup, release Gates, user acceptance
and deployment authorization remain separate and have not been asserted.
