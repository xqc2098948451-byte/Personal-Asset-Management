# WU017 Bond Quotes Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans inline, then one fresh independent whole-branch review.

**Goal:** Produce the Owner-authorized reviewed WU017 implementation candidate, without integrating main.

**Architecture:** Consume only the admitted immutable ChinaBondQuoteCandidate. Publish dedicated immutable snapshot/side records, a completion marker and independent side pointers in the same transaction as existing direct body pins. Date binding is explicit; optional SOURCE06 dated facts supply maturity only. Complete synthetic calculation contracts exercise the existing solver; current production revisions retain NOT_EVALUATED.

**Tech Stack:** Existing Python 3.13, Django, SQLite, pytest, QuantLib; no dependency changes.

**Spec:** Owner execution instruction (attachment a1d85c6f-ceaf-4cde-998d-12eb0b0138b8), published BCR-007, ACR-017/018/019, IPCR-014/015/016 and WORK_UNITS.md#wu-017.

## Global constraints

- BASE=625f0e210769318659b233217b48758c1857b676; branch wu017-abc-bond-market-quotes-20261022.
- No live ChinaBond request, wire schema/transport/BodyStore lifecycle/admission changes, scheduler, cleanup, WU020, merge or main push.
- No fake Observation, guessed units/conventions/maturity/date, six-code whitelist or business use of non-cash fields.
- Project remains 21/44; candidate is not integration/completion.
- Development runs minimal targeted tests. Final matrix → independent review → one fresh complete backend.

## Review focus

Exact evidence/intent and candidate projection binding; date/UI/query/hash correlation; strict time and Owner policy; two price directions; exact decimal storage; independently retained sides; all-or-nothing pointers/pins; raw JSON confined to adapter; current dated facts cannot become complete conventions.

## Task 1: Normalization and calculation boundary

Files: market/bond_quotes.py, market/adapters/chinabond_abc.py (offline candidate verification only), tests/collector/test_bond_quotes.py.
Consumes ChinaBondQuoteCandidate; produces DateBindingEvidence, OwnerTimezonePolicy, normalized sides and closed YTM results.

- [ ] Write failing direction/date/time/category/number/side tests; observe minimal RED.
- [ ] Implement exact normalization, five-condition gate and optional exact calculation-input solver boundary; observe GREEN.
- [ ] Cover every mandatory-contract omission and solver failure; no defaults.

## Task 2: Atomic persistence, protection and enrichment bridge

Files: market/models.py, market/bond_quote_store.py, market/bond_conventions.py, market/adapters/bond_contracts.py, migrations/0019+ and tests/integration/test_wu017_bond_quotes.py.
Consumes Task 1; produces immutable accepted business identities, protected current/fallback and WU018 queue bindings.

- [ ] Write failing disk-SQLite publication/rollback/evidence/guard/fallback/pin/enrichment tests; observe minimal RED.
- [ ] Add forward-only schema and SQLite service-capability/immutability/identity/provenance guards.
- [ ] Publish snapshot, rows, direct body pin, marker and pointers atomically. Preserve previous accepted side/date and pins.
- [ ] Bind ABC_QUOTE only to accepted WU017 SOURCE05 v2/strict-v2 identities; no generic Observation.
- [ ] Verify targeted failures only during development; normal implementation commit.

## Task 3: Frozen candidate verification

- [ ] One complete WU017 matrix plus affected retention/calculation/producer regressions.
- [ ] Fresh independent code/business/security whole-branch review; resolve material findings by ordinary commits.
- [ ] On exact final reviewed candidate run one complete backend regression; retain actual counts/skips/exit.
- [ ] Ordinary branch push, verify clean branch and remote SHA; return required Owner key/value receipt and stop.

## Execution rulings / progress

- Native worktree creation returned Not a git repository because the chat root is the parent directory. Used ordinary git worktree at the actual repository with the exact requested branch and base.
- Existing governance is MANUAL_GIT_GOVERNANCE; archived .gpt-codex state is not an execution gate.
- Owner supplied frozen design and explicit implementation authorization; no redundant design approval stage.
- Persist exact numbers as canonical decimal text, avoiding SQLite NUMERIC affinity precision loss.
- WU010 calculate_single_bond deliberately only evaluates CLIENT_SELL. Both sides therefore call its existing side-neutral QuantLib solve_ytm boundary with the correct typed side, without relabeling buy as sell or duplicating an algorithm.
- Ruling: persist a minimal guarded BondQuoteRefreshState so empty/failure fallback provenance survives a new reader/process; it carries query context and attempt time only, never a fabricated business quote/date.
- Ruling: pin both the SOURCE05 quote body and any accepted SOURCE06 maturity input body under the existing owner protocol. Preserve all accepted history conservatively; no automatic release path.
- Task 1: complete. Initial normalizer RED observed; 46 first cases GREEN; complete-contract RED (wrong RevisionRef attribute) corrected and both-side analytic zero-coupon vector GREEN; immutable nested provenance and inconsistent settlement RED/GREEN.
- Task 2: implemented. Linux publisher missing capability RED observed. Atomic publication, injected rollback stages, one-sided fallback, bridge, owner-scope and query reuse tested with minimal selections. Refresh durability and maturity-input pin gaps reproduced and corrected. Full matrix/review/full backend receipts will be retained outside the frozen candidate.
- Verification correction: the historical strict-v2 migration test used the latest migration as its 0018 endpoint. Bind that assertion to 0018, then additionally verify that 0019/0020 preserve every preexisting trigger and historical row. SQL staging adversarial tests also exposed NULL-query three-valued logic and a missing manifest source-binding check; both are now explicitly fail closed.
- Independent review of 0128266 found two P2 issues: SOURCE06 identity-conflict selection was bypassed, and category-conflicting optional enrichment rejected safe prices. Reuse the existing offline WU018 selector/readiness, downgrade unreliable enrichment only, verify selection again inside publication, and retain safe prices when an optional original is unavailable. Four new adversarial regressions were RED before the fix; six affected tests then passed. The P3 side-fallback reason is now NO_CURRENT_NEW_QUOTE_FOR_SIDE. Final exact-head matrix and a new fresh independent review remain required before the sole full backend run.
- The final pre-full migration audit found the older V19 graph test also pinned the leaf to 0018. Its two cases were RED; require one forward graph leaf descending from 0018 instead, preserving its provenance/no-backfill and original five intent-trigger assertions. No historical migration or lifecycle code changes.
- The second independent review found the existing-snapshot PUBLISHED branch left durable refresh state unchanged after a failure/empty refresh. Two explicit RED regressions cover both interleavings; the idempotent branch now atomically records the successful attempt while retaining the same snapshot, prices, dates, sides and body pins. Full backend remains unrun until final review PASS.
- The exact-head full backend run on 9a3b1c3 exposed a historical authentication schema allowlist that omitted the five new WU017 tables. A standalone reproduction failed at the exact table-set assertion; file-backed SQLite, DELETE journal mode and foreign keys had already passed. Add only those five explicit table names, retaining the closed-world assertion. The same standalone test then passed. Preserve the first full attempt as failed evidence; any further complete run requires resolving the Owner's ONE-run limit.
- A search for the same historical schema assumption found the account/DCA regression also globally forbade any table containing bondquote. Its targeted reproduction failed only after all DCA/strategy value and history assertions passed. Require exactly the five admitted WU017 quote tables and exempt only that explicit set from the historical forbidden-table check; keep all account tables, DCA, strategy and other forbidden-table assertions intact.
