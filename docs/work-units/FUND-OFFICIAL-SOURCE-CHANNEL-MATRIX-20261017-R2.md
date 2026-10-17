# Source Matrix R2（Phase B）

只更新DIRECT_SALES_ELIGIBILITY、PURCHASE_STATUS、PURCHASE_LIMIT；SHARE_CLASS_CURRENCY只投影R5批准身份。其余14组原78行数据逐项原样保留，非本轮新验证。新015518非销售来源行未捏造，缺失列入gaps。

```json
{
  "phase_b_summary": {
    "INPUT_ROWS": 79,
    "INPUT_SHA256": "59cce712ce081ec05d696bd6f09e598f974c7e6bed238ea7b1ffb4ba3513baef",
    "UNIQUE_MANAGERS": 17,
    "RESULT_COUNTS": {
      "UNRESOLVED": 47,
      "CURRENTLY_AVAILABLE": 7,
      "TEMPORARY_CURRENT_EXCLUSION": 23,
      "INELIGIBLE": 2,
      "OFFICIAL_CURRENT_POSITIVE": 7,
      "NO_CURRENT_RESTRICTION_PUBLISHED": 0
    },
    "BY_TARGET": {
      "NASDAQ100": {
        "AVAILABLE": 7,
        "TEMPORARY": 15,
        "INELIGIBLE": 2,
        "UNRESOLVED": 34
      },
      "SP500": {
        "AVAILABLE": 0,
        "TEMPORARY": 8,
        "INELIGIBLE": 0,
        "UNRESOLVED": 13
      }
    },
    "PURCHASE_STATUS": {
      "OPEN": 0,
      "LIMITED_OPEN": 7,
      "TEMPORARILY_SUSPENDED": 23,
      "CLOSED": 2,
      "UNRESOLVED": 47
    },
    "PURCHASE_LIMIT": {
      "RESOLVED": 27,
      "UNRESOLVED": 52
    },
    "PARENT_STATUS": {
      "ALL_SHARES_AVAILABLE": 2,
      "PARTIALLY_AVAILABLE": 1,
      "NO_CURRENTLY_AVAILABLE_SHARE": 6,
      "HAS_UNRESOLVED_SHARE": 14
    },
    "TOTAL_SOURCE01_CONTRACTS": 6,
    "ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01": 1,
    "ELIGIBLE_SHARES_NEED_NAV_SOURCE": 6,
    "NAV_NEXT_INPUT_ROWS": 7,
    "SOURCE02_BUSINESS_UNIVERSE_STATUS": "PARTIAL",
    "SOURCE02_STATUS": "NOT_PASS",
    "NETWORK": {
      "NETWORK_REQUESTS": 76,
      "SUCCESS": 67,
      "FAILURES": 8,
      "REDIRECTS": 1,
      "RETRIES": 0,
      "HTTP_RESPONSES": 73,
      "SEARCH_LOCATOR_QUERIES": 0,
      "THIRD_PARTY_SOURCES_USED": 0,
      "FINANCIAL_LOGIN_USED": "NO",
      "semantics": "NETWORK_REQUESTS counts bounded source attempts including DNS preflight/TLS failures. SUCCESS means complete HTTP200 not WAF, not successful business binding. Redirects are recorded/unfollowed and separate from failures; all literal followups are their own requests.",
      "first_request_started_at": "2026-10-17T13:15:20.726972+00:00",
      "last_request_finished_at": "2026-10-17T13:30:20.328783+00:00"
    },
    "CONSERVATION": {
      "FINAL_ROWS": 79,
      "UNIQUE_CODES": 79,
      "DUPLICATES": 0,
      "MISSING": 0,
      "EXTRA": 0
    },
    "INDEPENDENT_ACCURACY_REVIEW": "PENDING_FRESH_REVIEW",
    "NAV_ADAPTER": "NOT_PERFORMED",
    "FEES_CLOSURE": "NOT_PERFORMED",
    "SCHEDULER": "NOT_PERFORMED",
    "PRODUCTION_SOURCE_ADMISSION": "NOT_PERFORMED",
    "PUSH": "NOT_PERFORMED",
    "MERGE": "NOT_PERFORMED",
    "NEXT_ACTION": "RETURN_TO_OWNER_FOR_DIRECT_SALES_GAP_REVIEW"
  },
  "matrix_rows": 1408,
  "protected_original_records_unchanged": 1092,
  "protected_field_group_counts": {
    "LEGAL_IDENTITY": 78,
    "TARGET_INDEX": 78,
    "TARGET_ETF_RELATION": 78,
    "UNIT_NAV": 78,
    "CUMULATIVE_NAV": 78,
    "NAV_DISCLOSURE_RULE": 78,
    "SUBSCRIPTION_FEE": 78,
    "PURCHASE_FEE": 78,
    "REDEMPTION_FEE": 78,
    "SALES_SERVICE_FEE": 78,
    "FUND_SCALE": 78,
    "PORTFOLIO_HOLDINGS": 78,
    "INDEX_REFERENCE": 78,
    "FX_REFERENCE": 78
  },
  "r5_identity_projection_rows": 79,
  "updated_business_groups": [
    "DIRECT_SALES_ELIGIBILITY",
    "PURCHASE_LIMIT",
    "PURCHASE_STATUS"
  ],
  "protected_scope": "Other14 original field groups remain exactly the old78 records; no new015518 NAV/fee/index/FX channel is asserted. Its missing non-sales rows are explicit gaps.",
  "gap_rows": 2581,
  "SOURCE02_STATUS": "NOT_PASS"
}
```

旧identity gap文字原样保全并另注R5当前运营身份已闭合；历史/adapter余项仍保留。NAV、费率、index、FX、来源使用条款和生产验证没有升级。SOURCE02_STATUS=NOT_PASS。
