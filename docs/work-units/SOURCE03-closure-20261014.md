# SOURCE-03 — 可选参考不可用与条件 FX 闭合候选

Authority: `fde3e0d07078934c3a698eaa40ad316579f2a1ed`; Product/Frontend V2, Architecture V7, Plan V4. Standing user instruction of 2026-10-14 explicitly authorizes the optional-unavailability path and immediate WU-015 implementation after independent review. This is an implementation interpretation, not a frozen baseline change.

Candidate status: `CLOSURE_CANDIDATE / OPTIONAL_UNAVAILABLE / CONDITIONAL_FX_FAIL_CLOSED`. No live reference source is admitted. No assertion that the complete user portfolio is CNY is made.

| Required / optional criterion | Evidence / unresolved item | Behavior / why it blocks or does not block |
| --- | --- | --- |
| REQUIRED: correct S&P500/Nasdaq100 identity and return variant if a value is used | No admitted series; architecture MD-02 and WU-015 distinguish price/total-return and forbid Nasdaq Composite/ETF substitutions | Keep explicit `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`; no value or date fabricated. An unavailable T2 does not block NAV valuation or this allowed closure path |
| OPTIONAL: standalone gold reference | GOLD-004 decision and user instruction value the held gold fund by official NAV | No standalone collector required; explicit optional-unavailable status |
| OPTIONAL: low-volatility dividend benchmark series | Dated actual fund identity/benchmark evidence exists, but no admitted series | Retain unavailable reference state, do not invent an index or replace held-fund NAV |
| REQUIRED: FX applicability comes from actual valuation exposure | Six exact fund share identities are CNY; the complete holdings inventory is not supplied/verified; SOURCE-02 USD candidates are discovery evidence only | Caller must provide an explicit actual-currency inventory. Unknown inventory returns applicability UNKNOWN; empty/CNY-only verified inventory is NOT_APPLICABLE; any real non-CNY currency requires an exact admitted FX pair. No active collector merely because a USD candidate exists |
| CONDITIONAL REQUIRED: reliable FX unit/date/reference/evidence | No live FX source admitted | Real non-CNY exposure without accepted dated FX returns NOT_EVALUATED and prevents affected totals; no rate=1. This remains a live conditional-source blocker when exposure exists, not a reason to research or activate FX now |
| REQUIRED: source/time/unit/security | No source registered or requests scheduled | Existing WU-012 transport remains unchanged. No external account, paid access, hidden API or unreviewed source used |
| REQUIRED: retention protection | WU-012 typed Index/FX/Gold observations, semantic keys, active scopes, history windows and pin APIs already exist | WU-015 must consume these APIs for exact source/variant/pair keys, dated fallback, FX floor and required boundary samples; no duplicate schema or cleanup permission |
| REQUIRED: fixture versus live evidence distinction | This closure admits degradation behavior only | Fixture tests never constitute admission of a live index/FX feed. Future feed admission remains a separate SOURCE-03 evidence review |

Exact publication condition: fresh independent Reviewer, zero material findings, then publish the closure status. WU-015 completion still requires its actual implementation, focused tests, fresh full backend regression and independent implementation review. Gate3/Release/Deployment/Gate8/Gate9 are unclaimed; scheduler and destructive cleanup remain disabled.

Closure publication: fresh independent review of exact `e3c2a7f40faf315aa4d2733ba791f9fe07482ee3` returned PASS / 0 material findings. Receipt `D:/Asset Manage/continuation-evidence/independent-source03-e3c2a7f-review-20261014.json`, SHA256 `87277415e37ad845c91037f0c315c1e8cc0c4967cd4b5a79ff5f7a820d5389fa`. Status is now `CLOSED_AS_ALLOWED / OPTIONAL_UNAVAILABLE / CONDITIONAL_FX_FAIL_CLOSED`; live feed admission and conditional live FX validation remain unclaimed. WU-015 may proceed under standing authorization.
