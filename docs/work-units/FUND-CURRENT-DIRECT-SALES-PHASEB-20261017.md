# Phase B 当前管理人直销核验候选（待Fresh Review）

输入严格等于R5批准79条；按17manager当前来源逐码判断。当前状态不使用旧可购结果、历史NAV日或通用购买按钮。

```json
{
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
}
```

|Target|可购|暂停|资格不符|未决|
|---|---:|---:|---:|---:|
|NASDAQ100|7|15|2|34|
|SP500|0|8|0|13|

7条候选可购：南方016452/016453各10元、021000为200元；华安040046/014978单日单账户各5元；大成000834/008971按当前A/C各100元横幅。南方当前表及大成横幅没有完整标明period/account聚合，限额scope如实记PARTIAL，不从旧公告补写。
华夏6条、博时10条、招商2条、汇添富5条候选暂停。招商10/14新暂停覆盖9月旧10元限额；汇添富当前原始暂停表逐列覆盖五代码，恢复另行公告。
华安040047/040048当前USD产品绑定+现行招募明确直销不向个人开通外币/美元现钞，候选INELIGIBLE；份额身份仍active，不新增termination。易方达较窄的“直销中心暂不开通个人外币”不推广为全部自有渠道永久资格失败，仍未决。
其余47条未决保留明确原因，包括技术阻断、空code echo、只有disabled旗标而资格/状态语义未闭合、只有身份/NAV目录或模板。NO_CURRENT_RESTRICTION_PUBLISHED使用0次；无关键词未命中或技术失败推出可购/不存在。
只有CURRENTLY_AVAILABLE进入eligible与NAV-next清单；SOURCE01的6条合同仅离线exact-code join。旧3/75未沿用。SOURCE02仍NOT_PASS，生产/NAV/fee/index/FX adapter及scheduler未实施。
新source matrix R2只变3销售组并投影R5身份；其余原14组数据原样保留。gaps保留旧NAV/fee/index/FX/adapter/terms余项，身份旧缺口明确标R5当前运营已闭合。

## Manager coverage

|管理人|输入|可购|暂停|不符|未决|
|---|---:|---:|---:|---:|---:|
|万家基金管理有限公司|2|0|0|0|2|
|华夏基金管理有限公司|6|0|6|0|0|
|华安基金管理有限公司|4|2|0|2|0|
|华泰柏瑞基金管理有限公司|3|0|0|0|3|
|南方基金管理股份有限公司|3|3|0|0|0|
|博时基金管理有限公司|10|0|10|0|0|
|嘉实基金管理有限公司|5|0|0|0|5|
|国泰基金管理有限公司|3|0|0|0|3|
|大成基金管理有限公司|2|2|0|0|0|
|天弘基金管理有限公司|6|0|0|0|6|
|宝盈基金管理有限公司|2|0|0|0|2|
|广发基金管理有限公司|5|0|0|0|5|
|建信基金管理有限责任公司|5|0|0|0|5|
|招商基金管理有限公司|2|0|2|0|0|
|摩根基金管理（中国）有限公司|8|0|0|0|8|
|易方达基金管理有限公司|8|0|0|0|8|
|汇添富基金管理股份有限公司|5|0|5|0|0|

全部官方观测仅代表实际checked_at/current_check_cutoff范围。无金融登录、账户token/cookie、私有App接口、CAPTCHA绕过或第三方决策来源；SEARCH=0。网络SUCCESS只表示HTTP200完整且非WAF，不代表业务绑定成功。
