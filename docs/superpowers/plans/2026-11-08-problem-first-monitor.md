# Problem-first system monitor implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement the approved read-only problem-first monitor and deploy the verified release.

**Architecture:** Retain existing bounded operational readers and add a typed persisted-runtime observation. A presentation adapter groups existing operational evidence and monthly fund checks into actionable issues without changing financial facts. Vue details preserve the approved progressive disclosure and existing technical diagnostics.

**Tech Stack:** Django/Python, Vue 3/TypeScript, Vitest and Playwright.

**Spec:** `docs/superpowers/specs/2026-11-08-problem-first-monitor-design.md`.

**Global constraints:** No network/process probes or writes in GET; no sensitive/raw values; stale or unbound runtime observations are unknown. No financial or schedule changes. No server/shared-main mutations until explicit serial-window release. Keep Windows running.

## Task 1: Bounded persisted runtime observation

**Files:** new `backend/pam/api/runtime_observation.py`, `backend/tests/api/test_runtime_observation.py`; extend `system_health.py` and frontend `settings/contracts.ts` additively.

**Interface:** Optional `runtime_observation` health DTO. Contains status/reason/sample time, fresh typed unit states, HTTPS state/certificate expiry, application memory and available disk, protective stop presence, actual backup/restore status. Uses pinned profile's latest.json only; no report-directory creation or log scans.

- [x] Run existing monitor contract baseline. Expected: existing checks pass or independently record platform baseline failures.
- [x] Write behavioral tests for fresh observation, stale/mismatched/malformed/private-file rejection, no writes/network, STOP and safe allowlisted output. Run RED.
- [x] Implement minimal bounded projection; unknown if no verified profile or evidence. Run GREEN including existing health contracts.
- [x] Commit backend and optional typed decoder.

## Task 2: Problem-first Vue page

**Files:** new settings presentation adapter and issue/details components; refactor shared fund-check decoding/details; modify `SettingsView.vue`; update monitor/page tests and browser scenarios.

**Interfaces:** Consume Task 1 optional observation; keep legacy health responses valid. One fund-check fetch owned by page; all details use the same decoded rows. Calendar status emits current coverage separately from future missing years. Existing operational reason allowlists remain authoritative.

- [x] Run relevant existing frontend tests and retain baseline. Expected: no introduced failures.
- [x] Write tests exercising grouped/deduplicated source failures, missing-data versus waiting, fund differences, folded defaults, retrieval failures and unknown runtime. Run RED.
- [x] Implement adapter and page following approved mockup. Reuse diagnostics under collapsed footer; stop duplicating fault rows elsewhere. Never display a stale success as current.
- [x] Run GREEN for monitor modules, typecheck, lint, build. Browser verify actual behavior and screenshots at desktop/tablet/mobile, refresh/disclosure preservation and failed reads.
- [x] Commit frontend, tests and documentation.

## Task 3: Review and authorized deployment

- [x] Fresh whole-branch review with spec, plan and evidence. Fix important findings using RED→GREEN and relevant regression suite.
- [x] Recheck current origin/main, coordination and real server bindings/services. If occupied, continue independent preparation and wait; never take over another owner.
- [x] Merge latest main safely, rerun affected checks, push branch/main within released window. Prepare exact forward runtime overlay, seals, frontend hashes and rollback evidence preserving all current fixes and roles.
- [x] Deploy as reviewed, validate HTTPS /settings (actual monitor route), /strategy, /cash, /bonds and health/settings/fund-checks/calendar API, new resource hashes, scheduler and STOP. No unrelated data writes.
- [x] Record exact source/manifest, observations, tests and remaining limitations; report outcome.

## Review focus

Inspect root-cause dedup for mixed successes/failures and newer failed receipts, current versus future calendar gaps, stale-success behavior, safe path/identity/time validation in persisted observations, owner/read-only boundaries, and actual release predecessor preservation. Mockup numbers are illustrative and must never ship.

执行备注：发现实际金融发布未在main，已合入该现场源码及其文档到监控工作分支并推送，未隐式改main。发布中依赖重启竞态保留失败证据，经独立精确恢复审查后一次start事务恢复；所有现场验证以脱敏证据为准。
