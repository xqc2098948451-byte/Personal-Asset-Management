# ACR-021 — Linux server first testing and release boundary

Status: CANDIDATE / NOT PUBLISHED. Target: ARCHITECTURE_BASELINE_V22. Published predecessor: V21. Date: 2026-10-26 (Asia/Shanghai). Base main: dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a. Companion BCR-008 / IPCR-018.

Owner decision: eliminate Windows local production style runtime and local real environment acceptance as formal release prerequisites. Linux is the primary runtime, integration, and user acceptance environment. This record changes protected architecture prospectively under GOV-07; only separate review, Owner approval, manifest publication and ordinary main integration make it effective. No server or runtime action is authorized here.

## 1. Scope and inherited invariants

Product V7 / Architecture V21 / Plan V18 and integrated WU001–WU038 at base main are the starting authority. WU039–WU044 are not implemented or Gate passed. Product semantics, source admission, immutable evidence, owner authentication, CSRF, safe GC, recovery, nine Gate order, 79 requirement IDs, 44 WU IDs, and 100 direct dependency edges stay intact. Historical local and STOP records remain immutable. This change adds the minimum BCR-008 because Product Boundaries itself says local testing is a hard gate; no frontend or backend business change follows.

## 2. Isolated Linux test topology

```text
approved controlled HTTPS entry -> Caddy (static Vue build + same-origin API proxy)
                                -> loopback Waitress/Django, DEBUG=False
                                -> dedicated test SQLite DELETE database
separate systemd scheduler unit -> approved source adapters (disabled by default)
restricted persistent roots -> database, evidence/body, config, logs, encrypted backup
isolated restore root -> separate DB, keys, process identity and network policy
```

Python/Django/DRF/Waitress and locked application dependencies, Node built static frontend, Caddy/TLS, dedicated non-root service accounts, separate systemd web and scheduler units, SQLite pragmas/FK/lock behavior, health endpoints/status, log rotation and retention, startup/shutdown, release and persistent directory ownership must be defined in WU040. Node is build only. Backend and SQLite do not listen publicly. The scheduler is separately controllable and initially disabled; service installation or successful web startup must not activate jobs. Release replacement must not erase persistent roots or auto migrate the database. Version, config, schema, source registry, TLS trust, process identity, storage and health evidence bind one release candidate.

Test isolation is mandatory: a dedicated DB and storage roots, independent secrets and encryption keys, nonproduction or consented sanitized data, no production account/DB/backup mounts or key reuse, least privilege, controlled authenticated entry, HTTPS, network allowlist, and public access closed by default. An approved entry can be private tunnel, VPN or tightly restricted HTTPS endpoint; public exposure needs a separate Owner decision and security review. Test host/provider, capacity, budget cap, billing owner, duration and shutdown/cleanup plan must be stated before resource creation. No host or cost has been selected in this candidate.

## 3. Gate mapping and permission boundaries

| Gate | Old execution location | Prospective execution location / authority |
| --- | --- | --- |
| 1 AUTOMATED_TESTS_PASS | isolated development suite | same full RC automation, independent of server startup |
| 2 LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS | Windows native local runtime | isolated Linux test runtime; legacy identifier retained |
| 3 REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS | local live source exercise | isolated Linux, only after source operation permission and admission |
| 4 LOCAL_DATABASE_PERSISTENCE_PASS | local SQLite/restart | isolated Linux dedicated SQLite/restart; legacy identifier retained |
| 5 BACKUP_RESTORE_PASS | local new directory | isolated Linux encrypted backup and separate restore root |
| 6 FULL_UI_WORKFLOW_ACCEPTANCE_PASS | local nine page flow | controlled Linux HTTPS entry, full nine page technical flow |
| 7 FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS | local fault exercise | isolated Linux destructive/non-destructive scoped exercise |
| 8 USER_ACCEPTANCE_PASS | user uses local RC | user personally uses controlled Linux RC and signs conclusion |
| 9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION | separate server decision | separate production release authorization; test approval is insufficient |

Gate 2–7 must be sequential and bound to the same RC and recorded versions. The test host may physically be a Linux server, but its approval is a test deployment approval, not Gate 9. Before test deployment: explicit Owner scope for RC/host/provider/entry/cost/duration/data/rollback, security review of topology and isolation, and no purchase/access beyond that scope. Before live source requests: separate bounded Owner authorization plus source admission, exact allowlisted endpoints, permitted method/rate, evidence handling and budget. Before scheduler activation: separate Owner approval for jobs/cadence/lease/safety ceilings, plus Gate1 and safe prerequisites; enabling a systemd unit alone does not grant it. Before backup or restore: separate Owner approval for key/medium/retention/RPO-RTO and exact isolated target; a live DB switch requires another maintenance authorization. Before destructive fault or GC exercise: separate Owner approval for fault matrix/blast radius/recovery point, protected evidence and isolation; production data is forbidden. Each operation defaults off and fails closed when approval expires or is absent. Existing source and retention conditions are additional requirements, not replaced by these approvals.

WU044 preauthorization preparation performs the final-main and topology reconciliation plus fresh read-only architecture/security/maintainability review before Gate9. WU044 production execution begins only after valid Gate1–8, that completed machine maintenance gate and explicit Gate9 for exact production release/host/entry/cost/scope. Production DB migration, real service creation and cutover require their own approved maintenance steps. The test environment deployment log can support Gate2, but cannot be relabeled Gate9 or production deployment evidence.

## 4. Safety, rollback and evidence

Main risks: accidental public exposure, mixing test and production keys/data, scheduler/source calls without authority, destructive fault propagation, SQLite corruption or stale backup, cost overrun, and false Gate promotion. Mitigations are default closed ingress/jobs, separate identities/roots/keys, explicit operation tokens or records, bounded egress and budget, verified backup and new-root restore, fail-closed integrity checks, and Gate evidence tied to exact RC. Rollback stops test units and ingress, preserves failed evidence, restores only to an approved isolated root, and leaves production untouched. Code/config rollback does not downgrade a changed schema or resurrect legally pruned body data.

This candidate performs documentation and review only: Linux tests NOT RUN; all Gate2–9 NOT PASS; scheduler, real source requests, backup/restore exercise, fault drills, server access and production migration NOT AUTHORIZED. Separate review must report zero material architecture, security and implementation findings on the exact candidate HEAD.
