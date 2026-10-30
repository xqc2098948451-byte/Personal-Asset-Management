# All Confirmed Sources Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Execute the Owner-authorized scope continuously; do not repeat approval of existing source/cadence choices.

**Goal:** Activate previously confirmed fund/bond sources with real collection, persistence and UI status while retaining the actual trial month.
**Architecture:** Existing adapters/publishers and six-handler ALL_CONFIRMED trial flavor; exact scope amendment preserves original lifetime, collection reports distinguish real wire results, closed market backups grow only to the required current dependency graph.
**Tech Stack:** Existing Django/SQLite/Python, APScheduler, Vue/TypeScript, existing age; bounded Chromium/CDP only if required for same-query quote evidence.
**Spec:** `docs/superpowers/specs/2026-10-30-all-confirmed-sources-design.md`.

**Checkpoint 2026-10-30:** Tasks1–5 implemented, targeted-tested and independently reviewed including scoped fixes; do not reimplement or repeat those suites. Task6 native operation remains PENDING. Exact evidence is in `D:/Asset Manage/wu042-all-confirmed-sources-20261030/engineering-checkpoint.json` and the domain final reviews. Fixed root-owned browser is `/opt/pam-wu042/chromium-1248`; temporary profiles remain in private data. Admin preparation staged, awaiting actual Owner execution. Original trial S/E unchanged.

## Global Constraints

OriginalS/E/rawGCoff/private2GiB/code4GiB/common99299+sole161/no shutdown/production/newfee/full-suite. UDR00608–19/hour/max12/source/lowerlimits; preserve prior data and audits. Source scopes26mandatoryNAV/79metadata+constraints/ABC0002fiveclasses/7contracts; SOURCE03 absence explicit. USD optional scope unchanged.

## Review Focus

- Query/body/selected UI must refer to the same request; reject stale/future/cross-identity evidence.
- New publication and merely reconfirmed old facts retain distinct business dates.
- A failed refresh keeps last-good but never falsely advertises current success.
- New source rows/intent data must survive a fresh combined restore without restoring active work.
- Scope/code transition preserves oldS/E and configuration history, including19hour anddaily dedupe.

### Task 1: Real confirmed fund collectors and reports

**Files:** Create `backend/pam/market/confirmed_funds.py`, `eid_transport.py`, fixed catalog resource and `backend/tests/collector/test_confirmed_funds.py`; minimal changes to existing fund/universe/constraint validators/stores as required; create `collection_reports.py` shared closed report writer/reader.

**Interfaces:** `ConfirmedFundCollectors(store, owners, *, scope_checker, clock, client=None).nav/universe/constraints(context) -> JobOutcome`; `confirmed_nav_codes() -> tuple[str,...]` 26; `write_collection_report(profile, context, report)` and `read_collection_reports(profile)` in shared module. Bind catalog to original79/23/23CNY evidence, keep6manager contracts, EID onlyremaining20netnewcodes.

- [ ] RED: exactscope/encoding/date/currency/identity; real-source report vs archived import; unknown newannouncement refuses current re-publication; host floor andonebatch/hour counters.
- [ ] GREEN: smallest reviewed EID client and pure parsers ported from existing recipes; actual raw evidence and publication, no snapshot timestamp repaint.
- [ ] Focused pytest new file + immediately affected original tests only; original full baseline reused.
- [ ] Independent scoped review; Root commits after all shared ownership coordinated.

### Task 2: Bonds actual quote capture and scoped contracts

**Files:** Create `backend/pam/market/confirmed_bonds.py`, `quote_capture.py` and focused tests; minimal changes `adapters/chinabond_abc.py`, `adapters/bond_contracts.py`, `jobs/market_refresh.py` as needed. Root handles actual host browser provisioning.

**Interfaces:** `ConfirmedBondCollectors(...).quotes/contracts(context) -> JobOutcome`; `MatchedQuoteCapture(candidate, date_binding, ui_evidence)` from sameUI/query/raw identity; precise7code contracts, trustedreport fromTask1 shared module.

- [ ] RED: matched vs mismatchedUI/XHR/hash/day, anonymous fixed0002 request, missing browser/quote remainshonestfailure; exact7scope wireguards andShanghai day.
- [ ] GREEN: server sandboxed browser CDPpipe (no openeddebugport/nosandboxflag); durable SourceRefreshAttempt/budget before wire, then validated known response hash/size and RawBodyWriteIntent before filesystem archive; GETscope andexistingbusinesspublisher/enrichment reuse.
- [ ] Focused pure tests locally, native Linux persistence proof later; do not rerun the already-recorded82audit tests.
- [ ] Independent scoped review.

### Task 3: Scope amendment, cadence and runtime factory

**Files:** New `backend/pam/config/trial_sources.py`; change `trial_v2.py`, `trial_profile.py`, `jobs/trial_runtime.py`, source calendar policy as necessary; focused `tests/integration/test_trial_all_sources.py`, ops closed schema/policy. No restore code owned here.

**Interfaces:** explicitALL_CONFIRMED flavor (legacyV2unchanged); `validate_source_amendment(profile, original_start, original_lifetime)`; additive4task+NAVv3CAS preservingid/start_at/oldruns/setting; sixhandlers factories consumeTask1/2; hourlynextslot,300svaluation; newreportroot deriveddata.

- [ ] RED: originalS/E bytes retained acrossnewRC; reject omitted/forged lineage or scope; no oldstart/accept; version/idempotentCAS; sourcehour12/notpercode/19hour/skipneverfakefresh.
- [ ] GREEN: single forward amendment record + explicitlegacybranch, no generic migration engine.
- [ ] Focused tests and schema/check compile; nofullsuite.
- [ ] Independent review with actual deployment inputs later.

### Task 4: Current-market backup/restore and carry compatibility

**Files:** Extend `backup/split_market_contract.py`, `split_market.py`, `split_restore.py`, `trial_v2.py`, relevant closed export/retirement helpers; tests `test_all_source_market_backup.py`. Depends on exactTask1/2 representations; coordinate before coding.

**Interfaces:** Existing `create_split_backup`/encrypt/restore entrypoints, explicitversion dispatch; onlycurrent pointers plus trueprotection dependency closure; carry existing daily/rawreports andencrypted history viaamendment, never re-label oldcrypto/newRC. Keep32personalpoints; qualify existing pairs and an isolated currentDB clone without adding a live personal point.

- [ ] RED: universe/constraint/quote/contract/PUBLISHEDintent allnonnull source fixture; onlyPERSONAL vs combined restore, oldNAVpack compatibility, noactivejob/policy/temporaryintent, requiredrawandFK/hash; currentnotallmarket history.
- [ ] GREEN: trusted literals and topological restore, unknown owner/version rejected, originalgoodpair preserved onfailure.
- [ ] Focused SQLite tests; one necessary real-age native new-scope restore later, no repeatedfull.
- [ ] Independent review before ANYnewlivewire.

### Task 5: Existing API/UI current coverage

**Files:** existing `pam/api/equity.py`, `pam/api/bonds.py`, `pam/api/system_health.py`, frontendexistingviews/api types; newfocusedAPI/UI tests ifchanged.

- [ ] Expose oldfactdate/newcheckdate/currentpublication/sourceenabled/lastactualattempt status and candidateNAV. Preserveallcurrentinformation/layout/collapse styles.
- [ ] Failed/unknown/archived notsuccess, noamounts/logcredentials, nofinanciallogicclient side.
- [ ] TargetedAPI/UI checks only; independent review.

### Task 6: Actual execution and publication

- [ ] Root hashes exactnewcode/catalog/authority/oldstart+lifetime+acceptance/currentDBjobs+backup/unit/config preimages; independentexactoperationreview; noparallelhostoperator.
- [ ] Existing runtime naturalmonitor/guarddrain andSIGINTscheduler; clone/migrate/backup rehearsal; onlynewrootedruntimefiles, originalS/E/timer bytesremain.
- [ ] Provision sandboxed browser dependencies through bounded admin script if needed; no globalsandbox weakening, no paidservices ornewingress.
- [ ] Deploy additivejobs/cadence/lineage/newRC andactualsourceenabletimes; do not replay oldstart/recovery/source-enable scripts.
- [ ] Actualsamequeryquotes,requiredNAV,79fund/constraintchecks,7contractGETs; inspectactualDB/evidence/UI andsource failureclasses. Markindividualexceptions honestly andrepairtargeted.
- [ ] Real encrypted current-market closure restore, budgets/monitor/expiry/backup/firstjobs; update existing weeklyperiodicdriver+automation with new exactsource whilepreserving actualmonth.
- [ ] Independentwhole-delta review; ordinarymainmerge/push/freshremote check; projectstatusandcoverage ledger accurate40/44pendingremainingmonthgates.

## Execution rulings

User has explicitly selected execution of all previously confirmed sources/cadence. Do not pause for another design choice/plan approval. Preserve existing nonproduction actualmonth; changed source observation periods start at actualenabletime. Independent audits and tests do not confer live success. Host admin actions require actual privilege access; prepare concrete bounded script and request that missing execution only when necessary, continuing otherwork.
