# WU022 monthly snapshot / cutoff candidate

BASE_MAIN=`f6816b77b16fb7d8dfa440479bfe55d5a35c87d2`; branch `wu022-monthly-snapshot-cutoff-20261023`.
Implementation commit `6ddceffcc5b97dd68922a0e77af39aa93fdf5b54` adds localized history schema, compact capture/integrity and a disabled monthly job. The reviewed correction is `b974d1b46c91168f2f8d043204d930b3f73ce2bd`. WU022_STATUS=IMPLEMENTATION_COMPLETE_CANDIDATE; WU022_ADMISSION_STATUS=CANDIDATE_NOT_INTEGRATED. Project progress stays **24/44**.

## Contract and publication

`period_bounds` uses the month's last calendar day and next-month day 6 00:00 Asia/Shanghai, represented as an actual UTC capture instant. `account_at` reads accepted append-only revisions with as-of dates at/before cutoff and actual confirmations at/before capture. It retains real confirmed_at; later current balances do not substitute. `strategy_at` selects activation and effective identities valid at cutoff, including creation-time and owner checks.

Only an exact month-end immutable WU021 publication with valid context/input/compact hashes, account/confirmation bindings, market/date/window cutoff, matching metric set and complete assessment/findings publication can bind to history. No `CurrentAssessment` lookup or synthetic WU021 `capture_inputs` rerun is performed. Missing eligible runs or confirmations produce a persisted INCOMPLETE original with explicit missing reasons and no invented GREEN.

`MonthlySnapshot` and `MonthlySnapshotItem` use ImmutableModel and SQL update/delete/replace guards; FK relationships use PROTECT. The unique owner/period/INITIAL constraint is enforced in SQLite. Subsequent changed historical inputs return AMENDMENT_REQUIRED with the original artifact unchanged; WU023 is not implemented.

The manifest carries schema/canonicalization/hash versions, original strategy/activation and publication identities/hashes, calculator/component/rule versions, business date vector, logical source/semantic/unit summaries, canonical leaves and input root, payload/manifest hashes, coverage/reasons, and compact window count/calendar/adjustment/root metadata. It copies no full market rows, NAV/index series or raw bodies.

`validate_snapshot_integrity` reads history tables only: canonical payload, version/identity/strategy bindings, item digests, output/leaf cross-links, input/window roots and hashes. It needs no live market/body/current-strategy joins. Exact replay is separate and uses WU021 explicit historical evidence availability; normal history makes no replay guarantee.

## Protection boundary

The stable owner is `WU022_SNAPSHOT_CAPTURE`. The implemented path consumes immutable WU021 manifests; it never reads a GC-managed Observation or physical body. Therefore **no WU022 temporary market pin is needed or created**. There is no release-before-publication step and no permanent snapshot market pin. Existing current/in-flight, required-window, fallback, source-validation, explicit replay and other owners remain independent. Synthetic tests exercise collection during compact construction and observation/body GC after supersession; the original hash remains verifiable.

## Job boundary

`register_snapshot_job` registers `monthly-snapshot` with enabled=False and explicit operational versions. Daily trigger opportunities are idempotent for the persisted slot's previous month; capture remains ineligible until next-month day 6. An explicit target_period overrides slot derivation. Execution date never changes the persisted historical target. This capability does not start or enable a scheduler.

The existing WU019 commit_batch is unchanged. Candidate UUID/hash/checkpoint preparation is in memory only. Inside the callback, the actual snapshot and all items are inserted/loaded and validated, and every checkpoint binding is read from the actual DB row and compared before the callback returns actual accepted/skipped counts. Only then does the unchanged primitive persist JobBatch/checkpoint/result in the same root commit. A concurrent manual winner with another UUID causes rollback and bounded re-read, not publication of a loser checkpoint. Same batch retry does not recount; changed inputs are detected outside the callback as well.

## Evidence and limits

- Migrations: `history.0001_initial`, `history.0002_immutable_guards`; no existing migration edited. Fresh and current-main upgrade checks use scratch SQLite databases only.
- WU022 targeted after the review correction: **69 passed, 0 failed/errors/skipped**, Windows disk SQLite. Initial exact implementation additionally passed **66/66 on Linux**.
- Native dependency cone: **163 passed, 1 failed, 1 skipped**. The failure explicitly requires Linux V19 physical storage; the skip explicitly requires Linux cross-process flock. Raw output is retained. Definitive Linux cone: **165 passed, 0 failed/errors/skipped** at `6ddceff`; those dependency files and migrations remain byte-for-byte unchanged by the history-only review correction.
- Django check and migration drift check: PASS.
- Evidence root: `D:/Asset Manage/wu022-contract-gate-20261023`.
- WU021 calculation/publication/input contract, WU019 scheduler/models/commit_batch, WU020 retention/source semantics, account/strategy models and all pre-existing migrations are byte-for-byte unchanged.
- FULL_BACKEND_REQUIRED=NO_DEFERRED_TO_WU022_WU023_STAGE_GATE; FULL_BACKEND_RUN=NO.
- No real source request, production migration, scheduler startup/enablement, WU023/WU024 implementation, main merge or main push.

Fresh independent review/re-review: **PASS_0_MATERIAL_FINDINGS** at `b974d1b46c91168f2f8d043204d930b3f73ce2bd`. The final candidate receipt binds the actual final documentation-seal commit and remote equality. Its runtime/test/migration trees must equal the reviewed correction. Original exploratory/TDD failures and platform-limited native output remain evidence; they are not counted as final passing acceptance runs.

The first independent review found two P2 archive adaptation issues, both reproduced before correction: ignoring accepted archive confirmations and retaining a retired holding's DCA in required valuation inputs. The history selector now accepts both confirmation purposes and uses the cutoff's selected holding revision to retire its DCA, never the current archived_at flag. Tests also prove that an archive after cutoff cannot remove the earlier holding/DCA. The correction's 69-test targeted matrix is green; independent re-review verified the original probes **2 passed**, new regressions **3 passed**, and **0 remaining material findings**. The additional Linux targeted launch's resource-preflight error was preserved and the retry passed after cleaning only this task's collected reproducible checkouts/bundles.

No repeated whole dependency cone was needed after the local archive correction: only `history/provenance.py` and its new archive tests changed under backend from the exact Linux-tested implementation; the unchanged 165-test cone does not call the corrected history selector. All affected history/job/migration tests were rerun as the full 69-test WU022 matrix, followed by independent re-review. Full backend remains deferred to the combined WU022/WU023 stage gate.

WU023_STATUS=NOT_ELIGIBLE_UNTIL_WU022_INTEGRATED; WU024_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER. NEXT_ACTION=RETURN_TO_OWNER_FOR_WU022_INTEGRATION_DECISION. Candidate push and final clean/remote equality are recorded only after they actually occur in the task-external `owner-return.json`; no future main integration is asserted.
