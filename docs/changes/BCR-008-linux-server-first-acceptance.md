# BCR-008 — Linux server first release acceptance

Status: CANDIDATE / NOT PUBLISHED. Target: PRODUCT_BASELINE_V8. Published predecessor: PRODUCT_BASELINE_V7. Date: 2026-10-26 (Asia/Shanghai). Base main: dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a.

Authority: Owner explicitly cancels Windows local production style operation and local real environment acceptance as formal prerequisites, and selects isolated Linux server testing and personal user acceptance. This is a prospective product boundary change under GOV-03/GOV-07; it requires independent review and a separate Owner publication decision. Companion records: ACR-021 and IPCR-018.

## Old rule and exact replacement

The published Product V7 server hard gate requires local real environment testing and user use of a local system. Product V8 changes only the location and authorization model: Gates 2–7 must be exercised on an isolated Linux test environment using the same release candidate; Gate 8 is the user's own actual use of that candidate in a controlled Linux test entry; Gate 9 remains a separate explicit production deployment authorization. Windows remains a development platform and is not a release prerequisite. Gate 1 remains a complete automated release suite, not a server boot check.

The nine existing numbered Gate IDs and machine identifiers remain stable for historical evidence and integrations. The words LOCAL and SERVER in legacy identifiers do not authorize a Windows local test or a test deployment as production. Their effective environment and authorization meaning is fixed by ACR-021/IPCR-018. No Gate is deleted, merged, passed, or reordered. Old PASS/FAIL/STOP evidence remains immutable and cannot be copied to a new release candidate.

Affected requirements: SYS-007, UI-007, OPS-001, OPS-007, OPS-DEPLOY-001, OPS-DEPLOY-002. The existing OPS-DEPLOY-001 row in REQUIREMENTS_TRACEABILITY is prospectively updated to Product V8/CANDIDATE and the same ID in Implementation REQUIREMENT_MAPPING is aligned without changing its primary WU044 or supporting-WU identity. No investment rule, data meaning, frontend interaction, requirement ID, or Work Unit ID changes. The existing 79 requirements, 44 WUs and 100 direct DAG edges remain.

Test environment deployment needs its own explicit Owner authorization covering host, entry, release, resource and cost ceiling, duration, data class and rollback. That authorization permits only the stated deployment. Real public source requests, scheduler activation, backup or restore, GC/retention cleanup exercise, and destructive fault exercises require additional operation specific authorization and existing source, safety, and retention conditions. Production release requires Gate 1–8 evidence bound to the production candidate and a distinct Gate 9 decision; a test deployment record, Gate 8, or a governance publication is never Gate 9.

No live test, host access, resource purchase, service creation, migration or deployment is authorized by this candidate. Product V7 and its exact Git history remain authoritative until Product V8 is separately reviewed and published.
