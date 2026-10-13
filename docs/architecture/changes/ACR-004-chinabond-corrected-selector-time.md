# ACR-004 — ChinaBond 六券选择器纠正与报价时间安全投影

Baseline candidate: `ARCHITECTURE_BASELINE_V5`; starting main `d4f8cc8d646517a5e668724c2d66ac90ff211878`.

Status: `WORK CANDIDATE / PENDING EXACT-SHA INDEPENDENT REVIEW AND PUBLICATION`.

## 原因与最小裁决

用户确认第六只债券为 `2604103 / 26农发贴现03`，而 ACR-002 的隔离评估选择器误写 `2604106`。本 ACR 仅将六券集合中的 `2604106` 替换为 `2604103`；其余五券、两个精确 HTTPS POST target、固定请求、农行筛选 `0002`、日期、预算、限速、PublicHTTP DNS/SSRF/TLS/redirect/无认证边界均不变。用户确认与中国货币网同券公告是身份候选，不因此批准债券合同或 ChinaBond 来源。旧 `2604106` 查询和 228 行矩阵是不可改写的历史否定证据；新六券矩阵须另建版本。

ACR-003 已将 `curTimeStr` 列入固定 JSON path，却在无时区时只记录 `PRESENT_UNPROJECTED`。本 ACR 仅扩展该字段的闭合安全投影，不增加任何其他响应字段。原始完整响应继续只留 SHA-256、长度与安全元数据；任何响应 body、任意字符串、secret、session 或单字段原值 hash 均不得落盘。

## `curTimeStr` 的闭合规则

仅在 ACR-003 的完整 2xx、严格 UTF-8/JSON、端点 schema、六券行匹配全部通过后，从报价行固定 `$.cashBondList[i].curTimeStr` 或 `$.newIssueBondList[i].curTimeStr` 投影。保留固定 JSON path、完整 body SHA-256、采集 UTC 时间、严格状态及投影版本。仅接受字符串且精确匹配并经日历/钟点校验的下列形态：`HH:mm`、`HH:mm:ss`、`YYYY-MM-DD HH:mm`、`YYYY-MM-DD HH:mm:ss`，或 ACR-003 已接受的带明确 UTC offset 的 ISO 完整时间戳。长度有界，不接受前后空白、任意 suffix、数字 epoch、自由文本或动态 path。只有这些验证通过的数字、连字符、冒号、空格、`T`、`Z`、`+`、`-` 字符组成的完整值可保存；其余只记 `PRESENT_UNPROJECTED`/`INVALID`/`MISSING`，不得保存原值、局部片段或值 hash。

投影必须显式分类 `TIME_ONLY_UNZONED`、`DATETIME_UNZONED` 或 `DATETIME_ZONED`。`TIME_ONLY_UNZONED` 没有来源日期/时区，`DATETIME_UNZONED` 没有来源时区，二者都不是可计算的绝对来源报价时刻。官方报价页将选择器标为“报价日期”、列标为“报价时间”，但仅把 `quotationDate` 作为请求筛选，并直接显示 `curTimeStr`；页面没有证明两者可合成为逐行绝对时间，也没有证明时区。不得从请求日期、HTTP Date、采集时间、主机时区推断缺失部分。只有响应自身提供完整有效日期、时刻与明确时区，并经页面字段语义核对，才能计算 `fetched_at - source_quote_timestamp`；否则 lag 为 `NOT_EVALUATED`。

该投影只用于评估实际格式、日期与时区缺口。价格的机构/买卖方向、全价、分母、币种、basis 仍逐字段独立验证；可读值不等于已接受金融事实。不得由一个查询日、一次 POST 或两个相同响应宣称稳定性周期。ChinaBond recurring automation、衍生报价留存与第三方复用权限须另有肯定证据；缺失时 SOURCE-05 仍 `NOT_VALIDATED`，不得实现 production adapter。

## 生效与边界

本 docs-only work 经全新独立 Reviewer 对精确 SHA 审查 PASS 后，以单独 publication 固定 V5 manifest，再集成 main。其后 assessment-only 实现须另行精确 SHA 审查与集成，才能执行一次受限真实 POST phase；旧代码和旧证据不因本 ACR 自动成为新六券结果。Product/Frontend V1、Implementation Plan V2、其他 architecture 正文与 SOURCE-01/02/03/05/06 状态不变；production cleanup、release/deployment/Gate8/Gate9 均不升级。
