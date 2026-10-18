# FUND DIRECT-SALES EVIDENCE CHAIN REPAIR + GUOTAI/WANJIA TARGETED CLOSURE

万家019441/019442闭合为CURRENTLY_AVAILABLE / OFFICIAL_CURRENT_POSITIVE / LIMITED_OPEN。直销必须严格小于100CNY，A/C合并，单日单基金账户，多笔申购含定投累计。没有把100当可含上限，也没有把代销10元限额挪到直销。

国泰017028/017030/160213的自营直销资格按Owner明确授权的渲染页面观察更新为PROVEN，来源单列OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE / OWNER_EVIDENCE_ADMISSION。Owner没有提供截图原字节或原始观察时间，不伪造。当前e.gtfund.com普通解析仍198.18.0.65，Owner要求重试后仍预检拒绝。三条当前申购状态继续UNRESOLVED；不是说官方页面不存在或直销资格未证明。

2026-09-02官方PDF逐页核验确实列入这三条并于9月8日恢复节假日暂停的业务，但明确保留其他限制。www公告镜像忽略查询，真实表单指向被阻断的e域名，未完成后续限制目录检查。160213旧保存页面初始化有100/100，navDate为2026-10-14T16:00:00.000Z（净值日期），不能当作本轮交易状态时间。未用灰色按钮、未解释的boolean或旧1000元公告强行闭合。

确定性locator直接生成5个官方exact URL，SEARCH_ENGINE_REQUIRED=NO。动态fallback已实际检查万家渲染DOM、公开XHR、脚本和国泰保留HTML内嵌JSON；五种页面状态保持分开。

完整79行从R3重建，仅五条可变；其他74条逐对象完全继承，包括24条环境阻断share。来源矩阵仅15条（五share×三field group）可变，其他记录和gap值及顺序保留。SOURCE01/NAV adapter/生产网络安全未改，SOURCE02始终NOT_PASS。

```json
{
  "RESULT": "FUND_DIRECT_SALES_GUOTAI_WANJIA_CLOSURE_COMPLETE",
  "SOURCE_R3_SHA": "f9528b1909f5771b1e3a529dc217c7b5a53b1ac7",
  "SOURCE_ACCESS_DIAGNOSTIC_SHA": "0392e2a6ba2e68a4528f9086a6a5a4ca56427a95",
  "CURRENT_MAIN_SHA": "f8755c497314995171a86ea1c009ebcef819b83c",
  "TARGET_CODES": [
    "017028",
    "017030",
    "160213",
    "019441",
    "019442"
  ],
  "GUOTAI": {
    "017028": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "UNRESOLVED",
      "PURCHASE_LIMIT": "CURRENT_APPLICABILITY_UNRESOLVED",
      "FINAL_ELIGIBILITY": "UNRESOLVED"
    },
    "017030": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "UNRESOLVED",
      "PURCHASE_LIMIT": "CURRENT_APPLICABILITY_UNRESOLVED",
      "FINAL_ELIGIBILITY": "UNRESOLVED"
    },
    "160213": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "UNRESOLVED",
      "PURCHASE_LIMIT": "CURRENT_APPLICABILITY_UNRESOLVED",
      "FINAL_ELIGIBILITY": "UNRESOLVED"
    }
  },
  "WANJIA": {
    "019441": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "LIMITED_OPEN",
      "DIRECT_LIMIT": {
        "direct_sales_limit_threshold": 100,
        "currency": "CNY",
        "threshold_inclusive": false,
        "comparison_operator": "LT",
        "aggregation_scope": "A_AND_C_COMBINED",
        "period_scope": "PER_DAY",
        "account_scope": "PER_FUND_ACCOUNT",
        "transaction_scope": "SINGLE_OR_MULTIPLE_AGGREGATED",
        "business_scope": "SUBSCRIPTION_AND_DCA",
        "channel_scope": "MANAGER_DIRECT_SALES",
        "distribution_limit_threshold": 10,
        "distribution_threshold_inclusive": false,
        "distribution_channel_scope": "DISTRIBUTION_ONLY_NOT_DIRECT",
        "effective_from": "2026-09-28"
      },
      "FINAL_ELIGIBILITY": "CURRENTLY_AVAILABLE"
    },
    "019442": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "LIMITED_OPEN",
      "DIRECT_LIMIT": {
        "direct_sales_limit_threshold": 100,
        "currency": "CNY",
        "threshold_inclusive": false,
        "comparison_operator": "LT",
        "aggregation_scope": "A_AND_C_COMBINED",
        "period_scope": "PER_DAY",
        "account_scope": "PER_FUND_ACCOUNT",
        "transaction_scope": "SINGLE_OR_MULTIPLE_AGGREGATED",
        "business_scope": "SUBSCRIPTION_AND_DCA",
        "channel_scope": "MANAGER_DIRECT_SALES",
        "distribution_limit_threshold": 10,
        "distribution_threshold_inclusive": false,
        "distribution_channel_scope": "DISTRIBUTION_ONLY_NOT_DIRECT",
        "effective_from": "2026-09-28"
      },
      "FINAL_ELIGIBILITY": "CURRENTLY_AVAILABLE"
    }
  },
  "LOCATOR_CHAIN_REPAIR": {
    "DETERMINISTIC_OFFICIAL_LOCATORS": 5,
    "SEARCH_ENGINE_REQUIRED": "NO",
    "DYNAMIC_RENDER_FALLBACK_IMPLEMENTED": "YES",
    "FALSE_NEGATIVE_CAUSE": [
      "GT exact public route exists; current normal stack preflight rejects benchmark address.",
      "GT sales-institution tab uses dynamic public RPC; static text omitted that evidence. Owner admission repairs direct qualification without pretending a current HTTP fetch.",
      "WJ exact A/C pages plus original notice explicitly applying to both classes repair prior status binding; generic buttons and balance=1000 are not the positive/limit basis.",
      "Current source time and exhaustive later notices still cannot be fabricated from old snapshots or a holiday resumption."
    ]
  },
  "FINAL_79_ROW_COUNTS": {
    "UNRESOLVED": 27,
    "CURRENTLY_AVAILABLE": 22,
    "TEMPORARY_CURRENT_EXCLUSION": 28,
    "INELIGIBLE": 2
  },
  "UNRESOLVED_REDUCTION": 2,
  "CURRENT_ELIGIBLE_EXACT_SHARES": 22,
  "TOTAL_SOURCE01_CONTRACTS": 6,
  "ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01": 3,
  "ELIGIBLE_SHARES_NEED_NAV_SOURCE": 19,
  "COVERED_ELIGIBLE_CODES": [
    "016452",
    "017641",
    "019172"
  ],
  "BUSINESS_STATUS_CHANGED": "YES",
  "UNCHANGED_NON_TARGET_ROWS": 74,
  "ACCESS_BLOCKED24_RESEARCHED": 0,
  "NETWORK": {
    "DIRECT_COLLECTOR_HTTP_REQUESTS": 8,
    "DIRECT_GETS": 7,
    "PUBLIC_READ_ONLY_CMS_POSTS": 1,
    "PREFLIGHT_REJECTED_ATTEMPTS": 8,
    "BROWSER_TOP_LEVEL_NAVIGATIONS": 2,
    "BROWSER_AUTOMATIC_RESOURCE_REQUESTS": "NOT_EXPOSED; not included in collector request count",
    "SEARCH_ENGINE_QUERIES": 0,
    "REDIRECTS_FOLLOWED": 0
  },
  "SOURCE02_STATUS": "NOT_PASS",
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "INDEPENDENT_ACCURACY_REVIEW": "PASS",
  "BRANCH": "fund-direct-sales-guotai-wanjia-closure-20261018",
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "NEXT_ACTION": "RETURN_TO_OWNER_FOR_POST_GT_WJ_DIRECT_SALES_STATUS"
}
```

产物及证据哈希见同前缀sha256.json。当前current证据缺口与本轮已完成的资格/万家闭合分别报告；WORK UNIT COMPLETE不表示国泰三条当前可购已证明。
