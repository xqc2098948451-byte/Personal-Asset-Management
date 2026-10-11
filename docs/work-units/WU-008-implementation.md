# WU-008 implementation evidence

Scope: WU-008 only. This document records implementation evidence and is not authority.
Authority: frozen PRODUCT_BASELINE_V1 / FRONTEND_BASELINE_V1 / ARCHITECTURE_BASELINE_V1 / IMPLEMENTATION_PLAN_V1 and the user's explicit WU-008 instruction.

Starting main: c504023cea93169ee32acf197af9e444fe209ab7. Repository ID: 1403500640.
Preflight: local main = origin/main = live GitHub main; clean main; WU-001–007 in history; Product 5/5, Architecture 23/23, Implementation Plan 8/8 frozen blobs match both HEAD and working files.
Framework integration is suspended; `.gpt-codex` remains archived and unchanged.
Branch: wu-008-pure-calculations. Worktree: D:\Asset Manage\Personal-Asset-Management-wu-008.
Native worktree creation could not bind the chat's parent directory to a Git repository; used the explicitly requested Git repository/path with `git worktree add`.
Runtime: copied the existing WU-007 Python 3.13 virtualenv into the ignored local virtualenv; no dependency or lock changes.
Baseline checks: 123 core value / strategy schema / cash classification tests passed, exit 0.

## Execution checklist

- [x] Typed immutable context, bounded canonical manifest/hash, metric/null/reason/date/provenance and Decimal contracts; test RED then GREEN.
- [x] Fund settled valuation, conditional dated/unit-checked FX and pure in-transit ownership validation; independent literal vectors and RED then GREEN.
- [x] Allocation totals, explicit emergency strategy behavior, cash-only pending attribution, exact-sum weights/buckets and numeric interval distance; RED then GREEN.
- [x] Goal completion, coverage, explicit date/age time, continuous fractional projection, path status and milestones; RED then GREEN.
- [x] Reliable complete adjusted investment-series drawdown, exact peak/trough/loss and invalid-history degradation; RED then GREEN.
- [x] Standalone pure-suite side-effect guard; complete backend regression; Django checks; protected/frozen paths; fresh read-only implementation review.
- [ ] One candidate commit, feature-branch-only push, return candidate to GPT and stop — publication SHA/status is recorded in the external final handoff after this document's single containing commit.

## Technical implementation decisions

All financial arithmetic uses a fresh fixed Decimal context (50 significant digits, ROUND_HALF_EVEN, bounded exponent). Display comparison uses separate CNY 0.01 ROUND_HALF_UP. Input coefficient/exponent, reference count, sequence count, canonical tree depth/node count and projection horizons have technical resource bounds, not investment thresholds.
Calendar time convention is ACT/365.25 for elapsed date differences. Age targets map to a calendar anniversary of the explicit age reference date; Feb 29 maps to Feb 28 in a non-leap anniversary year. These conventions are centralized, manifest-bound, calculator-version-bound and tested. Annual path milestones are T=0,1,... plus the fractional final T, using the same continuous planning approximation and explicit assumptions.
No DB, migrations, API, frontend, collectors, risk levels, real personal assets, deployment or later WU work is included.

## Test evidence and implementation review

The initial test-first batches failed because their production interfaces did not yet exist: context 21, valuation 26, allocation 30, goals 33, drawdown 24. Each batch was run again after implementation; the initial 134 domain tests passed. Two architecture boundary tests brought this to 136. Allocation fixture assumptions about positional ordering were corrected to select by semantic kind/reference after constructor normalization; no required assertion was removed.

A fresh read-only reviewer inspected all new code/tests and the user instruction plus frozen requirements. It ran narrow independent probes, did not edit the checkout, did not run the full suite, and found no Critical issues but several Important issues. The following reproductions were added as RED tests before the corresponding fixes and then passed:

| Review issue / boundary | Fix and regression evidence |
| --- | --- |
| PENDING kind disagreed with WU-007 | Use PENDING_ALLOCATION throughout; incompatible PENDING rejected. |
| Unrelated unavailable equity suppressed reliable Ce | Category metrics retain independent actual dependency dates; reliable Ce/expense remains 2.5 even when personal_total is null. |
| Contradictory duplicate identities invalidated only the later category | Count identity duplicates before aggregation; every affected category and coverage depending on it is null/DUPLICATE_COMPONENT. |
| Numeric overflow escaped valuation/allocation | Fixed bounded arithmetic evaluator returns null/NUMERIC_RANGE for affected outputs; reporting MV 1e96 remains known while its overflowed return is null. |
| Accepted large projections failed display quantization | Separate bounded 128-digit CNY display quantization; valid 200-year projection above 1e60 compares successfully. |
| Context copied DefaultContext traps | Every Context field, traps and flags set explicitly; mutating DefaultContext.Inexact cannot change the result. |
| Raw already-valued positions lacked account/market provenance | Own account date required; reliable invested value needs market observation date and market source. Contradictory fact dates rejected. |
| Equivalent date/source ordering changed hash | Canonical date/provenance tuples before manifest creation; permutations have identical metric hashes. |
| Repeated refs exceeded limit before deduplication | Bound meaningful output union separately (4096); 1024 unique account positions successfully total 1024. |
| Same immutable identity accepted conflicting versions | Typed ref normalization rejects version conflicts; pending duplicate checks use identity independent of version. |
| Complete 10000-point history exceeded total-node budget | Separate per-container 10000 limit and total 100000-node limit; the maximum series evaluates to zero drawdown. |
| reliable/value/unavailable_reason contradictory | Reject the inconsistent input. The reviewer called this Minor; executor graded it Important because otherwise explicitly unavailable data can appear evaluated. |
| Extreme accepted values caused weight underflow | Weight normalization traps/rejects range loss, returns null/NUMERIC_RANGE without reporting tiny exposure as zero; reliable total remains available. |
| Metric direct construction admitted arbitrary state/reason/date summary | Require typed CalculationContext/EvaluationState, known-value reason absence and canonical conservative dates. |
| Age reference date missing from time provenance | Include age-reference fact date separately from valuation-reference date; future age-reference facts are NOT_EVALUATED. |

No second reviewer was dispatched. The findings are verified by their RED→GREEN regression tests and the final suite. This implementation review does not replace GPT's independent candidate review and does not authorize merge.

Rulings made: the malformed availability combination was upgraded from Minor to Important and fixed; cost inclusion alone does not prove nonzero HOLDING-owned pending has a market value, so it remains IN_TRANSIT_NOT_REPRESENTED rather than introducing pending pricing or cash attribution. Technical input limits and ACT/365.25/anniversary conventions are calculator-version-bound implementation assumptions. No product, architecture or frozen-plan decision was changed. No deferred minor findings.

Reviewer items outside its read-only remit remain separate acceptance tasks: full regression, frozen/live Git verification, Django checks, candidate/remote SHA. Real source reliability and coverage between drawdown window endpoints are explicitly supplied caller facts; WU-008 cannot independently fetch/validate them, and doing so would cross its authorized boundary. Future consuming adapters must preserve these contracts. No DB run, API serialization, collector or risk engine is implemented here.

Standalone command:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q -c tests/calculation/pytest.ini --confcutdir=tests/calculation -p no:django tests/calculation --tb=short
```

Latest domain/boundary result before the final full regression: **152 passed in 3.31s, exit 0**. The suite runs with no Django plugin or parent conftest. A fresh `python -S` probe initializes stdlib (zoneinfo initialization belongs to the reused core's stdlib bootstrap), then rejects forbidden imports and file/environment/clock/database/network APIs before importing and exercising all five calculation modules. Native Python code loading is not treated as a calculation file read. The same results hold under changed ambient Decimal precision/rounding/exponent/traps and repeated calls; DefaultContext trap independence is a separate regression.

The initial full regression was deliberately stopped after a new extreme-weight probe reproduced underflow; no partial run is used as completion evidence. After its regression and the metric/age-date contract checks, the final complete regression was started on a fixed snapshot of 114 backend Python source/test files. No source or test edits are made during this final run. Test output is retained in ignored `ops/local/.artifacts/wu-008-final-backend-pytest.log` and hashes in `wu-008-regression-inputs.json`; neither is an authority record or included in Git.

Django checks: final `manage.py makemigrations --check --dry-run` printed `No changes detected`, exit 0; `manage.py check` printed `System check identified no issues (0 silenced).`, exit 0. The first migration check warned because the ignored default artifact directory did not exist; creating that directory and repeating removed the warning. No migration file was created, and no real account database was used.

## Independent literal hand calculations

All amounts below are synthetic test values, not personal facts. Expected values are literals rather than values produced by implementation helpers.

| Fixture | Explicit inputs | Literal result |
| --- | --- | --- |
| Fund | settled units 10, CNY NAV 2.50, cost 20 | MV 25; P/L 5; return 0.25 |
| Loss / flat fund | cost 30 / 25 with MV 25 | P/L -5 / 0; positive-cost return computed, never a substituted price |
| Allocation | E60, B20, G10, Ce5, Ci5, Cp5; Ce excluded; Cp intended Nasdaq | personal_total 105; strategic_base 100; actual equity 60; weights .60/.20/.10/.10 |
| Emergency included | same values, explicit true | personal_total and strategic_base 105; cash numerator 15; weights sum 1 under fixed context |
| Zero-return projection | A100, C10, T5, r0 | F150, exact zero-return branch |
| Positive return | A100, C0, T2, r.1 | F121 |
| Negative return | A100, C10, T2, r-.1 | F100 |
| Fractional return | A100, C0, T.5, r.21 | F110 |
| FX | native MV25; USD/CNY700 per100 USD | CNY MV175; P/L155; NAV/account/FX dates distinct |
| Drawdown | adjusted levels100,120,90,110 on Jan1–4 | loss .25, peak Jan2, trough Jan3 |

Canonical synthetic context hash example:

```text
c33b648e37c65541619616aeb4733f239b5d822fb747e98e07dbe8420d8ce851
```

Synthetic fund metric input hash example:

```text
e133d821388d5870a6b9c7257f83cf1aa3e3efc1500a76cd4f928fb53f82f46f
```

These examples use fixed test UUID references, valuation_date 2026-01-10, calculator_name pam_simple_calculations and calculator_version wu-008.v1. They contain no generated run/request identifiers. Canonical context JSON and typed input details are reproducible with tests/calculation/helpers.py and test_valuation.holding().

## Exact changed files

```text
backend/pam/calculation/__init__.py
backend/pam/calculation/context.py
backend/pam/calculation/valuation.py
backend/pam/calculation/allocation.py
backend/pam/calculation/goals.py
backend/pam/calculation/drawdown.py
backend/pam/calculation/README.md
backend/tests/calculation/__init__.py
backend/tests/calculation/helpers.py
backend/tests/calculation/pytest.ini
backend/tests/calculation/test_context.py
backend/tests/calculation/test_valuation.py
backend/tests/calculation/test_allocation.py
backend/tests/calculation/test_goals.py
backend/tests/calculation/test_drawdown.py
backend/tests/calculation/test_purity.py
docs/work-units/WU-008-implementation.md
```

No existing production or test file is modified. The calculation module inventory is exactly the six Python modules above plus their README. Protected-path diff is empty for .gpt-codex, frontend, docs/investment-framework, all frozen authorities/manifests, all existing backend modules/configuration and dependency locks. Frozen Product 5/5, Architecture 23/23 and Implementation Plan 8/8 were reverified against both committed and on-disk Git blobs. Main remains clean at the starting SHA.

## GPT return checklist (65 requested fields)

1. Conclusion: WU-008_IMPLEMENTATION_READY_FOR_REVIEW. All implementation/test/check gates below have passed; candidate publication bindings are returned externally after the single containing commit and feature-only push.
2. Starting main: c504023cea93169ee32acf197af9e444fe209ab7.
3. Feature branch: wu-008-pure-calculations.
4. Worktree: D:\Asset Manage\Personal-Asset-Management-wu-008.
5. Candidate SHA: returned in external final handoff after the single candidate commit (cannot self-reference inside that commit).
6. Parent SHA: c504023cea93169ee32acf197af9e444fe209ab7.
7. Remote SHA: verified/returned externally after feature-only push.
8. Git status: final candidate/authoritative-main statuses verified/returned externally.
9. Exact changed files: the 17 paths above.
10. Module inventory: context, valuation, allocation, goals, drawdown and __init__, plus README.
11. Context contract: exact typed strategy/account/market refs, conventions, valuation_date/UTC time, calculator name/version; all explicit.
12. Manifest/hash: bounded tagged canonical JSON; semantic sets normalized; SHA-256 for context and full metric inputs.
13. Metric contract: value/null, unit, conservative as_of, full vector/provenance, typed evaluation/reason, context and manifest/hash.
14. Date/provenance: actual account/NAV/FX/series dates; earliest dependency summary; age reference separate; no fabricated synchronization/timestamps.
15. Decimal: input28/exp24, calculation50/HALF_EVEN/exp100, explicit traps/flags; separate CNY cents/HALF_UP display.
16. Fund formula: settled units × official unit NAV; P/L = CNY MV − confirmed settled CNY cost.
17. Zero cost: return null/COST_ZERO; P/L still known if applicable.
18. NAV missing: MV/P/L/return null/NAV_MISSING; no cost/zero substitute.
19. FX: exact matching pair, positive rate/quoted units, known basis/date/source/observation/reliability; valuation reference label.
20. No FX=1: foreign missing FX and pair/unit/date/reference/reliability failures tested; only actual CNY identity conversion.
21. In-transit: one represented owner; cash already includes it once; pending units excluded from settled value.
22. Conflicts: attribution/inclusion/owner/representation conflicts null complete totals and weights; settled holding can remain known.
23. Cp proof: Nasdaq/bond/gold/None intents preserve E60/B20/G10 and actual cash weight .10.
24. Personal total: E+B+G+Ce+Ci+Cp; literal vector105.
25. Strategic base: E+B+G+Ci+Cp when explicit false; literal100.
26. Emergency policy: explicit true adds Ce to base and cash numerator; base105/cash numerator15.
27. Top-level weights: reliable positive denominator; exact-sum residual contract; zero denominator null; no missing renormalization.
28. Bucket weights: actual settled equity denominator; zero equity null; independent40/60 vector .4/.6/0.
29. Target distance: pure fraction distance to inclusive interval; no tolerance/severity classification.
30. No risk levels: package emits calculation availability and goal path status only; no risk finding/overall engine.
31. Completion: reliable personal_total/positive target; known105/105=1; unknown assets propagate null.
32. Coverage: reliable Ce/positive monthly expense; Ce5/expense2=2.5; unrelated missing equity does not invalidate Ce.
33. Time: explicit target date or age/reference; conflicts/missing data degrade; relative to explicit valuation date.
34. Fractional convention: central ACT/365.25 plus calendar anniversary/Feb28 rule; version/manifest bound and literal tested.
35. Projection: frozen RC-06 formula using Decimal power and annual year-end contribution continuous planning approximation.
36. r=0: direct branch gives100+10×5=150, including fractional .5 ->105.
37. Reached/passed: T0, compare current assets; no past curve, no need for future assumptions.
38. Path status: compare CNY cents with HALF_UP; greater/equal/less=AHEAD/ON_TRACK/BEHIND.
39. Risk separation: GoalAssessment has no risk/advice/allocation-action fields; BEHIND stays a planning label.
40. Drawdown eligibility: explicit complete reliable adjusted NAV/index/window/provenance; personal total series ineligible.
41. Drawdown convention: nonnegative loss magnitude and exact peak/trough dates; known120→90=.25.
42. Incomplete history: null stable reason; no known-subset maximum claim.
43. No XIRR/annualized attribution: no such calculation interface/output implemented.
44. Independent hand vectors: literal table and tests above; all synthetic.
45. Determinism: repeat full result, semantic reorder hash tests, fresh side-effect guard interpreter, ambient and DefaultContext tests.
46. Purity: strict AST import boundary plus independent -S runtime denial of DB/network/environment/file/clock APIs after stdlib bootstrap.
47. Parameter hash: c33b648e37c65541619616aeb4733f239b5d822fb747e98e07dbe8420d8ce851.
48. Calculation tests: 152 passed in2.77s, exit0, standalone after final whitespace-only cleanup; module counts: context24, valuation27, allocation36, goals38, drawdown25, purity2.
49. Full backend result: 902 passed in937.44s (0:15:37), exit0; no skips/xfails/warnings; all750 inherited tests plus152 calculation/boundary tests.
50. Migration check: No changes detected, exit0, final check without warnings.
51. Django check: no issues, 0 silenced, exit0.
52. Dependency locks: all unchanged; no dependency/configuration change.
53. Product:5/5 frozen blobs, manifest unchanged.
54. Architecture:23/23 frozen blobs, manifest unchanged.
55. Implementation Plan:8/8 frozen blobs, manifest unchanged.
56. .gpt-codex: unchanged; archived governance records not synchronized/rewritten.
57. Frontend: unchanged, including lock and route/view tree.
58. Models/migrations: no model or migration file added/modified.
59. API: URL inventory and existing API files unchanged; no calculation route.
60. Market collectors: none.
61. Risk engine: none; WU-009 not begun.
62. Personal data: none; tests use synthetic refs/values only.
63. Deployment: none. Inherited runtime regression temporarily exercises loopback HTTP/process bind checks and closes them; no persistent service.
64. Deviations/blockers: no authority/scope change and no remaining implementation blocker; technical conventions/limits, native-worktree fallback and caller-certification limits documented. Candidate Git publication is bound in the external final handoff.
65. next_action: Return WU-008 candidate to GPT for independent review. Do not merge main. Do not begin WU-009.

## Final complete regression and publication boundary

Final command, worktree backend:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q --durations=10
```

Result: **902 passed in 937.44s (0:15:37), exit 0**. No skips, xfails, warnings or failures. All 750 inherited WU-001–007 cases and all 152 new pure-domain/boundary cases are included. A fixed snapshot of all 114 backend Python source/test files matched at the end of this run, proving no source/test edits occurred during it.

After the run, three trailing empty EOF lines were removed to satisfy staged `git diff --check`: calculation/__init__.py, tests/calculation/helpers.py and test_context.py. ASTs including every source location were verified identical before/after; no statement, algorithm or test assertion changed. The standalone suite was freshly rerun on those final bytes: **152 passed in 2.77s, exit0**. Django migration/check commands were also rerun, without warnings: `No changes detected` and `System check identified no issues (0 silenced).`, both exit0.

All implementation/test/authority gates are satisfied. This document belongs to the single candidate commit and cannot bind its own SHA or record a push before it occurs. The external final handoff supplies exact candidate/parent/remote SHA and final clean statuses. The authorized final action is one feature-branch-only push; no PR, main merge, deployment, framework state write or WU-009 action is performed. Preserve the branch/worktree for GPT's independent candidate review.

## Review correction of published candidate ba68d26

The preceding sections preserve the original candidate's execution evidence. This
section records the user's subsequent WU-008 correction request and supersedes the
original provenance and goal identity contracts where stated below.

Old published candidate: `ba68d26f4e26d0a0d0508633fb330e1109d8157f`.
Authoritative main remains `c504023cea93169ee32acf197af9e444fe209ab7`.
The correction is one normal child commit on `wu-008-pure-calculations`; its exact
SHA, parent, remote HEAD and clean statuses are supplied by the external final
handoff after commit/push. No amend, rebase, force push, main merge or WU-009 work.

### Corrected contracts

- Pure `GoalDefinition` requires an explicit typed `strategy_version_ref` with
  entity type `strategy_version`. Both `assess_goal` and `remaining_years` reject
  a different UUID or version before calculating, including disabled/missing-time
  goals. Full goal identity/content remains naturally encoded in each goal metric
  manifest; path points use the same version and exact assumptions.
- `make_metric` provenance is the canonical unique union of context strategy,
  actual passed dependency/source refs and actual dated input refs. Full run refs
  remain in `metric.context` and the context/metric manifests and hashes.
  Unrelated context accounts/observations are never copied into field provenance.
- `CalculatedMetric` direct construction requires a typed immutable tuple of at
  most 4096 refs, already sorted and deduplicated without contradictory versions.
  Its context strategy is mandatory, every non-source ref belongs to context, and
  every actual dated dependency must be represented. SourceRef's global supported
  kinds are unchanged.
- Settled fund fields depend on holding/NAV/market source and reporting FX facts
  when used. A cash owner affects aggregate eligibility, not settled fund value;
  its membership is still validated. Aggregates/weights explicitly retain actual
  independent and embedded in-transit revision/owner refs. Category amounts keep
  their own members' dependencies. Goal completion inherits actual personal-total
  dependencies; coverage inherits actual emergency cash; drawdown retains its
  actual series/source.
- Supplied NAV and FX source refs must be `SourceRef(market_source)`; manual and
  calculation sources are rejected at market input construction. Observation
  types remain `nav_observation` and `fx_observation`; absent inputs retain existing
  NOT_EVALUATED semantics. No global reference, model or persistence change.

### Regression and review evidence

New regression module: `backend/tests/calculation/test_review_correction.py`,
38 cases covering goal matching/mismatch/version/hash/path assumptions, exact fund,
allocation, goal and drawdown field dependencies, permutation/dedup, malformed
direct construction, missing dated refs, independent transit and market source types.
The existing goal fixture supplies its strategy identity; its numeric vectors and
all existing financial algorithms/conventions are preserved.

RED before correction: 26 failures/4 passes in the initial 30-case module, including
the expected missing goal input and accepted malformed/source provenance. Focused
portfolio reproductions failed at `ValuedPosition.from_fund` for both 512 and 1024
positions: old per-fund refs were respectively 1026 and 2050. Focused independent
transit regressions subsequently failed 3/3, and dated-reference regressions 2/2;
each passed after its corresponding minimal dependency fix.

Corrected full fund-to-adapter-to-allocation path supports 512 and 1024 positions
without changing the declared 1024 limit. Each synthetic CNY fund field carries
4 actual refs. Aggregated unique refs are respectively 1026 and 2050, and personal
totals are 12800 and 25600 CNY. The 4096 unique output-ref and bounded canonical
input-tree contracts still apply; there is no N-times-whole-context provenance.

Fresh read-only implementation review identified the independent-transit and dated
dependency omissions; both were reproduced, fixed and rechecked. Final review
found no remaining must-fix issue. It does not replace GPT's independent review.
The final regression uses a SHA-256 snapshot of all 116 backend Python input files
to verify that no source/test edits occur during complete validation.

### Exact correction files

1. `backend/pam/calculation/README.md`
2. `backend/pam/calculation/allocation.py`
3. `backend/pam/calculation/context.py`
4. `backend/pam/calculation/goals.py`
5. `backend/pam/calculation/valuation.py`
6. `backend/tests/calculation/test_goals.py`
7. `backend/tests/calculation/test_review_correction.py`
8. `docs/work-units/WU-008-implementation.md`

The correction changes no dependencies/locks, frontend, frozen authority, archived
`.gpt-codex`, investment-framework, DB/model/migration/API, collector or risk engine.
All calculations continue to use the existing Decimal, ACT/365.25, valuation, FX,
in-transit, Cp, totals/weights, distance, goal and drawdown behavior.

### Final correction validation

Standalone command (feature worktree backend):

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q -c tests/calculation/pytest.ini --confcutdir=tests/calculation -p no:django tests/calculation --tb=short --durations=3
```

Result: **190 passed in 61.98s (0:01:01), exit 0**. All 152 original calculation
tests plus 38 correction regressions are included; no skips, xfails or warnings.
The complete pure flow/import boundary remains covered without Django/site packages.
512/1024 full fund pipeline cases took 11.78s/45.38s in this standalone run.

Complete backend command:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q --durations=10
```

Result: **940 passed in 1014.73s (0:16:54), exit 0**. This includes all 750 inherited
backend cases and all 190 pure-calculation cases. No failures, skips, xfails or
warnings. The final 116/116 Python source/test snapshot matched exactly; no Python
source or test was modified during the run.

Final post-regression checks, all exit 0:

- `manage.py makemigrations --check --dry-run`: `No changes detected`.
- `manage.py check`: `System check identified no issues (0 silenced).`
- `python -m pip check`: `No broken requirements found.`
- Frozen HEAD blobs and working-file hashes: Product 5/5, Architecture 23/23,
  Implementation Plan 8/8 matched their original manifests.
- Backend requirements.lock / requirements-test.lock and frontend package-lock.json
  unchanged; no dependency or configuration change. Frontend, `.gpt-codex` and
  investment-framework match both the published candidate and main.
- Correction scope is exactly the eight files above; no DB/model/migration/ORM/API,
  market collector, risk engine or WU-009 implementation. `git diff --check` passes.
- Local main, origin/main and live remote main remain the authoritative
  `c504023cea93169ee32acf197af9e444fe209ab7`; main checkout is clean.

The containing correction commit cannot self-reference its own SHA or record the
push before it occurs. The external final handoff reports exact correction/new HEAD,
parent/remote SHA and final `git status --short`. The correction is ready for GPT's
independent review after the authorized normal feature-only push.

next_action: Return corrected WU-008 to GPT. Do not merge main. Do not begin WU-009.

## Second review correction of published candidate 3cb5272

Previous feature HEAD: `3cb52727317b616ba8804ca5f50ef84ed1eeca47`; its parent is the
original candidate `ba68d26f4e26d0a0d0508633fb330e1109d8157f`. Both published commits
remain intact. Main remains `c504023cea93169ee32acf197af9e444fe209ab7`. This correction
is one normal child commit on the same feature branch, followed by a normal push.
Its exact SHA/parent/remote HEAD and final status belong to the external handoff.

### Date and market-source contracts

`InTransitInput.account_as_of_date` is required and validated as an explicit
calendar date. It belongs to the supplied immutable account revision; no current
clock, valuation-date fallback, ORM or other lookup is used. A fund-attached fact
must match both the holding revision and holding account date. The synthetic
pending fixture now explicitly supplies its existing holding date, 2026-01-08.

Allocation collects both independently supplied and position-attached transit
facts. Every aggregate/weight whose availability depends on the ownership check
includes `InputDate(account, fact.revision_ref, fact.account_as_of_date)`. Existing
canonical date handling removes exact duplicates, rejects conflicting dates for
the same immutable revision, and retains the minimum actual dependency date.
Accounting-owner dates come from actual represented positions; no unrelated or
fabricated owner date is introduced. Independent transit does not affect category
amounts, so their date vectors remain limited to actual category members.

Future transit dates propagate null/INPUT_AFTER_VALUATION through personal_total,
strategic_base, top-level and bucket weights, and set coverage_complete=False.
The existing date guard also takes precedence when the future fact is unresolved.
The full transit input, including its date, is naturally bound into metric manifests
and hashes; repeating explicit inputs produces identical complete results.

Eligible `DrawdownSeries` kinds INVESTMENT_NAV/INVESTMENT_INDEX require at least
one typed SourceRef(market_source) at construction, hence nonempty provenance.
Empty, manual-only, calculation-only, mixed nonmarket-only, source-free and plain
EntityRef-imitation inputs are rejected. Other valid typed refs may coexist with
market sources and remain canonical. Global SourceRef rules are unchanged.
Ineligible series remain NOT_EVALUATED; complete/reliable/window/adjustment/return,
positive-value/duplicate-date requirements and the drawdown algorithm are preserved.

### Second correction regressions

New `backend/tests/calculation/test_second_review_correction.py` contains 31 cases.
RED on the published predecessor: **23 failed / 8 passed**, exposing missing
required dates, absent date propagation and accepted nonmarket provenance.
GREEN after the minimal implementation: **31 passed in 0.14s**, exit 0.

The dated tests prove positions dated 2026-01-10 plus independent transit dated
2025-12-01 give aggregate as_of_date=2025-12-01; an owner actually dated 2025-11-01
sets the still-earlier minimum. Future 2026-01-11 transit under a 2026-01-10 context
invalidates affected aggregates. Attached-date mismatches reject; matching attached
dates appear exactly once through the fund adapter. Date-only changes alter hashes,
identical inputs remain deterministic, and conflicting immutable dates reject.

Both eligible drawdown kinds reject every nonmarket shape above, accept market
and mixed typed-source provenance, and retain the literal loss .25 with peak
2026-01-02/trough 2026-01-03. Existing invalid-history cases remain covered.

Standalone final command uses the existing ignored feature-worktree runtime:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q -c tests/calculation/pytest.ini --confcutdir=tests/calculation -p no:django tests/calculation --tb=short --durations=3
```

Result: **221 passed in 60.28s (0:01:00), exit 0**, with no skips, xfails or warnings.
All previous 190 cases, including all 38 first-correction regressions and the
512/1024-position fund pipeline, remain green; 31 second-correction cases are added.

### Exact second correction files

1. `backend/pam/calculation/README.md`
2. `backend/pam/calculation/allocation.py`
3. `backend/pam/calculation/drawdown.py`
4. `backend/pam/calculation/valuation.py`
5. `backend/tests/calculation/test_second_review_correction.py`
6. `backend/tests/calculation/test_valuation.py`
7. `docs/work-units/WU-008-implementation.md`

No DB/model/migration/ORM/API/frontend/network/collector/risk implementation or
dependency change; WU-009 remains NOT STARTED. Previous calculation conventions,
financial formulas and the complete first-correction provenance contract remain.

Fresh read-only implementation review found no remaining must-fix issue. Independent
short probes covered transit/owner dates, missing owner, future owner, category
isolation, duplicate/conflicting attached dates, all drawdown eligibility guards and
mixed sources. This review does not replace GPT's independent review. The complete
regression freezes all 117 backend Python source/test inputs by SHA-256.

### Final second correction verification and publication boundary

Complete backend command (feature-worktree runtime):

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q --durations=10
```

Result: **971 passed in 1033.78s (0:17:13), exit 0**, with no failures, skips, xfails
or warnings: all 750 inherited backend cases plus all 221 calculation cases.
Final 117/117 Python source/test hashes matched the pre-run snapshot exactly.

Final post-regression checks, all exit 0:

- `manage.py makemigrations --check --dry-run`: `No changes detected`.
- `manage.py check`: `System check identified no issues (0 silenced).`
- `python -m pip check`: `No broken requirements found.`
- Product 5/5, Architecture 23/23, Implementation Plan 8/8: frozen HEAD blob and
  working-file hashes matched every original manifest entry.
- Backend requirements.lock / requirements-test.lock, frontend package-lock.json,
  frontend tree, archived `.gpt-codex` and investment-framework unchanged from both
  the previous published candidate and main. No new dependency or configuration.
- Exact scope is the seven files listed above; no DB/model/migration/API or WU-009
  implementation; `git diff --check` passes. Main checkout is clean and local,
  origin-tracking and live remote main remain the authoritative c504023 SHA.

The containing normal second-correction commit cannot self-reference its SHA or
record its push in advance. Exact new HEAD, parent, remote SHA and final clean
statuses are bound in the external handoff after the authorized normal feature-only
push. Original and first-correction commits are not amended, rebased or rewritten.

next_action: Return corrected WU-008 to GPT. Do not merge main. Do not begin WU-009.
