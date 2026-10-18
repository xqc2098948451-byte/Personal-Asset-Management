# 华泰柏瑞最后3条证据裁决与当前业务冻结候选

本轮从SOURCE最新79行筛出3条，其他76条所有原字段完整继承。原公告三页原件重读并哈希绑定；三条精确产品页、临时公告与基金通知目录分别有界核验。正式业务冻结仅在Fresh Review PASS后生成。

产品页10元是“直销起购金额”的展示字段；公告第2节另有旧的大额上限10元调整为5元。两种10元严格分列，未证明页面旧/默认/已豁免，也没有把10元写成公告最低申购。最新有日期的专项公告精确覆盖A/C/I，9/22起单基金账户单日单笔或累计超过5元（不含5元）可拒绝，三类合并，含定投。三条当前精确页面仍正常开放。以这些正面证据判LIMITED_OPEN/CURRENTLY_AVAILABLE；保留首次/追加、最低金额实际适用、跨渠道及额外执行规则scope PARTIAL，不推断任意正数金额均可执行。10/10法律原文未读，不把9/22说成晚于该文件或当前页面采集。

历史OFFICIAL_SOURCE_CONFLICT与最新上游CURRENT_PURCHASE_STATUS_NOT_PROVEN分别保留；本轮RESOLVED_SEMANTIC_FIELD_MISMATCH，未证明同渠道同申购类型同一时点且无例外的最低10/最高5同时适用。直销资格继续PROVEN。

| share_code | direct_sales_eligibility | purchase_status | cap CNY | limit_scope_status | eligibility |
|---|---|---|---:|---|---|
| 019524 | PROVEN | LIMITED_OPEN | 5 | PARTIAL | CURRENTLY_AVAILABLE |
| 019525 | PROVEN | LIMITED_OPEN | 5 | PARTIAL | CURRENTLY_AVAILABLE |
| 022664 | PROVEN | LIMITED_OPEN | 5 | PARTIAL | CURRENTLY_AVAILABLE |

```json
{
  "RESULT": "FUND_DIRECT_SALES_BUSINESS_FINAL_CLOSURE_COMPLETE",
  "RESULT_GATE": "EFFECTIVE_ONLY_AFTER_FRESH_REVIEW_PASS_AND_BOUND_FREEZE",
  "SOURCE_SHA": "093a7ddd13914f15b86154771f6e23223d139495",
  "CURRENT_MAIN_SHA": "f8755c497314995171a86ea1c009ebcef819b83c",
  "TARGET_CODES": [
    "019524",
    "019525",
    "022664"
  ],
  "BUSINESS_CUTOFF": "2026-10-18",
  "BUSINESS_CUTOFF_TIMEZONE": "Asia/Shanghai",
  "CURRENT_CHECK_CUTOFF": "2026-10-18T09:48:55.579Z",
  "HUATAI_PB": {
    "019524": {
      "direct_sales_eligibility": "PROVEN",
      "purchase_status": "LIMITED_OPEN",
      "purchase_limit_amount": "5",
      "limit_scope_status": "PARTIAL",
      "eligibility": "CURRENTLY_AVAILABLE",
      "previous_conflict_resolution": "RESOLVED_SEMANTIC_FIELD_MISMATCH"
    },
    "019525": {
      "direct_sales_eligibility": "PROVEN",
      "purchase_status": "LIMITED_OPEN",
      "purchase_limit_amount": "5",
      "limit_scope_status": "PARTIAL",
      "eligibility": "CURRENTLY_AVAILABLE",
      "previous_conflict_resolution": "RESOLVED_SEMANTIC_FIELD_MISMATCH"
    },
    "022664": {
      "direct_sales_eligibility": "PROVEN",
      "purchase_status": "LIMITED_OPEN",
      "purchase_limit_amount": "5",
      "limit_scope_status": "PARTIAL",
      "eligibility": "CURRENTLY_AVAILABLE",
      "previous_conflict_resolution": "RESOLVED_SEMANTIC_FIELD_MISMATCH"
    }
  },
  "PRODUCT_PAGE_10_CNY_FIELD_SEMANTICS": "DIRECT_SALES_MINIMUM_DISPLAY_FIELD; FIRST_ADDITIONAL_EFFECTIVE_APPLICABILITY_UNVERIFIED",
  "OFFICIAL_5_CNY_NOTICE_FIELD_SEMANTICS": "CURRENT_MAXIMUM_SINGLE_AND_ACCOUNT_DAILY_CUMULATIVE_SUBSCRIPTION; A_C_I_COMBINED; INCLUDING_DCA",
  "NOTICE_HISTORICAL_10_CNY_FIELD_SEMANTICS": "PRIOR_LARGE_SUBSCRIPTION_MAXIMUM_SUPERSEDED_BY5; NOT_MINIMUM",
  "TRUE_SAME_FIELD_CONFLICT": "NO",
  "NO_EXECUTABLE_POSITIVE_INTERVAL_PROVEN": false,
  "FINAL_SP500": {
    "CURRENTLY_AVAILABLE": 5,
    "TEMPORARY_CURRENT_EXCLUSION": 16,
    "INELIGIBLE": 0,
    "UNRESOLVED": 0
  },
  "FINAL_NASDAQ100": {
    "CURRENTLY_AVAILABLE": 24,
    "TEMPORARY_CURRENT_EXCLUSION": 32,
    "INELIGIBLE": 2,
    "UNRESOLVED": 0
  },
  "FINAL_79": {
    "CURRENTLY_AVAILABLE": 29,
    "TEMPORARY_CURRENT_EXCLUSION": 48,
    "INELIGIBLE": 2,
    "UNRESOLVED": 0
  },
  "CURRENT_DIRECT_SALES_BUSINESS_SCOPE": "CLOSED",
  "CURRENT_ELIGIBLE_EXACT_SHARES": 29,
  "TOTAL_SOURCE01_CONTRACTS": 6,
  "SOURCE01_COVERED": 3,
  "NEED_NAV_SOURCE": 26,
  "NAV_NEXT_INPUT_ROWS": 29,
  "DIRECT_SALES_BUSINESS_GAPS_REMAINING": 0,
  "EXECUTION_SCOPE_STATUS": "PARTIAL_RETAINED_FOR_TARGET3; NOT_A_CLASSIFICATION_GAP",
  "SOURCE02_STATUS": "NOT_PASS",
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "CONSERVATION": {
    "ROWS": 79,
    "UNIQUE_CODES": 79,
    "DUPLICATES": 0,
    "MISSING": 0,
    "EXTRA": 0,
    "NON_TARGET_ORIGINAL_FIELDS_INHERITED": 76
  },
  "INDEPENDENT_ACCURACY_REVIEW": "SEE_BOUND_ACCURACY_REVIEW_JSON",
  "CANDIDATE_APPROVAL_STATUS": "SEE_REVIEW_GATED_BUSINESS_FREEZE_ARTIFACT",
  "BRANCH": "fund-direct-sales-final3-huatai-pb-closure-20261018",
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "NEXT_ACTION": "RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE"
}
```

全部文件及SHA入口见同名JSON与sha256清单。生产代码/SOURCE01未改，无NAV adapter，无push/merge。
