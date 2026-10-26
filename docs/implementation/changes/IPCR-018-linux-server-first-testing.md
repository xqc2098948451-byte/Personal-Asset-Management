# IPCR-018 — Linux server first testing implementation plan change

Status: CANDIDATE / NOT PUBLISHED. Target: IMPLEMENTATION_PLAN_V19. Published predecessor: V18. Date: 2026-10-26 (Asia/Shanghai). Base main: dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a. Aligns BCR-008 / ACR-021.

## Reason and scope

The Owner removes Windows local production style runtime and local Gate2–7 as release prerequisites and selects an isolated Linux server test environment. At base main WU001–WU038 are integrated; WU039–WU044 remain unimplemented or unaccepted. This is a governance candidate only, with no runtime implementation, server access or Gate result. Historical STOP/FAIL and published Plan V18 stay intact. The current published Product V7 local hard gate requires BCR-008; IPCR-018 cannot take effect alone.

## Exact WU delta

| WU | Revised future responsibility | Preserved boundary |
| --- | --- | --- |
| 039 | Keep Online Backup, encrypted independent copy, lease/body/pin/lifecycle consistency and new-root restore. Add Linux path, file ownership/umask, systemd coordination, isolated restore identity/keys/network and permissions tests. | No current runtime work, no live DB overwrite, UDR-002 and backup/restore operation approval remain. |
| 040 | Build isolated Linux native test runtime: locked Python/Django/DRF/Waitress, Vue static build, Caddy/HTTPS, systemd web and separately disabled scheduler, SQLite DELETE/FK/locking, separate persistent roots, logs, health, release/config manifests and safe stop/restart. | Windows dev tooling optional; no automatic migration, source calls, job activation or Gate2 PASS from boot. |
| 041 | Run complete isolated automated RC suite with all 79 requirement mappings and TEST-06 A–T; preserve Gate1 evidence and negative/security tests. | Linux startup is not a substitute; no skip or fabricated PASS. |
| 042 | Execute Gate2→7 on one isolated Linux RC, preserving every source, persistence, backup, UI, safe GC and failure/degradation assertion; keep real evidence and STOP on failure. | Each live source/scheduler/backup/restore/GC retention cleanup/fault operation needs its own bounded authorization; test deployment alone grants none. Gate4 actual GC must wait for its own approved scope and recovery point. |
| 043 | Prepare controlled HTTPS access and checklist; user personally uses the same Linux RC and signs Gate8. | Technical UI Gate6 and agent/E2E do not sign Gate8. |
| 044 | Production release only after Gate1–8, fresh machine architecture reconciliation and separate production Gate9; stage, authorized migration, cutover, health, rollback. | Test release approval/evidence never equals Gate9 or production deployment authorization. |

WU040 remains dependent on WU039; WU041→042→043→044 remains serial. No WU045, no renumbering and no new direct DAG edge. OPS-DEPLOY-001 keeps primary WU044; its requirement summary is aligned with Product V8 in REQUIREMENT_MAPPING. WU041's frozen ID set includes all 79 requirements, including OPS-008, whose supporting mapping now includes WU041. WU039 may be implemented in isolated automation without Linux host access; its actual Gate5 belongs to WU042. WU040 future test deployment requires an explicit Owner test authorization covering host/provider, entry, TLS, resource/cost ceiling, duration, nonproduction data and rollback. WU042's real operations are separately authorized as described in ACR-021. Production migration remains WU044 only after explicit maintenance authorization.

## Ordered future implementation and evidence

1. After Owner publication of BCR-008/ACR-021/IPCR-018 and separate WU039 authorization/UDR-002, implement and review WU039 with isolated backup/restore tests.
2. After WU039 integration and separate WU040 authorization, implement Linux package/config/systemd/Caddy and deterministic isolated tests; produce a release candidate without accessing a server until an exact test deployment authorization exists.
3. Run WU041 complete automation on that RC. Failed/omitted core tests block Gate1.
4. Obtain exact test deployment authorization, prepare isolated Linux runtime, then obtain operation specific authorizations as each Gate2–7 action is due. Record each Gate separately and in order; no Linux Gate is currently PASS.
5. Provide Gate1–7 package to WU043 for the user's actual operation and explicit Gate8 conclusion.
6. Reconcile final integrated main/topology, obtain separate Gate9 production approval, then and only then authorize WU044 production deployment and any approved migration/cutover.

Evidence must bind source commit, locks, frontend dist, schema/algorithm/source registry/config, host class, test data classification, approvals, start/stop and health, Gate results, and immutable failures. A revised RC invalidates affected evidence; review and rerun in Gate order. Security review checks closed ingress, least privilege, independent DB/keys, source egress, scheduler state, logs and backup restore isolation. Rollback stops test services and ingress, preserves audit evidence, and restores only approved isolated data. No business API/frontend change, purchase, SSH, service creation, scheduler activation or live source request is in this candidate.
