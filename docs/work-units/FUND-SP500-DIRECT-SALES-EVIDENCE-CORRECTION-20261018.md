# SP500 Phase A 直销证据裁决纠正

本轮只处理007721、007722、022523。直销公告上一轮已采集；纠正的是证据层级及资格/当前业务状态的裁决，不是把旧原件冒称新发现。三份官方PDF本轮重新直接取回，SHA256均与上一轮一致，6页图已核对。

2025-06-03公告（06-04生效）精确列出A007721/C007722/D022523，定义直销中心和网上直销系统，并规定本公司直销首次及追加申购各最低1元。因此按Owner本轮证据规则，三条direct_sales_eligibility=PROVEN，依据EXACT_SHARE_MANAGER_OFFICIAL_DIRECT_SALES_NOTICE。

GENERIC_CAVEAT vs EXACT_SHARE_SPECIFIC_DIRECT_SALES_POSITIVE_EVIDENCE：当前销售页和2025-10-21招募说明书保留上线查询语句；该招募说明书日期确实晚于06-03公告，不能伪造先后。其通用查询语句没有明确取消三code直销资格。同一06-03公告第2页的尚未开通/暂停例外也完整保留，作为业务开通/暂停条件解释，不将其单独提升为某exact份额直销资格被撤销的证据。实际暂停/开放另由2026-09公告与当前精确页共同决定。

A/C：09-18公告自09-21暂停申购、定投，当前两exact页均关闭，最终TEMPORARY_CURRENT_EXCLUSION。D：09-01公告自09-02恢复并限额，09-18表格明确“否”且第2(3)条继续09-01限制，当前D页开放，最终CURRENTLY_AVAILABLE / LIMITED_OPEN / OFFICIAL_CURRENT_POSITIVE。本轮三个精确临时公告目录74/73/18条全部保存，未出现09-18之后条目；该有界检查不冒称全站无限检索。

D原文规则（仅去排版空白，PDF与原始text均保留）：

- single_transaction_limit_rule：暂停本基金D类基金份额单笔金额100元以上（不含100元）的申购（含定期定额投资）业务申请
- daily_cumulative_limit_rule：单个基金账户单日累计申购D类基金份额的金额不得超过100元（不含100元）
- daily_excess_rejection_rule：如单日累计申购D类基金份额金额超过100元，本公司有权拒绝

单基金账户、单日累计、含定投、按D份额独立计；单笔超过100限制。单日原文“不含100元”与“超过100元有权拒绝”并存，故daily边界不强行归一，limit_scope_status=PARTIAL，不将每日恰好100写成无条件可执行。该边界不改变存在正数限额申购的资格裁决。

其余76条原字段逐值继承，NASDAQ58条没有重新研究或改写。即使Fresh Review PASS，本轮也禁止启动NASDAQ Phase B。SOURCE02仍NOT_PASS。

```json
{
  "RESULT": "SP500_DIRECT_SALES_EVIDENCE_CORRECTION_COMPLETE",
  "SOURCE_SHA": "bfb5cf3d718363e62734c07d2ef6002798642ed4",
  "ORIGINAL_RESEARCH_SHA": "0d0f0c7a8a05c87adf388e3a8152510115df6dbf",
  "SP500": {
    "CURRENTLY_AVAILABLE": 5,
    "TEMPORARY_CURRENT_EXCLUSION": 16,
    "INELIGIBLE": 0,
    "UNRESOLVED": 0
  },
  "NASDAQ100": {
    "CURRENTLY_AVAILABLE": 18,
    "TEMPORARY_CURRENT_EXCLUSION": 25,
    "INELIGIBLE": 2,
    "UNRESOLVED": 13
  },
  "FULL79": {
    "CURRENTLY_AVAILABLE": 23,
    "TEMPORARY_CURRENT_EXCLUSION": 41,
    "INELIGIBLE": 2,
    "UNRESOLVED": 13
  },
  "SP500_UNRESOLVED": 0,
  "NASDAQ100_UNRESOLVED_REMAINING": 13,
  "SP500_CURRENT_DIRECT_SALES_SCOPE": "CLOSED",
  "PHASE_A_REVIEW": "PASS",
  "PHASE_B": "NOT_STARTED_NOT_AUTHORIZED_THIS_ROUND",
  "NON_TARGET_ORIGINAL_FIELDS_INHERITED": 76,
  "NASDAQ_ORIGINAL_FIELDS_INHERITED": 58,
  "SOURCE02_STATUS": "NOT_PASS",
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "NETWORK": {
    "official_hosts": [
      "cdn-thweb.tianhongjijin.com.cn",
      "www.thfund.com.cn"
    ],
    "direct_pdf_requests": 3,
    "browser_top_level_navigations": 3,
    "automatic_resource_requests": "NOT_EXPOSED",
    "search_queries": 0
  },
  "CURRENT_CHECK_CUTOFF": "2026-10-18T07:37:08.504Z",
  "NEXT_ACTION": "RETURN_TO_OWNER_FOR_NASDAQ100_13_RESIDUAL_REVIEW"
}
```
