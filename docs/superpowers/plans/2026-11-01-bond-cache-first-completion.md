# Bank-aware cache-first bond reference completion

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Execute inline; one independent whole-change review before native activation.

**Goal:** Complete missing reference data for every quoted bond, checking the database for the entire bank-aware scope before any source request.

**Architecture:** Preserve quote bank/source identity and both directions. Share reference facts by bond code. Build a complete inventory first, reuse verified complete basic references, and query only missing/incomplete codes. Replace the obsolete seven-request/one-daily-batch business cap with the actual admitted missing-code inventory; retain 1024-code/2048-side bounds, host coordination, five-second spacing, per-code daily attempt guard, fixed anonymous endpoint, raw provenance and immutable records.

**Tech Stack:** Existing Django/SQLite, bounded official HTTP transport, sealed Linux runtime overlay.

**Spec:** Owner approved the preceding chat requirements and explicitly requested implementation and real collection verification. No frontend changes or parallel host deployments.

## Global Constraints

- No full suite; only reference, related source policy, backup compatibility and runtime checks affected by this change.
- Original nonproduction S/E, base RC, quote bank0002 source scope and host resource budgets remain unchanged. No new bank is enabled.
- Never delete/reset old SOURCE06 daily budgets, source debt, failed runs or STOP audit. New admitted missing-inventory operation has a separate additive identity.
- No credentials, personal amounts, crypto, backup point, data deletion, shutdown or production authorization.
- Existing complete source-validated basic data is reusable without an artificial daily expiry. Missing contract conventions are reported separately; never invent calculation readiness.

## Review Focus

- Two banks share a bond code: both quote dependencies retained while reference fetch is shared.
- Partially populated or invalid cached record: does not suppress a needed lookup.
- All inventory checks finish before the first HTTP request; all cached means zero HTTP and zero collection claim.
- A failed/blocked source cannot cause repeated hot requests or corrupt last-good data.
- Native endpoint may not match synthetic fixtures: prove actual response and field coverage before claiming live success; stop on repeated structural failure.

### Task 1: Implement and verify cache-first inventory and bounded drain

Files: backend/pam/market/bond_reference.py, bond_reference_job.py, tests/collector/test_bond_reference.py; add focused tests for cache inventory and bank grouping.

- [x] Write RED tests for more-than-seven missing codes; all-cached zero queries; incomplete cache; per-bank grouping; all preflight reads before network; repeated execution preserves cached snapshot count.
- [x] Run focused tests and confirm expected RED.
- [x] Implement inventory, code-shared usable-reference verification, bank/source-aware dependency grouping and missing-only drain, retaining existing guard/transport semantics.
- [x] Run focused tests and related policy/backup checks once; record exact evidence.
- [x] Commit reviewed code. Keep legacy entry behavior explicit; no silently modified existing runtime manifest.

### Task 2: Activate and prove real source capability

- [x] Prepare exact new sealed overlay/control manifest, independent review, additive inventory budget binding and CAS unit preimages; no schema migration is required unless implementation proves otherwise.
- [x] Stage create-only; verify native imports/preflight without source IO; activate with original services/resources/month retained, preserving failure recovery evidence.
- [x] Inventory all current accepted quote codes and saved references before source IO. Execute only missing-code source requests with existing locks/spacing/limits and stop on structural/source failure rather than multiplying it.
- [x] Save per-code outcomes and basic/calculation field coverage. Do not claim all-source or WU042 acceptance from component success.
- [x] Update project progress, private current resume/checkpoint and original observer identity as necessary; serialize merge/push with any frontend work.

实际结果147/147基础资料，包含3只明确贴现债频率不适用；Owner质疑内部1次/日后增加失败有界重试及精确缺失3代码修复，原机会保留。基础资料补齐不等于WU042或完整计算合同已完成。
