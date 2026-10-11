# WU-005 implementation record

Authorization: execute WU-005 only, from main `1557668073d3a891b536364767e0028a5a0129b1`.
Spec: frozen `docs/implementation/WORK_UNITS.md#wu-005`, DB-02, DM-02/04, API-03 and the explicit execution request.
Goal: persist independently confirmed equity/gold account facts, current DCA and immutable history.
Architecture: six concrete account tables; WU-003 exact scaled integers, AcceptedRevision/CoreAudit and BEGIN IMMEDIATE CAS; stateless HMAC previews with persistent consumption/idempotency in AccountConfirmation.
Tech stack: existing Django/SQLite/stdlib; no dependency or frontend changes.

## Execution plan

- [x] Test and implement six tables, protected FKs, linear revision chains and SQLite immutability guards.
- [x] Test and implement closed v1 candidate validation, separate settled/pending values and explicit conflict facts.
- [x] Test and implement read-only context, explicit changes/carry, signed preview and high-impact challenge.
- [x] Test and implement atomic idempotent commit, archive and reference-only old/new audit.
- [x] Test all specified conflict, independence, rollback and security cases against disk SQLite.
- [x] Verify WU-004 database upgrade, restart persistence, all existing regressions, migration drift and frozen blobs.
- [x] Fresh-context branch review and fix substantiated findings.

Candidate handoff: one commit with the authorized subject, feature-branch push only, then stop. Final commit/remote identifiers are recorded in the local handoff report after the push.

## Carry contract review correction plan

Authorization: correct reviewed candidate `fb368e670bd5254da08d51babbece869af7ac91a` on the same feature branch; one normal correction commit, normal push, no main merge or WU-006.

- [x] Reproduce the invalid multi-source parent with regression tests, including unchanged WU-003 ConfirmationReference construction, model clean and raw SQLite negative inserts.
- [x] In accounts/confirmation.py choose the actual selected holding/DCA source with greatest published_generation; in accounts/models.py enforce manual/null and carry/non-null equivalence.
- [x] Add accounts/0003_confirmation_carry_guard.py without rebuilding/dropping historical tables or modifying published migrations; retain owner/module/earlier-period guards.
- [x] Verify targeted tests, full backend pytest, fresh disk migration, WU-004 upgrade/restart/integrity/FK, migration drift/system/pip checks, frozen blobs and unchanged locks.
- [x] Record results and prepare the correction handoff for GPT review.

Final authorized Git step: one normal correction commit, feature-only normal push; resulting SHA, parent and remote verification are recorded in the local correction handoff after publication.

## Review focus

Omitted holdings remain unchanged; inactive/archived identities never reactivate implicitly.
Uncertain cost/cash/ownership attribution stays CONFLICT, never becomes an estimate.
Preview binds all bases and generation; carry uses an explicit source confirmation belonging to the module.
Changed/reordered JSON canonicalizes deterministically; floats, duplicate keys and public metadata are rejected.
Persistent replay precedes generation checks; expired previews are rejected, including replay after expiry.

## Technical choices within authorization

Fund units use scale 6; CNY account reporting amounts use minor-unit scale 2. Both are exact nonnegative signed-int64 values, represented by explicit value/unit/scale objects.
Frequency v1 stores only DAILY/WEEKLY/MONTHLY cadence, no calendar dates, cron, next-order or execution semantics.
Preview lifetime is 600 seconds, matching WU-004; normal binding and high-impact response use separate HMAC purposes.
Carry selection names holding, source confirmation and whether its DCA is included. Source is the current holding confirmation, from an earlier period; included DCA also requires an earlier-period source. Every selected fact receives a new revision even if its values match. After review correction, carry_from is always the actual selected holding/DCA source with greatest published_generation; all exact sources remain protected through each previous_revision chain. Manual confirmations always have null carry_from.
Existing total-cost changes are always high impact until a reviewed configurable threshold exists.
Account source timezone is Asia/Shanghai with explicit business as_of_date; confirmed_at is server UTC.
Native worktree creation returned Not a git repository; Git fallback used the user-suggested path and exact branch.
Frozen reviewed design and explicit execution authorization take precedence over adding a new spec/approval cycle. Candidate is a single final commit as requested.

## Ledger

Preflight: local/origin/live main match; main clean; WU-001..004 present; product 5/5, architecture 23/23, implementation 8/8 match.
Baseline environment: initial external WU-004 venv run gave 281 passed/2 environment-path failures. Recreated ignored worktree-local Python 3.13.16 venv from existing native runtime and exact existing lock (no lock edits); startup entrypoint 3/3 passed.
TDD: empty context failed 404; invalid-schema matrix failed 404; implemented accounts routes/models/domain; first domain/API set 39/39 passed.
Atomicity: real two-connection same-key replay, same-preview competition and two-tab stale edits passed; post-confirmation/revision/DCA/audit/generation/pre-commit and post-archive failures rolled back and valid retries succeeded.
Regression fixes RED→GREEN: float coercion rejected before ORM IntegerField conversion; historical replay remains identical after later archive; multi-source carry appends all selected facts while retaining protected source chains.
Upgrade: WU-004-shaped disk database upgraded by actual manage.py migrate --noinput; all original rows/generation retained; new process reads both module facts/DCA/confirmations/audit/generation and replays idempotently, integrity/FK checks clean.
Existing regression inventory: authorized account tables/routes added to exact inventories; WU-002 scratch builder excludes dependent accounts app. Three initial inventory/legacy-fixture failures were reproduced and three targeted tests then passed.
Pre-review full suite: 364 passed, exit 0. Independent read-only reviewer reproduced two Important input issues: extreme Decimal exponent returned 500; duplicate fund identity within one candidate previewed successfully then failed at commit. Both were reproduced with three failing API regression cases and repaired in accounts validation; those three tests then passed. Final full-suite verification includes these additional regressions.
Original read-only reviewer reported no unresolved Critical/Important/Minor issues. Subsequent GPT review identified the multi-source null-parent conflict with WU-003; the correction plan above addresses it. Expired replay rejection, sparse confirmation dates and period/as_of/confirmed_at independence remain unchanged; current DCA history remains stored, with full historical presentation reserved for later authorized UI work.
Final full suite: `& '.\.venv-current\Scripts\python.exe' -m pytest -q` from backend: 367 passed in 280.68s, exit 0. This includes WU-001..004 regressions and the three review regressions.
Fresh final disk database: `manage.py migrate --noinput` completed all migrations, exit 0; `manage.py makemigrations --check --dry-run` reported No changes detected, exit 0; `manage.py check` reported no issues, exit 0.
Frozen Git blobs remain Product 5/5, Architecture 23/23, Implementation Plan 8/8. Frozen manifests, .gpt-codex, investment framework, frontend and dependency locks remain unchanged. Candidate contains only accounts implementation, its wiring, tests and this execution record.

## Carry correction verification

RED: corrected multi-source expectation and new cross-WU/model/raw-DB tests produced 6 failed and 6 passed. Failures reproduced null multi-source parent, original ConfirmationReference rejection, missing explicit clean validation and carry/null raw INSERT acceptance.
GREEN: related account contract/domain/invariant/upgrade set 40 passed, exit 0; expanded upgrade suite 3 passed, exit 0. Final suite adds selected-versus-unselected DCA coverage and verifies the exact carry-guard error.
Final full backend command: `& '.\.venv-current\Scripts\python.exe' -m pytest -q`; 381 passed in 333.76s, exit 0. Existing precision, pending conflict, security/challenge, idempotency/concurrency, rollback, archive, DCA/strategy separation, CoreAudit and CAS regressions all remain in the complete suite.
Fresh disk `carry-correction-fresh.scratch.sqlite3`: migrate --noinput applied 0001/0002/0003 and all predecessors, exit 0; makemigrations --check --dry-run: No changes detected, exit 0; check: no issues, exit 0; pip check: No broken requirements found, exit 0. Read-only integrity_check=ok and foreign_key_check=[]; original confirmation/immutable guards plus new carry guard present.
Upgrade/restart: WU-004-shaped actual disk migration includes 0003, preserves original rows/generation, then fresh-process reads/replay/integrity/FK pass. Published 0002→0003 upgrade preserves all six table rootpages/DDL/rows and every original trigger; only the carry INSERT guard is added. Invalid accepted carry/null history makes the forward migration fail without table/row/trigger mutation or a false applied-migration entry; automatic historical repair is not authorized.
Read-only correction reviewer found no Critical/Important/Minor issues. Deterministic parent selection includes only actual selected holding/DCA sources, and re-resolves within the existing BEGIN IMMEDIATE transaction. Core contract, published 0001/0002, API routes and all unrelated behavior remain unchanged.
Final frozen blobs: Product 5/5, Architecture 23/23, Implementation Plan 8/8; protected manifests/.gpt-codex/investment-framework/core/frontend/dependency locks unchanged. No WU-006 or deployment work.
