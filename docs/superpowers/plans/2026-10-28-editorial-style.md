# Editorial C style Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan inline. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Apply the selected MagicPath C visual language while preserving every existing information field and operation.

**Architecture:** Central CSS tokens control warm surfaces, text, borders, controls and status tones. Existing layout classes and scoped styles consume those tokens; chart changes are presentation options only. Vue templates, API bindings and business state remain byte-identical.

**Tech Stack:** Existing Vue 3, TypeScript, CSS, Element Plus and ECharts; no dependency changes.

**Spec:** `docs/superpowers/specs/2026-10-28-editorial-style-design.md`

## Global Constraints

- Base `f52c8b789f7026713a3a74a127835d07b1eb3cad`; branch `ui-editorial-style-20261028`.
- No Vue script/template edits; chart options may change visual colors/typography only.
- All visible information, labels, status meaning and user actions remain available.
- No backend/full-suite rerun, API/contract changes or sample-data substitution.
- Preserve WU040 backend, lifetime, access restriction and resource limits.

## Review Focus

- Long financial numbers and UUIDs must wrap or scroll without covering adjacent fields.
- Wide tables retain every column and remain independently scrollable on narrow screens.
- Unknown, partial and unavailable states retain truthful labels and distinct styling.
- Drawers/dialogs rendered outside the application shell inherit legible controls and focus indicators.
- Desktop, tablet and mobile navigation retain all nine links without obscuring the content.

## Task 1: Apply the visual layer

**Files:** `frontend/src/styles.css`, `frontend/src/features/read/read.css`, `frontend/src/features/manual/manual.css`; existing style blocks in StrategyView, HistoryView, RiskView, SettingsView, HistorySnapshot and OperationalState; presentation keys in `frontend/src/charts/options.ts`.

- [x] Record the live nine-page baseline and screenshots; record all Vue script/template hashes.
- [x] Define C palette and control tokens, restyle shared shell/cards/tables/badges/forms/login and responsive spacing.
- [x] Replace scoped legacy blue-gray surface/control colors with the shared tokens; retain selectors and behavior.
- [x] Apply the C chart palette/text/axes without changing data, legends, null gaps or accessible tables.
- [x] Run `npm run build` (includes `vue-tsc --noEmit` typecheck), `npm run lint` and selected existing display/interaction tests. Expected: exit0; no backend full-suite run.
- [x] Verify Vue template/script equality and a diff limited to styles/chart presentation/docs.

## Task 2: Review and deliver the test build

- [x] Perform one independent whole-change review, resolve material findings within scope.
- [x] Commit the isolated UI candidate and bind the built assets to its SHA.
- [x] Upload a read-only static build under the existing private WU040 root; change only Caddy's static root and restart Caddy. Keep the old root for rollback.
- [x] Verify the same real nine pages, labels/fields/section counts, login and confirmation UI; inspect desktop/mobile overflow and console errors.
- [x] Keep the working browser entry open, return screenshots and validation summary. Do not merge main or advance any WU/Gate status.

## Execution notes

- Native inline execution chosen because the visual tokens and scoped styles are tightly coupled; no parallel implementers.
- Ruling: this is a reversible style-only change, so do not add CSS-mirroring tests or rerun all suites. Existing relevant frontend checks plus real-browser inspection are the verification boundary, following Owner's no-full-rerun direction.

## Execution result

- UI commit `72b72dca148248a8a58083e73d3e8802620b9d81`; frontend tree `2d2af7408235954a79c1d977736c1f35ea6ae2f7`.
- Build/typecheck/lint passed; 7 selected Vitest files / 150 checks passed; 11 selected Playwright shell/visual checks passed. Existing jsdom canvas notices and color-environment notices are recorded; no new dependency added to silence them.
- All 35 Vue script/template/custom blocks are unchanged. Chart semantic inputs, values, null gaps, legends and ARIA are unchanged.
- Independent read-only code review: PASS; no critical, important or minor findings.
- Real HTTPS: all nine pages match baseline headings/table headers/labels/buttons/statuses/disclosure counts; all nine pass 390px overflow/navigation checks.
- Real drawer and second confirmation dialog inspected at desktop/mobile sizes; keyboard focus outline checked. Temporary synthetic preview cancelled without save. All persisted table and raw-body hashes match the original WU040 synthetic baseline.
- Only Caddy's static `root *` line changed. Web PID remained `3893942`; backend release, web.env, test lifetime, TLS, ACL and proxy settings unchanged. Old root/config retained for rollback.
- Evidence: `D:/Asset Manage/frontend-editorial-style-20261028/`. WU progress/Gates and production authorization unchanged.

