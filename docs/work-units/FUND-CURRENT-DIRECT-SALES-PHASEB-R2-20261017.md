# FUND CURRENT DIRECT SALES — GAP CLOSURE R2

{
  "RESULT": "FUND_CURRENT_DIRECT_SALES_PHASEB_R2_COMPLETE",
  "SOURCE_PHASEB_SHA": "f292a79adb8495abbe9357c5fa7ef52535eec149",
  "INPUT_ROWS": 79,
  "STARTING": {
    "UNRESOLVED": 47,
    "CURRENTLY_AVAILABLE": 7,
    "TEMPORARY_CURRENT_EXCLUSION": 23,
    "INELIGIBLE": 2
  },
  "TARGETED_UNRESOLVED": 47,
  "TARGETED_LIMIT_SCOPE": 5,
  "UNRESOLVED_REASON_COUNTS_BEFORE": {
    "NO_CURRENT_MANAGER_STATUS_SOURCE": 10,
    "DIRECT_SALES_ELIGIBILITY_NOT_PROVEN": 3,
    "SHARE_NOT_FOUND_ON_CURRENT_STATUS_PAGE": 2,
    "CURRENT_OFFICIAL_SOURCE_ACCESS_FAILURE": 16,
    "PURCHASE_STATUS_AMBIGUOUS": 12,
    "PERSONAL_VS_INSTITUTIONAL_SCOPE_AMBIGUOUS": 0,
    "DIRECT_VS_DISTRIBUTION_CHANNEL_AMBIGUOUS": 0,
    "USD_OR_SPECIAL_SHARE_SCOPE_AMBIGUOUS": 4,
    "OFFICIAL_SOURCE_CONFLICT": 0,
    "OTHER": 0
  },
  "FINAL": {
    "UNRESOLVED": 29,
    "CURRENTLY_AVAILABLE": 20,
    "TEMPORARY_CURRENT_EXCLUSION": 28,
    "INELIGIBLE": 2,
    "OFFICIAL_CURRENT_POSITIVE": 20,
    "NO_CURRENT_RESTRICTION_PUBLISHED": 0
  },
  "BY_TARGET": {
    "SP500": {
      "CURRENTLY_AVAILABLE": 4,
      "TEMPORARY_CURRENT_EXCLUSION": 8,
      "INELIGIBLE": 0,
      "UNRESOLVED": 9
    },
    "NASDAQ100": {
      "CURRENTLY_AVAILABLE": 16,
      "TEMPORARY_CURRENT_EXCLUSION": 20,
      "INELIGIBLE": 2,
      "UNRESOLVED": 20
    }
  },
  "LIMIT_SCOPE": {
    "FULLY_RESOLVED": 2,
    "PARTIAL": 3,
    "UNRESOLVED": 0
  },
  "CURRENT_ELIGIBLE_EXACT_SHARES": 20,
  "ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01": 3,
  "ELIGIBLE_SHARES_NEED_NAV_SOURCE": 17,
  "NAV_NEXT_INPUT_ROWS": 20,
  "SOURCE02_BUSINESS_UNIVERSE_STATUS": "PARTIAL",
  "SOURCE02_STATUS": "NOT_PASS",
  "NETWORK": {
    "NETWORK_REQUESTS": 56,
    "FAILURES": 10,
    "REDIRECTS": 3,
    "RETRIES": 0,
    "SEARCH_LOCATOR_QUERIES": 19,
    "THIRD_PARTY_SOURCES_USED": 0,
    "FINANCIAL_LOGIN_USED": "NO",
    "COMPLETE_VALID_RETAINED_PAGES_REDOWNLOADED": 2
  },
  "CONSERVATION": {
    "ROWS": 79,
    "UNIQUE_CODES": 79,
    "DUPLICATES": 0,
    "MISSING": 0,
    "EXTRA": 0
  },
  "INDEPENDENT_ACCURACY_REVIEW": "PASS",
  "BRANCH": "fund-current-direct-sales-phase-b-r2-20261017",
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "NAV_ADAPTER": "NOT_PERFORMED",
  "NEXT_ACTION": "RETURN_TO_OWNER_FOR_REMAINING_DIRECT_SALES_GAPS"
}

All79 rows are rebuilt from the exact PhaseB candidate. Five limit targets are not eligibility reclassifications. New positive outcomes rely on active dated exact-share limit notices revalidated against successfully accessed current manager-specific directories; no absence-rule promotion is used.

CCB direct CNY A/C cap is50, not the general table10. USD1 applies only to each exact listed USD class. Morgan current10CNY/1USD supersedes older direct300/30. Harvest five-share open-ended full suspension is temporary exclusion.

Limit targets: DCFund2 fully resolved; NF3 account/day/class/transaction scope clarified but cross-channel pooling remains partial. Positive eligibility is retained.

Known request-discipline deviations: two complete valid retained official pages were downloaded again before the cross-round reuse guard. C0003 repeats A0012 Tianhong root with only Drupal dynamic token changes; C0006 repeats A0040 Morgan notice byte-for-byte. Both requests are logged and neither is counted as independent business corroboration. The independent reviewer found the initially omitted C0003 disclosure; automated cross-round audit now enumerates both. Search is discovery only; quoted evidence comes from saved official raw.

Research date is the actual capture time in request manifest. The20261017 artifact suffix denotes the fixed source universe and does not backdate R2 captures. Retrieval time is never substituted for official publication/effective/status date.

Business gaps remain for: 万家基金管理有限公司(2), 华泰柏瑞基金管理有限公司(3), 国泰基金管理有限公司(3), 天弘基金管理有限公司(6), 宝盈基金管理有限公司(2), 广发基金管理有限公司(5), 易方达基金管理有限公司(8). Technical failures and ignored/static search parameters produce no business-negative inference.

Independent fresh accuracy review: PASS. See accuracy-review.md/json and review-completion-delta.json. All reviewed business CSV bytes remain unchanged after review.

Artifacts:
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-results.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-available.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-temporary-exclusion.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-ineligible.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-unresolved.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-limit-scope.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-evidence.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-manager-summary.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-request-manifest.jsonl
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017.json
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017.md
- FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261017-R2.csv
- FUND-NAV-SOURCE-NEXT-INPUT-20261017-R2.csv
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-accuracy-review.json
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-accuracy-review.md
- FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-sha256.json
