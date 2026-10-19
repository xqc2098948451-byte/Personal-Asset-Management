# GT/WJ evidence chain repair plan

Spec: FUND-DIRECT-SALES-GUOTAI-WANJIA-CLOSURE-20261018-instruction.txt.
Base: 0392e2a6ba2e68a4528f9086a6a5a4ca56427a95; business base f9528b1909f5771b1e3a529dc217c7b5a53b1ac7.
Goal: replace search-dependent discovery with exact-code official locators and close only the five authorized rows when evidence supports it.

## Design and constraints

- Execute the user's detailed design inline. All tooling and outputs stay in docs/work-units; no production imports/configuration changes.
- Scope: 017028,017030,160213,019441,019442. The other 74 rows are copied exactly from R3, including all 24 access-blocked shares. No new network for those 24.
- Official product URLs are generated directly. GT route casing is normalized for identity only; do not substitute a different host as if it were the same source.
- Non-global standard-stack addresses fail closed. Never use direct-IP, --resolve, hosts overrides, public-resolver pinning, proxies, VPN, login or WAF evasion.
- GT e.gtfund.com currently returns a benchmark address. Owner's explicitly supplied direct-channel observations can be admitted with OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE / OWNER_EVIDENCE_ADMISSION. Their actual screenshot capture time was not provided: record that fact and the instruction context, never manufacture a capture timestamp or HTTP response.
- Current status/limits require their own exact evidence. Direct-channel admission alone does not prove OPEN. 160213's page-time field must be observed; if inaccessible/missing, preserve a specific partial gap.
- Reuse SHA-verified complete historical official PDF bytes where available, extract original pages and inspect relevant table layout. Do not download an identical static PDF unnecessarily.
- Ruling after source inspection: allow the single read-only public CMS POST exactly as published in cmsPage.js (categoryId/pageNumber/pageSize), with no authentication or transaction side effect. It returned a302 error redirect, which was not followed. All other direct acquisition uses GET.
- Bounded research budget: up to 20 new ordinary official GETs across product pages, supplied PDFs and exact-code/fund official notice directories, plus at most 8 discovered public script/XHR/render dependencies. No whole-site crawl. No repeating 403/405/WAF. Redirects only after official-host and standard-address checks, and count every hop. No search before exact URLs.
- If a static page is incomplete, inspect saved scripts/embedded JSON/public official XHR or guarded rendered DOM; do not equate incomplete extraction to NO_EVIDENCE.
- Public HTTP sources are only gtfund.com/wjasset.com and their official subdomains. No third-party business evidence.
- Absence of later restrictions is never inferred from an incomplete/failed directory check. Current explicit positive fields may independently support availability; limits can remain PARTIAL separately.
- If any five target business fields change, rebuild a full 79-row revision and exact-code eligible/NAV joins. Preserve all unrelated matrix/gap records byte-equivalent in value and order.

## Execution

- [x] 1. Pin lineage and source artifacts; write failing locator regression, implement direct locator/state taxonomy, verify search is unnecessary.
- [x] 2. Admit Owner observations with honest provenance; capture normal official pages/PDFs and bounded GT later notices; inspect dynamic evidence and PDF originals.
- [x] 3. Create claim-level evidence and five independent decisions; rebuild full79, eligible/NAV, and only five shares × three allowed field groups in matrix/gaps.
- [x] 4. Verify conservation, unchanged74, exact bindings/limits, source/raw hashes and security/scope boundaries; freeze for fresh independent review.
- [ ] 5. Resolve review findings, freeze final hashes and commit locally. No push/merge. Report any remaining GT status/time/notice gaps explicitly.
