# WU-006 implementation record

Authorization: WU-006 only; MANUAL_GIT_GOVERNANCE; starting main `0a9b12d60856c5c1ac482657b63ae1bfbb45d2e7`.
Spec: frozen `docs/implementation/WORK_UNITS.md#wu-006` and the explicit 66-item execution/handoff request.
Goal: extend the WU-005 confirmation protocol to synthetic bond account balance facts.
Architecture: three separate bond identities/revisions; shared AccountConfirmation, HMAC challenge, persistent replay, CoreAudit and generation CAS. Forward SQLite rebuild captures/restores all existing triggers and checks unchanged confirmation rows and FK integrity.
Tech stack: existing Python 3.13.16, Django 5.2.18, SQLite and stdlib; exact existing locks.

## Execution plan

Inline execution under executing-plans/TDD; final candidate is a single reviewed commit after verification. User's explicit feature-push instruction overrides generic workflow approval prompts.

- [x] Task 1: quantity boundary. Create `accounts/bonds.py` and `tests/unit/test_bond_quantity.py`. `quantity(value)` accepts closed DIRECT_FACE_AMOUNT or UNITS_CONVERSION shapes; test exact literal vectors, fractional units, zero, precision/overflow/float/nonfinite/source errors RED then GREEN.
- [x] Task 2: persistence and upgrade. Extend `accounts/models.py`; add forward `0004` module rebuild and `0005` bond guards. Test old WU-005 rows/custom triggers/strategy/audits/generation unchanged, invalid module/carry and immutable guards, integrity/FKs. New bond models consume quantity validation and AcceptedRevision; enforce stable identities, PROTECT and one root/successor.
- [x] Task 3: protocol. Extend `funds.py` dispatch and `confirmation.py` bond resolution/writes through `bonds.py`; leave the five routes intact. `normalize_change`, `resolve`, `write_revision` provide bond-specific content; shared preview/commit own tokens/transactions. Test create/revise/carry/same-period updates/module isolation/strict fields/archive/challenge RED then GREEN.
- [x] Task 4: durability/atomicity. Add bond disk tests for two real connections, same-key/preview/tab contention, failures after each write including archive/generation/pre-commit, process restart plus replay; assert reference-only audit and immutable history.
- [x] Task 5: complete regression, fresh disk migrate, migration drift/system checks, frozen hashes, scope/lock checks, final branch review. Record exact results and trigger inventory. Candidate Git state is returned in the handoff; commit/push only feature branch then stop.

## Precision and provenance contract

Face amount, total cost and explicit face value per unit use CNY scale 2 (integer cents); original units use `bond_units`, scale 6. Each stored integer is finite, nonnegative and <= 9223372036854775807. Fractional pieces are supported. Trailing zero decimals are accepted only if exactly representable; no rounding. Conversion checks Python integer multiplication `units_scaled * unit_face_minor == face_amount_minor * 1000000`; SQLite guards verify the same identity using bounded integer decomposition without REAL overflow.
DIRECT_FACE_AMOUNT stores no fabricated units, per-unit value or source. UNITS_CONVERSION requires explicit `unit_source={kind: USER_MANUAL}`; a PROTECT AccountConfirmation reference identifies who/which confirmation supplied it. Carry/archive preserve that original reference; an explicit new manual quantity uses the new confirmation.

## Review focus

SQLite rebuild must restore custom and cross-table triggers byte-for-byte. Large legal conversion products must remain integer-exact. Sparse multi-source carry must select only actual carried confirmations. Historical replay after archive must serialize original history. Archive dispatch must honor module even if UUIDs collide across fund/bond tables.

No cash, quotes/contracts, inference, financial calculations, frontend/deployment or personal data. Frozen authorities/manifests, `.gpt-codex`, investment-framework and locks remain untouched.

## Verification evidence

All commands use the ignored local `backend/.venv-current/Scripts/python.exe`, Python 3.13.16 installed from the existing WU-001 local runtime. Installation used `pip install --require-hashes -r requirements-test.lock`; no lock or dependency additions.

- Before implementation: full `python -m pytest -q`, 381 passed in 342.57s, exit 0.
- Quantity/API RED: 48 failed / 25 passed in 71.74s before bond support. Unknown-field rejection already passed because bond module was initially unsupported; subsequent positive-create tests ensure those negatives are not vacuous.
- Persistence RED: 17 failed in 23.59s before the new models/protocol existed.
- Exact database/authentication inventory tests were reproduced as failing, then extended only by the three authorized bond tables. Forbidden quote/trade/cash/calculation tables remain prohibited.
- Final unit and large SQLite conversion group: 40 passed in 7.88s, exit 0 (36 unit cases plus four database vectors).
- Upgrade/rebuild-failure/raw-quantity group: 4 passed in 7.89s, exit 0. Explicit restoration failure rolls back schema, every old row and migration-recorder state; a retry succeeds. Missing published carry guard refuses migration before mutation.
- Separate-process restart comparison: passed in 3.73s, exit 0. Compares every raw column of BondInstrument/BondHolding/BondHoldingRevision/CoreAudit, serialized confirmation/context, generation and counts. Original request replays in a newly started interpreter without duplicates.
- Fresh disk `PAM_DB_PATH=.../ops/local/.artifacts/wu-006/final-fresh.scratch.sqlite3`, `PAM_ENVIRONMENT=test`: `python manage.py migrate --noinput` exit 0, all WU-001 through WU-006 migrations; `python manage.py makemigrations --check --dry-run` gives `No changes detected`, exit 0; `python manage.py check` gives zero issues, exit 0; `python -m pip check` gives no broken requirements, exit 0. Application startup remains unchanged and does not auto-migrate.

Final complete command, from the worktree `backend` directory: `./.venv-current/Scripts/python.exe -m pytest -q`. Result: **487 passed in 519.19s (0:08:39), exit 0**. Includes the 381 existing WU-001 through WU-005 cases and 106 new bond cases. The earlier partial full run was stopped after discovering the stale table-inventory assertion; it is not used as a successful verification result. Only this final full run verifies the final code and tests.

## SQLite upgrade inventory and history proof

`test_wu005_upgrade_retains_rows_triggers_and_restart_replay` creates an actual disk DB with accounts migrations through `0003_confirmation_carry_guard`, equity/gold facts, equity carry, strategy version/activation/parameters, CoreAudit and generation 4, then executes a separate process `python manage.py migrate --noinput`. It compares old rows and all pre-existing trigger SQL exactly. Django adds normal content types/permissions for three new models; every prior permission/content-type row is retained. Confirmation IDs/hashes and all old account/strategy/audit data remain identical; generation stays 4 during upgrade.

Upgrade trigger inventory: 59 before (57 published + 2 synthetic operator triggers), 74 after; all 59 name/SQL pairs retained, 15 bond guards added. Fresh database: 72 total triggers (29 published account guards + 15 bond guards + 28 core/strategy guards).

The preserved 29 account triggers are:

```text
accounts_accountconfirmation_no_delete
accounts_accountconfirmation_no_replace
accounts_accountconfirmation_no_update
accounts_accountconfirmation_safe_insert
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
```

The preserved 28 core/strategy triggers are:

```text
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
```

The upgrade additionally retains `synthetic_custom_confirmation_guard`, `synthetic_cross_confirmation_guard` and explicit `synthetic_confirmation_index`. The custom confirmation guard is exercised after migration. Cross-table trigger preservation is checked byte-for-byte.

The 15 new bond triggers are:

```text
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
```

After upgrade: invalid `cash` module, invalid carry source and confirmation update/delete remain rejected. `PRAGMA integrity_check` returns `ok`; `PRAGMA foreign_key_check` returns `[]`. New synthetic bond confirmation succeeds and survives independent-process restart/replay.

## Scope and independent implementation review

Final scope verification compares both disk Git blobs and HEAD blobs to each manifest: Product 5/5, Architecture 23/23, Implementation Plan 8/8. Protected-path diff is empty, including `.gpt-codex`, investment-framework, frontend, manifests, lock files and published account migrations 0001/0002/0003. Authoritative local main, origin/main and live GitHub main remain `0a9b12d60856c5c1ac482657b63ae1bfbb45d2e7`; main is clean. `git diff --check` exits 0.

A separate read-only review agent examined the complete request, frozen WU authority, migration/history guarantees, shared protocol, provenance and tests. No Critical/Important/Minor findings. It independently evaluated actual SQLite conversion SQL against Python integer arithmetic for 91,628 boundary/random/invalid vectors; all matched. Maximum legal original units multiplied by CNY 10000 is included in both unit and database regression.

Persistent replay retains the already reviewed WU-005 600-second preview/challenge validation behavior. Expired replay is not redesigned in this WU. The independent implementation review does not replace the requested GPT candidate review and gives no main-merge authorization.
