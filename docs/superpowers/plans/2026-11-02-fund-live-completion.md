# Fund Live Completion Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans inline; one independent whole-change review and exact-native review before deployment. Owner requests relevant checks only, no full-suite rerun.

**Goal:** Complete the remaining32 CNY NAV mappings and the changed-metadata/new-announcement to persisted-current/API path for the existing79-share pool.

**Architecture:** Preserve static v1 contracts and historical captures; use versioned parsers and immutable source-backed public disclosures for current changes. Reuse three existing source jobs, cache repeated parent detail reads within a batch, and wire current/captured public constraints into existing reads and valuation.

**Tech Stack:** Existing Python/Django/SQLite/httpx, existing HTML/XML parsers, bounded PDF extraction, Vue/TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-02-fund-live-completion.md`.

## Global Constraints

- Historical79 pool preserved; current55 CNY pool +3 existing extra NAVs =58. Exclude all24 USD codes before requests and from frontend fund lists; noFX or newfund discovery.
- Three fund source jobs and valuation remain; no new permanent job/source bank, fullsuite, cleanup, crypto, fee, shutdown or S/E change.
- Current public source inputs may advance; old26/source resources and historical runs remain verifiable.
- One host mutation controller only after independent exactcode/inputs/resources/write-set/recovery review; existing monthly observation stays active.

## Review Focus

- Missing share label/unknown classification cannot borrow parent or other-currency NAV; exact-source mapping or explicitmissing required.
- A new legal-document link is not itself a changedfund identity or a permission to purchase.
- Announcement tables can split currency/class/channel and aggregate amounts; ambiguous/multi-rule text must not silently enablepurchase.
- Futureeffective, expiredtemporary restrictions, out-of-order and same-date conflicting events require deterministic dated selection.
- Dynamic records must survive backup/replay/raw protection; API must not execute a collector or rewrite oldfacts.

## Task1 — all-share NAV mappings and source semantics

Files: `market/fund_live_nav.py` (new), `market/confirmed_funds.py`, `market/eid_transport.py`, versioned NAV resource; tests `tests/collector/test_fund_live_nav.py`.

Interface: `nav_targets()` returns58 CNY typed exactcontracts; `parse_live_nav(contract, body, *, observed_on)` returns typed NAV; `parse_detail_bindings(parent, body)` yields code-bound classifications and labelled rows. Original six manager endpoints remain unchanged; noUSD fallback queries.

- [ ] Retain existing public responses and inspect each missingmapping; prove original6 and existing20 semantics before expansion.
- [ ] Write RED cases rejecting all24USD before queries, classificationlocality, missinglabel, excludedUSD, wrongcode/currency/date, duplicates/conflicts; run new focused tests and confirm expectedfailures.
- [ ] Implement versioned58 CNY contracts/parsers/request scope and once-per-parent detail reuse; preserve legacy parser entrypoints.
- [ ] Run new pure tests and existing confirmedNAV/transport/rollbackguard checks; record actual source gaps separately and commit.

## Task2 — current metadata and announcement body/events

Files: `market/fund_disclosures.py`, `market/fund_announcements.py` (new), `market/models.py`, additive migration0023, relevant collector/request code; tests `tests/collector/test_fund_disclosures.py`, `test_fund_announcements.py`.

Interface: metadata parser returns typed55-CNY-scope public facts with rawrefs; announcement parser returns exactdated constraint events with code/class/currency/channel/scope and explicitunknown reasons; publisher is immutable/idempotent and selection is clock-aware. Unknown relevantnewevents cannot present oldconstraint as freshlyconfirmed.

- [ ] Write RED cases from actualretained currentdetails and official announcementbodies, including changedlink-only, multi-currency/class, future/temporary/resumption/correction/conflict and irrelevantdocuments.
- [ ] Implement bounded anonymous officialdocument fetching and HTML/PDF body parsing; verify originaltext/table semantics visually on representativePDFs.
- [ ] Implement immutablepersistence/current selection/rawprotection and integrate existing SOURCE02/04 collectors; keep unrelatedvalidresults on per-codefailure.
- [ ] Run focusedparser/storage/negativeeffect/idempotency/migration tests and commit.

## Task3 — capture, reads, backup and actual integration

Files: `calculation/context.py`, capture modules, `api/equity.py`, `backup/split_all_sources_contract.py`, `backup/schema_compat.py`, runtimeoverlay and relatedfrontend mapping/read contracts; focused capture/API/backup/frontend tests.

- [ ] Write RED checks for exactliveconstraint capture, oldreplay, API currentname/status, current/effective dates and raw dependency closure in old/newbackup formats.
- [ ] Implement currentread/capture/backup compatibility and scope-version amendment for same3 jobs; update requiredsealedruntime files, notunrelatedfront layout.
- [ ] Run alltaskrelevant checks once and independentwholechange review; fix actualimportantfindings with RED→GREEN, retain minor limitations.
- [ ] Build exactbounded native migration/activation/recovery plan, independentlyreview it, then serialdeploy and verify actualsource rows, naturalscheduling, API/HTTPS, services/resources and originalS/E.
- [ ] Update repository status, private resume/checkpoint and observer pins with actualresults; merge/push only qualifiedwork. Keep realmissingresults and formalWU042 pending accurately reported.
