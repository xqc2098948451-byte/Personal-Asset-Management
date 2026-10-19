# WU-014 owner-policy closure and runtime implementation plan

> **For agentic workers:** Execute this plan within the existing WU-014. Use test-first implementation and independent review. Owner explicitly authorizes continuation after SOURCE02 closure PASS without another permission round.

**Goal:** Close SOURCE02 under the 2026-10-19 Owner decision, then produce an immutable, complete, source-independent fund-universe runtime candidate.

**Architecture:** The EID-specific adapter reads accepted, hash-bound artifacts and produces normalized contracts. The domain validates exact scope, all nine business fields, provenance and frozen business states; the storage service publishes an immutable snapshot and members with one atomic current-pointer transition. Existing WU-012 BodyStore, protection owners, pins and SQLite guards remain effective. No network fetch, refresh job, scheduler or cleanup is activated.

**Tech Stack:** Existing Python 3.13.16 / Django 5.2.18 / SQLite DELETE / pytest locks.

**Spec:** Owner instruction `SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-owner-instruction.txt`, frozen `docs/implementation/WORK_UNITS.md#wu-014`, BCR-005 / ACR-016 / IPCR-013 after their exact fresh reviews and local publication. Base `2604d623a891ff062008b7572c6c2a6f05c8cca3`.

## Global constraints

- 23 parents; 79 exact shares; business states 29 CURRENTLY_AVAILABLE / 48 TEMPORARY_CURRENT_EXCLUSION / 2 INELIGIBLE / 0 UNRESOLVED.
- 711 business cells = 690 official EID cells + 21 Owner-policy cells. Eight source-required groups = 632/632. Direct-sales = 58 EID + 21 policy.
- Policy `OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1`, effective business date 2026-10-19, only the Owner's exact 21-code list. Owner defaults have no source URL/document locator and `official_source_claim=false`.
- Current explicit official negative > current explicit official positive > allowed Owner default. Direct-sales evidence basis is separate from frozen current-availability evidence basis.
- EID identity is fundId plus exact share; rnd is excluded from canonical source identity. Domain code contains no EID URL construction, HTML selectors or XHR field mapping.
- Existing business freeze and previous source evidence are immutable; no renewed source search. SOURCE01 / WU013 / WU016 / WU020 / frontend / scheduler / cleanup remain untouched.
- No push or merge. Stop after the independently reviewed, freshly tested WU-014 candidate.

## Review focus

- A complete-looking 79-row candidate with an identity/class/currency/target or field-set substitution must fail, even when aggregate counts are correct.
- Policy evidence must survive normalization and persistence without acquiring official URLs, claims or availability-positive status.
- A source failure, a 78-row replacement or a failure during member/protection creation must leave the last complete pointer and protections unchanged.
- Immutable snapshot/member/history records must resist ORM updates, direct SQL updates/deletes and INSERT OR REPLACE; current pointer cannot refer to staged/incomplete members.
- Source assessment dates, official publication/version dates, Owner-policy effective dates and storage creation time must remain distinct; historical source checks must never be relabeled as a new live check.

## Task 1 — Governance and source closure

**Files:** New BCR-005 / ACR-016 / IPCR-013, minimally affected current authority bodies, SOURCE02-OWNER-DEFAULT-* artifacts and SOURCE02-FINAL-* coverage artifacts under docs/work-units.

**Interfaces:** Consumes the accepted 2026-10-18 EID registry/coverage/identity map and frozen 79 business rows. Produces the exact 711-cell matrix, exact 21 policy cells, 632-required coverage and independent-review-bound admission.

- [ ] Programmatically compare the exact 21 gaps with the Owner list; preserve every official normalized output and provenance string for the other 690 cells.
- [ ] Review Product, Architecture/security/maintainability and Implementation/DAG against an immutable candidate commit; publish only reviewed governance body hashes locally.
- [ ] Obtain fresh independent SOURCE02 closure review of the matrix and gate. Only then record SOURCE02 PASS and begin product runtime code.

## Task 2 — Accepted-artifact adapter and normalized contracts

**Files:** `backend/pam/market/adapters/fund_universe.py`, normalized contracts in `backend/pam/market/universe.py` or a focused adjacent module, generated accepted input/scope data under `backend/pam/market/data/`, generation recipe under docs/work-units.

**Interfaces:** Adapter consumes accepted artifact bytes with exact SHA256 bindings and outputs a normalized candidate with exact members, nine per-member fields, source-or-policy provenance, assessment/publication dates, manifest version and validation inputs. The domain consumes normalized contracts only. The accepted data are generated from artifacts, never 79 handwritten business-code rows.

- [ ] Add failing tests for exact 79/23 conservation, field cardinality, class/currency/target binding, manifest hash mismatch, changed artifact bytes and missing field/provenance.
- [ ] Add policy cases A/B/C/D: explicit official positive wins; missing semantic field uses allowed policy; explicit current negative overrides policy; policy never makes an official claim. Unknown/out-of-scope defaults fail closed.
- [ ] Add canonical fundId/exact-share identity tests, rnd removal and ambiguous/duplicate identity rejection.
- [ ] Run tests red; implement the smallest accepted-artifact adapter and normalized validator; run green.

## Task 3 — Immutable storage and atomic complete publication

**Files:** Snapshot/member/current-pointer models in the existing market app; necessary forward-only market migrations; publication service and focused tests in `backend/tests/collector/test_fund_universe.py` and adjacent focused files as needed.

**Interfaces:** `publish(candidate, ...)` validates complete normalized scope before writing, then persists snapshot, members and required protection references atomically; `current()` returns only a published complete snapshot. A source-loading boundary reports failure while retaining last-valid data. No refresh activation.

- [ ] Write failing disk-SQLite tests for complete publication, current79/incoming78 rejection, 79-row wrong-parent or substituted identity rejection, rollback mid-publication, immutable history, and a new revision preserving old rows.
- [ ] Write failing tests for source failure preserving pointer, business state/evidence basis and original assessment dates; policy provenance preserved in stored members; separate publication/assessment/policy/created dates.
- [ ] Write tests for current/previous/source-validation evidence protection, shared raw-body reuse and existing legal PRUNED/retention semantics. Use existing BodyStore/owner/pin mechanisms rather than creating a collector deletion boundary or weakening WU-012 guards.
- [ ] Implement protected snapshot/member references, deterministic canonical manifest hashing, required schema and SQLite immutability/publication guards. Do not claim completeness from row count alone.
- [ ] Run targeted tests and migration consistency checks until green; record actual commands/exit statuses.

## Task 4 — Exact-tree review, fresh full suite and return

**Files:** `WU014-IMPLEMENTATION-20261019.md/.json`, code-review and test receipts, source-closure reviews and final SHA256 index.

- [ ] Reconcile actual WU-014 topology with a versioned `WU014-IMPLEMENTATION-20261019-machine-reconciliation.json/.md` overlay on the frozen V4 machine graph. Bind an already-existing code commit/backend tree, list the real module/model/migration/test changes, retain disabled jobs, and reject an overlay whose tree does not match. Review code and overlay together without changing the reviewed governance bodies.
- [ ] Freeze an immutable runtime candidate commit and obtain fresh independent code review for scope, source/domain separation, provenance, atomicity, partial protection, history, security and maintainability.
- [ ] Fix any findings and re-review the exact changed source tree. Preserve failed review rounds.
- [ ] After fresh code review PASS/0 material, run the complete backend suite on the final exact code tree, exit 0, and record fresh test count. Do not inherit baseline or historical results.
- [ ] Verify main remains the expected f8755c497314995171a86ea1c009ebcef819b83c, DAG/44 WUs unchanged, original artifacts immutable, no out-of-scope runtime changes and clean Git status after local commits.
- [ ] Return exact source coverage vs business coverage, snapshot/version/hash, tests/reviews and final commit; stop for Owner integration.

Plan self-review: all requested failure cases map to Tasks 2–4. The Owner's provided specification and explicit continuation instruction determine scope and execution; no new product or architecture scope is introduced by this implementation map.
