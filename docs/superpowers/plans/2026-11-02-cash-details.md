# Cash Account Details Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Edit and add cash account details in place, allow multiple entries per category, and remove the manual confirmation date card.

**Architecture:** Add category and storage description to immutable cash revisions, preserving the position's original category for legacy captures. Read current category from the latest revision, and reuse the focused confirmation drawer for each row. Keep old request and capture formats readable.

**Tech Stack:** Django 5.2, SQLite, Vue 3, TypeScript, Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-11-02-cash-details.md`

## Global Constraints

- Account/storage is one free-text field.
- Multiple entries per cash category are allowed and summed by category.
- Preserve immutable history, preview/commit review, and old captured valuation manifests.
- Remove the cash page's global manual confirmation control and manual confirmation date card.

## Review Focus

- Existing revisions migrate without losing immutable triggers or changing historical cash category.
- Reclassifying pending cash clears incompatible planned use.
- Editing one entry preserves other entries with the same category.
- An old captured valuation manifest still uses the position's legacy category.
- A saved entry appears in the account table and relevant category sum.

---

### Task 1: Cash revision model and migration

**Files:** `backend/pam/accounts/models.py`, `backend/pam/accounts/migrations/0009_cash_details.py`, `backend/tests/database/test_cash_invariants.py`.

- [ ] Add failing tests for duplicate categories, revision-scoped category, and immutable SQL protections.
- [ ] Run tests and confirm the expected failures.
- [ ] Add migration with backfill, constraints, and restored insert/immutability triggers.
- [ ] Run focused database tests and migration checks.

### Task 2: Cash confirmation and valuation/read contracts

**Files:** `backend/pam/accounts/cash.py`, `backend/pam/calculation/assessment.py`, `backend/pam/api/holdings.py`, `backend/pam/backup/restore.py`, `backend/pam/backup/split_contract.py`, `backend/pam/accounts/README.md`, related tests.

- [ ] Add failing API and calculation tests for same-category entries, reclassification, storage description, and sums.
- [ ] Run tests and confirm the expected failures.
- [ ] Implement request compatibility, revision writes, current reads, and backup/restore handling.
- [ ] Run focused API, calculation, backup, and database tests.

### Task 3: Focused cash page editing

**Files:** `frontend/src/views/CashView.vue`, `frontend/src/features/manual/{ManualConfirmationDrawer.vue,ManualFactFields.vue,state.ts,types.ts,admission.ts}`, `frontend/src/features/read/assets.ts`, frontend tests.

- [ ] Add failing UI tests for the removed controls/date card, per-row edit, add, and cash fields.
- [ ] Run tests and confirm the expected failures.
- [ ] Wire focused add/edit actions and field validation; render the saved account description.
- [ ] Run focused frontend tests, typecheck, and build.

### Task 4: Integration

- [ ] Run relevant backend and frontend suites; resolve concrete failures.
- [ ] Validate migration on a copy of a database with existing cash history, including trigger and integrity checks.
- [ ] Review diff, merge to main, and report deployment status accurately.
