# Dashboard metrics closure implementation plan

> **For agentic workers:** Use superpowers:executing-plans for implementation and independent review before host changes. Parallel workers own disjoint calculation, collection preparation and synthetic-input preparation scopes.

**Goal:** Close the existing equity/gold/bond-reference/overview metric paths the Owner listed, acquire genuinely missing public inputs once within an exact bounded operation, and enter explicitly synthetic missing personal inputs in the existing test account.

**Architecture:** Preserve backend captured valuation as the authority. Persist equity/gold aggregates from the same captured holding inputs; keep the API read-only. Use the existing weighted curve collector/store for one real bundle, and existing cash/strategy services for append-only synthetic inputs. Never substitute example values for official market observations.

**Tech stack:** Existing Django/SQLite backend, Decimal calculations, Vue typed readers; existing Linux test runtime.

**Spec:** Owner request in this chat (2026-11-03), existing UDR-015 and current runtime receipts. Latest request supersedes the previous instruction to leave personal inputs UNSET for this test account only.

## Global constraints

- No full-suite rerun; relevant red/green calculation/API/collection/input tests only.
- No new bank, fund, permanent job/timer, cleanup, crypto, costs, production authority, shutdown or S/E change.
- Current main e81a39b; only web uses6571f4f/5f274a34, other entries ac87dbc/1506ebdc. No old controller replay.
- Sources remain genuine and dated. One bounded missing-data collection; no resetting quotas/cooldowns or clearing previous failures. Exact invocation must be independently reviewed before host mutation.
- Synthetic cash/goal/duration settings are labelled and append-only; preserve existing holdings/history, store an external exact receipt and use idempotency.

## Review focus

- Cost and units remain computable when NAV is absent; profit/return stay unavailable when required valuation is absent.
- Empty confirmed module versus missing confirmation must remain distinguishable; no partial sum or zero-denominator return.
- Overview denominator/cash cannot become available merely because one module has a value; cash test input must close the real capture chain.
- Curve bundle requires all40 points on one real closing date, original five bodies and metadata; no fixture publication.
- Exact synthetic identity, original capture/version preimages and current controller/source budgets must be checked before each one-use operation.

## Task 1: Persist missing equity and gold summary outputs

- [ ] Trace `pam/api/equity.py`, `pam/api/gold.py`, `pam/calculation/assessment.py`, existing valuation helpers and publication capture.
- [ ] Add red regressions for `equity.total_cost/unrealized_pl/unrealized_return`, `gold.units/total_cost/unrealized_pl/unrealized_return`, complete same-run inputs, unavailable NAV and empty/missing modules.
- [ ] Implement minimal exact backend aggregate outputs with dates/provenance, without API or frontend arithmetic and without rewriting historical runs.
- [ ] Pass relevant tests; commit only owned calculator/helper/test files.

## Task 2: Prepare and perform one bounded missing public-input collection

- [ ] Read current yield scope/collector/transport/store, current durable opportunity counters and actual missing input metadata; no source request in preparation.
- [ ] Prepare exact fixed endpoint request list, max calls/bytes/time, single-operation idempotency, hash-bound code and host write set. Resolve once-only Owner-requested execution outside regular callback by separate reviewed authorization rather than mutating permanent schedules.
- [ ] Independently review; execute once; preserve raw evidence and genuine business date; publish only a complete valid bundle or retain truthful failure.

## Task 3: Enter missing synthetic personal inputs

- [ ] Derive the minimal synthetic cash baseline/fixed-expense, goal, duration and required strategy parameters from current service contracts, leaving existing holdings intact.
- [ ] Prepare labelled input JSON and service-level preview with fixed idempotency/preimage; no seed execution during preparation.
- [ ] Independently review and apply once to the exact existing test owner. Keep generated values clearly separate from market data and preserve before/after receipts.

## Task 4: Integrate, deploy and verify

- [ ] Review code and exact native operation independently; coordinate the deployment window and retain original resources/units/anchors.
- [ ] Activate minimal reviewed runtime changes, apply the once-only inputs/collection, and use the normal valuation/publication path.
- [ ] Verify every Owner-listed field at calculation, persistence, API and frontend decoder boundaries without exporting private amounts. Record remaining exceptions explicitly.
- [ ] Update project progress and ledgers, push reviewed main, preserve workspace branches and release coordination.
