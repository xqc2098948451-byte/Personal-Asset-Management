# SOURCE02 字段级正式来源准入 — 2026-10-18

`RESULT = WU014_BLOCKED_BY_FORMAL_FIELD_SOURCE_COVERAGE`。属于现有 WU-014；本轮不新建正式 WU。

9/9 必需字段组各至少有一条正式官方路径，但精确份额覆盖为 68/79，仍缺 11 个 exact-share × field 单元，因此 SOURCE02 仍为 NOT_PASS。独立审查 PASS 表示本次评估准确，不表示来源覆盖或 runtime 门禁已通过。

## Owner policy / governance alignment

Owner 决策见 SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.md / .json。BCR-003、MD-09、IPCR-010 的当前有界用途、可替换 adapter 和 fail-safe 合同可按本次规则解释，使用最小解释附录；冻结 Product/Architecture/Implementation 正文、manifest 与 .gpt-codex 未更改。旧条款/能力评估保留历史，不覆写。

准入单位为 source + field + exact scope + recipe。一般条款不确定性与 FORMAL_V1 可以并存；只有明确适用于当前用途的禁止才 fail closed。没有把 Owner 截图、普通目录访问或空动态容器当作正式字段证据。

## 剩余自动官方字段缺口

| Parent | Field | Exact shares |
| --- | --- | --- |
| 017028 | DIRECT_SALES_ELIGIBILITY | 017030 |
| 019524 | PURCHASE_LIMIT | 019524, 019525, 022664 |
| 019736 | PURCHASE_LIMIT | 019736, 019737 |
| 270042 | DIRECT_SALES_ELIGIBILITY | 000055, 006479, 006480, 021778, 270042 |

广发缺其个人自身直销规则的可验证自动路径：原管理人招募说明书的普通 HTTP 返回405，正常浏览器 PDF 未取得正文。国泰017030正常公开产品页的销售栏目本次未取得直销机构字段；017028、160213本次已自动取得并仅按各自 exact scope 登记。华泰柏瑞、宝盈所缺为当前限额公告的自动路径：前者HTTP/正常浏览器无响应，后者HTTP403且浏览器PDF未取得正文。原业务事实和Owner材料继续保留，均未重分类。精确URL、refs和原因见 blockers.csv 与 observations.json。

## 证据与请求边界

从前次90个host、28个current-role候选及 accepted freeze/evidence refs 程序提取source paths。近期成功自动原始证据按URL/代码/字段/日期/hash复用；EID用于已支持的具体字段，没有因HTTPS失败否定已有HTTP披露路径，也未重请求全部79份额。

本轮5次HTTP单次尝试、6次浏览器顶层导航；浏览器子请求总数未知。HTTP与浏览器是必要的正常方法验证，不含多周期或频率试验。DNS/peer/TLS/HTTP/MIME在工具可提供时记录；浏览器未暴露的网络字段保持unknown。华泰柏瑞失败导航的精确时间未独立保存，记录已知时间区间，不伪造精确retrieved_at。

少数旧AX文本因Git checkout换行由LF转CRLF，验证明确记录原始规范文本hash、本地文件hash与仅限AX文本的CRLF→LF转换；HTTP body不做该转换。文本提取输出只使用已接受且body/text双hash配对的结果，或直接解析原PDF；不读取未经验证的伴随文本。旧Word97官方文档的自动main-document提取recipe继承 FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-doc-extract.py，仅读CFB/FIB/PlcPcd、不执行宏。

万家状态recipe保留精确产品页、公开fundState请求代码绑定、直接机构DOM、有效限额公告的完整组合；空响应fundcode不作为唯一身份依据，颜色/minmoney/NAV日期均不作申购限额或状态日期。

## 机械验证与停止边界

验证命令：`python docs/work-units/SOURCE02-FORMAL-FIELD-ADMISSION-20261018-verify.py`。完整结果见 verification.json。79×9矩阵从formal子集重建，与711行role map及blocker反集一致；冻结CSV hash和23/79/29/48/2/0守恒通过。业务日期、公开日期、抓取/本地保存时点分别保留，未知不填造。

SOURCE02未通过，因此未进入WU014 runtime：没有model/migration/service/snapshot导入实现，未运行runtime targeted/code review/full backend。PARTIAL_REPLACEMENT_PROTECTION、HISTORY_IMMUTABILITY运行时测试均NOT_RUN；这不把冻结输入不变伪称运行时测试通过。SOURCE01未修改，NAV Owner范围仍29 available / 23 CNY required / 6 USD not required / 0 gaps / CLOSED。WU016/WU020/scheduler/cleanup/push/merge均未执行。

## 完整返回值

```json
{
  "RESULT": "WU014_BLOCKED_BY_FORMAL_FIELD_SOURCE_COVERAGE",
  "CURRENT_ROLE_SOURCE_PATHS": 126,
  "FORMAL_V1_SOURCE_ENTRIES": 331,
  "FORMAL_V1_PARTIAL_ENTRIES": 0,
  "TECHNICALLY_BLOCKED": 16,
  "SEMANTICS_NOT_VALIDATED": 7,
  "EXPLICIT_PROHIBITION": 0,
  "HISTORICAL_ONLY": 1,
  "REQUIRED_FIELD_GROUPS": 9,
  "FIELD_NOT_PRESENT": 3,
  "FORMAL_FIELD_GROUPS_COVERED": 9,
  "FORMAL_FIELD_GROUPS_MISSING": [],
  "SOURCE02_FIELD_SOURCE_COVERAGE": "COMPLETE",
  "FORMAL_SOURCE_EXACT_SHARE_COVERAGE": "68/79",
  "EXACT_FIELD_CELLS_COVERED": 700,
  "EXACT_FIELD_CELLS_REQUIRED": 711,
  "MISSING_EXACT_FIELD_CELLS": 11,
  "CURRENT_SOURCE_USE_ADMITTED_FOR_V1": "NOT_PASS",
  "SOURCE02_STATUS": "NOT_PASS",
  "SOURCE_REVIEW": "PENDING",
  "WU014_IMPLEMENTED": "NO",
  "TARGET_PARENT_COUNT": 23,
  "EXACT_SHARE_ROWS": 79,
  "AVAILABLE": 29,
  "TEMPORARY": 48,
  "INELIGIBLE": 2,
  "UNRESOLVED": 0,
  "SNAPSHOT_VERSION": null,
  "MANIFEST_HASH": null,
  "PARTIAL_REPLACEMENT_PROTECTION": "NOT_RUN",
  "HISTORY_IMMUTABILITY": "NOT_RUN",
  "OWNER_ADJUDICATION_PROVENANCE": "PRESERVED_IN_FROZEN_INPUT_NOT_PROMOTED_TO_OFFICIAL",
  "TARGETED_TESTS": "ASSESSMENT_VERIFIER_PASS; WU014_RUNTIME_NOT_RUN",
  "FRESH_CODE_REVIEW": "NOT_RUN",
  "FRESH_FULL_BACKEND": "NOT_RUN",
  "FULL_BACKEND_TEST_COUNT": null,
  "NAV_OWNER_SCOPE": {
    "TOTAL_AVAILABLE": 29,
    "NAV_REQUIRED_CNY": 23,
    "NAV_NOT_REQUIRED_USD": 6,
    "NAV_REQUIRED_GAPS": 0,
    "NAV_REQUIRED_SCOPE_STATUS": "CLOSED"
  },
  "SOURCE01_MODIFIED": "NO",
  "WU016_STARTED": "NO",
  "WU020_STARTED": "NO",
  "SCHEDULER_ENABLED": "NO",
  "CLEANUP_ENABLED": "NO",
  "THIRD_PARTY_BUSINESS_SOURCES_USED": 0,
  "FINANCIAL_LOGIN_USED": "NO",
  "SECURITY_GUARD_BYPASS_USED": "NO",
  "PUSH": "NOT_PERFORMED",
  "MERGE": "NOT_PERFORMED",
  "BRANCH": "wu014-field-scoped-formal-source-admission-20261018",
  "NEXT_ACTION": "RETURN_TO_OWNER_WITH_ONLY_MISSING_AUTOMATIC_OFFICIAL_FIELD_SOURCES",
  "OWNER_SOURCE_POLICY": {
    "FORMAL_SOURCE_IS_FIELD_SCOPED": "YES",
    "CURRENT_AUTOMATED_FETCH_SUCCESS_REQUIRED": "YES",
    "FIELD_SEMANTICS_VALIDATION_REQUIRED": "YES",
    "EXPLICIT_PERMISSION_REQUIRED": "NO",
    "FIXED_REFRESH_FREQUENCY_PROOF_REQUIRED": "NO",
    "LONG_TERM_STABILITY_PROOF_REQUIRED": "NO",
    "SCHEDULER_REQUIRED": "NO",
    "EXPLICIT_CURRENT_PROHIBITION_FAILS_CLOSED": "YES",
    "CURRENT_AUTOMATED_FETCH_REQUIRED": "YES",
    "SEMANTIC_VALIDATION_REQUIRED": "YES",
    "FIXED_FREQUENCY_PROOF_REQUIRED": "NO"
  },
  "ASSESSMENT_REVIEW_INPUT_MANIFEST_SHA256": "4863c32fbaa71fe5bb4d0a0be2e54a1d00a1626ad9fa9bda744faa83e92b9004",
  "FIELD_REGISTRY_SHA256": "ef218214ecb5498f8c047a769ce0e5f371f6f4e9488496cea2c27422b74701b2",
  "COMMIT": "RETURNED_AS_FINAL_GIT_HEAD; NO_SELF_REFERENTIAL_COMMIT_HASH_IN_PAYLOAD",
  "SHA256": "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-sha256.json",
  "ARTIFACTS": [
    "SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.json",
    "SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.md",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-blockers.csv",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-browser-observations.json",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-build.py",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-current-fetch.jsonl",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-exact-scope.csv",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-fetch.py",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-fields.csv",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-host-role-disposition.csv",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-plan.md",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-request-manifest.jsonl",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-review-inputs.json",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-seal.py",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-sha256.json",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-sources.csv",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-verification.json",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018-verify.py",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018.json",
    "SOURCE02-FORMAL-FIELD-ADMISSION-20261018.md",
    "SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.csv",
    "SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.json",
    "SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv"
  ]
}
```

Owner将正式数据源准入改为field-scoped：官方来源只要当前能够通过正常、无安全绕过的自动方式取得目标字段，且字段语义、exact scope和provenance可验证，就列为FORMAL_V1 source。当前不要求证明固定刷新频率、长期稳定性或explicit licence；只有明确当前禁止、技术不可抓取、字段缺失或语义无法验证才阻断。该规则不改变已冻结的79条基金业务事实。
