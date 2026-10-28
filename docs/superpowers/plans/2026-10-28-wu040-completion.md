# WU040 Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans inline. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete and integrate WU040 under Owner-approved Phase1 prerequisite; update progress only after real acceptance.
**Architecture:** Preserve Caddy/Waitress/SQLite/native user-systemd; publish prospective governance first, then narrowly finish operational delivery.
**Tech Stack:** Existing locked Python3.13/Django/Waitress, Vue dist, Caddy2, user systemd, existing host logrotate.
**Spec:** docs/superpowers/specs/2026-10-28-wu040-completion.md

## Global Constraints

- 79 requirements /44 WUs /100 direct edges; WU039 remains incomplete and Gate5 blocked.
- No automatic Gate1–9 PASS, source/scheduler/GC/real backup/production/new fees/lifetime extension.
- Preserve all old receipts and truthful tested-commit provenance; application/runtime source equivalence can reuse unaffected tests.
- Ordinary governance and WU040 integration only; no force/rebase/amend of published history.

## Review Focus

- A completed WU040 must not silently release formal Gate1/5/8/9.
- Log rotation can affect only two fixed private operational logs and their numbered archives.
- Upgrade/rollback preserve nonempty checkpoint/prune/PRUNING without auto recovery/GC/migration.
- RC/status/maps distinguish actually deployed roots from integrated main and never expose secrets.
- Independence proof must not falsely claim the desktop was literally closed.

### Task 1: Publish exact completion prerequisite governance

Files: UDR-010/BCR-010/ACR-023/IPCR-020, scoped current overlays in Product boundaries/traceability, deployment design, WU/DAG/gates/decisions/mapping, MMA policy overlay; three manifests only at publication.
- [ ] Author prospective bodies without runtime changes or editing historical evidence.
- [ ] Verify old bodies remain byte-preserved behind overlays; schema, 79 IDs/primary,44/100 and links unchanged.
- [ ] Fresh independent Product, Architecture/security and Plan/DAG review exact work; fix findings.
- [ ] Ordinary main integration plus metadata-only baseline publication, fresh review/race/push/ref verification; progress remains38/44.

### Task 2: Finish runtime operational contracts

Files: ops/server unit templates, private fixed logrotate config, two manifest schemas; runtime-procedure; tests/integration runtime preservation/log rotation coverage.
- [ ] Merge published governance into existing bda890a-based completion branch.
- [ ] Write RED checks for absent bounded operational logging and nonempty state preservation across actual backend process/release boundaries.
- [ ] Add minimal unit/logrotate configuration and explicit rollback/handover; preserve disabled scheduler and all forbidden side effects.
- [ ] Execute actual Linux targeted/security/config checks; retain earlier unaffected full-node/frontend evidence by exact equivalence.
- [ ] Generate reviewed code/dist/config/schema/topology interfaces and current MMA candidate mapping; no completion claim yet.

### Task 3: Deploy, independently review and integrate

Files: current MMA MD/YAML, README/DEVELOPMENT_STATUS, WU040 evidence and release/status JSON; private host configs and receipts.
- [ ] Verify new rendered units and private logs/config; snapshot existing config/units/state without recording secrets.
- [ ] Controlled backend release switch and rollback preserve live89 tables/body; only approved test services/config change.
- [ ] Verify TLS/auth/API/nine pages/permissions/default-disabled jobs/expiry/budget/log rotation/SSH independence and document manual desktop-close limitation accurately.
- [ ] Fresh whole-change independent code/security/maintainability and exact integration review; address substantive findings.
- [ ] Ordinary WU040 main integration then independently reviewed status publication; progress39/44 only if every required acceptance item closed.
- [ ] Fresh remote equality, code/manifest binding and clean-worktree receipt; keep Gate5/production and remaining WUs unchanged.
