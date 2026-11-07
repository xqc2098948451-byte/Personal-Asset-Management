# Calendar-bound Collection and Capacity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Bind existing collectors to explicit business calendars, check fees monthly with missing-only retries and revision-triggered updates, and enforce the approved heavy-window and resource envelopes.

**Architecture:** Add one sealed, optional forward policy. Preserve legacy manifests, job identities, spent opportunities and historical validation. Run independent workers with shared host/parse admission; only new eligible slots use the approved longer deadline. Reuse immutable evidence and existing stores instead of a new parallel data pipeline.

**Tech Stack:** Python3.13, Django5.2, SQLite, httpx, Linux systemd/cgroupv2; existing React UI and seven sealed runtime entry points.

**Spec:** ../specs/2026-11-07-calendar-bound-schedule-capacity-design.md

## Global Constraints

- Owner selected max50-minute heavy processing; only fund-fees/dividend-fees/fund-returns/dividend-returns qualify. Ordinary900s, references180s, valuation120s, ABC last17:45 remain.
- Parent2560MiB/160% and collection1280MiB/120% remain; guardCPU5→20% with timeout180s. One globally admitted PDF child, bounded phase reservations, preserve web/monitor/lifetime priority.
- Host interval5.1s and all stricter existing per-source/day budgets remain. No immediate retry, no full suite, no new permanent jobs or historical catch-up.
- S2026-10-29T16:08:51.590327Z/E2026-11-29T16:08:51.590327Z remain. No crypto, restore, cleanup, shutdown, new cloud cost, production or automatic formal WU completion.
- Worktree D:/PAMDIV only. Root owns job policy, resource/native/runtime, packaging/deployment and progress. Parallel implementers own only the files listed in their briefs and must not commit other work.

## Review Focus

- A new longer cutoff must not retroactively bless an old timed-out attempt; bind new policy to exact effective-from slot and preserve old900-second validation.
- Non-trading/UNKNOWN dates still monitor metadata/version signals; unchanged signals do not cause PDF downloads or new business values. Source timestamps are never replaced by check times.
- Monthly success must be per actual required share/file and include parsing/publication; partial failures and unchanged verified success must behave differently from a downloaded but unparsed PDF.
- Shared host/PDF admission cannot deadlock across independent workers or hold SQLite transactions while waiting; expiry/lifetime ends bound the whole descendant tree.
- Backup and reference must not overlap accidentally; archive restoration needs the policy identity to validate newer attempts without weakening legacy receipts.

### Task 1: Forward policy, calendar mapping and scheduling (root)

**Files:** Create backend/pam/jobs/calendar_collection_policy.py; modify jobs/collection_schedule.py, collection_worker.py, market/trading_calendars.py; add focused unit/jobs tests.

**Interfaces:** The optional policy exports KEY='calendar-bound-collection-v2', enabled(profile=None), window_seconds(lane,slot), effective_deadline(lane,slot,end=None), domestic_state(day), require_live_setting(), load_from_config(config_root), recheck_config(), require_setting(database). The sealed value includes effective_from_utc; slots before it keep legacy cutoffs. Import is inert and no setting/file auto-installs.

- [x] Add failing tests for50/15/3/2minute cutoffs, original E clamp and preactivation slots; CLOSED/UNKNOWN monitoring; current/next-year holes; shared CNY QDII DCA with Morgan exceptions.
- [x] Implement exact policy and integrate deadline consumers without moving old start/config/anchors. Keep future calendar-revision refresh and use existing immutable current calendars.
- [x] Run only new tests and existing related schedule/calendar tests; commit explicit owned files.

### Task 2: Monthly fees and version-triggered missing-only progress (fee implementer)

**Files:** Create market/fee_monthly_policy.py; modify market/fund_product_summary_runtime.py, dividend_fee_collection.py and associated stores only if needed; focused fee tests.

**Interfaces:** Consume Task1 enabled/domestic_state/effective_deadline. Keep all existing public collection signatures and legacy behavior when policy disabled. Root owns the central module; do not edit it. Success state may use existing immutable results/evidence plus fenced SystemSetting progress; no new migration without root review.

- [x] Test month-boundary/midmonth activation, existing valid month success, partial share success, failed next-trading-day retry, no same-day immediate retry, and changed-file trigger after month completion.
- [x] On monthly ordinary checks, only missing items are candidates; monitor reuse existing metadata/announcement version identities and immutable PDF bytes. No fee whole-document download merely to claim unchanged monitoring; unknown/no reliable signal stays explicit.
- [x] Remove no existing evidence/attempt/debt; respect stricter per-parent/slot/day limits and represent remaining work as pending, not a complete monthly pass.
- [x] Replace both dividend fee900-second checks with the common effective deadline; run focused fee tests and commit only owned paths.

### Task 3: Report deadlines, evidence validation and unchanged reuse (report implementer)

**Files:** market/fund_return_collection.py, fund_return_store.py, dividend_return_collection.py, dividend_benchmark_collection.py, relevant scopes only where compatible forward policy is required; focused return tests.

**Interfaces:** Consume Task1 enabled/effective_deadline. Preserve old scope JSON literals and validation for preactivation attempts. No editing Task1 policy, fee files or native/backup wrapper. Keep all existing public signatures.

- [x] Test new heavy slot valid beyond15minutes but before50, exact deadline rejection, old attempts still900seconds, and original E clamp.
- [x] Bind all collector/transport/publication/store validation to the same effective deadline; do not enlarge unrelated sources or caller authority.
- [x] Reuse an already parsed unchanged document/version/period without re-extracting its PDF; a new document/version must still undergo exact report/period/share validation. Keep complete/pending counts truthful.
- [x] Run focused report tests and commit only owned paths.

### Task 4: Resource admission, backup compatibility and native wiring (root)

**Files:** jobs/collection_dispatch.py/context.py and worker; config/trial_resource_policy.py; PDF parser launchers; ops/server native extra manifest/loading; backup calendar/settings projection where required; focused tests.

- [x] Add failing tests for one PDF child across workers, deadline-aware release,1280MiB shared admission, backup/reference collision handling, guard20% under existing160% parent and historical default behavior.
- [x] Make admission bounded, keep each business lane independent; never sleep inside DB transactions. Persist delayed/missing work rather than kill web or mislabel source as unchanged.
- [x] Install the new sealed policy before role graph validation in all seven entry points; preserve legacy policy config and source provider seals. Include new policy metadata needed by archive validation; no real backup/crypto execution.
- [x] Run finite integration and native graph tests; prepare exact reviewed package, unit hashes, forward settings and no-catch-up slot changes.

### Task 5: Independent integration review, bounded deployment and project status (root)

- [x] Review each implementation diff and finite results, then whole branch including original guardrails; fix substantive findings only.
- [x] Review the actual host/manifest/input hashes, expiry/S-E, all seven roles, backup producers,13definitions,16lanes and unit resource invariants before any host mutation. Recheck coordination; only root may mutate host.
- [x] Deploy via one precise reviewed forward controller, preserve STOP/failed records and one scheduler lease; do not run manual repeat-all collectors. Perform bounded read-only API/TLS/role/resource checks and observe the next actual permitted slots when available.
- [ ] Commit/push explicit task files normally, synchronize root-owned status docs and trial ledgers; release coordination. Report implementation/deployment vs natural-source/backup pending separately.

工程与本轮受限发布完成；“观察下一自然槽”仅在可得时读取，尚未发生的新策略实际来源/晚间峰值/日备份不据此签PASS。实际独审及脱敏收据见implementation记录。
