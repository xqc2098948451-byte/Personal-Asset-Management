# Calculation closure implementation plan

> **For agentic workers:** Use superpowers:executing-plans for integration and superpowers:dispatching-parallel-agents for independent calendar/curve modules. Do not repeat full tests.

**Goal:** Implement UDR-015 against existing frontend pages, keeping absent personal inputs explicitly unset until Owner enters and reconciles them.

**Architecture:** Extend the existing Django/Vue contracts rather than creating another dashboard or scheduler. Public market inputs remain dated and immutable; pure calculations consume captured inputs. Cash facts, projections and actual holdings stay distinct.

**Tech Stack:** Python/Django, SQLite, Decimal, Vue/TypeScript, pytest/Vitest.

**Spec:** `docs/decisions/UDR-015-cash-and-weighted-yield-benchmark.md` plus current Owner clarification: backend and frontend must align; personal cash and parameters remain unset, not fabricated or zero-filled.

## Global constraints

- Preserve historical facts, failed operations, current monthly trial S/E and resource bounds.
- No full suite, personal amount/credential output, shutdown, production authorization or new cleanup/crypto.
- Existing cash records are not deleted or reset; missing inputs use null and actionable missing-field reasons.
- Three top-level calendar families: bond (interbank/counter exceptions distinct), US-index funds (domestic and relevant overseas open-day intersection), domestic gold/low-vol (market identity preserved).
- Fund suspension/limits override calendar eligibility. Calendar coverage and NAV disclosure are separate, no invented universal T+n.
- Five curve weights 40/25/10/10/15%; tenors 3M/6M/1Y/2Y/3Y/5Y/7Y/10Y weights 5/5/15/15/25/20/10/5%; same date and complete 40 points, missing never renormalized.
- Local implementation is not runtime admission. Live change requires current host/config checks and independent review of its concrete operation.

## Review focus

- No personal setup: null, explicit UNSET, no inferred salary/balance/target or zero coverage.
- Cash conservation: simulated deductions do not create real holdings and must retain matching pending investment value without double counting.
- Calendar exception/coverage: weekend opening, extra counter closure, US-only holiday, unknown future year.
- Curve provenance: same date, correct AAA series, YTM rather than spot/forward, no silently missing tenor.
- Frontend refresh keeps drafts; GET does not mutate accounts or collect sources.

## Tasks

- [x] 1. Implement `pam.market.trading_calendars` and targeted tests with explicit dated source evidence; expose group/market-specific decisions and versioned coverage. No live scheduler changes in this task.
- [x] 2. Implement `pam.market.weighted_yield` and targeted tests for strict public response parsing and Decimal two-stage weighting. Identify storage/collector integration using existing transport and short-write boundaries; do not claim actual capture without evidence.
- [x] 3. Implement cash read/compute/form alignment: balance/income/expense, fixed-expense coverage, unset setup and salary-before-reconciliation flow. Preserve legacy records/history and version calculation semantics rather than rewriting old snapshots.
- [x] 4. Integrate calendar and benchmark into existing capture/API/risk/UI boundaries; duration target midpoint only when valid bounds supplied; risk tolerances remain unset.
- [x] 5. Run only relevant domain/API/frontend/backup compatibility checks, perform fresh independent branch review, fix material findings, and update development status with exact local/runtime distinctions.
- [x] 6. Prepare and independently review the concrete serialized deployment/verification operation; only execute within existing authorization and host/resource/source budgets. Record real receipts and remaining natural observations.

## Execution ledger

- 2026-11-03: Existing isolated worktree verified; origin/main 59b9760 integrated as c6328eb, preserving local discount-par fix and UDR-015. No host change or repeated full test.
- Ruling: Owner's question authorizes implementation of the agreed scope; no new design approval round, and missing personal inputs do not block public-source development.

- 2026-11-03 actual: sourceac87dbc/manifest1506ebdc, four additive migrations, 18:41:20Shanghai recovered3core/4timer and lease54;18:43:25natural valuation published new policy/cashUNSET. Real weighted-source collection remains PENDING for its next eligible natural slot; personal inputs, full browser and future backup observations remain explicit. All failed graph/probe/STOP receipts retained.
