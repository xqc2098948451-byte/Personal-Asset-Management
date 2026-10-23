# WU021 valuation / risk publication candidate

Base main: `737ad6f362a08520b3258cf8f2462d8e41f30b64`.
Branch: `wu021-valuation-risk-lifecycle-20261023`.
Final reviewed/tested implementation: `69b70c81abad0dd7686f14b93ca8bc7c25a412e9`.
Backend tree: `59bcd3ee7fe44e650e19dabde2f799c322cead1d`.
Tests tree: `59275177edb0fd94ec6fd4b66c11b76b5ca2059f`.
Production `backend/pam` tree: `128e0d908a9c7a2d5a6af2cf21270f0de55ad883`;
unchanged from the fully reviewed fac45c6 runtime.

Status: **IMPLEMENTATION_COMPLETE_CANDIDATE / CANDIDATE_NOT_INTEGRATED**.
This record does not integrate WU021 or make WU022/WU024/WU025 eligible.
Project progress remains **23/44**. Only integration can raise it to 24/44.

## Publication and consistency

The calculation Django app persists InputCapture, ValuationRun, CalculatedMetric,
RiskAssessment, Finding, ResolvedRiskEvent and an independently mutable owner
current pointer. History uses PROTECT relationships, ORM immutability and SQLite
UPDATE/DELETE/REPLACE guards. Only forward migrations were added:

- `0001_initial`
- `0002_history_guards` (irreversible guards)
- `0003_finding_calculation_current_rule_scope` (Django-generated partial index)

Capture reads the explicit StrategyVersion, accepted account revisions and
confirmations, exact selected market identities, core generation and market
generation in one short writer boundary. The same boundary records current
calculation pins and declared history windows with boundary/predecessor pins.
The manifest preserves true logical model/source/semantic key/date/hash identity;
non-Observation immutable quote/convention inputs are never fabricated as
Observation rows.

WU008 calculations and WU009 evaluations run outside the writer transaction.
Before persistence, publication reconstructs the complete typed expected result
from the durable capture outside the transaction. This binds metric output and
metadata, rule inventory/configuration/policy, aggregation and rebalance content
to the captured facts. Hash membership alone cannot establish result identity.

The final short transaction checks core and independent market generation, exact
account snapshots, JobRun fence/config/version bindings when present, and then
atomically appends run, metrics, assessment, findings, resolution events and the
current pointer. A failed write retains the previous pointer. Identical logical
publication and JobBatch retries preserve run/assessment/resolution identity.

## Retention and history

`WU021_VALUATION_CURRENT` resolves current/in-flight captures as active,
superseded/explicitly discarded captures as inactive, and unknown/error as
fail-closed through the existing registry. No TTL, PID or process lifetime is
used. Pin/window primitives now support the existing capture transaction as well
as their original standalone root operation; deletion semantics are unchanged.

Durable publication contains canonical input and compact manifests with run,
strategy, component/rule versions, leaf identities/digests, date vector, summary
and root hashes. It has no required FK to ordinary market observations. A
superseded run's temporary groups are released only after the replacement commit
through existing `release_pin_group`; release failure safely over-retains. Other
owners' protection remains independent. Aggressive GC after legitimate release
preserves compact history and leaves no dangling required FK.

Ordinary history does not promise exact replay. An explicit request creates
`WU021_EXACT_REPLAY` / EXPLICIT_HISTORICAL_EVIDENCE protection after checking the
original exact inputs still exist. It cannot recreate evidence already removed.

## Risk, rebalance and jobs

Each assessment appends findings with stable rule/version/module/scope identity;
the current rule/scope index forbids duplicate current versions. Resolution is a
new idempotent event with MARKET_RECOVERED, ACCOUNT_UPDATED or
STRATEGY_SUPERSEDED reason. Current views only read the pointer's assessment and
CURRENT findings. Known RED and missing/unknown data coverage remain independent.

Pending allocation remains cash exposure; intended asset is explanatory.
Purchase constraints produce separate execution findings without changing targets
or waiving allocation deviation. Rebalance is explanation only: new cash, then
coupon/maturity flows, then existing assets. It creates no orders, trades or
replacement fund choices.

WU017 quote-only price/valuation consumes the existing accepted quote contract.
The pre-existing WU010 dirty-price arithmetic is shared through a small primitive;
missing complete WU018 conventions leave YTM/duration/DV01 NOT_EVALUATED, with no
guessed conventions or current-yield substitution.

`CurrentAssessmentView` is an internal future-consumer service, with no complete
REST endpoints. `valuation-risk-refresh` uses WU019 JobRun/fencing/version bindings
and checkpoints; registration is disabled and preserves the existing eight WU020
jobs. Trigger capability covers market generation, strategy generation, freshness
and account confirmation changes. No scheduler or production auto refresh runs.

## Verification record

Evidence root: `D:/Asset Manage/wu021-contract-gate-20261023`.

- Broad targeted at c2c461c: 907 collected, 906 passed, one risk purity-scope
  failure, exit 1. It treated the new authorized lifecycle persistence module as
  pure calculation infrastructure. Its original JUnit and failure remain.
- Corrected affected at e43e031: 47 passed, exit 0.
- Independent e43 review: FAIL / 3 P1 findings, preserved in
  `independent-review-e43.txt`: forged dependency/output values, replaced captured
  rule configuration, and missing independent market generation CAS.
- Four new regressions failed before their fixes and passed afterward. A fifth
  proves market generation enters logical context/publication identity.
- fac45c6 Linux affected: 52 passed, 0 failed/errors/skips, exit 0. The first launch
  was stopped before pytest by a disk preflight; its HARNESS_ERROR evidence was
  retained. Only this task's completed/reproducible checkouts and copied bundles
  were cleaned, with receipts; no threshold was relaxed.
- Targeted reconciliation: 913 unique final passing outcomes, retaining all
  original artifacts/exits and binding the final affected code/test changes.
  SHA256: `16b0430bed7b3f7054df69d8884a781717afe87d4b0b334f2a3d2ab2b4467851`.
- Fresh independent fac45c6 review: PASS / 0 material findings; five independent
  regressions and one additional scratch probe passed. Report SHA256:
  `c679d45cf5fd0609f4124ac2e77bf6ca203957d44ae6b655f66592340db009de`.
- First fresh complete backend at fac45c6: 2810 collected, 2805 passed, 2 failed,
  0 errors, 3 Windows PowerShell entrypoint skips, exit 1 (6266.125 seconds).
  Both failures were legacy test adapters: the exact table allowlist omitted the
  new calculation tables, and the WU002-only installed-app fixture did not exclude
  calculation when excluding core. Original evidence: `full-initial-failed`.
- Both failures reproduced locally before their minimal fixture-only changes;
  both then passed. The table assertion remains exact and all upgrade-preservation
  assertions remain intact. No production code or migration changed in this fix.
- Independent exact 69b70c8 fixture-fix review: PASS / 0 material findings,
  including two independently passing regressions and 28 evidence-file hashes.
  Report SHA256:
  `3e6b5b9c412bdad157f4b0f497f9587f4ad8b3465289754064887968d71f4265`.
- Final targeted reconciliation: **915 unique passed / 0 failed / 0 errors /
  0 skips**; Linux fixture-only affected 2/2 passed. Original fac45c6 reconciliation
  remains in `targeted-reconciled-fac45c6.json`; current reconciliation SHA256:
  `f8dea9f876e67dba54126e6bb86382db48c43853ab28fbb52dbe66d2893e6e29`.
- Final fresh complete backend at exact 69b70c8: **2810 collected / 2807 passed /
  0 failed / 0 errors / 3 skipped / exit 0**. The three skips remain only the
  default/absolute/relative Windows PowerShell entrypoint cases.
  Evidence: `full-final-pass`; summary SHA256:
  `40c1b3cbca83316ef163be7340154da5b4b33dd444b76fa21a9a598da3f68af9`;
  JUnit SHA256:
  `fb7a7a2a9f0f2a57f9fb3bdae220a10484a8047fe5f3288dbbe6ca4c800f02ca`.
- Material cadence deviation: **ONE_EXTRA_FULL_BACKEND_RUN_AFTER_TWO_LEGACY_FIXTURE_FAILURES**.
  Two complete runs were performed, with a fixture-only correction and independent
  review between them. The first failed full is preserved and never relabelled.

All final full evidence-file SHA256 values, exact source bindings, 2810 JUnit
outcomes, expected skip identities and isolation flags were independently checked
by `seal_verification.py`; its output is `verification-seal.json` in the evidence
root. No implementation/migration scope deviation occurred.

The exact reviewed/tested 69b70c8 candidate was ordinarily pushed. This final
documentation-only seal must retain exact backend/tests trees; its ordinary push,
fresh remote equality, unchanged main and clean-worktree receipt are recorded in
external `owner-return.json`, avoiding a self-referential commit SHA. Main is
neither merged nor pushed. Next action is Owner's WU021 integration decision.

The Linux harness uses an exact source bundle, detached isolated checkout,
synthetic SQLite/body fixtures and a loopback-only network namespace with no
external routes. No real source request, production DB, scheduler, cleanup daemon,
market deletion bypass or downstream implementation was authorized or performed.
