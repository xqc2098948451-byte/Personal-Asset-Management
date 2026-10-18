# FUND EID exact-share NAV validation plan

**Goal:** Validate, without presupposing coverage, whether anonymous CSRC EID can supply official UNIT_NAV for the frozen eligible exact shares.

**Authority:** User attachment `已粘贴的文本.txt` (exact local copy: `evidence/FUND-EID-NAV-VALIDATION-20261018/user-request.txt`); frozen business commit `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8`; expected remote main `f8755c497314995171a86ea1c009ebcef819b83c`.

**Architecture:** Research-only Python scripts, immutable raw bytes with SHA256 and request receipts, deterministic offline tables and aggregate gates. All outputs stay under `docs/work-units/`. Existing SOURCE01 contracts and production code are read-only.

**Execution:** User explicitly requested execution. Execute inline; one fresh independent reviewer after evidence and outputs exist. No additional plan-approval pause. Native worktree creation returned `Not a git repository` because the app project points to the container directory; git worktree fallback uses the established sibling-directory convention.

## Tasks

- [x] Verify origin/main, business-freeze object, clean checkout; create requested branch at business freeze.
- [x] Read both frozen CSV inputs; enforce 29 unique CURRENTLY_AVAILABLE codes; exact-code join SOURCE01 funds (six contracts).
- [x] Inventory reusable official EID raw responses; start at the public index HTML, follow only observed same-host public page/script/API links. Record every new request; serial host start interval >=5.1s; at most one retry for timeout/5xx; stop on security denial.
- [x] Establish code -> fundId -> detail -> NAV and field-label provenance. For every share, preserve separate mapping/NAV status and uncertainty; collect up to ten recent records if available. Do not infer child-share coverage from a parent.
- [x] Reuse local SOURCE01 raw evidence, compare up to five common NAV dates with Decimal; preserve insufficient-overlap and unresolved outcomes. New manager discovery requests remain zero.
- [x] Produce all required tables, source-semantics and contract candidate (unresolved fields stay null), gap-only next input and narrative. No production admission or freshness SLA.
- [x] Run offline reconstruction/invariants, scope/hash checks and fresh independent 21-point accuracy review; correct material findings and commit research artifacts locally. No push/merge.

## Review focus

- Parent identity/catalog presence does not prove exact-share NAV binding.
- Technical access failure must never become NOT_FOUND or NAV_MISSING without evidence.
- UNIT_NAV, CUMULATIVE_NAV, NAV_DATE, disclosure date and retrieval time remain independent.
- Currency never defaults to CNY; no FX conversion or common QDII T+n.
- Empty cross-check intersections are explicit unperformed checks, never zero-mismatch success.

## Verification

Offline verifier must recompute input/code conservation, category/index totals, overlap, request timing/retry/host scope, raw SHA256, output rows and research-only git boundary. Review uses raw evidence, not just report claims.

## Final acceptance

Fresh independent reviewer: PASS, 21 requirements, 3186 independent offline assertions, zero failures and no substantive findings. Final data outcome: 27/29 exact shares validated; 017642/017643 remain scoped EID NAV identity gaps. SOURCE01 comparison: 3 shares × 5 dates = 15 Decimal exact matches. Terms remain UNRESOLVED; production admission remains NO; SOURCE02 remains NOT_PASS. Complete final verifier and seal immediately before local commit; push and merge prohibited.
