# WU-005 account facts contract

WU-005 introduced equity/gold manual holdings and current DCA. The bond and cash
extensions are documented below. This protocol saves ACCOUNT FACT, with no public
metadata, NAV, valuation, transaction ledger, orders or scheduler.
All data examples in the tests are synthetic.

## Exact values and identity

FundInstrument is UUID + unique `fund_code` + server UTC `created_at`. Codes are 1–32
uppercase ASCII alphanumeric/dot/underscore/hyphen characters, beginning alphanumeric.
This is user-confirmed account identity, not manager/benchmark/share-class/currency metadata.

Holding is UUID + protected owner/fund + immutable module/bucket + created_at/archived_at.
The unique identity is owner/fund/module. Multiple fund products may share an equity bucket.
Modules: `equity`, `gold`. Equity buckets: `sp500`, `nasdaq100`,
`china_low_vol_dividend`. Gold bucket must be null. Identity classification never follows
strategy targets and cannot be silently changed through a fact revision.

Numbers use WU-003 DecimalValue/ScaledInteger and signed int64 bounds:

```json
{"value":"12.345678","unit":"fund_units","scale":6}
{"value":"1000.25","unit":"CNY","scale":2}
```

Units use scale 6, account reporting money uses CNY minor-unit scale 2. Values must be
nonnegative; zero units/cost are accepted. Decimal text/integer inputs canonicalize exactly;
floats, bools, excess precision, non-finite values, overflow and mismatched units are rejected.
SQLite financial columns are INTEGER, with type guards. ORM revisions validate integers
before Django can coerce a float to int. No market value, P/L or return is calculated.

## Pending facts

No pending: `{"kind":"NONE"}`. Otherwise:

```json
{
  "kind":"AMOUNT",
  "value":{"value":"123.45","unit":"CNY","scale":2},
  "included_in_total_cost":"UNKNOWN",
  "included_in_cash":"UNKNOWN",
  "attribution":"UNKNOWN"
}
```

`kind` is AMOUNT or UNITS; UNITS uses fund_units scale 6. Neither can contain both.
The two inclusion flags are YES/NO/UNKNOWN, attribution is HOLDING/CASH/UNKNOWN/CONFLICT.
Typed fields persist separately from settled units/total cost. UNKNOWN/CONFLICT attribution,
UNKNOWN inclusion, both inclusions YES, or attribution inconsistent with the inclusion flags
persists CONFLICT. Nothing is inferred, cash is never deducted, pending units are never
fabricated. No cross-module cash reference is introduced before WU-007.

## Candidate and explicit operations

Preview request has exactly `candidate`, `base_revisions`, `base_generation`.
Candidate v1 has exactly:

```json
{
  "schema_version":1,
  "module":"equity",
  "period":"2026-09",
  "as_of":"2026-09-30",
  "changes":[],
  "carry_forward":[],
  "dca_changes":[]
}
```

`period` is canonical monthly YYYY-MM, `as_of` is an explicit ISO business date,
`confirmed_at` is server UTC. These three values are independent.
At least one explicit operation is required. Omitted identities are UNCHANGED.
At most 100 entries per collection, 200 bases and 32768 request bytes; duplicate JSON keys
and unknown fields are rejected. Operation lists sort by canonical UUID before hashing.

- CREATE holding: operation, client-provided new holding_id UUID, fund_code, bucket,
  units, total_cost, in_transit. Client UUID does not create any record during preview.
- REVISE holding: operation, holding_id, units, total_cost, in_transit. Identity stays fixed.
- Carry selection: holding_id, confirmation_id, include_dca boolean. Source is the current
  holding revision's earlier-period confirmation. DCA inclusion copies the current plan
  only if its source confirmation is from an earlier period.
- DCA CREATE/REVISE: operation, holding_id, amount, frequency, active boolean, effective_date.
  Frequency is `{"schema_version":1,"kind":"DAILY|WORKDAY|WEEKLY|MONTHLY"}`.
  `WORKDAY` is eligible only on verified fund subscription-open dates. Other cadences
  retain their existing schedule semantics; no arbitrary cron or next order is stored.
- ARCHIVE is accepted only by the two archive routes, with exactly operation + holding_id.

Each touched existing holding must have an exact base entry:
`holding_id: {"holding_revision":"UUID","dca_revision":"UUID or null"}`.
Both current leaves are checked even when only one is changed. New identities must not have
bases. Missing/extra bases are rejected. No independent holding write or unarchive route exists.

## Context, carry and preview

Context returns current facts, revision bases, last module confirmation, prior-month facts,
current DCA, archive status and draft-only carry candidates. No confirmation/revision/date
refresh or generation bump occurs. Equity and gold have independent history.

Explicit carry commit appends confirmation and selected holding/DCA revisions even when
values match. USER_MANUAL requires null carry_from; USER_CARRY_FORWARD_CONFIRMATION requires
a protected non-null parent from the actual selected holding/DCA source confirmations.
Choose the selected source with greatest published_generation (UUID breaks a generation tie
deterministically); never substitute an unrelated latest module confirmation. Each protected
previous_revision chain preserves its exact confirmation source. The request content hash binds all explicit selections.
Mixed manual changes and carry are accepted with USER_CARRY_FORWARD_CONFIRMATION source_kind.

Preview returns canonical candidate, bases/generation, full old/new summary, high_impact,
content_hash, preview_id, expires_at, preview_binding and challenge. It creates no business
rows and does not bump generation. Cost changes on existing holdings always require review
until a reviewed configurable large-change threshold exists. Zero units and archive always
require review. Initial positive-unit creation does not receive a fictional cost threshold.

Both tokens use PAM_SECRET_KEY + stdlib HMAC-SHA256, with separate preview/high-impact purposes.
They bind operation purpose, preview UUID, module, period, as_of, candidate hash, all base
revisions hash, generation, schema, high-impact hash, owner, HMAC session fingerprint and
expiry. They carry no raw session ID or economic payload. TTL is 600 seconds; expired
bindings return 409 PREVIEW_EXPIRED, including expired replay, and never silently refresh.
An independent challenge field carries the signed high-impact response; confirmed=true
cannot substitute for it.

## Commit, history and archive

Commit request has exactly preview request fields plus preview_id/content_hash/
preview_binding/challenge. The HTTP Idempotency-Key header is mandatory (1–128 safe ASCII
characters). Candidate/schema/hash/signature are revalidated; the root BEGIN IMMEDIATE
transaction checks persistent idempotency and preview consumption, expiry after lock wait,
current bases/archive status and generation before saving facts.

One transaction performs one generation CAS bump, AccountConfirmation insert, explicit
HoldingRevision/DCAPlanRevision inserts, old/new CoreAudit inserts and optional archive
state update. Any failure rolls everything back. Short writes use WU-003's bounded
DB-only retry (maximum 3 attempts on SQLite lock errors only).

AccountConfirmation stores UUID, owner, module, period, as_of_date, confirmed_at, source_kind,
carry_from, schema_version, content_hash, preview_id, idempotency_key, request_hash,
published_generation and purpose. Unique owner/key and globally unique preview consumption
are persistent. Semantic hash binds preview/candidate/bases/generation/owner/purpose; canonical
key or numeric spelling changes do not change the semantic request.

HoldingRevision inherits AcceptedRevision UUID/ref/previous/UTC date provenance, adds
protected holding/confirmation, exact settled/pending fields, conflict_status and operation.
DCAPlan is UUID + protected one-to-one holding + created_at; revisions add protected plan/
confirmation, amount_minor, typed frequency version/kind, active and effective_date.
Each revision table has one root per identity and one successor per predecessor; database
guards reject self/cross-identity/backwards-generation links. Current resolution selects the
unique leaf; accepted history is never updated.

Same key + same semantic request returns the original immutable confirmation result (200),
with no extra revisions/audit/bump. Different semantic request or consumed preview/new key
returns 409. Expiry and owner/session binding remain enforced on replay. Historical response
archive status derives from that revision; later archiving cannot change a replay's result.

Archive is always a high-impact preview/challenge flow. It appends an ARCHIVE holding revision
with unchanged economic values, appends inactive DCA revision when a plan exists, writes audit,
sets archived_at atomically and bumps generation once. History remains available. It creates
no sell/redemption/proceeds fact. Ordinary confirmation cannot reactivate archived identity.

CoreAudit is the WU-003 reference-only schema: CREATE/REVISE/ARCHIVE, entity, old/new revision,
UTC timestamp, actual confirmation UUID and preview challenge UUID when required. No economic
payloads or secrets are logged or copied into audit payloads. Audit references reach immutable
facts with concrete protected FKs back to identity and confirmation.

## Routes and status codes

All routes are owner-session-only; all POST routes use real CSRF. Existing error envelope
and strategy metadata are reused. No bearer authentication, CORS wildcard, upload or URL input.

| Method | Route | Success |
| --- | --- | --- |
| GET | /api/v1/manual-confirmations/context/ | 200 |
| POST | /api/v1/manual-confirmations/preview/ | 200 |
| POST | /api/v1/manual-confirmations/commit/ | 201, replay 200 |
| POST | /api/v1/holdings/{id}/archive/preview/ | 200 |
| POST | /api/v1/holdings/{id}/archive/commit/ | 201, replay 200 |

400 invalid schema/value/classification/key; 403 owner/session/CSRF rejection; 404 unknown
identity; 405 wrong method; 409 stale revision/generation, archived edit, content/signature/
challenge conflict, invalid carry source, idempotency conflict, consumed/expired preview;
415 non-JSON input; 503 persistence/auth unavailable.

Migrations: accounts.0001_initial creates exactly the six account tables and constraints;
accounts.0002_account_guards installs SQLite immutable/type/chain/archive guards.
accounts.0003_confirmation_carry_guard adds the manual/null and carry/non-null insert guard,
retaining all original tables, rows and triggers. Its migration state uses the equivalent
strict check; SQLite tables are not rebuilt. Existing inconsistent accepted history makes
the migration fail for reviewed forward repair; it is never silently rewritten. Application
startup never migrates. Data recovery is a reviewed forward repair preserving accepted history,
not destructive reverse/drop. Unit tests verify upgrade from actual WU-004 schema, existing
auth/session/rate-limit/core/strategy preservation and process-restart reads/idempotent replay.

# WU-006 bond extension

Bond account facts use separate `BondInstrument`, `BondHolding` and append-only
`BondHoldingRevision` tables. Code is a bounded `[A-Z0-9][A-Z0-9._-]{0,31}` account
identity, with no inferred issuer, type, term, price or market availability.
Owner+instrument remains a stable identity after archival. All FKs use PROTECT.

The existing five manual-confirmation/archive routes accept `module=bond`.
CREATE carries `operation`, `holding_id`, `bond_code`, `quantity`, `total_cost`;
REVISE omits `bond_code`. The shared envelope still requires `dca_changes=[]`;
carry selections require `include_dca=false` and bases require `dca_revision=null`.
Unknown fields at every level are rejected. No other write routes exist.

Quantity is one of the following closed schemas (synthetic examples):

```json
{"basis":"DIRECT_FACE_AMOUNT","face_amount":{"value":"1250","unit":"CNY","scale":2}}
```

```json
{"basis":"UNITS_CONVERSION","face_amount":{"value":"1250","unit":"CNY","scale":2},"original_units":{"value":"2.5","unit":"bond_units","scale":6},"face_value_per_unit":{"value":"500","unit":"CNY","scale":2},"unit_source":{"kind":"USER_MANUAL"}}
```

Face amount, total cost and per-unit face value are nonnegative signed-int64 cents,
scale 2: maximum CNY `92233720368547758.07`. Original units are nonnegative
signed-int64 millionths, scale 6: maximum `9223372036854.775807`. Fractional
original pieces are allowed. Float/nonfinite/overflow and unrepresentable extra
precision are rejected; representable trailing zeros do not require rounding.
The conversion product must equal canonical face exactly; subcent results are
rejected. Python uses integer products; SQL decomposes the product into bounded
integer terms so legal large values never rely on SQLite REAL. Face/cost are
balance facts; neither is a price or an input to valuation calculations.

Direct input stores NULL original units, per-unit value and source. Conversion
requires explicit USER_MANUAL basis plus `unit_source_confirmation` PROTECT FK;
that confirmation identifies the owner and when the unit was supplied. Explicit
manual changes reference the new confirmation; carry/archive preserve the original
unit-source confirmation and previous-revision chain. No default CNY 100 exists.

All modules share the existing 600-second owner/session HMAC binding, challenge,
persistent idempotency/preview consumption, reference-only CoreAudit and exactly
one transactional generation CAS. Zero face, archival and any existing total-cost
change require challenge. Initial cost alone does not. Monthly confirmation and
multiple immediate balance revisions within the same period are supported.
Multi-source carry chooses the greatest-generation actual carried confirmation;
context and preview stay read-only. Current resolution is the unique chain leaf.

Forward migration `0004_bond_manual_facts` performs one transactional rebuild of
AccountConfirmation to expand the CHECK to equity/gold/bond, preserving every
column of every old row. It requires the published guards, captures/restores all
SQLite triggers (including custom/cross-table triggers) and custom indexes, then
verifies rows, generation, trigger definitions, integrity and FKs. The existing
0003 source invariant is now also represented by the rebuilt CHECK. `0005_bond_guards`
protects new identities/chains/conversions/archives. Failed restore rolls back the
entire migration. Published 0001/0002/0003 remain unchanged. Startup never migrates.

Public bond names/contracts/quotes and financial calculations belong to later WUs.

## WU-007 cash facts

CashPosition is a completely immutable UUID/owner/initial-cash-kind/created-at identity.
Multiple positions can have the same business category. The closed kinds are
EMERGENCY (Ce), INVESTMENT (Ci), and PENDING_ALLOCATION (Cp). No archive or deletion
exists; an explicitly confirmed zero balance describes an empty entry.

CashPositionRevision appends the current cash category, optional free-text account/storage
description (up to 160 characters), amount, currency, intended asset, business date,
confirmation and previous revision. Amount uses the existing exact nonnegative
CNY scale 2 protocol, stored as signed-int64 integer cents; zero is allowed.
Currency is explicitly required and currently only CNY is accepted. No FX or
minor-unit semantics for another currency are inferred.

Only Pending may have intended_asset. It is null or the closed structure
`{asset_class: equity|bond|gold, equity_bucket: sp500|nasdaq100|china_low_vol_dividend|null}`.
Equity requires one bucket; bond/gold require null. It is a description of planned
use: Pending remains physical cash, without holding/strategy/DCA changes or deductions.
Fund in-transit attribution is neither inferred nor automatically reconciled.

The three existing manual-confirmation routes accept module=cash. CREATE requires
operation, position_id, cash_kind, amount, currency and intended_asset; REVISE may
include a new cash_kind. Both operations may include storage_label. The shared outer
envelope is unchanged and dca_changes must be [].
Bases use `{position_id: {cash_revision: UUID}}`; carry selections use
`{position_id, confirmation_id}`. Responses name cash_positions and do not disguise
cash as a holding or DCA plan. Both holdings archive routes reject module=cash
before resolving an identity, including UUID collisions with other modules.

Context and preview are read-only. Explicit monthly carry commits create a new
confirmation/revision even for unchanged balances. Confirmation-level carry_from
is the greatest-generation actually selected source; the revision chain preserves
each precise source. Other modules keep their dates and revisions.

Every existing amount change, including a reduction to zero, requires
CASH_AMOUNT_CHANGE_REVIEW_REQUIRED through the existing owner/session-bound,
600-second HMAC challenge. Initial CREATE (including zero) and amount-unchanged
intended-only edits do not acquire a fabricated amount threshold. The shared
short transaction retains persistent idempotency, preview consumption, generation
CAS and reference-only CoreAudit; it does not contain amount or intended-use details.

Forward migrations 0006/0007 extend AccountConfirmation to equity/gold/bond/cash,
create the two cash tables, and add immutability/chain/classification guards.
No prior migration is edited. The SQLite rebuild preserves every old table's
columns and rows, every trigger (including operator/cross-table triggers), every
explicit index, and generation; failures roll back the migration.

No total, strategic weight, allocation, coverage-month or data-status calculation
is provided here. Those consumers belong to later WUs. No banking, credentials,
imports, automatic confirmation, transfers, orders or notifications exist.
