# WU025 — Risk & Goal Read APIs implementation candidate

BASE_MAIN=`0ab923e599b8de116fe15c50b30898d573d1711d`.
Branch: `wu025-risk-goal-read-apis-20261024`.
Admission: `CANDIDATE_NOT_INTEGRATED`. Project progress remains **27/44**.
WU026/WU027 remain `ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER`.

`GET /api/v1/risk/` publishes WU021's persisted assessment, coverage, known/unknown findings and data issues. Resolved events are a separate owner-scoped, stably paginated history. Overall risk is never reaggregated by the API; INFO and Data Status stay independent.

`GET /api/v1/goals/` binds to the current published valuation run's exact strategy. Explicit historical strategy queries select that owner's latest published matching run by valuation_at/created_at/id. Without such a run the original definition remains available and valuation-dependent fields are explicitly NOT_EVALUATED. Existing persisted goal metrics use the shared MetricDTO; a read-only adapter restores exact domain inputs for RC06's existing assess_goal path/status calculation. No financial formulas are duplicated.

The common auth/query/error/transaction boundary is shared; WU024's CurrentAssetReadContext and mandatory same-run behavior are unchanged. Both new resources require owner GET access and no-store. GETs create no business writes. Goal modifications remain StrategyVersion writes.

Validation: 67 targeted cases; 510 unique dependency-cone cases (509 native passes plus the one existing Linux physical-storage case passing in a private Linux mount/network namespace); 145 existing auth/security cases pass. The native platform rejection and two test-harness preflight failures are retained separately. No full backend run. Django/import/URL checks pass, migration diff is NONE, and domain/publication/strategy/schema/frozen baseline trees are unchanged.

The independent review verdict, exact candidate tree binding, complete owner return, RC02 seven-scenario matrix, goal eleven-scenario matrix, sanitized HTTP examples and raw/effective JUnit evidence are held in `D:/Asset Manage/wu025-risk-goal-read-api-20261024/`. Only a zero-material-findings review admits the pushed implementation candidate; integration remains an Owner decision.

No schema/migration, scheduler, real source request, downstream implementation, main merge or main push. Full backend remains deferred to the WU027 exact API-cluster candidate.
