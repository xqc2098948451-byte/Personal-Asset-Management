# Asset workspace redesign implementation plan

> **For agentic workers:** Use superpowers:subagent-driven-development for the independent strategy and cash/scheduling slices; root integrates shell and asset views. The user authorized implementation and deployment; no additional approval gate is needed.

**Goal:** Implement the approved light-style interactive design, retain real existing finance/collection workflows, and deploy the coherent web/scheduler/static candidate without changing History.
**Architecture:** Vue views keep read-only captured-run contracts; strategy revisions capture configurable weights; cash calibration and daily accrual use immutable, idempotent services. No browser-only financial approximations.
**Tech Stack:** Vue 3 / TypeScript / Vite / Django / Decimal / SQLite trial runtime.
**Spec:** `D:/Asset Manage/pam-frontend-rethink-20261109/layout-deduplication-revision.md` (later sections override earlier), `repository-feature-audit.md`, approved `asset-workspace-redesign.html` in this chat's visualization folder.

## Global Constraints
- Preserve HistoryView, history features/API, old facts/strategy versions, real errors/unknowns, trial lifetime, source schedules/resources, and Windows/Linux running state.
- Start from deployed d106234, which fast-forwards fetched main 3b4540f; do not edit the dirty original checkout.
- Keep fund pools and all bond trial modes; no manual equity/gold trade entry. Market cards above tabs; add holdings inside holdings only.
- Use existing guards/idempotency/version conflicts; autosave never replaces an editing DOM or sends incomplete invalid drafts.
- Only directed tests, lint/typecheck/build and focused browser tests, not the full suite per AGENTS.md.
- Update PROJECT_CONTEXT and finance rules after integration; generate/check including --base d106234. Never claim deployment from local tests.

## Review Focus
Financial units; immutable historical weights; positive-weight missing curves; target+range validation; DAILY closed-day accumulation and fee tiers; idempotent retries; calibration dates/payroll double count; multi-account cash balances; consistent captured-run publication; session/draft safety; history unchanged; role manifest coherence and migrations.

### Task 1: Strategy parameters and authoritative benchmark
Files: backend/pam/strategy/{schema,service}.py, market/{weighted_yield,calculation_closure_scope}.py, calculation related consumers; frontend/src/views/StrategyView.vue and features/strategy/*; relevant strategy/weighted-yield tests.
Implement independent target duration plus limits; conservative new/reset defaults; strategy-captured category and tenor weights and scope. Four default-collapsed bond groups, auto-save after valid debounce, no history/shortcuts. Preserve old configuration read compatibility and existing saved values. Root coordinates finance assumptions interface with Task 2.
Verify: add regression tests before behavior, observe RED, run directed backend and frontend strategy tests; typecheck. Expected valid weights change benchmark; invalid/missing remain unknown or rejected; historical snapshots retain old values; editing multiple fields stays focused.

### Task 2: Cash calibration and shared DCA schedule/budget
Files: backend/pam/accounts/{cashflow,financial_state,fund_reconciliation}.py and models/migrations, jobs/cash_simulation.py, calculation closure/liabilities, api cash/finance; frontend/src/views/CashView.vue, features/cash/*, features/finance/FinancialState.vue, DcaTable.vue and DcaPurchaseFields.vue as needed.
Implement account-level dated calibration with explicit monthly salary arrival status; no manual income/expense UI. Account/fixed-expense unified table horizontal filter, separate totals and living coverage; DCA reconciliation and liabilities tabs retain existing formal controls. Move global salary assumptions into calculation page via composable/component contract. Derive DCA budgets from enabled real plans/calendar; DAILY accumulates closed dates until OPEN, unknown does not discard, aggregated fee tier, retries idempotent, pause/change/cross-month traceability. Frequency/channel filters on DCA tables. Preserve actual transactions/history.
Verify: directed cashflow/finance/DCA tests RED→GREEN, date/payroll/multiple accounts/cross-month/retry/fee-tier cases, no manual budget injection.

### Task 3: Shell, overview, holdings and bond layout
Files: frontend/src/layouts/AppShell.vue, styles.css, views/{Overview,Equity,Gold,Bonds}View.vue, features/read/HoldingsTable.vue, ResourceFeedback.vue, resource.ts, auto-refresh.ts, features/bonds/quotes.ts; focused layout and quotes tests.
Implement touch sidebar and remove top bar/redundant headings. Tabs per asset; top market reference + open equity allocation. Holdings no NAV/fee, horizontal category + dividend index dropdown, lightweight adds; no transaction forms. Bond compact quote table/sorts/six maturity bins and open risk contribution; compact cashflows and all trial modes. Overview no duplicate totals/tables, target and attention once. Background refresh no transient busy layout shifts and stable state. History shared output retained.
Verify: targeted view/contracts/quote/layout tests, lint/typecheck/build; browser desktop/narrow screenshots and draft/filter/focus refresh checks. Expected desktop quotes no horizontal overflow and correct header/data alignment.

### Task 4: Integration, review, merge and server publication
Run directed integrated tests, independent review and repair material issues; maintain index/evidence. Compare current main and role overlays, acquire released serial window only with no controller. Build exact candidate source/static hashes and manifest-bound web/scheduler plus any schema consumers; test native role loading and backup compatibility. Perform precise reviewed transition; never partial web-only backend update. Verify TLS URLs, resources SHA, Owner read APIs, migrations, valuation/scheduler/STOP/service state; record actual limitations separately. Push main after safe merge, release window, keep computers on.
