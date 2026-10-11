# WU-007 implementation record

Authorization: WU-007 only; MANUAL_GIT_GOVERNANCE; starting main `0326079173774b5f765aeb22087442628d18999e`.
Spec: frozen `docs/implementation/WORK_UNITS.md#wu-007` and the explicit execution request supplied in this chat.
Goal: persist three independent, monthly, manually confirmed physical cash facts through the existing confirmation protocol.
Architecture: immutable CashPosition identities and append-only CashPositionRevision; cash-specific normalization/resolution/serialization; existing AccountConfirmation, HMAC challenge, idempotency, CoreAudit and generation CAS. Forward SQLite migration preserves existing rows, triggers and indexes transactionally.
Tech stack: existing Python 3.13, Django 5.2, SQLite and stdlib; no dependencies or lock changes.

## Execution plan

The user supplied and authorized the design and execution workflow. No new architecture choice is required. The requested single candidate commit and feature-only push govern the execution workflow.

- [x] Task 1: write cash classification/amount/schema/API tests first and observe missing cash support. Cash candidate uses `position_id`, `cash_kind` on CREATE only, `amount`, `currency=CNY`, `intended_asset`; bases use `{cash_revision: UUID}`; carry uses `{position_id, confirmation_id}`. Test exact values, typed intended assets, mutually exclusive categories, forbidden fields and no financial calculations.
- [x] Task 2: persistence and forward upgrade. Extend `accounts/models.py` with CashPosition(id, owner PROTECT, immutable cash_kind, created_at) and CashPositionRevision(position PROTECT, confirmation PROTECT, amount_minor int64, currency, nullable intended_asset_class/intended_equity_bucket, as_of_date, operation CREATE/REVISE and inherited AcceptedRevision fields). Add `0006_cash_manual_facts` and `0007_cash_guards`. Verify WU-006-shaped upgrade, every old row/trigger/index, generation, missing-guard/restore/rebuild rollback and retry, integrity/FKs.
- [x] Task 3: cash adapter and shared protocol. Create `accounts/cash.py`: normalize_change, normalize_intended_asset, normalize_candidate, normalize_bases, cash_fact, serialize_position, context, resolve, write_revision. Dispatch `funds.normalize_candidate/normalize_bases` by module; dispatch shared confirmation context/resolve/serialization/write by module. Shared services retain challenge/transaction/audit/generation. Existing amount changes alone produce CASH_AMOUNT_CHANGE_REVIEW_REQUIRED; initial zero and intended-only changes do not. Reject cash on archive purpose before identity lookup.
- [x] Task 4: durability and atomicity. Real disk tests exercise concurrent same-key/preview/stale-base requests, transactional failures at generation/confirmation/identity/revision/audit/pre-commit boundaries, independent-process restart and original-request replay. Test multi-source carry selects greatest published_generation among actual selected sources and preserves per-revision provenance; exact timestamps/revisions remain independent across modules.
- [x] Task 5: full backend regression and fresh disk migration; makemigrations drift, system/pip checks; read-only independent final implementation review; frozen/scope/lock/main checks; create one candidate commit and push only wu-007-cash-manual-facts. Return exact requested handoff evidence and stop.

## Global constraints and review focus

CNY scale 2 only; nonnegative exact signed-int64 minor units, zero allowed, no floats/nonfinite/rounding/FX. Pending intended asset is nullable or equity plus a closed equity bucket, bond, or gold; no product IDs and no side effects on actual holdings/strategy/DCA. Cash identity has no archive/delete/unarchive. No frontend, imports, credentials, connectors, real data, calculations, status engine, scheduler, deployment or WU-008. Frozen authorities/manifests, historical migrations 0001–0005, `.gpt-codex/**`, investment-framework and locks remain unchanged.

Review focus: all SQLite custom/cross-table triggers and explicit indexes survive rebuild; migration failures leave schema/data/recorder unchanged; cash UUID collisions cannot dispatch archive to another module; same-value carry creates a new monthly revision without refreshing other modules; canonical amounts and intended-only edits bind correctly to shared challenge/idempotency.

## Execution evidence

Pre-execution: local main = origin/main = live GitHub main = starting SHA; main clean. Repository ID 1403500640 verified through GitHub API. WU-001–006 commits and accounts migrations 0001–0005 present. Product 5/5, Architecture 23/23 and Plan 8/8 manifest entries match both HEAD and disk Git blobs.

Native worktree tool returned `Not a git repository` for the parent chat directory; Git fallback created the user-specified worktree and exact feature branch. Baseline uses the existing WU-006 ignored virtual environment without installing or changing dependencies.

TDD RED: `python -m pytest -q tests/unit/test_cash_classification.py` returned 17 failed / 29 passed (exit 1). Positive exact-value, zero/classification, intended-asset and typed revision/carry cases failed because cash is not yet a supported module. Existing closed-schema negative cases already rejected input; their validity is rechecked alongside successful cash inputs after implementation. The initial API zero-cash test separately returned 400 INVALID_REQUEST instead of 200 before support.

Initial baseline: 485 passed / 2 failed in 585.59s, exit 1. Failures were `tests/test_dev_entrypoint.py::test_backend_entrypoint_reaches_waitress_with_each_path_kind[default]` and `[relative]`: the shared executable was outside this worktree and its expected local `.venv-current` did not exist. No production files had changed. Copied the identical ignored locked virtual environment into this worktree, without changing dependencies or tests; targeted startup verification and the final full suite use this local executable. This initial run is not reported as a passing full baseline.

## Cash fact and protocol contract

`CashPosition` / `accounts_cashposition`: UUID identity, owner PROTECT, immutable cash_kind and UTC created_at; DB UNIQUE(owner,cash_kind) and closed EMERGENCY/INVESTMENT/PENDING_ALLOCATION enum. No archive state or physical-delete path.

`CashPositionRevision` / `accounts_cashpositionrevision`: inherited AcceptedRevision UUID, protected previous_revision and logical reference metadata; position and confirmation PROTECT; amount_minor signed-int64 integer cents; explicit currency CNY; nullable intended_asset_class/equity_bucket; CREATE/REVISE; as_of_date and created_at match confirmation. One root and one successor, same-position predecessor, increasing confirmation generation and DB/ORM immutability. Current fact is the unique leaf, not a mutable balance row.

Amount is existing CNY scale-2 exact money, nonnegative with zero allowed, maximum CNY 92233720368547758.07. No float, bool, nonfinite, rounding, sub-cent or overflow; equivalent trailing zeros canonicalize. Unsupported currencies are rejected without FX assumptions. Pending intended asset is null or equity plus sp500/nasdaq100/china_low_vol_dividend, bond or gold with null bucket. Non-pending intended fields must be null; product/holding identifiers are forbidden.

Only the existing context/preview/commit routes accept cash. The outer shared envelope remains schema_version/module/period/as_of/changes/carry_forward/dca_changes; cash dca_changes is empty. CREATE names position_id/cash_kind; REVISE never accepts cash_kind. Cash typed bases are `{position_id: {cash_revision: UUID}}`; carry selections are `{position_id, confirmation_id}` without fake DCA flags. Responses and preview summaries use cash_positions. Archive preview/commit reject CASH_ARCHIVE_NOT_SUPPORTED before fund/bond identity lookup, including synthetic UUID collisions.

Context exposes positions/current IDs, amount/currency/intention, last cash confirmation, previous-period facts, draft carry sources, typed bases and generation inside the shared read transaction. Context and preview write no facts or generation. Explicit carry commit creates another immutable revision and monthly AccountConfirmation even for the same amount. Source kind/carry_from obey existing manual-vs-carry guard; confirmation carry_from is the greatest published_generation among actually selected sources, while each previous_revision preserves its exact source confirmation.

Every existing amount change, including one cent or zero, requires CASH_AMOUNT_CHANGE_REVIEW_REQUIRED. Initial CREATE and unchanged amount/intended-only corrections do not invent a threshold. The existing 600-second HMAC owner/session/preview/content/base/generation/high-impact binding is reused unchanged. No cash token table, confirmed=true bypass or separate challenge service. Persistent replay retains the existing session and 600-second expiry validation; expired replay is not redesigned here.

Commit uses the existing short write and generation CAS, durable idempotency and preview consumption. Same key/canonical request returns the original immutable result; different request or consumed preview under a new key returns 409. Accepted confirmation, identity/revision and reference-only CoreAudit publish once; errors roll back all writes. Audit entity is cash_position, revision cash_position_revision, CREATE/REVISE, with old/new/confirmation/challenge references and no amount/intended details.

Pending CNY 20000 intended Nasdaq100 remains amount_minor=2000000 physical cash. Tests compare all fund/bond/DCA/strategy rows, timestamps and revisions unchanged. No virtual holding, cost/units/face mutation, automatic deduction or inference about fund in-transit facts. Tests also exclude coverage, totals, weights, deviation, data-status metrics and actual bank/import/transfer/mutation routes. All financial/credential/import field injections are rejected by the closed envelope/change schemas.

## Targeted GREEN and setup corrections

- Local virtualenv startup tests: 3 passed in 4.84s, exit 0; pip check clean. The copied environment is ignored and contains the same existing locked dependencies; no install was performed.
- Unit cash group: 46 passed in 0.07s, exit 0.
- Persistence invariants plus upgrade/failure group: 57 passed in 25.07s, exit 0. Subsequent strengthened old carry/bond/custom/cross-table guard behavior assertions: affected upgrade test 1 passed in 3.62s, exit 0.
- API group: 141 passed / 1 failed in 309.39s, exit 1. The failure was a test setup error: requesting CSRF after adding a second user correctly activates owner-readiness rejection. Obtain CSRF first, then create/login the non-owner; affected case 1 passed in 2.72s, exit 0. This partial group is not presented as a successful final full run.
- Atomicity/restart group: 18 passed in 39.55s, exit 0. Three races use two distinct real SQLite connections; eleven failures are injected after actual writes (CREATE generation/confirmation/identity/revision/audit/pre-commit; REVISE same except identity creation). Compare complete raw account/core/strategy rows before/after failure, then successful retry and unchanged replay. Stale base/generation, same key conflict, same preview/new key, original response after later revision and canonical trailing-zero replay are covered.
- Independent writer/reader restart evidence: 1 passed in 3.69s, exit 0. Different process IDs; 3 identities, 4 revisions, 2 confirmations, 4 audits, generation 2. Every cash column, confirmation/audit/SystemState row, context and original replay match; replay adds nothing.
- Existing stale assertions were reproduced as 3 failed / 14 passed in 13.91s. Two exact table inventories gain only the authorized cash tables; forbidden calculation/trade/market tables remain excluded. The legacy bond upgrade invalid-module vector becomes crypto because cash is now authorized. The affected existing group then gives 5 passed in 11.29s, exit 0.

## Upgrade, failure and integrity evidence

Forward `0006_cash_manual_facts.py` requires all 72 published WU-001–006 guards before mutation. It captures every old table's column names and values, all triggers (including operator/custom/cross-table SQL), and every explicit index. One transactional AccountConfirmation rebuild expands only its module CHECK, restores exact SQL and verifies identical complete snapshots plus FK/integrity checks before adding the cash models. `0007_cash_guards.py` adds the ten cash guards. Historical migrations 0001–0005 are unchanged.

The upgrade test starts a real WU-006 disk DB with equity/gold manual and carry confirmations, bond direct-face and units conversion including unit_source_confirmation, additional strategy version/audits, and generation 7. A separate process runs manage.py migrate --noinput. All 25 old tables retain their columns and rows; auth_permission/contenttypes and django_migrations retain every old row and append only legitimate new records. IDs, content/request hashes, carry_from and bond source references remain equal, generation stays 7. All 74 old trigger SQL definitions and 44 old explicit-index SQL definitions remain identical. After upgrade there are 84 triggers (74 retained + 10 new); fresh DB has 82 triggers (72 existing + 10 new) and 48 explicit indexes (42 existing + 6 new cash indexes).

Failure injection covers missing account carry guard, missing bond conversion guard, missing core audit guard, missing strategy schema guard, trigger-restoration failure and failure after actual table rebuild. Each fails closed and compares complete schema/data/migration-recorder state unchanged; restore the missing guard or remove injection and retry succeeds. Old carry, bond conversion/revision, custom and cross-table guards are explicitly exercised after upgrade. Unsupported module crypto remains rejected; cash is accepted.

Fresh disk path is ignored ops/local/.artifacts/wu-007/final-fresh.scratch.sqlite3, PAM_ENVIRONMENT=test. Local Python commands manage.py migrate --noinput, manage.py makemigrations --check --dry-run, manage.py check and -m pip check all exit 0. Output: No changes detected; System check identified no issues (0 silenced); No broken requirements found. PRAGMA integrity_check=[("ok",)]; foreign_key_check=[]. No application startup auto-migration was added.

## Trigger and index inventory

The following inventory is captured from the final fresh database; the WU-006-shaped upgrade additionally preserves operator triggers synthetic_cash_upgrade_cross and synthetic_cash_upgrade_custom, and operator indexes synthetic_cash_upgrade_bond_index and synthetic_cash_upgrade_confirmation_index. All named old trigger/index SQL is compared exactly by the upgrade test.

Preserved upgrade triggers (74):

```text
accounts_accountconfirmation_no_delete
accounts_accountconfirmation_no_replace
accounts_accountconfirmation_no_update
accounts_accountconfirmation_safe_insert
accounts_bond_code_guard
accounts_bond_conversion_guard
accounts_bond_holding_archive_only
accounts_bond_holding_no_delete
accounts_bond_holding_no_replace
accounts_bond_holding_safe_insert
accounts_bond_revision_guard
accounts_bondholdingrevision_no_delete
accounts_bondholdingrevision_no_replace
accounts_bondholdingrevision_no_update
accounts_bondholdingrevision_safe_insert
accounts_bondinstrument_no_delete
accounts_bondinstrument_no_replace
accounts_bondinstrument_no_update
accounts_bondinstrument_safe_insert
accounts_confirmation_carry_guard
accounts_confirmation_guard
accounts_dca_revision_guard
accounts_dcaplan_no_delete
accounts_dcaplan_no_replace
accounts_dcaplan_no_update
accounts_dcaplan_safe_insert
accounts_dcaplanrevision_no_delete
accounts_dcaplanrevision_no_replace
accounts_dcaplanrevision_no_update
accounts_dcaplanrevision_safe_insert
accounts_fund_code_guard
accounts_fundinstrument_no_delete
accounts_fundinstrument_no_replace
accounts_fundinstrument_no_update
accounts_fundinstrument_safe_insert
accounts_holding_archive_only
accounts_holding_no_delete
accounts_holding_no_replace
accounts_holding_revision_guard
accounts_holding_safe_insert
accounts_holdingrevision_no_delete
accounts_holdingrevision_no_replace
accounts_holdingrevision_no_update
accounts_holdingrevision_safe_insert
core_coreaudit_no_delete
core_coreaudit_no_replace
core_coreaudit_no_update
core_coreaudit_payload_guard
core_coreaudit_safe_insert
core_generation_insert_type
core_generation_update_type
strategy_activation_chain_guard
strategy_goal_integer_guard
strategy_goaldefinition_no_delete
strategy_goaldefinition_no_replace
strategy_goaldefinition_no_update
strategy_goaldefinition_safe_insert
strategy_parameter_json_guard
strategy_parameter_schema_guard
strategy_strategyactivation_no_delete
strategy_strategyactivation_no_replace
strategy_strategyactivation_no_update
strategy_strategyactivation_safe_insert
strategy_strategyparameter_no_delete
strategy_strategyparameter_no_replace
strategy_strategyparameter_no_update
strategy_strategyparameter_safe_insert
strategy_strategyversion_no_delete
strategy_strategyversion_no_replace
strategy_strategyversion_no_update
strategy_strategyversion_safe_insert
strategy_version_insert_guard
synthetic_cash_upgrade_cross
synthetic_cash_upgrade_custom
```

New cash triggers (10):

```text
accounts_cash_confirmation_guard
accounts_cash_revision_guard
accounts_cashposition_no_delete
accounts_cashposition_no_replace
accounts_cashposition_no_update
accounts_cashposition_safe_insert
accounts_cashpositionrevision_no_delete
accounts_cashpositionrevision_no_replace
accounts_cashpositionrevision_no_update
accounts_cashpositionrevision_safe_insert
```

Preserved upgrade explicit indexes (44):

```text
accounts_accountconfirmation_carry_from_id_e4757776
accounts_accountconfirmation_owner_id_9c5cd429
accounts_bond_linear
accounts_bond_root
accounts_bondholding_instrument_id_b169c13a
accounts_bondholding_owner_id_b0ae203f
accounts_bondholdingrevision_confirmation_id_81425723
accounts_bondholdingrevision_holding_id_9a098b55
accounts_bondholdingrevision_previous_revision_id_41e4c75b
accounts_bondholdingrevision_unit_source_confirmation_id_6acc2d2e
accounts_confirmation_period
accounts_dca_linear
accounts_dca_root
accounts_dcaplanrevision_confirmation_id_59cff815
accounts_dcaplanrevision_plan_id_026a72a7
accounts_dcaplanrevision_previous_revision_id_45727629
accounts_holding_fund_id_8270ee78
accounts_holding_linear
accounts_holding_owner_id_5386926e
accounts_holding_root
accounts_holdingrevision_confirmation_id_a31488d9
accounts_holdingrevision_holding_id_5fdffc9e
accounts_holdingrevision_previous_revision_id_c5ac0950
auth_group_permissions_group_id_b120cbf9
auth_group_permissions_group_id_permission_id_0cd325b0_uniq
auth_group_permissions_permission_id_84c5c92e
auth_permission_content_type_id_2f476e4b
auth_permission_content_type_id_codename_01ab375a_uniq
auth_user_groups_group_id_97559544
auth_user_groups_user_id_6a12ed8b
auth_user_groups_user_id_group_id_94350c0c_uniq
auth_user_user_permissions_permission_id_1fbb5f2c
auth_user_user_permissions_user_id_a95ead1b
auth_user_user_permissions_user_id_permission_id_14a6b632_uniq
core_coreaudit_actor_id_12f5884f
django_content_type_app_label_model_76bd3d3b_uniq
django_session_expire_date_a5c62663
login_attempt_retention
strategy_strategyactivation_strategy_version_id_5a1e58aa
strategy_strategyparameter_strategy_version_id_e116e87a
strategy_strategyversion_created_by_id_3e5119de
strategy_strategyversion_parent_version_id_4180e6ab
synthetic_cash_upgrade_bond_index
synthetic_cash_upgrade_confirmation_index
```

New cash explicit indexes (6):

```text
accounts_cash_linear
accounts_cash_root
accounts_cashposition_owner_id_c4b78374
accounts_cashpositionrevision_confirmation_id_64126241
accounts_cashpositionrevision_position_id_2f8fd8b8
accounts_cashpositionrevision_previous_revision_id_11d3ec73
```

## Scope and independent implementation review

Final manifest verification reads every frozen Git blob from HEAD and compares each on-disk Git blob: Product 5/5, Architecture 23/23, Implementation Plan 8/8. Protected-path diff is empty for all manifests, .gpt-codex, docs/investment-framework, frontend, backend requirements.lock/requirements-test.lock, frontend package-lock.json and historical accounts migrations 0001–0005. Exactly 18 implementation/test/documentation paths are changed. Only synthetic financial fixtures are present. No third-party dependency, frontend implementation or future work unit is introduced.

Authoritative main checkout remains clean. Local main, origin/main, git ls-remote main and live GitHub main remain 0326079173774b5f765aeb22087442628d18999e. GitHub repository ID 1403500640 and xqc2098948451-byte/Personal-Asset-Management were verified before implementation. One candidate commit with that direct parent will be pushed only to wu-007-cash-manual-facts after all acceptance checks. No main merge, PR or WU-008 initiation is authorized.

A fresh read-only reviewer inspected the user request, cash adapter/shared services/models/0006/0007, all new tests, legacy assertion adjustments and relevant HMAC/transaction/API/immutability contracts. No Critical/Important/Minor findings. It also ran an independent temporary disk DB (not the full suite's database): three CREATE categories, same-month Emergency amount and Pending intended-only correction, then mixed two-source carry and Pending manual correction. Result: 3 identities, 8 revisions, 3 confirmations, 8 audits, generation 3; greatest actually selected carry generation, normal intended-only correction, exact historical replay without row changes, nested bank_account rejection, integrity ok and FK empty, exit 0. This implementation review does not replace the user's requested GPT candidate review or authorize merging.

All tests use existing local runtime and synthetic data. No persistent server or deployment is started. The inherited compatibility test briefly exercises real loopback Waitress HTTP and closes its listener/thread. Entrypoint child processes reach Waitress and exit on an intentionally reserved port. These are regression checks, not a deployed or persistent service. Ignored test databases/logs and local virtualenv are not included in Git.

## Exact changed paths

```text
backend/pam/accounts/README.md
backend/pam/accounts/cash.py
backend/pam/accounts/confirmation.py
backend/pam/accounts/funds.py
backend/pam/accounts/models.py
backend/pam/accounts/migrations/0006_cash_manual_facts.py
backend/pam/accounts/migrations/0007_cash_guards.py
backend/tests/cash_fixtures.py
backend/tests/api/test_cash_confirmation.py
backend/tests/unit/test_cash_classification.py
backend/tests/database/test_cash_atomicity.py
backend/tests/database/test_cash_invariants.py
backend/tests/database/test_cash_restart.py
backend/tests/database/test_cash_upgrade.py
backend/tests/database/test_account_invariants.py
backend/tests/database/test_bond_upgrade.py
backend/tests/security/test_session.py
docs/work-units/WU-007-implementation.md
```

## Final complete backend regression

Worktree backend command: `& '.\.venv-current\Scripts\python.exe' -m pytest -q`.

Final result: **750 passed in 1012.90s (0:16:52), exit 0**. This includes all 487 inherited WU-001–006 tests and 263 cash tests (46 unit, 142 API, 50 database invariants, 7 upgrade/failure, 18 atomicity/restart). No source/test edits occurred during the final run; hashes for all 57 source/test files match the fixed regression snapshot. Only documentation was completed during that run.

All existing authentication/session/CSRF, local bootstrap/runtime, exact-value/references, core persistence/generation/audit, strategy config/publication/history, fund confirmations/carry correction and bond confirmation/conversion/upgrade/atomicity cases passed. The final full run incorporates the corrected non-owner API setup and all three justified legacy assertion updates; earlier failed/partial runs remain recorded above and are not substituted for this final result.

All authorized acceptance checks and the independent read-only implementation review are complete. The candidate commit's SHA, parent, exact remote branch SHA and clean Git status are returned in the external handoff after the one commit and feature-only push. No additional implementation commit, main merge, deployment or later work unit is authorized.

Next action: Return WU-007 candidate to GPT for independent review. Do not merge main. Do not begin WU-008.
