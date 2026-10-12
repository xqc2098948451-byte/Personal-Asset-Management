Status: IMPLEMENTATION_PLAN_V2_FROZEN

Governance mode: MANUAL_GIT_GOVERNANCE
Framework integration: SUSPENDED_DUE_TO_BOOTSTRAP_DEADLOCK
Framework evidence: ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE

Product baseline: PRODUCT_BASELINE_V1 / FROZEN
Business baseline: FROZEN
Frontend baseline: FRONTEND_BASELINE_V1 / FROZEN
Product boundaries: FROZEN
Requirements traceability: FROZEN
Architecture baseline: ARCHITECTURE_BASELINE_V2 / FROZEN
Implementation plan: IMPLEMENTATION_PLAN_V2 / FROZEN / PUBLISHED
IPCR-001: ACCEPTED / INCORPORATED
Implementation Plan publication verification: VERIFIED / INTEGRATED TO MAIN

Implementation progress:
WU-001 through WU-012 INTEGRATED / COMPLETED
WU-019 INTEGRATED / COMPLETED
WU-028 INTEGRATED / COMPLETED
WU-029 INTEGRATED / COMPLETED

WU-010 integration evidence:
Original integration evidence (retained historical record):
Integrated main HEAD: 7906e9b38cff5313dd16f478d51fe975bada4d7d
Final validation: 242 PASSED
Adapter: WU010-1.0.0 / QuantLib 1.43
QuantLib Linux x86_64 binary SHA-256: a2a50e566b2cd6706085c4bb7da15f73419da1f4dd2d9359c51bd91d95aca889
Review corrections remain ordinary immutable commits; no amend/rebase/force push was used.

WU-010 supplemental correction:
Reviewed correction: 0a19b1ed64c69bfe9884424e2f323b5105fab905
Integration merge: 9bc1819bee58bbe5737455dbb11114da9d384f53
Adapter: WU010-1.0.1 / QuantLib 1.43
Final full backend: 1145 PASSED / Python 3.13.16 / Windows AMD64
Independent review: PASS; integration single-bond regression: 24 PASSED.
Evidence: docs/work-units/WU-010-review-corrections.md
Missing ACT/ACT nominal reference periods remain unavailable; no stub convention is guessed.

WU-028 integration evidence:
Reviewed candidate: 6d7923a4c23f29e6e6b7797a41b25648d2d8ef50
Integration merge: 3ed9f0fb6b1ebdd860901736ba0375ba5c14e769
Independent review: PASS; 13 unit tests / production build / 4 browser tests PASS.
Integration production build / 4 browser tests PASS, including isolated real session/CSRF.
Evidence: docs/work-units/WU-028-implementation.md
Nine business routes are explicit placeholders; complete business pages remain pending.

Execution authorization mode:
STANDING USER AUTHORIZATION TO PROCEED ACCORDING TO THE FROZEN PLAN
Effective per current WU only after its predecessor review/integration conditions are satisfied.
Stop conditions: prominent boundary/governance issue, or the same error class recurring 3 or more times.
This standing authorization does not waive WU scope, tests, review, integration discipline, user decisions, or deployment Gates.

Current work under standing authorization:
WU-030 has a sealed implementation candidate under independent final review.
WU-013 / WU-014 have started isolated source preflight; real-source work is stopped at the local non-public DNS boundary.
WU-015 / WU-017 / WU-018 meet their frozen predecessor conditions but remain not started while affected source access is pending.

WU-011:
INTEGRATED / COMPLETED
Reviewed candidate and supplement: 3080d338d5379e939de0a0281462b977acff15f0 / 5b202bc9fda4d4e3ba6aba40acfed0dc2585b648.
Independent quote-fact, yield-basis and market-median cohort review: PASS; 35 focused tests PASS.
Sealed WU-011 full backend: 1180 PASSED; final combined backend: 1294 PASSED.
Integration merge: 0e20c1a6e8a336e7ddd1d3e3132489b5e5133531.
Evidence: docs/work-units/WU-011-implementation.md and docs/work-units/WU-011-012-019-integration.md.

WU-012:
INTEGRATED / COMPLETED
Reviewed final supplement: 3e4b0fb23be526bb3142def0390a408b7a6d53c8.
The isolated integrity review triggered the user's section 6.4 stop. Original candidate ae31aca was not integrated and no real business data was touched.
The user explicitly authorized five minimal fixes and isolated revalidation: canonical payload, exact UUID pin matching, invalid window refusal, related raw body integrity protection, and protection coverage default incomplete.
Independent review: PASS; 73 market tests plus strict schema increment PASS. Existing-state migration preserves records/body/pins and triggers while restoring fail-closed coverage.
Original fb53de3 full remains 1209 PASSED / 1 FAILED evidence: the WU-002 legacy fixture had not excluded the later market app. The reviewed fixture-only supplement preserves all upgrade assertions and changes no production code.
Final sealed combined backend: 1294 PASSED, including the corrected legacy upgrade and all market tests; independent final source/log binding PASS.
Integration merge: 0e20c1a6e8a336e7ddd1d3e3132489b5e5133531.
Production cleanup remains disabled; SOURCE-00 remains FIXTURE_ONLY / NOT_BUSINESS_SOURCE / NOT_VALIDATED.

WU-019:
INTEGRATED / COMPLETED
Original candidates and failed/stopped validation evidence are preserved.
Version-invalid pending checkpoint handling had two failed correction reviews; the third correction 1881f0e1edf7521f61a820407eff561f4d71b995 passed independent boundary review and sealed full backend (1178 PASSED). No third failed correction occurred.
Final reviewed legacy-fixture/audit supplement: 57b593bc7069266486f8da1b9edbe6ea619900ec; production code unchanged.
Final sealed combined backend: 1294 PASSED. Integration merge: 0e20c1a6e8a336e7ddd1d3e3132489b5e5133531.
Scheduler primitives do not register business collection or production retention jobs.

WU-029:
INTEGRATED / COMPLETED
Reviewed final supplement: dc5a3d1444263ea2c8907c52117d5e5bbd54ccff; original dcd3736 and first supplement f884d14 remain preserved review history.
Independent final review PASS: scalar/date bounds, complete preview summary, full captured-request semantics, expiry and uncertain same-key save recovery are closed; legal list normalization remains accepted.
Author 66 unit tests / build / 7 browser tests PASS; main integration 66 unit tests / build / 7 browser tests PASS, including real isolated SQLite lost-response recovery.
Integration merge: b55778009e4b52be0cbae9e6f8c4b919df79e354. Backend tracked tree remains identical to the sealed 1294-test combination.
Reviewed minimal idempotency-key client option and fixed loopback API proxy are handed off to WU-030.
Evidence: docs/work-units/WU029/implementation.md and docs/work-units/WU029/review-repair.md.

WU-030:
SEALED CANDIDATE / INDEPENDENT FINAL REVIEW PENDING / NOT INTEGRATED
Candidate: b2114823c51b59e0592253c9a80f7799345b747a; original 9d4eb61 and ordinary shared-interface merge a7810a2 are preserved.
Author evidence: 126 unit tests / build / source-only fixture types / real six-wire admission PASS; standard 15 browser tests (original app 7 plus manual 8) PASS, with two subsequent screenshot-only cases revalidated.
Business-date, required high-impact and expired-unknown-intent pre-review repairs have targeted RED/GREEN evidence. Independent final review and main integration remain pending; no complete business page or acceptance Gate is claimed.

WU-013 / WU-014:
ISOLATED PREFLIGHT STARTED / SOURCE NOT_VALIDATED / AFFECTED REAL-SOURCE WORK STOPPED
Local DNS resolves the assessed official hosts to non-global 198.18.x.x addresses; the existing PublicHTTP guard rejected WU-014's four requests before HTTP/body access.
The user supplied six actual fund codes/classes, then requested and received the official host list. Network restoration has not been reported. No holdings, quantities, balances, financial credentials, raw bodies, observations or collector implementation commits were created.
Evidence: docs/work-units/SOURCE-network-assessment.md. Source metadata preparation and runtime installation do not constitute a source checkpoint PASS.

WU-015 / WU-017 / WU-018:
ELIGIBLE UNDER STANDING AUTHORIZATION / NOT STARTED / AFFECTED SOURCE ACCESS PENDING

Other WU-013 through WU-044, except those explicitly listed above:
PLANNED / BLOCKED BY PREDECESSORS / NOT STARTED

UDR-004:
APPROVED / RESOLVED (2026-10-12)
Decision record: docs/decisions/UDR-004-public-market-retention.md
Ordinary observations: 730 calendar days; raw body: 180 calendar days; unreferenced superseded universe: 365 calendar days from superseded_at.
Historical exact normalized replay inputs are pinned long-term as specified in the decision; raw body is pinned only when required for that artifact's provenance/replay semantics.
Cleanup cadence: WEEKLY / CONFIGURABLE. Protection overrides age; unknown ownership/generation/reference/integrity/migration state means DO NOT DELETE / FAIL CLOSED.
This resolves configuration defaults; the retention foundation is integrated, while production execution and full acceptance remain pending.

Retention/GC implementation:
FOUNDATION INTEGRATED / PRODUCTION CLEANUP DISABLED

Market collectors:
NOT IMPLEMENTED

Release/source/deployment Gates:
NOT RUN

Server deployment:
NOT AUTHORIZED

Next action:
Complete WU-030 independent review and integration. Resume affected source work only after network restoration and fresh wholly-public DNS verification, then satisfy each frozen source checkpoint; fixture or web metadata preparation is not live-source acceptance.
Do not interpret standing execution authorization as Gate8 USER_ACCEPTANCE_PASS or Gate9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION.
