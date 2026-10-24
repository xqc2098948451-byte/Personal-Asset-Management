# WU023 historical reports and amendments — implementation candidate

Authority: Owner's 2026-10-24 implementation instruction. Base main:
`47e496c7470b1f514145b71952a27d87209ed5a8`. Branch:
`wu023-historical-reports-amendments-20261024`. Formal progress remains **25/44**;
this branch is not integrated. WU024 is eligible awaiting Owner; WU026 awaits
WU023/WU024 integration; WU039 remains ineligible.

`pam.history.reports.publish_report` publishes an immutable INITIAL report from
already-published original monthly snapshots. Caller supplies both period endpoints;
SEMIANNUAL requires exactly six consecutive calendar months, ANNUAL twelve. Missing
months stay in the expected-period manifest. A present incomplete monthly snapshot
is recorded separately. Strategy identity/hash/effective metadata, metrics, status,
risk, rebalance, date vectors and compact source/unit/window evidence remain frozen
per month. Reports explicitly state `NO_INVESTMENT_RETURN_ATTRIBUTION`.

Same identity/inputs return EXISTING; newly available source inputs return
REPORT_AMENDMENT_REQUIRED without altering the original. Snapshot amendments do not
change a report or its effective view. Explicit report amendments recompose only
the selected original/amended monthly views, with their exact source hashes.

`pam.history.amendments` exposes snapshot/report preview and commit domain services.
Signed previews bind owner, original, chain base, original effective hash, proposed
payload, original strategy bindings and exact correction evidence. Commit validates
the proposal again in the existing BEGIN IMMEDIATE boundary. Stale bases return
AMENDMENT_CHAIN_CONFLICT. SQLite insert guards and unique roots/previous nodes enforce
one winner; originals, items, runs, amendments and evidence/release metadata use
ImmutableModel plus the shared SQLite immutable guards.

The v1 snapshot correction scope is explicit accepted historical monetary account
facts, copied from a named immutable revision with the same owner, entity, business
date and denomination context. Arbitrary payloads, current pointers, guesses and
zero defaults are not evidence. The correction manifest retains exact source revision,
confirmation, source/date/semantic/unit identities and digests. Valuation and risk
remain their frozen original results, explicitly NOT_RECOMPUTED. This version does
not implement a second calculator or execute full historical recomputation:
requests requiring it return RECOMPUTE_UNAVAILABLE and persist no failed correction
run. Successful runs are VERIFIED_CORRECTION with explicit correction and original
calculator/rule versions; none claims FULL_HISTORICAL_REPLAY.

`HistoryView(owner_id=...)` separates ORIGINAL and CURRENT_CORRECTED_VIEW and returns
the linked amendment chain, compact integrity, replay and evidence availability.
Integrity reads only business history and compact manifests, including after market
GC and connection reload. Availability is computed separately and never rewrites
an original manifest/hash. A narrow corrected view does not claim exact calculation
reproduction merely because the original run's inputs are retained.

`pam.history.replay` independently validates supported original WU021 replay sets:
exact normalized members and window boundaries, immutable account/configuration/
convention and calculator/rule versions, every necessary body and a complete explicit
durable pin set. A hash, evidence row, empty group, nonexistent group or partial row
pin is insufficient. Existing WU021 evidence is reused only when that complete check
passes. Unsupported market dependency adapters fail closed as UNAVAILABLE.

History-specific replay metadata uses the existing ProtectionOwner/RetentionPin and
EXPLICIT_HISTORICAL_EVIDENCE protocol. Explicit release first records retirement,
then calls release_pin_group for only its own groups; a retry safely completes any
outstanding release. Register `history.replay.register_owners(owners)` whenever an
operational registry consumes this owner's pins, including after restart. Active,
retired and unknown references resolve True, False and None respectively. Normal
reports and amendments create no market pins and copy no full series or raw bodies.

Forward migrations: history.0003_reports, 0004_amendments, 0005_replay_evidence,
0006_history_guards. Existing WU022 migrations and snapshot/provenance code, WU021
valuation/risk, WU020 deletion semantics and WU019 commit_batch are unchanged.
The security suite's exact schema enumeration adds all nine history tables; the
assertion remains exact. No HTTP, deletion endpoint, scheduler start, live source
request, production/personal database migration or actual restore is performed.

Verification snapshot at documentation creation: native targeted gate **102 passed**
plus **24 passed** monthly-cutoff regression, zero failures/errors/skips; fresh and
exact WU022 schema upgrade/reload included. Linux direct dependency gate, fresh
independent review and the single frozen-candidate WU022/WU023 full backend gate are
tracked in `D:/Asset Manage/wu023-history-stage-20261024/`.

This document is frozen before the final review/full run. It does not predict those
results or its own commit SHA. The external `owner-return.json`, reconciliations,
review report, full JUnit/SHA256 and source-tree manifest bind the eventual results
to the exact candidate commit without changing the tree after the full run. All
development/harness failures remain in that evidence package. No main merge/push
or downstream implementation follows from a candidate PASS.

The first fresh review at `a2cf501` found two material issues: a caller could create
a self-hashed false correction through ordinary ORM, and a scalar from changed
bond/DCA business context could be spliced into old facts. That failed report and
all three independent reproductions are retained externally. The history-only fix
reconstructs exact evidence and output in model acceptance and independent reads,
including corrected strategy bindings; all non-monetary business context must
match. Invalid evidence inserted by bypassing model validation reads as INVALID.
Report evidence verification follows only its declared frozen sources, preserving
the same view when another missing monthly original later arrives. No account,
valuation/risk, retention, scheduler or existing migration was changed by the fix.
Ten regression cases cover the repair; nine first failed together, the additional
frozen-source case was independently reproduced and corrected. The affected final
gate passed 60 tests; the complete targeted reconciliation contains 136 unique
passing cases, retaining the unchanged WU022/dependency evidence. A new fresh
review and exact final full gate remain required after this repair.

The second independent review at `7815c33` confirmed those repairs and found a
read concurrency issue: two separate chain queries could mix an older payload
with a newer chain in one VALID response. The resolver now passes the same
validated immutable chain list to HistoryView along with its latest/payload;
no second chain query is used for DTO assembly. Real second-thread commit
regressions cover both snapshot and report reads (two RED cases, then 35 affected
tests GREEN). Targeted reconciliation now covers 138 unique passing cases. This
repair requires another fresh whole-candidate review before the full gate.

Fresh review at `23ea88c` passed with zero material findings. The first complete
history-stage backend run collected 2,947 cases: 2,943 passed, one failed, three
existing Windows PowerShell cases skipped, zero errors (exit 1). The failure was
the WU002 upgrade fixture loading history while excluding its dependent apps.
Its legacy-only app exclusion now includes history; the complete upgrade and all
owner/session/rate-limit/generation assertions remain unchanged. Runtime and
migrations are unchanged. Initial failure evidence is retained externally.
Affected regression and a fresh review must pass before the single permitted
replacement final full run; this document does not predict their results.
