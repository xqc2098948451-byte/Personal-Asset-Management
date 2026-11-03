# WU027 System Read APIs Implementation Plan

> 2026-11-03实施修订：本计划下方的“系统读取使用一个事务”已由实际并发故障修正。系统监控是逐项运维采样，采用SQLite只读自动提交并恢复连接模式，避免在跨查询验证期间预留写锁；金融估值读取的单一捕获快照保持。依据和实际验证见[系统监控修复](../../implementation/SYSTEM-MONITOR-READ-REPAIR-20261103.md)。

> **For agentic workers:** Use superpowers:executing-plans; implementation stays in this session and one fresh independent reviewer audits the complete candidate.

**Goal:** Publish owner-only truthful SystemHealthDTO and AllowedSettingsDTO, then pass the exact candidate API cluster backend gate.

**Architecture:** Read existing jobs, market, accounts and history evidence in one read transaction. Explicit adapters select typed non-secret fields; absent evidence is UNKNOWN, and backup/restore remains an unknown provider until WU039.

**Tech Stack:** Existing Django / SQLite / pytest.

**Spec:** Owner execution attachment (93 sections), WU-027, API-02/API-04, JOB-04, SEC-02, ACR-001.

## Global Constraints

- BASE_MAIN=c94111b4566384a098142543e07ba5e8685956b1; branch=wu027-system-health-settings-apis-20261025.
- GET /api/v1/system/health/ and /api/v1/system/settings/ only; schema=system-read-v1.
- No schema/migration, secret/path/raw payload, settings write API, scheduler/source/cleanup execution, runtime migration, frontend, WU039 or main integration.
- Project progress stays 29/44; candidate is not integrated.
- Targeted + dependency cone + security precede fresh independent whole-candidate review; then one complete backend suite. Preserve first failure and allow one replacement only after defect fix and fresh review.

## Review Focus

- Persisted malformed operational JSON must fail safely, never leak its strings.
- In-flight source attempts must remain distinct from accepted business dates.
- Retention partial progress must retain committed counts and its historical policy.
- Missing heartbeat and generation disagreement must never appear healthy.
- Owner-specific confirmations/snapshots and financial state remain isolated.

### Task 1: Truthful system health

**Files:** Create backend/pam/api/system.py and system_health.py; test backend/tests/api/test_system_contracts.py.
**Interfaces:** read_system_health(owner_id) -> dict; SystemHealthDTO; system_get wraps authentication, GET/query validation, one transaction and sanitized errors.

- [ ] Write and observe failing contract tests for routes, DB/scheduler, collectors/business dates, confirmations, snapshots, unknown backup and explicit maintenance.
- [ ] Implement explicit read-only adapters without financial publication reads/writes.
- [ ] Run contract tests and confirm truthful evidence and no business writes.

### Task 2: Retention and settings

**Files:** Create backend/pam/api/system_settings.py and system_retention.py; extend tests.
**Interfaces:** read_settings() -> AllowedSettingsDTO; retention_health() -> dict; storage_health(database_bytes) -> dict.

- [ ] Write and observe failing tests for unknown/disabled/partial/failed runs, actual counts, run-bound cutoffs, retained dates, persisted storage and typed config allowlists.
- [ ] Implement Policy.validate adapter, safe source policies/status, release/data versions and retention checkpoint summary.
- [ ] Run targeted, auth/security, Django check, URL regression and makemigrations --check (isolated scratch DB only).

### Task 3: Candidate gates and return

**Files:** Evidence outside repository at D:/Asset Manage/wu027-system-health-settings-20261025; append candidate-only development status.

- [ ] Run dependency-cone tests with actual counts; independently resolve every platform-specific result.
- [ ] Commit exact candidate; fresh independent whole-candidate review with 0 material findings.
- [ ] Run exactly one fresh complete backend suite on reviewed candidate; retain all results.
- [ ] Bind evidence/tree/head, verify old migration blobs and existing routes, push candidate branch normally, verify clean status and unchanged origin/main; return every requested field in owner-return.json.

## Execution ledger

- Base and predecessor gate verified. Owner already supplies exact approved scope, execution order and tests; execute without an additional design approval round.
- Native worktree creation failed because chat workspace is a repository parent; use the existing clean repository on the explicitly requested candidate branch.
