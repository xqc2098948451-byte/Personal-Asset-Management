# WU-011 Bond Portfolio Metrics and Controls

Branch: `wu-011-bond-portfolio-metrics`. Starting integrated main:
`9bc1819bee58bbe5737455dbb11114da9d384f53` (reviewed WU-010 correction).
Authority: frozen WU-011, RC-04/05 and the user's continuous execution authorization.
Dependencies WU-009 and WU-010 are reviewed and integrated. Version: `wu-011.v1`.

## Calculation boundary

`portfolio.py` consumes immutable typed positions, their exact WU-010 input/metrics,
one CalculationContext, explicit strategy configuration and optional comparison,
FX, reference-sample and liquidity evidence. Context/strategy/input hashes,
versioned holdings/contracts/quotes, dates and units are validated. It has no
database, HTTP, scheduler, account mutation or frontend access.

Dirty market value weights produce market-value-weighted calculated YTM and
modified duration. Duration contributions and their nonzero-denominator
percentages are separate. Absolute symmetric DV01 sums in CNY per 1bp; foreign
currency market value/DV01 requires explicit reliable quoted-unit FX. Zero
denominators and any applicable unavailable input return null for the affected
full metric. Known value/count/face coverage is explicitly labelled; there is
no subset weighted result presented as the full portfolio. Unknown account
coverage blocks full metrics, while confirmed face by currency and known value
remain separate. All five frozen bond types remain represented.

The maturity structure uses contractual maturity dates and explicit versioned
calendar-day boundaries, with half-open bins and a separate past-maturity bin.
Future contract cashflows split coupon and principal, scale by face, aggregate
by actual adjusted payment date and currency, and retain position/conventions
references. They never claim receipt or forecast currency conversion. Unsupported
WU-010 schedules/conventions remain unavailable, including missing ACT/ACT
reference periods; no new bond convention is guessed.

Duration and YTM controls reuse WU-009 interval rules. FIXED_RANGE consumes an
explicit user-version interval. MARKET_MEDIAN filters the configured currency,
bond types and term range to reliable FRESH nonfuture observations, uses an
independent Decimal median, retains exact sample dependencies in the rule and
returns NOT_EVALUATED for insufficient configuration/samples. It never switches
mode. DISABLED affects only YTM control. Missing bounds/tolerances receive no
business defaults. Technical sample batches are bounded to 1024 while a configured
minimum up to the existing strategy schema limit 100000 remains valid and may
be insufficient for the batch.

Official and calculated YTM values remain separately visible. Unexplained
differences beyond supplied, versioned technical reconciliation evidence produce
CONFLICT for the YTM dependency; no official quote is rewritten. Liquidity uses
verified bid/ask evidence bound to the same quote date, side price, basis and
per-100 unit, plus explicit spread/account-coverage thresholds. Missing quote or
conditions is NOT_EVALUATED, not an inferred RED. A verified deviation can coexist
with unavailable coverage; a reference quote never guarantees execution.
RebalanceInputs carries these checks and contract flows in the frozen
new-funds, coupon/maturity, existing-assets order, with no forced transaction.

Configuration DTOs are pure consumed input contracts. This WU neither extends
the persisted strategy schema nor saves new configuration; future publication
must construct these inputs from their actual verified configuration/evidence.
No targets, liquidity thresholds, maturity bins or comparison tolerances are
silently seeded. The canonical portfolio manifest/hash binds all supplied values
and references; results retain the calculator identity for future immutable
publication rather than overwriting history.

## Independent arithmetic and verification

The two-bond vector supplies independent synthetic single metrics: MV 200/300,
YTM .05/.10, Dmod 2/4, DV01 .04/.12. Hand results are MV 500, weights .4/.6,
weighted YTM .08, Dmod 3.2, duration contributions .8/2.4, duration percentages
.25/.75 and absolute DV01 .16 CNY/1bp with DV01 percentages .25/.75. These
portfolio assertions do not use QuantLib as their aggregation oracle.

Tests first failed to import the nonexistent module, then 15 initial cases passed.
Five subsequent evidence regressions failed for missing median rule provenance,
liquidity quote date/price/basis mismatches and configured sample minimum above
the batch bound; their minimal corrections passed. A further regression showed
future FX incorrectly suppressing confirmed nominal face; face provenance now
uses its actual account/contract dependencies independently of invalid FX.
Final portfolio target run: 23 passed in 0.30s, exit 0. Numeric assertions were
not relaxed, skipped or weakened. Tests also cover five-type preservation,
missing full metrics, zero denominators, modes, FX units, date/context/version
rejection, no-exposure classification, duplicate identity, Decimal ambient
precision independence and contract cashflows versus received cash.

Runtime: worktree-local Python 3.13.16, Windows AMD64, locked dependencies.
Broader calculation/risk/entrypoint regression and independent review are pending
at the original evidence commit. That pre-seal broader run ended with 421 passed
in 117.67s, but source changed during that run, so it is not exact final full
evidence. Complete backend regression and integration remain pending.
Logs are retained locally below ignored `.venv/wu011-*.log`.

## Independent review corrections

The first independent 23-case rerun passed, but adversarial review found three
admission defects: a rebound manifest could pair unknown source quote facts
with known derived metrics; different discount/yield conventions could be
aggregated; and a market median cohort could be incompatible with the holdings
or use a non-market source. No candidate was integrated or full run started.

Eleven added regressions first failed, then passed after the minimum corrections.
Known derived metrics now require the actual price, unit, side and basis;
contradictory typed inputs are rejected while truthful unknown WU-010 results
still retain nominal face. Aggregated yield, duration and DV01 require a common
explicit day-count, compounding, frequency, settlement and settlement-flow
inclusion basis. Incompatibility leaves dirty market value and contractual
cashflows available and makes the affected aggregate metrics unavailable; no
yield convention conversion or coupon-tenor inference occurs. Original single
inputs and calculated YTM comparisons remain preserved.

Market reference inputs now require market source identity and every applicable
holding to belong to the stated currency/type/term cohort. Incompatible scope
returns reference/control NOT_EVALUATED with
`PORTFOLIO_REFERENCE_SCOPE_MISMATCH`, while preserving the calculated weighted
YTM fact and original mode. The original positive median fixture now uses
holdings of its declared cohort; its numeric expectations and excluded-sample
assertions remain unchanged. No target or benchmark fallback was introduced.
An additional actual-settlement-date regression checks the same basis boundary.
Each review root received its first correction; no third-failure condition has
been reached. Final target result and independent rereview are recorded after
the supplementary candidate is sealed; full validation remains pending.

## Rollback and remaining boundaries

R2: an ordinary forward correction/revert isolates this calculator version and
preserves its manifest, source inputs and already published historical artifacts.
The module does not publish or recalculate history; WU-024 supplies the API and
later historical WUs publish immutable artifacts. No IRR/guaranteed return, tax,
forced sale, hardcoded target or subset-as-full result is produced. Frozen
baselines/manifests, `.gpt-codex` and research remain unchanged. Source/release/
deployment Gates are NOT RUN; server deployment remains NOT AUTHORIZED.
