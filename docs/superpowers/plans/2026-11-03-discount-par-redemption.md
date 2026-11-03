# Discount bond par redemption implementation plan

> **For agentic workers:** Use superpowers:executing-plans to implement this bounded change inline.

**Goal:** Apply the Owner's 2026-11-03 statement that discount bonds repay 100 per 100 face at maturity, without presenting that assumption as official source evidence.

**Architecture:** Keep exact official proofs for the three already verified code/date pairs. For other CNY ordinary discount bonds accepted by the existing plain model, persist an explicit Owner assumption in derived terms. Version only affected cache identities so old immutable failures survive and unrelated READY caches are reused.

**Tech Stack:** Existing Python/Django/SQLite implementation and pytest.

**Spec:** Owner statement in this chat: “贴现到期支付100元的本金”. Existing model limits remain: CNY, non-installment, non-perpetual, no explicit options, zero coupon, one maturity cashflow, term <=366 days, quote-date T+0 and contractual unadjusted dates. No new legal-effectivity qualification.

## Global constraints

- Reuse the existing isolated worktree; do not modify the frontend chat's worktree.
- No source HTTP, new jobs, schema migration, raw/reference rewrite, cleanup, crypto, new backup point, fee, trial extension or shutdown.
- Existing history and official proof URLs remain unchanged. An Owner assumption is never an official-source claim.
- Host deployment is serialized after the current bond/cash deployment owner releases its window, using independently reviewed exact inputs.
- Do not repeat the full test suite.

## Review focus

- Newly observed discount codes receive a 100 maturity cashflow with explicit Owner provenance.
- Issuance price/prcpl is not mistaken for redemption; existing feature/date/currency guards still apply.
- Previously persisted failures remain valid historical rows and cannot shadow new derived results.
- Existing fixed coupon and original official discount cache identities remain unchanged.
- Cache lookup remains bulk, and backup/history validation accepts both genuine legacy rows and new assumption rows, rejecting forged legacy READY rows.

## Task 1: Terms and immutable derived cache

- [x] Add failing term tests for a new discount code and provenance, plus unchanged rejection guards.
- [x] Add failing integration tests for a legacy failure followed by a distinct READY result, idempotency, legacy READY compatibility and bounded bulk lookup.
- [x] Implement the assumption in `backend/pam/market/bond_calculation_terms.py` and targeted input identity in `bond_metric_store.py`; preserve original raw-body reconstruction in `backup/split_all_sources_contract.py`.
- [x] Run only term, metric, API and backup-related targeted regressions; review and commit.

## Task 2: Serial integration and actual readback

- [ ] Coordinate the current deployment owner; do not race host or shared main changes.
- [ ] Prepare and independently review an exact current-role overlay and bounded local-cache proof; preserve historical rows.
- [ ] Deploy within existing authorization, verify actual derived results and normal valuation/API reads without extra collection.
- [ ] Update project status and private current records with actual evidence and remaining limitations.

Ruling 2026-11-03 15:01 Asia/Shanghai: defer another scheduler restart while today's SOURCE05 is still waiting on its restart cooldown. Owner's latest question prioritizes the missing current-day quotation; avoid pushing that acquisition back another hour. Local code/review and 38-side real retained-input proof are complete, while stage/probe/deployment/actual persistence remain unexecuted. Current host window belongs to the frontend cash-category deployment. Do not infer activation from the prepared local release or replay historical controls.
