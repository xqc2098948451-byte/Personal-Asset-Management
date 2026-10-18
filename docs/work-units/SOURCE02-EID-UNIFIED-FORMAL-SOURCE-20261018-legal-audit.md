# EID legal extraction audit

Local-only extraction. No network operations. Frozen business values are excluded from parsed outputs.

Request manifest SHA256: 0266940b745efa0391e5552170f65c53ede7982f75c4ea853e69efc9b6f25c59. Records: 238.

Verified unique EID response bodies: 204. PDF bodies: 107. XBRL HTML summaries: 3. Matched prospectuses: 21 parents.

Every emitted PDF quote is independently re-extracted from the referenced physical PDF page with pypdf and matched after NFKC/whitespace normalization.
XBRL HTML summaries are parsed from hash-verified original HTML with BeautifulSoup, after removing script/style nodes. HTML evidence has no physical PDF page and is never labeled as PDF evidence.
No parent-only code inheritance, no manager-host evidence, no global classification-code-to-currency inference.
Document publication/catalogue dates are distinct from legal effective dates. Unknown dates remain null.

| Field | EID supported | Required |
|---|---:|---:|
| LEGAL_IDENTITY | 79 | 79 |
| TARGET_INDEX | 79 | 79 |
| TARGET_ETF_RELATION | 79 | 79 |
| SHARE_CLASS | 79 | 79 |
| CURRENCY | 79 | 79 |
| MANAGER_IDENTITY | 79 | 79 |
| DIRECT_SALES_ELIGIBILITY | 58 | 79 |

Missing reason counts: {"NO_DIRECT_SALES_FIELD_IN_EID": 4, "SEMANTICS_AMBIGUOUS": 17}

| Share code | Field | Reason within checked EID evidence |
|---|---|---|
| 003718 | DIRECT_SALES_ELIGIBILITY | NO_DIRECT_SALES_FIELD_IN_EID |
| 003722 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 012860 | DIRECT_SALES_ELIGIBILITY | NO_DIRECT_SALES_FIELD_IN_EID |
| 012861 | DIRECT_SALES_ELIGIBILITY | NO_DIRECT_SALES_FIELD_IN_EID |
| 012871 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 016452 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 016453 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 017028 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 017030 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 018966 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 018967 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 018968 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 018969 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 019736 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 019737 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 021000 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 021773 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 040047 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 040048 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 160213 | DIRECT_SALES_ELIGIBILITY | SEMANTICS_AMBIGUOUS |
| 161125 | DIRECT_SALES_ELIGIBILITY | NO_DIRECT_SALES_FIELD_IN_EID |

Limitations: The extractor is conservative about exact-code currency and class binding. A named common prospectus is shared only with exact EID-bound classes explicitly present in that prospectus. Direct-sales qualification is separate from current availability/status. A negative restricted to the direct center is not promoted to an exclusion of all manager-owned electronic channels. Huaan's amount paragraph contrasts electronic systems and direct institutions, while its broader direct-institution list includes electronic platforms; that local scope ambiguity is retained instead of asserting an all-channel negative. ETF names/codes are parsed from EID bodies only, including a report's named target-fund basic information plus its exact-share table when corroborated by current share summaries. This is an extraction candidate, not the independent-review verdict.
