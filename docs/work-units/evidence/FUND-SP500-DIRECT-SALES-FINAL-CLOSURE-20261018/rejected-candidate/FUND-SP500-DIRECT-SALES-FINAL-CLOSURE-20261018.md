# S&P500 精确份额最终直销闭合

只更新007721、007722、022523；其他76条原有字段继承。两份Owner官方PDF均本轮正常系统DNS/TCP准入后直接取回，全部4页已渲染核对。普通采集器被WAF拦截的网页，在正常浏览器中显示当前精确代码及状态，未登录或操作验证码/安全绕过。

A/C：2026-09-18公告自2026-09-21暂停申购与定投，当前各自精确页显示关闭；D没有继承A/C暂停。D：2026-09-01公告自09-02恢复并限额，09-18再次明确D不暂停且维持该限制，当前精确页显示申购和定投开放。当前公告目录A/C最新为09-18，D为09-01；均保存当前浏览器AX。

直销资格链：2025-06-03官方公告（06-04生效）列明三个exact code及销售机构/直销中心/网上直销系统规则；结合各自当前精确销售机构页的管理人自有直销信息和最新招募说明书相关服务机构/个人投资者定义。保留“具体上线情况查询”及未开通/暂停业务例外，不把通用说明单独当作当前购买许可。

D额度：100 CNY单笔阈值，单基金账户、单日累计、含定投、各份额独立计算、未见直销/代销例外。单笔>100禁止；每日原文含“不含100元”，与“超过100元有权拒绝”并存，未将每日恰好100的边界伪装成完全明确。正数1至不足100元的直销申购区间有证据，purchase_limit_resolution保留LIMIT_SCOPE_PARTIAL。

计数口径：上游16条UNRESOLVED为SP500三条与NASDAQ100十三条之和。没有凑出16条纳指target。PHASE B须等待本阶段独立复核PASS。

```json
{
  "SOURCE_SHA": "0d0f0c7a8a05c87adf388e3a8152510115df6dbf",
  "TARGET_CODES": [
    "007721",
    "007722",
    "022523"
  ],
  "SP500": {
    "CURRENTLY_AVAILABLE": 5,
    "TEMPORARY_CURRENT_EXCLUSION": 16,
    "INELIGIBLE": 0,
    "UNRESOLVED": 0
  },
  "SP500_CURRENT_DIRECT_SALES_SCOPE": "PARTIAL",
  "PHASE_A_REVIEW": "PENDING",
  "FULL79": {
    "CURRENTLY_AVAILABLE": 23,
    "TEMPORARY_CURRENT_EXCLUSION": 41,
    "INELIGIBLE": 2,
    "UNRESOLVED": 13
  },
  "NON_TARGET_ORIGINAL_COLUMNS_INHERITED": 76,
  "COUNT_RECONCILIATION": "16 is total UNRESOLVED across both indices: SP500=3 plus NASDAQ100=13. It is not 16 NASDAQ100 exact shares.",
  "SOURCE02_STATUS": "NOT_PASS",
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "NETWORK": {
    "DIRECT_COLLECTOR_ATTEMPTS": 8,
    "DIRECT_HTTP200": 8,
    "DIRECT_SUCCESS": 4,
    "DIRECT_WAF": 4,
    "BROWSER_TOP_LEVEL_NAVIGATIONS": 3,
    "BROWSER_AUTOMATIC_RESOURCE_REQUESTS": "NOT_EXPOSED",
    "SEARCH_QUERIES": 6,
    "SEARCH_SNIPPETS_USED_AS_BUSINESS_EVIDENCE": 0
  },
  "LIMIT_BOUNDARY_NOTE": "D is positive limited-open; original daily100 boundary qualifier is preserved and limit scope remains partial. It does not prevent eligibility closure for proven sub100 positive amounts."
}
```
