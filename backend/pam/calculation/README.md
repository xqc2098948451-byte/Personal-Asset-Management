# WU-008 pure calculation contracts and WU021 publication

Callers provide immutable, explicitly dated inputs and the exact strategy version.
The WU008 modules (`context`, `valuation`, `allocation`, `goals`, `drawdown`) import
only Python stdlib and `pam.core.values` / `pam.core.references`. They do not load
account models, query persistence, fetch prices, access configuration or sample a clock.

WU021 adds a separate Django publication boundary in `inputs`, `assessment`,
`publication` and `models`. `capture_inputs` requires explicit market identities,
valuation time, strategy and data classification; it captures and pins inputs in
one short transaction. `calculate` runs outside transactions; `publish` compares
the captured generation and optional JobContext authority before atomically appending
the complete assessment and moving its current pointer. Publication does not bump
the core facts generation. Released old inputs have logical provenance, without
permanent Observation FKs. History windows also require explicit versioned calendar
dates before the calculator can assert complete history.

`register_owners` registers the current/in-flight and explicitly requested replay
resolvers on a retention OwnerRegistry. A restart does not expire captures. Failed
callers must explicitly `release_capture`; successful supersession releases through
`release_pin_group` after publication commits. Release failures retain protection.
`pin_exact_replay` is a separate explicit request and refuses missing originals.
`CurrentAssessmentView(owner_id).get()` is an internal future-consumer read service.
`pam.jobs.valuation_refresh` provides disabled registration and a JobRun handler;
neither imports nor registration starts a scheduler or source request.

## Interfaces

| Module | Public domain interface |
| --- | --- |
| context | CalculationContext, TechnicalConventions, CalculatedMetric, InputDate, EvaluationState, Reason; canonical_json / make_metric |
| valuation | FundValuationInput, FXReference, InTransitInput; value_fund / validate_in_transit |
| allocation | AllocationStrategy, ValuedPosition, AllocationInput, AllocationResult; calculate_allocation / distance_to_interval |
| goals | GoalDefinition, GoalAssessment, GoalPathPoint; assess_goal / remaining_years / project_assets |
| drawdown | SeriesPoint, DrawdownSeries, DrawdownResult; maximum_drawdown |

`ValuedPosition.from_fund` preserves fund availability, pending ownership and context
identity. Bond market value is an already-valued CNY input with account/market dates
and source provenance. WU-008 computes no bond prices, yields, duration or DV01.

## Context, hash and metric

Context contains strategy_version_ref, account_revision_refs, market_observation_refs,
explicit technical conventions, valuation_date, optional UTC valuation_at,
calculator_name and calculator_version. Account/market refs are semantic sets:
canonical ordering and exact duplicate elimination are deterministic. Contradictory
versions of the same immutable identity are rejected. No UUID is generated here;
existing reference UUIDs identify the caller's facts.

Canonical JSON sorts mapping keys, tags Decimal and references, removes Decimal
trailing zeros and negative zero, preserves ordered sequences, and sorts semantic
sets. Mapping keys beginning with `$` are reserved to prevent type-tag collisions.
SHA-256 binds the context. Each metric's manifest additionally binds the actual
typed numeric inputs, units, flags, strategy parameters and assumptions, so a
changed value with unchanged refs still changes the metric hash. Drawdown points
are sorted and packed as canonical `date:value` strings within the node budget.

Every metric carries value/null, unit, as_of_date, full input_dates, provenance,
EVALUATED/NOT_EVALUATED, stable typed reason, context, input_manifest and input_hash.
For persisted metrics, `input_hash` authenticates the stored canonical text as
required by split restore and the run summary. New rows reference the immutable
run context by `context_hash` and retain the calculator digest in `original_hash`.
Use `row.resolved_input_manifest()` for the verified full calculator input on
both legacy and reference rows. The current assessment view continues to expose
the original calculator digest.

Field provenance is the canonical unique union of the explicit strategy version
and that field's actual dependency/source refs, including all actual dated input
refs. Unrelated run-wide account/market
refs remain in the attached context and its hash, without entering field provenance.
Direct CalculatedMetric construction requires a bounded immutable typed tuple,
already sorted and deduplicated, including the context strategy; every non-source
ref must belong to that context, and actual dated inputs must be represented.
The factory canonicalizes actual passed and dated refs.
`as_of_date` is the minimum dependency date; it does not represent synchronous
sampling. Null never means zero. Facts dated after valuation_date are not evaluated.
One immutable account/observation cannot carry conflicting fact dates. A series
identity intentionally has many observation dates. Dates and source references
are normalized before hashing. Created/fetched/calculated timestamps are not inputs.

## Decimal and resource contract

- Raw numeric inputs: Decimal only, finite, at most 28 coefficient digits,
  exponent and adjusted magnitude bounded to ±24. Values are not silently rounded.
- Calculated values: 50 significant digits, ROUND_HALF_EVEN, exponent/adjusted
  magnitude bounded to ±100. Context precision, exponent, rounding, traps and flags
  are explicitly set, independent of ambient Context and DefaultContext.
- InvalidOperation, DivisionByZero, Overflow and Underflow trap. Numeric range
  failure returns null/NUMERIC_RANGE for affected calculated metrics; direct
  projection rejects invalid assumptions/range with ValueError.
- CNY display comparison: 0.01 ROUND_HALF_UP in a separate bounded 128-digit
  quantization context covering all accepted output magnitudes. Display precision
  does not alter the internal calculation precision.
- Input refs/positions/pending facts: 1024 per vector; output provenance union:
  4096 unique refs. Full date vectors and series points: 10000. Canonical containers:
  10000 items, total nodes: 100000, depth: 16, text: 4096 characters. Goal horizon:
  400 years, hence at most 402 path points. These are technical resource limits.
- Top-level and bucket weights divide reliable complete values. The rounding
  residual is assigned to the largest nonzero component to sum to exactly one
  under the fixed 50-digit contract. Zero exposure remains zero. This corrects
  Decimal representation only; it never fills missing values or targets.

## Fund, FX and in-transit

NAV/FX sources must be SourceRef with entity_type=market_source; manual_source and
calculation_source are rejected here without changing the global SourceRef contract.

Native settled value = settled_units × official_unit_nav. CNY conversion is the
identity. Foreign conversion requires matching base NAV currency/counter CNY,
positive exact rate and quoted_base_units, COUNTER_PER_BASE_UNITS basis, reliable
dated observation and source refs. CNY value = native value × rate / quoted units;
there is no reciprocal inference or fallback rate. Output labels FX as
VALUATION_REFERENCE_NOT_EXECUTABLE_RATE, preserving account, NAV and FX dates.

Unrealized P/L = CNY market value − confirmed CNY settled cost; return = P/L / cost
only when cost > 0. Missing cost, zero cost, mismatched cost currency and uncertain
pending cost inclusion produce explicit null/reason as appropriate. Missing NAV
invalidates value and dependent P/L/return; cost is never a price substitute.

Pending units are never settled units. A declared CASH owner must be one explicit
cash revision included once in the allocation vector; inclusion flags must agree.
InTransitInput requires an explicit calendar account_as_of_date for its revision.
Fund-attached transit must have the same revision and date as the holding fact.
Independent transit dates enter every affected aggregate/weight input-date vector;
as_of_date remains the minimum real dependency date, and future transit dates yield
null/INPUT_AFTER_VALUATION. Represented owners supply their own actual position
dates. No transit or owner date is fabricated from valuation_date.
Pending monetary claims cannot exceed that owner's cash value. Cash-owned pending
is already in Ce/Ci/Cp and is never added again. HOLDING attribution of nonzero
pending value is conservatively IN_TRANSIT_NOT_REPRESENTED: cost inclusion does
not establish a market value, and this WU has no authorized pending pricing rule.
Unknown/conflicting attribution, cash/cost inclusion, absent owner or representation
blocks personal_total, strategic_base and all dependent weights. Individual reliable
settled market values remain available and aggregate coverage is explicitly false.

## Allocation

Cash kinds match WU-007: EMERGENCY, INVESTMENT, PENDING_ALLOCATION. Intended use
only explains future plans; Cp always contributes to actual cash exposure.

personal_total = E+B+G+Ce+Ci+Cp. The explicitly supplied strategy flag controls
whether Ce enters strategic_base and its cash numerator. Default explicit false:
base=E+B+G+Ci+Cp, cash numerator=Ci+Cp. True adds Ce to both. Zero base gives
null/ZERO_STRATEGIC_BASE. Bucket denominator is actual settled equity value;
zero equity gives null/ZERO_EQUITY_BASE. No strategy target substitutes for a value.

Reliable invested positions require their own account date, market observation
date and market source provenance. Complete=False or any unavailable component
blocks full totals/weights; no known subset is renormalized. Category metrics retain
independently reliable Emergency Cash for goal coverage when an unrelated invested
position is missing. Duplicated identities invalidate every affected category,
even when the contradictory copies claim different classifications.
Aggregate field provenance includes actual independently supplied in-transit
revisions/owners because ownership validation determines aggregate availability.
Category amounts keep their own member dependencies; settled fund valuation does
not take a cash owner's balance as a dependency.

distance_to_interval computes 0, lower−current, or current−upper in fraction units.
It does not emit tolerance decisions, risk findings or risk levels.

## Goals and drawdown

GoalDefinition carries its explicit strategy_version_ref. assess_goal and
remaining_years reject a different context strategy before evaluating availability.
The goal identity and all assumptions are included in every goal metric manifest.

Current goal assets are personal_total. Completion = current/positive target;
emergency coverage months = reliable Ce/positive monthly_living_expense. Missing
or nonpositive denominators return distinct stable reasons.

Time uses explicit valuation_date. ACT/365.25 maps date difference into fractional
years. A target_age plus explicit age_reference_age/date maps to a calendar
anniversary; February 29 maps to February 28 in a non-leap anniversary year.
Simultaneous time definitions must resolve to the same target date. Missing or
unprovable definitions are not silently selected. No birth date is required.
The single conventions definition is context/manifest/calculator-version bound.

RC-06 projection: A(1+r)^T + C((1+r)^T−1)/r, year-end contributions with continuous
fractional interpolation. The r=0 branch is A+C×T. Require r>−1, C≥0, T≥0. Disabled
goals generate no curve and GOAL_DISABLED. Missing future assumptions do not use
defaults. At/reached the target, T=0 and current assets are compared directly,
even when future return/contribution assumptions are absent. Compare CNY displayed
values to label AHEAD/ON_TRACK/BEHIND; these statuses carry no investment advice.
Paths use T=0 and annual elapsed-year milestones plus a fractional final point,
all with the same context/assumptions and an explicit planning-approximation label.

Eligible series construction requires a nonempty provenance tuple containing at
least one SourceRef(market_source). Other valid typed refs may coexist; empty or
manual/calculation-only provenance is rejected without changing global SourceRef.

Drawdown requires explicit INVESTMENT_NAV/INVESTMENT_INDEX, complete/reliable
history and window, confirmed dividend/split or total-return adjustment, adjusted
levels and provenance. Window endpoints must be covered. Completeness between
endpoints is the caller's explicit certified input; this pure module cannot query
a trading calendar or validate a collector's certification. Invalid/nonpositive
values or duplicate/conflicting dates yield null and stable reasons. The algorithm
tracks a high-water mark and emits nonnegative loss_magnitude_fraction and exact
peak/trough dates. Equal peaks retain the earliest date, ties in losses retain the
first occurrence; no-loss series use the first point for both anchors. Personal
asset-total growth is ineligible. No XIRR, portfolio annualization or attribution.

## Verification commands

From the worktree backend, use the existing ignored `.venv-current` runtime:

```powershell
& '.\.venv-current\Scripts\python.exe' -m pytest -q -c tests/calculation/pytest.ini --confcutdir=tests/calculation -p no:django tests/calculation
& '.\.venv-current\Scripts\python.exe' -m pytest -q --durations=10
& '.\.venv-current\Scripts\python.exe' manage.py makemigrations --check --dry-run
& '.\.venv-current\Scripts\python.exe' manage.py check
& '.\.venv-current\Scripts\python.exe' -m pip check
```

The first command excludes Django's pytest plugin and parent conftest. The fresh
`-S` interpreter purity probe bootstraps stdlib (including zoneinfo used by existing
core values), then denies filesystem/environment/clock/DB/network APIs before
importing calculation and executing all modules. It proves identical outputs under
changed ambient Decimal context without installed third-party packages. Interpreter
source loading and stdlib initialization are outside calculation execution.
