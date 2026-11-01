# Bond Metrics Path Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans inline; request one independent whole-change and exact-native-plan review before deployment.

**Goal:** Turn accepted public bond references and quotes into traceable YTM, modified duration, DV01 and captured portfolio metrics, preserving precise unsupported reasons.

**Architecture:** Validate source-backed terms and versioned conventions, produce public per100-face metrics in an immutable derived market snapshot, and capture only the held-bond snapshots into the existing valuation ledger. Keep old quote publications and historical runs immutable. Carry new market schema and its raw/quote/reference closure through backup and native overlays.

**Tech Stack:** Existing Python/Django/SQLite, Decimal, QuantLib where its conventions match, Vue/TypeScript read interfaces.

**Spec:** docs/superpowers/specs/2026-11-01-bond-metrics-path.md (Owner approved the preceding described path and said to proceed).

## Constraints and review focus

- No full suite, new source job/bank, extra fees, raw deletion, backup point, shutdown or month extension.
- MonthS/E, core RC/profile/scope and original6 jobs remain. Only reviewed additive computation/persistence writes.
- Field presence differs from contractual meaning: payment months vs frequency, fractional coupon vs percent, discounted issue value vs redemption.
- Quotedate, knowledge/observed time and calculation time remain distinct; no historical look-ahead claims.
- Exact buy/sell quote identity, stale/fallback status and unsupported terms survive to API/UI.
- Old backup schemas and historical immutable runs remain readable; current/captured inputs retain exact protection.

## Task 1 — source semantics and pure calculation

- [x] Retain and hash source renderer/authoritative method references; export public-only current147 raw/quote inputs for bounded local validation, no account values.
- [x] Write RED tests for explicit schedules, month-frequency units, discount/regular terms, price-yield roundtrip, analytical/simple known vectors, symmetric1bp DV01 and rejection of missing/contradictory inputs.
- [x] Implement focused `market/bond_calculation_terms.py` and `calculation/bonds/market_metrics.py` (names adjusted only if an existing module owns the same responsibility).
- [x] Run the relevant new and existing bond calculation tests; verify real147 source coverage/rejections offline and commit.

## Task 2 — persistence, source/valuation scheduling and capture

- [x] Add immutable derived market model/migration0022 and its validator/protection, raw/reference/quote bindings and idempotent store; RED missing rows/duplicate/update/corrupt evidence tests first.
- [x] Add new schema to current market backup projection and exact prior-schema restore compatibility; old packages remain readable; no actual crypto/restore run.
- [x] Reuse existing callbacks to refresh missing/stale derived metrics; no extra scheduler/HTTP. Capture held-bond derived identities and immutable input/result metadata in valuation manifest.
- [x] Reuse portfolio weighting/coverage rules and publish actual held metrics; keep old runs unchanged. Add bounded integration tests and commit.

## Task 3 — reads, interface and native integration

- [x] API joins only matching persisted public quote metrics; holdings/cashflows use captured run results. Render numbers/date/specific reasons; no GET writes.
- [x] Run targeted API/UI/type/build and old/new backup/capture checks; independent whole-change review.
- [x] Create exact sealed runtime/schema/backup overlay and bounded native plan; review actual writes/resources/recovery and latest frontend coordination before action.
- [x] Stage create-only and deploy serially. Validate actual147 result coverage, natural valuation, DB, services/HTTPS and source/job invariants; no duplicate sources or full suite.
- [ ] Update repository/private resume/checkpoint/observer identities with actual outcomes; merge/push after independent actual integration review.

## Actual completion evidence — 2026-11-02

Implementation and bounded native integration completed; independent actual integration review P1/P2=0. See [actual record](../../implementation/BOND-METRICS-PATH-20261102.md). Existing natural valuation and retained market results are verified; authenticated Windows browser interaction remains unverified because the tool could not establish the current Edge URL. This checklist is implementation scope only, not WU042/formal Gate completion. No full suite or crypto was run. The final checkbox remains pending until the documentation is integrated and pushed.
