# Nasdaq100 最后13条直销研究

从SOURCE_SHA已提交79行程序筛选13条；只研究这13条。S&P50021行及其他45行原字段逐值继承。

天弘018043/018044：精确销售页列明管理人直销机构，09-18公告自09-21暂停申购/定投，当前精确页关闭，转TEMPORARY_CURRENT_EXCLUSION。022525：09-01公告自09-02恢复正数限额，09-18明确D不暂停且继续100元规则，当前精确页开放，转CURRENTLY_AVAILABLE/LIMITED_OPEN；daily100边界PARTIAL，不套用SP500的1元最低额。

华泰柏瑞019524/019525/022664：精确产品页有直销起购10元，09-22公告将单笔/单日上限从10降至5，A/C/I合并、含定投、单基金账户。直销资格PROVEN，但正数直销可行区间冲突，三条OFFICIAL_SOURCE_CONFLICT。不能凭“正常开放”或正上限直接判可买，也不作永久不适格。原PDF有startxref/EOF解析警告；3页完整提取/渲染并目视核对，警告保留。

广发5条：统一表完成code/类别/币种连接，购买/定投按钮disabled，但业务状态映射未证明。人民币公告标题10-12恢复后10-14再次暂停；美元最新相关标题09-10暂停。正文未读取成功，起效日及exact code范围不冒充已核实，五条STATUS_BINDING_INSUFFICIENT。宝盈2条：当前DNS/TCP正常，A的TLS EOF及浏览器连接关闭；C不重复同故障host，仍TLS_OR_TRANSPORT_FAILURE。

公告目录和产品页有界核验；附带出现的其他基金不作为本轮研究。广发产品页风险收益第三方数据不用于业务裁决。没有搜索引擎、第三方业务源、金融登录或安全绕过。

三层裁决与人工任务如下；精确URL、需查看区块和预期字段详见Owner CSV。

| share_code | direct_sales_eligibility | purchase_status | eligibility | unresolved_reason |
|---|---|---|---|---|
| 000055 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | STATUS_BINDING_INSUFFICIENT |
| 006479 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | STATUS_BINDING_INSUFFICIENT |
| 006480 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | STATUS_BINDING_INSUFFICIENT |
| 018043 | PROVEN | TEMPORARILY_SUSPENDED | TEMPORARY_CURRENT_EXCLUSION |  |
| 018044 | PROVEN | TEMPORARILY_SUSPENDED | TEMPORARY_CURRENT_EXCLUSION |  |
| 019524 | PROVEN | UNRESOLVED | UNRESOLVED | OFFICIAL_SOURCE_CONFLICT |
| 019525 | PROVEN | UNRESOLVED | UNRESOLVED | OFFICIAL_SOURCE_CONFLICT |
| 019736 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | TLS_OR_TRANSPORT_FAILURE |
| 019737 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | TLS_OR_TRANSPORT_FAILURE |
| 021778 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | STATUS_BINDING_INSUFFICIENT |
| 022525 | PROVEN | LIMITED_OPEN | CURRENTLY_AVAILABLE |  |
| 022664 | PROVEN | UNRESOLVED | UNRESOLVED | OFFICIAL_SOURCE_CONFLICT |
| 270042 | NOT_PROVEN_CURRENT | UNRESOLVED | UNRESOLVED | STATUS_BINDING_INSUFFICIENT |

```json
{
  "RESULT": "FUND_NASDAQ100_FINAL_13_REVIEW_COMPLETE",
  "SOURCE_SHA": "6369338e75c6e98c4972b824e32a8c62ccbfdd70",
  "CURRENT_MAIN_SHA": "f8755c497314995171a86ea1c009ebcef819b83c",
  "MAIN_DRIFT_CLASSIFICATION": "NONE",
  "NASDAQ100_UNRESOLVED_INPUT_COUNT": 13,
  "NASDAQ100_UNRESOLVED_INPUT_CODES": [
    "000055",
    "006479",
    "006480",
    "018043",
    "018044",
    "019524",
    "019525",
    "019736",
    "019737",
    "021778",
    "022525",
    "022664",
    "270042"
  ],
  "MANAGER_GROUPS": [
    {
      "manager": "华泰柏瑞基金管理有限公司",
      "input_count": 3,
      "share_codes": [
        "019524",
        "019525",
        "022664"
      ],
      "CURRENTLY_AVAILABLE": 0,
      "TEMPORARY_CURRENT_EXCLUSION": 0,
      "INELIGIBLE": 0,
      "UNRESOLVED": 3,
      "remaining_reasons": {
        "OFFICIAL_SOURCE_CONFLICT": 3
      },
      "official_hosts": [
        "www.huatai-pb.com"
      ],
      "research_only": true,
      "SOURCE02_STATUS": "NOT_PASS"
    },
    {
      "manager": "天弘基金管理有限公司",
      "input_count": 3,
      "share_codes": [
        "018043",
        "018044",
        "022525"
      ],
      "CURRENTLY_AVAILABLE": 1,
      "TEMPORARY_CURRENT_EXCLUSION": 2,
      "INELIGIBLE": 0,
      "UNRESOLVED": 0,
      "remaining_reasons": {},
      "official_hosts": [
        "www.thfund.com.cn"
      ],
      "research_only": true,
      "SOURCE02_STATUS": "NOT_PASS"
    },
    {
      "manager": "宝盈基金管理有限公司",
      "input_count": 2,
      "share_codes": [
        "019736",
        "019737"
      ],
      "CURRENTLY_AVAILABLE": 0,
      "TEMPORARY_CURRENT_EXCLUSION": 0,
      "INELIGIBLE": 0,
      "UNRESOLVED": 2,
      "remaining_reasons": {
        "TLS_OR_TRANSPORT_FAILURE": 2
      },
      "official_hosts": [
        "www.byfunds.com"
      ],
      "research_only": true,
      "SOURCE02_STATUS": "NOT_PASS"
    },
    {
      "manager": "广发基金管理有限公司",
      "input_count": 5,
      "share_codes": [
        "000055",
        "006479",
        "006480",
        "021778",
        "270042"
      ],
      "CURRENTLY_AVAILABLE": 0,
      "TEMPORARY_CURRENT_EXCLUSION": 0,
      "INELIGIBLE": 0,
      "UNRESOLVED": 5,
      "remaining_reasons": {
        "STATUS_BINDING_INSUFFICIENT": 5
      },
      "official_hosts": [
        "www.gffunds.com.cn"
      ],
      "research_only": true,
      "SOURCE02_STATUS": "NOT_PASS"
    }
  ],
  "FINAL_NASDAQ100": {
    "CURRENTLY_AVAILABLE": 19,
    "TEMPORARY_CURRENT_EXCLUSION": 27,
    "INELIGIBLE": 2,
    "UNRESOLVED": 10
  },
  "FINAL_79": {
    "CURRENTLY_AVAILABLE": 24,
    "TEMPORARY_CURRENT_EXCLUSION": 43,
    "INELIGIBLE": 2,
    "UNRESOLVED": 10
  },
  "UNRESOLVED_CODES": [
    "000055",
    "006479",
    "006480",
    "019524",
    "019525",
    "019736",
    "019737",
    "021778",
    "022664",
    "270042"
  ],
  "UNRESOLVED_REASON_COUNTS": {
    "STATUS_BINDING_INSUFFICIENT": 5,
    "OFFICIAL_SOURCE_CONFLICT": 3,
    "TLS_OR_TRANSPORT_FAILURE": 2
  },
  "MANUAL_OWNER_REVIEW_REQUIRED": 10,
  "MANUAL_OWNER_REVIEW_CODES": [
    "000055",
    "006479",
    "006480",
    "019524",
    "019525",
    "019736",
    "019737",
    "021778",
    "022664",
    "270042"
  ],
  "FALSE_NEGATIVE_CAUSE_COUNTS": {
    "DYNAMIC_RENDER_REQUIRED": 3
  },
  "FALSE_NEGATIVE_CAUSE_SEMANTICS": "Newly resolved shares only; previous access failure was not proof of business exclusion. Unresolved10 are not counted as proven false negatives.",
  "SP500_UNRESOLVED": 0,
  "NASDAQ100_CURRENT_DIRECT_SALES_SCOPE": "PARTIAL",
  "CURRENT_ELIGIBLE_EXACT_SHARES": 24,
  "TOTAL_SOURCE01_CONTRACTS": 6,
  "SOURCE01_COVERED": 3,
  "NEED_NAV_SOURCE": 21,
  "NAV_NEXT_INPUT_ROWS": 24,
  "RAW_EVIDENCE_REUSED": 1,
  "NEW_RAW_EVIDENCE": 7,
  "DUPLICATE_RAW_DOWNLOADS": 0,
  "RAW_COUNT_SEMANTICS": "Unique retained original response bodies: six HTTP responses (four405 plus two200 PDF) and one browser PDF=7 new; historical manager root reused once. AX/text/png/renamed-PDF copies are derivatives, not new downloads.",
  "DUPLICATE_SEMANTICS": "No repeated successful original URL/body download. One TH browser revisit for notice href logged. Generic405 extracted text coincides across four distinct URLs; raw byte hashes differ. Incomplete browser operation actual wire count not exposed.",
  "NETWORK_REQUESTS": {
    "instrumented_http_attempts": 7,
    "browser_top_level_navigations": 15,
    "browser_attachment_operations": 2,
    "underlying_browser_wire_requests": "NOT_EXPOSED",
    "automatic_resource_requests": "NOT_EXPOSED",
    "dns_tcp_admitted_hosts": 6
  },
  "SUCCESS": {
    "instrumented_http": 2,
    "browser_navigation_retained": 13,
    "browser_original_attachment": 1
  },
  "FAILURES": {
    "instrumented_http": 5,
    "browser_navigation": 2,
    "browser_attachment_operation_timeout": 1
  },
  "NETWORK_SUCCESS_SEMANTICS": "Browser navigation success means retained rendered page or blank PDF viewer, not business proof; attachment timeouts are not HTTP wire counts.",
  "RETRIES": 0,
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "CONSERVATION": {
    "ROWS": 79,
    "UNIQUE_CODES": 79,
    "DUPLICATES": 0,
    "MISSING": 0,
    "EXTRA": 0,
    "UNTOUCHED_ROWS_ORIGINAL_FIELDS_INHERITED": 66
  },
  "SOURCE02_STATUS": "NOT_PASS",
  "INDEPENDENT_ACCURACY_REVIEW": "SEE_SEPARATE_HASH_BOUND_ACCURACY_REVIEW",
  "CURRENT_CHECK_CUTOFF": "2026-10-18T08:08:33.201179+00:00",
  "BRANCH": "fund-nasdaq100-final-13-closure-20261018",
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "NEXT_ACTION": "RETURN_TO_OWNER_WITH_EXACT_NASDAQ100_OFFICIAL_PAGES_TO_CHECK"
}
```

Fresh Review及其输入SHA单独存档；本文件不自称审查已通过。完整79行、eligible、NAV均从同一结果重建。SOURCE02仍NOT_PASS。

本轮只处理最新业务结果中的 Nasdaq100 未决精确份额。S&P500 已闭合，不再重查。所有仍需Owner人工确认的项目均提供精确官方页面和需要查看的字段，不再要求Owner自行搜索。
