# WU-009 implementation evidence

Authorization: WU-009 ONLY, MANUAL_GIT_GOVERNANCE. WU-010–WU-044 NOT AUTHORIZED.

Starting main: `6d761e24041dac9316d5ffb209155480b1e17e06`.

Branch: `wu-009-pure-risk-rules`.
Worktree: `D:\Asset Manage\Personal-Asset-Management-wu-009`.
Final verification date: 2026-10-12 (Asia/Shanghai).

Preflight: local main = origin/main = live GitHub main; main clean; WU-001–008 integrated.
Frozen manifests: Product 5/5, Architecture 23/23, Implementation Plan 8/8.
Framework remains suspended; `.gpt-codex/**` is archived evidence and is unchanged.

Implementation plan, derived from the authorized request and frozen RC-02/RC-05/TEST-02:

- [x] Write failing Decimal interval and RC-02 aggregation tests.
- [x] Implement immutable typed rules, dependency reliability, provenance and explicit configuration.
- [x] Implement bounded coverage and ordered aggregation with independent DataEvaluation and INFO.
- [x] Verify typed execution/liquidity inputs, YTM disabled isolation, pending cash and goal separation.
- [x] Verify architecture purity, full backend regression and Django/dependency checks.
- [x] Review diff, recheck frozen files and prepare the normal feature-only commit/push.

Actual commit/push bindings and clean post-publication statuses are verified in the final
external handoff after this evidence file is committed; they cannot be self-recorded here.

Design decisions (corrected after review): Data Status classifications are explicit
inputs, aggregated by frozen MD-04 priority CONFLICT > MISSING > STALE > FRESH.
QDII levels are explicit policy input (no invented severity mapping).
Empty/all-not-applicable scopes return NOT_EVALUATED with no known level because no frozen
scope-specific vacuous GREEN contract exists. Known GREEN remains possible alongside noncritical unknown.
No new dependency, persistence, API, frontend or future WU work is planned.

## Exact file inventory

Original candidate inventory: all 14 changes were new files. Existing WU-001–008
source/tests remain unchanged. The separate review correction inventory is below.

```text
backend/pam/risk/__init__.py
backend/pam/risk/rules.py
backend/pam/risk/aggregate.py
backend/pam/risk/coverage.py
backend/pam/risk/README.md
backend/tests/risk/__init__.py
backend/tests/risk/helpers.py
backend/tests/risk/pytest.ini
backend/tests/risk/test_risk_boundaries.py
backend/tests/risk/test_risk_aggregation.py
backend/tests/risk/test_domain_inputs.py
backend/tests/risk/test_input_validation.py
backend/tests/risk/test_purity.py
docs/work-units/WU-009-implementation.md
```

## Typed contract and rule behavior

1. `RiskLevel` is exactly GREEN/YELLOW/RED. `InvestmentRiskStatus` adds
   NOT_EVALUATED, which is never placed in the known severity map. `InfoItem` is separate.
2. `DataStatus` is exactly FRESH/STALE/MISSING/CONFLICT. Overall `DataEvaluation`
   must be supplied explicitly; frozen MD-04 supplies its independent data ranking.
   Base, caller issues, current dependencies and generated issues all contribute. Issues retain
   affected dependency IDs, consuming `RuleKey`s, actual dates/provenance, reasons and
   `reliable_for_rule` where supplied. Confirmation freshness is upstream input.
3. `RuleKey` binds rule ID/version/module/scope; `RuleDefinition` adds critical,
   required dependency IDs, unit, applicability and reason. Versioned strategy reference
   is explicit. Goal paths are not a risk domain. Display reasons are not identities.
4. `IntervalRule` consumes `IntervalTarget` and `DependencyInput(CalculatedMetric)`.
   Targets/tolerances are typed caller input, with no product seed/default values in code.
   Numeric validation, deterministic 50-digit arithmetic, canonical dates/references and
   hashing reuse WU-008. Non-finite/float/unbounded numbers and unit mismatches are rejected.
5. Missing target or any tolerance returns NOT_EVALUATED with the configuration
   dependency ID. Required missing/unreliable metrics preserve their IDs and reasons.
   Null remains null; optional missing dependencies never become critical by inference.
6. Explicit DISABLED/NO_EXPOSURE returns `applicable=False`, `status=None`, reason;
   it is not unknown. `YTMMode.DISABLED` only excludes BOND_YTM. Other domains still evaluate.
   Applicable BOND_YTM with mode=None is NOT_EVALUATED with YTM_MODE_MISSING and
   its configuration dependency ID. Declared median references/samples must be reliable;
   no MARKET_MEDIAN to FIXED_RANGE fallback exists.
7. `RuleEvaluation` retains its source rule, dependencies and YTM mode. Public result
   construction re-derives and checks every derived field against those explicit inputs,
   rejecting null-as-GREEN, altered known levels, unreliable-as-known, disabled-as-known,
   fabricated manifests and fabricated dates.
8. `evaluate_execution` consumes `ExecutionInput` and an explicit `ExecutionPolicy`.
   NORMAL/CONSTRAINED/SUSPENDED levels come from that policy. Missing policy/mapping/input
   is unknown. The execution state remains factual even if the caller configures GREEN.
   No strategy or DCA mutation occurs; allocation remains an independent result.
9. Liquidity uses typed metrics, target/tolerance and explicit required quote/coverage
   dependency IDs. Missing quote/threshold/coverage is NOT_EVALUATED, never an implicit RED.
10. Duration/YTM/DV01 are not calculated here. Partial bond metrics remain unknown and
    are not normalized into a fictitious complete metric. No subsequent collector work exists.

## Exact interval boundary evidence

Synthetic fixture only: L=Decimal("0.2"), U=Decimal("0.4"),
tL=Decimal("0.05"), tU=Decimal("0.1"). These are test values, not defaults.

| Boundary | Just below | Exact boundary | Just above |
| --- | --- | --- | --- |
| L = 0.2 | 0.199999 YELLOW | 0.2 GREEN | 0.200001 GREEN |
| U = 0.4 | 0.399999 GREEN | 0.4 GREEN | 0.400001 YELLOW |
| L-tL = 0.15 | 0.149999 RED | 0.15 YELLOW | 0.150001 YELLOW |
| U+tU = 0.5 | 0.499999 YELLOW | 0.5 YELLOW | 0.500001 RED |

Zero tolerance: below L and above U are immediately RED; L and U remain GREEN.
Equal L/U and a Decimal scale span from -1e24 to 1e24 with 1e-24 tolerance are tested.
Ambient precision/rounding/exponent changes do not alter evaluations.

## RC-02 aggregation matrix

`aggregate_risk` filters only CURRENT, then decides in exact sequence:
reliable RED -> critical unknown -> reliable YELLOW -> evaluated GREEN.
With no known evaluation it returns NOT_EVALUATED / NO_KNOWN_EVALUATION.
All result collections are built independently of the overall decision.

| Case | Inputs | Investment risk | Worst known | Coverage | Required retained evidence |
| --- | --- | --- | --- | --- | --- |
| A | RED + critical unknown | RED | RED | Incomplete | RED finding + unknown rule |
| B | YELLOW + critical unknown | NOT_EVALUATED | YELLOW | Incomplete | YELLOW finding + unknown rule |
| C | YELLOW + known GREEN | YELLOW | YELLOW | Complete | Both known evaluations |
| D | All GREEN/evaluable | GREEN | GREEN | Complete | All known evaluations |
| E | Only critical unknown | NOT_EVALUATED | null | Incomplete | No fabricated GREEN |
| F | RED + YELLOW | RED | RED | Complete | Both known findings |
| G | GREEN + reliable STALE | GREEN | GREEN | Complete | Data Status STALE + true dates/reliability |

Each matrix test checks result, worst known, counts, unknown dependency IDs and evidence.
Additional cases cover two RED, no averaging, noncritical unknown, missing optional data,
explicit non-applicability, disabled rules, empty/all-unknown collections, and exclusion of
RESOLVED/HISTORICAL/INACTIVE RED alongside CURRENT GREEN.

`EvaluationCoverage` carries current/applicable/evaluable/unknown/critical-unknown/
not-applicable `RuleKey` tuples and corresponding counts. `complete` is nonempty current
coverage without unknowns; an overall RED never changes this condition.
`unknown_rules` retains RuleEvaluation identity, critical flag, module/scope/unit,
missing/unreliable dependency IDs, reason, dates and references.
`known_findings` uses the same immutable structure but only known current applicable
evaluations; `level` is a RiskLevel, and current/target/reason/data_date/evidence are retained.
Results sort by known severity then stable key; unknown/not-applicable keys and INFO are
separately canonical. `worst_known_risk` is null with no known result and does not replace overall.

## Separation and purity evidence

- GREEN+FRESH, GREEN+reliable STALE, RED+FRESH, RED+MISSING+critical unknown,
  YELLOW+noncritical MISSING all have direct unit assertions.
- STALE input still reliable can be GREEN; explicitly unreliable STALE becomes unknown.
  Data statuses never choose known investment severity. FRESH+unreliable retains
  INPUT_UNRELIABLE as the data issue reason.
- Monthly confirmation overdue is a caller-supplied STALE issue and does not force RED.
- Actual WU-008 allocation is consumed: changing pending intended_asset changes no actual
  exposure weights; the actual cash metric still triggers its configured deviation.
- Actual WU-008 Goal BEHIND is an InfoItem and leaves otherwise known GREEN unchanged.
  No goal domain or increased-risk suggestion exists.
- Two architecture tests enforce allowed imports and run a complete domain flow in a fresh
  Python interpreter with no site packages while DB/network/explicit filesystem reads/
  environment/clock APIs raise on access. Python's source loader still loads modules;
  standard-library initialization occurs before the runtime guards, as in WU-008.
- No third-party imports, current/latest lookups, financial action capability, active
  notification capability, models, persistence, routes, frontend or new dependency.

Determinism: rule/dependency/result/issues/INFO permutations are tested, and relevant
changes in version/configuration/reliability change hashes. Each rule manifest references
metric input/context hashes instead of copying the large WU-008 manifest tree. Its version,
strategy reference, typed rule/configuration, source evidence and actual dependencies are
bound into canonical JSON. Aggregate manifest additionally binds actual evaluated status,
current value, applicability and unavailable dependency IDs. Both use SHA-256.

Technical resource bounds: 1,024 rule/results; 64 dependencies/rule; 1,024 dates per
evidence vector; 4,096 provenance refs/issues/INFO items; WU-008 canonical tree bounds.
Invalid typed identity, duplicate current scope/version, contradictory strategy contexts,
invalid numerics, references and oversized vectors are rejected.

## Original candidate verification record

Final runtime: worktree-local
`D:\Asset Manage\Personal-Asset-Management-wu-009\backend\.venv-current\Scripts\python.exe`.
The virtual environment was created with `venv --without-pip`, then an ignored local `.pth`
references WU-008's existing locked site-packages. No third-party installation, upgrade,
new dependency or lock change occurred. Commands run from WU-009 backend with its own source.

Standalone risk command:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q -c tests/risk/pytest.ini --confcutdir=tests/risk -p no:django tests/risk --tb=short --durations=3
```

Pre-final result with reused WU-008 executable: **106 passed in 0.83s, exit 0**;
no skips, xfails or warnings. A final run with the local executable follows below.
Final local-runtime result: **106 passed in 0.80s, exit 0**, no skips, xfails or warnings.
Initial tests failed for absent functionality. Review regressions were each observed
failing before their fixes: result inconsistency, missing caller reasons, constrained
state explanation and FRESH-but-unreliable explanation.

Independent read-only review found two Important issues and two explanation issues;
all were addressed with the regression cases above. That initial review does not declare
final GPT approval or a completed risk system. Final independent GPT review remains next.

Management checks use `PAM_DB_PATH=:memory:`; no persistent account database is used:

```powershell
python manage.py makemigrations --check --dry-run
python manage.py check
python -m pip check
```

All exit 0: `No changes detected`; `System check identified no issues (0 silenced).`;
`No broken requirements found.`

The initial inherited baseline run using the external WU-008 executable was
**969 passed, 2 failed in 1149.97s, exit 1**. Both failures were existing
`test_backend_entrypoint_reaches_waitress_with_each_path_kind[default/relative]`:
the default executable was absent from WU-009 and the external executable could not
be made relative to WU-009. The local virtual environment fixed the runtime paths;
all three entrypoint cases then passed in 4.58s. No product/test/launcher code was changed.

Final full backend regression command:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q --durations=10
```

Final full backend regression: **1077 passed in 1052.49s (0:17:32), exit 0**;
no failures, skips, xfails or warnings. This includes all 971 inherited cases
(750 WU-001–007 cases plus 221 WU-008 calculation cases) and 106 risk cases.
Before the final run, all 127 Python source/test files were SHA-256 snapshotted;
the final post-run comparison matched **127/127**, including the full file set.

Post-regression makemigrations/check/pip check again returned the exact success outputs
above, all exit 0. The isolated in-memory check created no migration or persistent data.

Final-runtime management checks also returned exit 0 with the exact outputs above.
Frozen manifests were rechecked after implementation: Product 5/5, Architecture 23/23,
Implementation Plan 8/8. Product/architecture/implementation bodies and manifests,
`.gpt-codex/**`, investment-framework, frontend, dependency locks, all existing calculation/
core/accounts/strategy/authentication/config source and local launcher files are unchanged.
Changes are restricted to the exact 14 new files listed above.

No unresolved implementation blocker or known deferred review issue remains.
The only execution deviation was worktree-local runtime setup after the inherited path
tests rejected the reused external executable. Existing product/source/test/launcher files
were unchanged. Scope-specific all-not-applicable GREEN and implicit QDII severity
mapping remain deliberately undefined rather than invented; callers use the explicit
contracts described above. No WU-010 work was started.

Conclusion: `WU-009_IMPLEMENTATION_READY_FOR_REVIEW`.

## Handoff constraints

The containing candidate commit cannot self-reference its own SHA. The final return
will bind the actual candidate SHA/parent/remote SHA and clean statuses after a normal
feature-only push. No main merge, force push, history rewrite, authority update or
WU-010 work is authorized. Worktree is retained for GPT review.

next_action: Return WU-009 candidate to GPT for independent review. Do not merge main.
Do not begin WU-010.

## WU-009 review correction

Authorization: one normal child correction commit on `wu-009-pure-risk-rules`, followed
by a normal push. Original published candidate remains
`c429b8cb6b5e0a9ef65a855b95c3de662398c584`; its parent and authoritative main remain
`6d761e24041dac9316d5ffb209155480b1e17e06`. No amend, rebase, force push or main merge.
The correction commit's SHA, parent and remote HEAD are bound in the external final
handoff after publication, since a commit cannot contain its own SHA.

The subsequent independent review identified two contract errors in that candidate:
the overall data status ignored frozen MD-04 aggregation, and an unconfigured YTM mode
implicitly evaluated an interval. The original no-data-ordering interpretation was
incorrect; this correction implements the existing frozen authority without changing it.

Exact correction files (five modifications and one new regression module):

```text
backend/pam/risk/README.md
backend/pam/risk/__init__.py
backend/pam/risk/aggregate.py
backend/pam/risk/rules.py
backend/tests/risk/test_review_correction.py
docs/work-units/WU-009-implementation.md
```

### Corrected contracts and direct evidence

`aggregate_data_status` is a pure reduction over a nonempty, bounded tuple of typed
DataStatus values. Its dedicated map is FRESH=0, STALE=1, MISSING=2, CONFLICT=3.
RiskLevel, InvestmentRiskStatus and untyped strings are rejected. It neither computes
freshness nor reads a clock. `DataEvaluation` combines its base and caller issue
statuses; `aggregate_risk` also combines all current rule dependency statuses, then
all generated issues. Noncurrent dependency evidence is excluded as before. Lower
priority issues retain IDs, consuming keys, dates, provenance, reasons and reliability.
The independent RC-02 known-risk severity map and decision sequence are unchanged.

| Explicit status inputs | Result |
| --- | --- |
| FRESH only | FRESH |
| FRESH + STALE | STALE |
| STALE + MISSING | MISSING |
| MISSING + CONFLICT | CONFLICT |
| FRESH + STALE + MISSING + CONFLICT | CONFLICT |
| base FRESH + current dependency STALE | STALE |
| base FRESH + caller issue MISSING | MISSING |
| base STALE + generated CONFLICT issue | CONFLICT |
| base MISSING + dependencies FRESH | MISSING |

All 24 status permutations give CONFLICT; all 36 combinations of rule/issue
permutations produce equal results, canonical manifests and SHA-256 hashes, retaining
all five issues in the fixture (including STALE and MISSING evidence under CONFLICT).
Reliable GREEN+STALE stays GREEN/STALE; known GREEN plus noncritical missing stays
GREEN/MISSING; reliable RED+CONFLICT stays RED/CONFLICT. Critical unreliable inputs
remain NOT_EVALUATED under RC-02 even when their DataStatus is FRESH.

Applicable BOND_YTM with `ytm_mode=None` now returns NOT_EVALUATED with
`YTM_MODE_MISSING` and the configuration dependency ID, preserving other unavailable
IDs and input reasons. Values that previously produced GREEN, YELLOW or RED all remain
unknown in this state. DISABLED returns applicable=false, status=null, YTM_DISABLED.
FIXED_RANGE and MARKET_MEDIAN with complete reliable explicit inputs retain normal
interval evaluation, including GREEN/YELLOW/RED boundary behavior. Missing, absent or
unreliable declared median reference/sample inputs give NOT_EVALUATED with their IDs;
the mode remains MARKET_MEDIAN and never falls back to FIXED_RANGE. Unconfigured or
disabled YTM mode leaves duration, liquidity, allocation and explicit execution policy
evaluation independent.

Evaluator and aggregator manifest versions advance to `wu-009.v2`, so hashes identify
the corrected semantics. Immutable result consistency checks and purity boundaries
remain in place. No dependency, persistent state, API or future-WU behavior is added.

### Correction verification

Before the implementation fixes, the initial 40-case correction module produced
**15 failed, 25 passed**: failures directly exposed the wrong data status and implicit
YTM mode. After the DataStatus correction, its 18 MD-04 cases passed. The completed
correction module contains 44 cases, including typed/bounded status reduction and
additional unavailable YTM evidence. One additional test assertion was corrected to
respect the existing metric-level INPUT_MISSING reason while retaining the caller's
dependency reason; no extra product behavior changed for that assertion.

Standalone risk suite: **150 passed in 0.86s, exit 0**, including all original 106
cases and 44 correction cases; no failures, skips, xfails or warnings.
Management checks with `PAM_DB_PATH=:memory:` all exit 0: `No changes detected`;
`System check identified no issues (0 silenced).`; `No broken requirements found.`
Product 5/5, Architecture 23/23 and Implementation Plan 8/8 blobs match the frozen
manifests. Main is clean; correction diff is restricted to the six files above.

Independent read-only correction review: no Critical, Important or Minor findings.
The reviewer independently ran **150 passed in 0.95s**, accepted the maximum 4,097
explicit statuses and 4,096 issues, and verified configuration dependency status
aggregation. Current HEAD and index were untouched. Deferred review judgments are
the final full-backend/management/frozen-manifest verification and publication bindings
(handled by the main execution), upstream median sample selection/calculation and
undeclared input generation, and original-candidate redesign/runtime integration or
future WUs/market-retention changes (outside this correction's scope).

Complete correction backend regression, using the same worktree-local runtime and
`python -m pytest -q --durations=10`: **1121 passed in 1156.37s (0:19:16), exit 0**.
No failures, skips, xfails or warnings. Counts are all 971 inherited WU-001–008 cases
plus 150 risk cases. All 128 Python source/test paths and raw SHA-256 fingerprints
match their pre-run snapshot (**128/128**), including the complete file set.

Post-regression management checks again returned the three exact success outputs
above, all exit 0. Frozen blobs again match Product **5/5**, Architecture **23/23**,
Implementation Plan **8/8**. Protected-path diff is empty: dependency locks,
`.gpt-codex/**`, investment-framework, all frozen bodies/manifests, frontend,
calculation/core/accounts/strategy/authentication/config source, old tests and local
launcher files are unchanged. No DB/model/migration/ORM/API/collector/scheduler/
notification/transaction code or rolling-retention architecture change exists.
Main remains clean at the authoritative SHA. WU-010 has not been started.

No outstanding correction blocker or scope deviation remains. The manifest version
increment records the corrected semantics; the original published commit is preserved.
The ordinary child commit and normal push are authorized; actual correction/parent/
remote HEAD and clean post-publication statuses are verified in the external handoff.

Conclusion: `WU-009_CORRECTION_READY_FOR_REVIEW`.

next_action: Return corrected WU-009 to GPT. Do not merge main. Do not begin WU-010.
