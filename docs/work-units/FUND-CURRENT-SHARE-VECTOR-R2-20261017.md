# Phase A R2 current share vector — unreviewed candidate

**Complete current share vector remains UNRESOLVED. Phase B is NOT_PERFORMED and readiness is NOT_READY.**

R1 is rejected reference evidence only. No R1 candidate summary is used as an input ceiling. All 78 inherited records remain intact, and class directories plus legal sections are independently reconciled.

## Recomputed counts

- TARGET_PARENT_FUNDS = 23
- SP500_PARENT = 6
- NASDAQ100_PARENT = 17
- PRIOR_KNOWN_SHARES = 78
- CURRENT_ACTIVE_EXACT_SHARES = 79
- NEWLY_DISCOVERED_CURRENT_SHARES = 1
- TERMINATED_PRIOR_SHARES = 0
- SHARE_IDENTITY_CONFLICTS = 0
- PARENTS_CLOSED_EXACT = 14
- PARENTS_CLOSED_CURRENT_HISTORY_PARTIAL = 6
- PARENTS_UNRESOLVED = 3
- SHARES_WITH_EXACT_EFFECTIVE_FROM = 70
- SHARES_WITH_EFFECTIVE_DATE_UPPER_BOUND_ONLY = 9
- SHARES_WITH_EFFECTIVE_DATE_UNRESOLVED = 0
- DATE_STATISTICS_DENOMINATOR = CONFIRMED_CURRENT_ACTIVE_EXACT_SHARES_ONLY
- ADDITIONAL_LEGAL_SHARE_RECORDS = 4
- ADDITIONAL_EXACT_CODES_CURRENT_STATUS_UNRESOLVED = 2
- LEGAL_SHARE_RECORDS_CODE_UNRESOLVED = 2
- ADDITIONAL_LEGAL_RECORDS_DATE_UNRESOLVED = 4
- CURRENT_TARGET_IDENTITY_DRIFT = 0
- CURRENT_TARGET_IDENTITY_DRIFT_SCOPE = No current index-family drift observed in all 23 own legal documents; current ETF names/statements retained, historical exact ETF codes are not claimed freshly revalidated.
- COMPLETE_CURRENT_SHARE_VECTOR = UNRESOLVED
- PHASE_B_INPUT_IDENTITY_SUFFICIENT = NO
- PHASE_B_READINESS = NOT_READY
- PHASE_B_STATUS = NOT_PERFORMED
- INDEPENDENT_ACCURACY_REVIEW = PENDING_FRESH_REVIEW
- CANDIDATE_APPROVAL_STATUS = UNREVIEWED_CANDIDATE
- NETWORK_REQUESTS = 163
- FAILURES = 2
- EMPTY_HTTP_200_BODIES = 3
- HTTP_REDIRECTS = 3
- REUSED_R1_REQUEST_RECEIPTS = 237
- RETRIES = 0
- THIRD_PARTY_SOURCES_USED = 0
- FINANCIAL_LOGIN_USED = NO

The 70 exact and 9 upper-bound statistics apply only to the confirmed current exact share set. 4 additional legal records remain explicitly unresolved and are present in the vector, parent and date outputs. They are not silently dropped or counted as confirmed active.

## Parent completeness

| Parent | Current exact codes | Closure | Basis |
|---|---|---|---|
| 000834 | 000834, 008971 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 007721 | 007721, 007722, 022523 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 015299 | 015299, 015300, 015518 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | MULTI_DOCUMENT_COMPLETE_ENUMERATION |
| 016055 | 016055, 016056, 016057, 016058, 024237 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 016452 | 016452, 016453, 021000 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 016532 | 016532, 016533, 016534, 016535, 021838 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 017028 | 017028, 017030 | UNRESOLVED | UNRESOLVED |
| 017641 | 017641, 017642, 017643, 019305 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 018043 | 018043, 018044, 022525 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 018064 | 018064, 018065, 018066 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | MULTI_DOCUMENT_COMPLETE_ENUMERATION |
| 018966 | 018966, 018967, 018968, 018969, 021773 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 019172 | 019172, 019173, 019174, 019175 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 019441 | 019441, 019442 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 019524 | 019524, 019525, 022664 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 019547 | 019547, 019548 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 019736 | 019736, 019737 | UNRESOLVED | UNRESOLVED |
| 040046 | 014978, 040046, 040047, 040048 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | MULTI_DOCUMENT_COMPLETE_ENUMERATION |
| 050025 | 006075, 013425, 013499, 018738, 050025 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 160213 | 160213 | UNRESOLVED | UNRESOLVED |
| 161125 | 003718, 012860, 012861, 161125 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 161130 | 003722, 012870, 012871, 161130 | CLOSED_EXACT | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 270042 | 000055, 006479, 006480, 021778, 270042 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | CURRENT_PROSPECTUS_EXPLICIT_COMPLETE_SHARE_SECTION |
| 539001 | 012751, 012752, 012753, 023422, 539001 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | MULTI_DOCUMENT_COMPLETE_ENUMERATION |

## Sentinel conclusions

- 019736: current RMB A/C 019736/019737 confirmed. Original official offering assigns USD spot A=019738 and C=019739, but expressly did not offer USD initially. Current legal settings retain the USD categories; current operative activation/nonactivation is unproven. HTTPS TLS and public product-directory HTTP403 are technical gaps, not absence evidence. Parent UNRESOLVED.
- 040046: RMB A 040046, RMB C 014978, USD cash A 040047 and USD spot A 040048 confirmed. The specific current legal clause says C currently only has RMB, qualifying the broad currency definition. Current vector closed; C exact historical inception remains partial.
- 015518: current exact A USD SPOT, not FORM_UNRESOLVED. Its own summary and 2022 first business announcement bind the code/form. Exact independent legal inception remains unknown; positive existence bound 2022-04-20 and operational opening 2022-04-21 are separate. Parent 015299 has A/C RMB plus A USD spot; current law expressly leaves C USD unopened.
- Other unresolved parents: 017028 A/C USD spot exact code and current activation unresolved; 160213 lacks an explicit exhaustive current category statement despite corroborating singleton observations.
- 539001: the broad A/C/D currency definition is qualified by the specific D creation notice: D only RMB, code023422, effective2025-02-12. The complete date-bounded subsequent change directory is retained.

## Date and target interpretation

A code’s continuous inception is separated from later A designation, renaming or ETF transformation. Later class dates are never borrowed from the parent. Upper bounds are never copied into exact inception. Purchase opening dates are not automatically inception dates. Per-share evidence and searches are in the effective-dates artifact.
All 23 own legal documents were checked for current index family and, when applicable, target ETF statements. No index-family drift was observed. This does not claim that every inherited exact ETF code has been freshly revalidated; current statements and this limit are explicit in each parent record.

No direct-sales eligibility, current purchase status/limit, NAV, fee calculation, adapter or scheduler work is performed. Runtime and all SOURCE01 contracts remain outside this additive research revision.

Independent review is pending. The worker does not equate history-partial closure with reviewer acceptance or Phase B admission.
