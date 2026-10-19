# Direct CSRC EID final identification implementation plan

> Execute inline as explicitly requested; one fresh independent reviewer after the worker completes. No manager-site queries, push, merge, runtime changes or historic evidence rewrites.

**Goal:** Directly query each of the fixed 1,715 codes at EID and preserve an auditable, cutoff-aware seven-way partition.

**Architecture:** One resumable anonymous serial collector writes append-only request receipts and raw responses. An offline deterministic adjudicator binds exact-code identities to cutoff-relevant EID legal evidence. New artifacts are limited to this work-unit prefix.

**Tech Stack:** Python 3.13, httpx, standard-library CSV/JSON/HTML parsing, local Git.

**Spec:** User attachment `C:/Users/xqc/.codex/attachments/e234e6fd-7819-404a-8ee6-6981221eab21/已粘贴的文本.txt`.

## Constraints and scope reassessment

- Fixed main `a949d88ca81d8994a033aa795a80c85876ac7181`; parent reconciliation `d03bedef805655e271788a38545c2941b22cac3f`; cutoff 2026-06-30.
- Exact input blob SHA256 `eeaff04aecc955cd2e255246c6e9cbe079df4635679937cfdc05c9b48b33e8e1`.
- External fund domain only eid.csrc.gov.cn. Anonymous GET, no environment proxy, no cookies/auth, no automatic redirects, public DNS/peer only, normal TLS verification.
- Single root requester; minimum **end-to-start 5.1 seconds** across requests and restarts. Four attempts maximum per logical query, with backoff; auth/challenge responses stop the source path. No parallel EID requests.
- This explicit 1,715-code authorization prospectively supersedes earlier self-set 2,000-body research review point for this exact one-off pass. Historical limits and receipts remain unchanged. Initial plan bounds: 1,754 exact fund queries (input + Known39), up to 1,754 interim catalog queries where necessary, up to 1,754 detail reads, two bounded body requests per selected legal report, and at most one additional historical/catalog path per unresolved code; three retries maximum. Reassess actual work at each phase boundary and before any unplanned expansion. No request is justified merely by remaining headroom.
- Exact-code returned rows only. fundId, uploadInfoId and report ID stay separate. Multiple identities or unresolved cutoff/name conflicts remain insufficient.
- No-information requires successful empty registry AND reasonable exact-code report path; failures remain technical. Benchmarks alone and absent index language never prove active identity.
- Full SP500/Nasdaq100 only; preserve feeder/wrapper precedence and EID-only target ETF chains. Existing evidence may supplement but never replace the fresh direct query of every input code.

## Review focus

1. HTTP-200 application errors, challenges, malformed JSON and empty successful catalogs have distinct outcomes.
2. A current EID short name is not silently promoted to a cutoff legal name.
3. An underlying ETF introduction never supplies its own code/type/channel to the wrapper.
4. Other SP/Nasdaq variants and benchmark references cannot become targets.
5. Interrupted attempts cannot disappear, duplicate on restart, or violate throttle.

## Tasks

- [ ] Validate fixed Git input, preserve request scope and acquire exact-code pilot responses.
- [ ] Run resumable route-ordered B/C/D/F/E/G registry pass for every code and same-query Known39 controls.
- [ ] Read only necessary metadata/detail/legal HTML; close sufficient cases promptly and preserve all unresolved/conflicting cases.
- [ ] Generate results, subsets, raw-evidence/requests manifests, controls, summary/report and deterministic verifier with hashes.
- [ ] Verify all 1,715 codes, seven-way conservation, positive proof for every exclusion, Known39/159 and actual request timing/hash integrity.
- [ ] Obtain fresh independent accuracy review of at least the 15 user-required checks; resolve findings, commit locally and return to owner.
