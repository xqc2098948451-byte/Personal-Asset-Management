# Pure risk domain — WU-009

`evaluate_interval` and `evaluate_execution` consume only immutable typed inputs.
`aggregate_risk` combines current results and returns `RiskEvaluation`.
No infrastructure services or runtime state are consulted.

WU021 adds `lifecycle.py` as a separate persistence adapter. It appends immutable
Finding and ResolvedRiskEvent rows; it does not change pure evaluator/aggregation
semantics. Current consumers read only the current assessment's CURRENT findings.

## Status and identity contracts

- `RiskLevel`: GREEN, YELLOW, RED only. Known severity is RED > YELLOW > GREEN.
- `InvestmentRiskStatus`: those three values plus NOT_EVALUATED. Unknown is an
  evaluation state, never a fourth severity. `InfoItem` is a separate explanation.
- `DataStatus`: FRESH, STALE, MISSING, CONFLICT. MD-04 defines the independent
  data priority CONFLICT > MISSING > STALE > FRESH. `aggregate_data_status`
  aggregates explicit classifications; `DataEvaluation` combines its supplied
  base status and every issue. `aggregate_risk` also includes every current rule
  dependency status and generated issue. This ordering never assigns a RiskLevel.
  Issues preserve dependencies, consuming rule keys, actual dates, references,
  and explicit reliability. Freshness is evaluated upstream.
- `RuleDefinition`: stable rule ID/version, domain, scope, critical flag, required
  dependency IDs, unit, and explicit applicability/reason. Goal paths have no risk
  domain. Identity never derives from display text.
- Each evaluator requires a versioned `strategy_version_ref`. Metric contexts must
  identify that same strategy; no current/latest lookup exists.

## Numeric inputs and configuration

`IntervalRule` binds a typed `IntervalTarget`, current dependency ID, and configuration
dependency ID. Both IDs belong to the rule's required dependencies. Targets and tolerances
have a common explicit unit matching the current metric and rule. Missing bounds or
tolerances are unknown; invalid bounds, negative tolerances, mismatched units, floats,
non-finite values, and unbounded values are rejected.

The exact inclusive contract is:

| Current value | Status |
| --- | --- |
| L <= x <= U | GREEN |
| L - tL <= x < L, or U < x <= U + tU | YELLOW |
| Outside both tolerance bands | RED |

Zero tolerance gives RED immediately outside the target. Arithmetic and validation
reuse WU-008's fixed Decimal contract without epsilon or ambient-context dependence.
No business allocation or tolerance defaults exist in this package.

`DependencyInput` wraps a `CalculatedMetric` with explicit `reliable_for_rule` and
independent data status. Missing required metrics, NOT_EVALUATED metrics or unreliable
required dependencies yield NOT_EVALUATED, preserving reasons, dates and references.
Optional dependencies may be supplied for explanations; they do not silently become
required/critical. Supplied parameter evidence can explicitly make a configured rule
unreliable. Unknown values remain null; unavailable current values are never replaced.

Explicit DISABLED/NO_EXPOSURE records are not applicable, with null status and reason.
`YTMMode.DISABLED` affects only BOND_YTM. Duration, liquidity, allocation and execution
remain independent. Applicable BOND_YTM with no configured mode returns NOT_EVALUATED
with `YTM_MODE_MISSING` and its configuration dependency ID. FIXED_RANGE and
MARKET_MEDIAN evaluate only explicit reliable required inputs; missing or unreliable
declared median reference/sample dependencies remain unknown without mode fallback.
Complete portfolio bond metrics must be supplied upstream; this
package performs no bond analytics or subset normalization.

## Execution, liquidity and allocation

`ExecutionInput` carries NORMAL/CONSTRAINED/SUSPENDED. `ExecutionPolicy` is an explicit
caller-defined state-to-known-level mapping. An absent policy or missing state mapping
is unknown; there are no implicit QDII severity choices. Only the EXECUTION domain
consumes these inputs. Results preserve the actual execution state independently of
the selected level. They do not alter strategy or recurring contribution plans.

Liquidity uses an interval rule over explicitly supplied metrics, thresholds and
required coverage/quote dependency IDs. An absent quote/coverage/threshold is unknown.
The evaluator accepts actual allocation metrics from WU-008; pending allocation remains
cash. Intended allocation cannot alter actual numerators or exempt deviation.

## Aggregation and coverage

Current applicable evaluations follow this decision sequence:

1. Any reliable known RED => RED.
2. Otherwise any critical unknown => NOT_EVALUATED.
3. Otherwise any reliable YELLOW => YELLOW.
4. Otherwise a known evaluated GREEN => GREEN.

Empty or entirely non-evaluable/non-applicable sets return NOT_EVALUATED with
`NO_KNOWN_EVALUATION`, since the frozen contract defines no scope-specific vacuous GREEN.
Noncritical unknown does not block an otherwise known evaluation.

`known_findings` includes current reliable known results (including GREEN) and preserves
level, identity, current/target, reason, dates and evidence. It sorts by known severity,
then stable rule key. `unknown_rules` is separate and preserves critical flags and
unavailable dependency IDs. `not_applicable_rules` retains explicit reasons. RESOLVED,
HISTORICAL and INACTIVE results contribute to neither current risk nor current coverage.
Lifecycle persistence is outside this work unit.

`EvaluationCoverage` retains keys and counts for all current, applicable, evaluable,
unknown, critical unknown, and not-applicable rules. `complete` requires a nonempty
current set with no unknown rules. Overall RED cannot manufacture complete coverage.
`worst_known_risk` uses only RiskLevel and is null when no known result exists; it can
remain YELLOW while investment risk is NOT_EVALUATED.

## Determinism and limits

Dependencies, dates, references, issues, explanations and results are canonicalized.
Each rule retains its source rule, dependencies and actual provenance; public result
construction re-derives all fields and rejects contradictions. Rule manifests include
evaluator version, explicit strategy, rule/configuration, reliability and input evidence.
Metric input/context hashes are referenced without copying WU-008's large manifests.
Aggregate manifests include aggregator version and the actual contributing evaluation
states. Evaluator and aggregator versions are `wu-009.v2` for the corrected contracts.
Hashes are SHA-256 of canonical JSON.

Technical limits: 1,024 input results/rules; 64 dependencies per rule; 1,024 dates per
evidence vector; 4,096 provenance references, data issues or explanation items. Canonical
serialization reuses WU-008's bounded tree. These are resource bounds, not investment
thresholds. Identical explicit inputs produce identical results across input permutations
and ambient Decimal contexts.

Run the standalone unit suite without Django:

```powershell
python -m pytest -q -c tests/risk/pytest.ini --confcutdir=tests/risk -p no:django tests/risk
```
