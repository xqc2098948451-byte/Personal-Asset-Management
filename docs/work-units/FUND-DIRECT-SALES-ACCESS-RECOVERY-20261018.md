# 基金直销访问恢复及未决份额复核（2026-10-18）

当前 Codex 系统解析及 TCP/443 验收通过：16 个官方 host 均为公网地址。原 27 条未决中，11 条取得当前官方暂停申购证据，转为暂时排除；16 条保留真实 HTTP 安全策略、WAF 或 TLS/传输缺口。已终态 52 条原有字段逐值继承。

国泰 017028 / 017030：2025-10-17 起暂停申购及定投。当前精确页面 declare_state=false 且申购按钮禁用，当前 exact-code 官方临时公告目录的最近 50 条覆盖该生效日至今，未返回后续恢复公告。9 月节假日恢复公告明确保留其他限制。

国泰 160213：2026-09-22 发布的公告明确自 2026-09-28 暂停申购及定投；2026-09-24 15:00 后申请适用该安排。当前页面保存的单笔/单日 100/100 CNY 设置仍被记录，但暂停期间不构成有效正数购买额度。Owner 原始直销资格 provenance 完整继承，本轮 direct fetch 单独保存。

易方达 8 条：本轮各自精确产品页包含暂停申购提示，并逐一绑定自身公开交易状态接口；个人客户“网上直销”“直销中心”的 subscription 均为 false。接口日期为 2026-10-16；当前页面提醒在 2026-10-18 获取。未把 NAV 日期当作交易状态日期，也未推断暂停起始日。未下载法律 PDF。

剩余 16 条：天弘 6 条 WAF_OR_ANTI_BOT；广发 5 条 HTTP_SECURITY_POLICY_BLOCK（405）；华泰柏瑞 3 条及宝盈 2 条 TLS_OR_TRANSPORT_FAILURE。以上均不是业务 negative，也不再标为当前 DNS 环境阻断。

网络按 manager 串行。统一源与 exact 页面复用；产品脚本及公开 XHR 属于对应页面的动态依赖。国泰仅三代码公告查询，页面标题搜索未产生有效代码绑定，随后使用页面公开脚本声明的 info.fund.report 批查询。一次 perPage=100 收到明确上限 50 参数校验错误后，改为 50；此为参数修正，不计作临时故障重试。没有机械重试 403/405/WAF，没有执行脚本中的 hashcash challenge。

本轮未使用浏览器自动加载资源，动态内容以嵌入 JSON、官方脚本和公开 no-login XHR 核验。独立 web 工具对官方公告目录的 1 次打开失败，仅作访问诊断，不作业务证据，单独计入网络统计。两份国泰暂停公告已渲染并核对完整第 1 页表格与脚注。

只修改 docs/work-units 下的研究、诊断和 revision artifacts。SOURCE02 仍为 NOT_PASS。费用、NAV、指数和 FX 记录均继承；未改生产网络、guard、adapter 或配置。

```json
{
  "RESULT": "FUND_DIRECT_SALES_ACCESS_RECOVERY_COMPLETE",
  "SOURCE_GT_WJ_SHA": "51e13e9b444df0d28f7f3258eeafa4868f070433",
  "SOURCE_ACCESS_DIAGNOSTIC_SHA": "0392e2a6ba2e68a4528f9086a6a5a4ca56427a95",
  "R3_SHA": "f9528b1909f5771b1e3a529dc217c7b5a53b1ac7",
  "CURRENT_MAIN_SHA": "f8755c497314995171a86ea1c009ebcef819b83c",
  "MAIN_DRIFT": "NONE",
  "PHASE_A": {
    "HOSTS_ANALYZED": 16,
    "PUBLIC_GLOBAL_HOSTS": 16,
    "STILL_NONPUBLIC_HOSTS": 0,
    "TCP_443_SUCCESS_HOSTS": 16,
    "OLD_198_18_BLOCKER_RESOLVED_HOSTS": [
      "api.efunds.com.cn",
      "cdn-thweb.tianhongjijin.com.cn",
      "e.efunds.com.cn",
      "e.gtfund.com",
      "gfwx.gffunds.com.cn",
      "huatai-pb.com",
      "www.huatai-pb.com"
    ],
    "CODEX_RUNTIME_DNS_FIX_CONFIRMED": "YES"
  },
  "PHASE_B": {
    "TARGET_UNRESOLVED_ROWS": 27,
    "ACCESS_REVALIDATION_TARGETS": 24,
    "GUOTAI_CURRENT_STATUS_TARGETS": 3,
    "NEWLY_RESOLVED_AVAILABLE": 0,
    "NEWLY_RESOLVED_TEMPORARY": 11,
    "NEWLY_RESOLVED_INELIGIBLE": 0,
    "STILL_UNRESOLVED": 16
  },
  "GUOTAI": {
    "017028": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "TEMPORARILY_SUSPENDED",
      "LIMIT": "NOT_APPLICABLE_WHILE_FULLY_SUSPENDED",
      "INACTIVE_NUMERIC_PAGE_OBSERVATION": {
        "high": 10000,
        "low": 10,
        "add": null,
        "ccn": "申购",
        "application": 99999,
        "accumulation": 10000
      },
      "ELIGIBILITY": "TEMPORARY_CURRENT_EXCLUSION",
      "EFFECTIVE_FROM": "2025-10-17"
    },
    "017030": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "TEMPORARILY_SUSPENDED",
      "LIMIT": "NOT_APPLICABLE_WHILE_FULLY_SUSPENDED",
      "INACTIVE_NUMERIC_PAGE_OBSERVATION": {
        "high": 10000,
        "low": 10,
        "add": null,
        "ccn": "申购",
        "application": 99999,
        "accumulation": 10000
      },
      "ELIGIBILITY": "TEMPORARY_CURRENT_EXCLUSION",
      "EFFECTIVE_FROM": "2025-10-17"
    },
    "160213": {
      "DIRECT_SALES_ELIGIBILITY": "PROVEN",
      "PURCHASE_STATUS": "TEMPORARILY_SUSPENDED",
      "LIMIT": "NOT_APPLICABLE_WHILE_FULLY_SUSPENDED",
      "INACTIVE_NUMERIC_PAGE_OBSERVATION": {
        "high": 100,
        "low": 1,
        "add": null,
        "ccn": "申购",
        "application": 99999,
        "accumulation": 100
      },
      "ELIGIBILITY": "TEMPORARY_CURRENT_EXCLUSION",
      "EFFECTIVE_FROM": "2026-09-28"
    }
  },
  "FINAL_79": {
    "CURRENTLY_AVAILABLE": 22,
    "TEMPORARY_CURRENT_EXCLUSION": 39,
    "INELIGIBLE": 2,
    "UNRESOLVED": 16
  },
  "SP500": {
    "CURRENTLY_AVAILABLE": 4,
    "TEMPORARY_CURRENT_EXCLUSION": 14,
    "INELIGIBLE": 0,
    "UNRESOLVED": 3
  },
  "NASDAQ100": {
    "CURRENTLY_AVAILABLE": 18,
    "TEMPORARY_CURRENT_EXCLUSION": 25,
    "INELIGIBLE": 2,
    "UNRESOLVED": 13
  },
  "UNRESOLVED_FINAL_REASONS": {
    "HTTP_SECURITY_POLICY_BLOCK": 5,
    "WAF_OR_ANTI_BOT": 6,
    "TLS_OR_TRANSPORT_FAILURE": 5
  },
  "FALSE_NEGATIVE_CAUSE_COUNTS": {
    "STATUS_PAGE_NOT_REACHED": 8,
    "FAKE_IP_ADDRESS_PREFLIGHT": 3
  },
  "CURRENT_ELIGIBLE_EXACT_SHARES": 22,
  "TOTAL_SOURCE01_CONTRACTS": 6,
  "ELIGIBLE_SHARES_ALREADY_COVERED_BY_SOURCE01": 3,
  "ELIGIBLE_SHARES_NEED_NAV_SOURCE": 19,
  "SOURCE01_SHA256": "3533acf36414d147516fecd6f17827314ea6d43a641bdb0a536c3bda4ab96789",
  "SOURCE02_STATUS": "NOT_PASS",
  "NETWORK": {
    "NETWORK_REQUESTS": 39,
    "DIRECT_COLLECTOR_ATTEMPTS": 38,
    "EXTERNAL_WEB_TOOL_DIAGNOSTIC_CALLS": 1,
    "SUCCESS": 31,
    "FAILURES": 8,
    "HTTP_2XX": 33,
    "RETRIES": 0,
    "APPLICATION_PARAMETER_CORRECTIONS": 1,
    "SEARCH_ENGINE_QUERIES": 0,
    "REDIRECTS_FOLLOWED": 0,
    "BROWSER_NAVIGATIONS": 0
  },
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "CONSERVATION": {
    "ROWS": 79,
    "UNIQUE_CODES": 79,
    "DUPLICATES": 0,
    "MISSING": 0,
    "EXTRA": 0
  },
  "TERMINAL_52_REGRESSION": "ORIGINAL_COLUMNS_IDENTICAL",
  "INDEPENDENT_ACCURACY_REVIEW": "PASS",
  "BRANCH": "fund-direct-sales-access-recovery-r1-20261018",
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "BLOCKERS": {
    "HTTP_SECURITY_POLICY_BLOCK": 5,
    "WAF_OR_ANTI_BOT": 6,
    "TLS_OR_TRANSPORT_FAILURE": 5
  },
  "NEXT_ACTION": "RETURN_TO_OWNER_WITH_TRUE_RESIDUAL_BUSINESS_GAPS",
  "ARTIFACTS": [
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018.md",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018.json",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-dns.csv",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-hosts.csv",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-http.csv",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-share-revalidation.csv",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-request-manifest.jsonl",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-locator-registry.json",
    "FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv",
    "FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-ACCESS-RECOVERY.csv",
    "FUND-NAV-SOURCE-NEXT-INPUT-20261018-ACCESS-RECOVERY.csv",
    "FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-ACCESS-RECOVERY.csv",
    "FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-ACCESS-RECOVERY.csv",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-accuracy-review.json",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-validation.json",
    "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-sha256.json"
  ],
  "SHA256_MANIFEST": "FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-sha256.json"
}
```

完整证据与路径见同名前缀 evidence.csv、request-manifest.jsonl、hosts.csv、dns.csv、share-revalidation.csv、locator-registry.json；完整 revision 为 FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv。SHA256 见 FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-sha256.json。
