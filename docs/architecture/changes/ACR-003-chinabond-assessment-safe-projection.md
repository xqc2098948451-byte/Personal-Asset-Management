# ACR-003 — ChinaBond 隔离评估的 hash-only 响应证据与安全字段投影

Baseline candidate: `ARCHITECTURE_BASELINE_V4`；starting main `9c6a1ba375055c649c2dda189d9442c26e8ca5d3`。

Status: `FIXED WORK CANDIDATE / PENDING EXACT-SHA INDEPENDENT REVIEW AND PUBLICATION`。

## 原因与裁决

ACR-002 的隔离 POST 实现连续三次独立审查发现：响应任意字段、获准展示字段及短凭据文本均可能将 secret 写入原始 body。其“额外 metadata 仅保留原件”和“安全原件”条款无法同时保证拒存未知凭据。用户已授权本最小变更。ACR-002 的两个精确 HTTPS target、固定请求、六券、8 次预算、限速、大小、PublicHTTP DNS/SSRF/TLS/redirect 边界和 source 准入要求全部继续有效；本记录仅替换该 assessment phase 的响应证据持久化合同。其他来源与生产 evidence/retention 合同不变。

对于这两个 POST，响应 body **默认且本阶段始终不落盘**。完整且未截断的响应只记录整份原始字节的 SHA-256、字节数、状态/MIME、请求与采集时间、target、固定请求 hash、DNS/TLS/执行 SHA、parser/contract 版本；超限响应只记录已接收有界前缀的 hash、前缀长度及 `TRUNCATED`，不得称为完整 body hash。任何错误、未知 MIME/结构、非 2xx、redirect、JSON 拒绝或投影拒绝都只留安全元数据和否定结果；不得将响应片段、任意响应头、异常文本、脱敏 body 或秘密检测结果写入证据。body availability 必须明确为 `NOT_RETAINED`，不得称 `PRESENT` 或可用于逐字 replay。

ACR-002 中“额外 JSON metadata 仅保留原件”“先保留有界安全原件”以及默认原文留存，**对本隔离评估被本 ACR 取代**。未知字段完全忽略；不能仅凭检查字符串中是否含 `api_key`、`password` 等词决定保存原文。未来若需要保存特定原文，须另行审查精确 schema、保密边界和授权；本 ACR 不开启此例外。

## 只读投影合同

仅在完整 2xx `application/json` 响应通过 ACR-002 的严格 UTF-8、无重复键、有限深度/大小、非对象拒绝及端点结构校验后，产生 assessment-only JSON 投影。投影仅限请求绑定的六券；报价表中其他债券行不保存。每条投影记录携带请求债券代码或报价行中严格匹配的六券代码、固定已审查 JSON path、完整原 body SHA-256、采集 UTC 时刻、投影版本和字段状态。不得写入业务 DB、source registry、accepted observation、replay pin 或 published calculation；投影不是原始响应，也不能代替精确原文 replay。

允许保存的值采用闭合类型规则：六券代码只能是合同中的数字字面量；价格、利率、期限等字段只能是对应已审查展示 path 的有限非负十进制数，保留原 JSON 数值或严格十进制字符串及其单位未验证状态，不自行换算；日期/时间只允许可完整解析、具明确时区的格式，其他时间原文不保存；机构仅对响应逐行明确等于官方页面已证明的 `0002` / `农业银行` / `中国农业银行` 时记录 `ABC_MATCH`，其余仅记 `UNVERIFIED`，不保存自由文本。债券名称、合同自由文本、任意 metadata、未知字段、列表中的非六券行及不符合闭合规则的值一律不保存；已审查 path 可记 `PRESENT_UNPROJECTED` / `INVALID` / `MISSING`，但不得附原值或该值的单独 hash。路径须来自端点固定白名单，不能从响应对象动态生成。任何输出均不得包含任意响应字符串、错误正文或响应头。

字段投影必须同时保留“值可读”与“金融含义已验证”的区别。请求筛选 `traderCode=0002` 不证明响应机构；仅 `ABC_MATCH` 可作为机构候选，还需逐行与官方页面语义核对。HTTP成功、JSON成功或投影成功都不代表 SOURCE-05、字段单位、报价日期或债券合同通过。报价 lag 仅在响应自身给出完整真实日期、时间、时区时计算；本机请求日期、HTTP Date 和 fetched-at 不得代替。六券 228 行矩阵只依据实际响应逐字段更新，缺失与不确定项维持 `MISSING` / `NOT_VALIDATED`。

## 审查与适用范围

本正文、MD-03 链接及架构索引经新独立 Reviewer 对精确 work SHA 审查通过后，由单独 publication 固定 V4 manifest，再集成到 main。后续代码须另以精确 SHA 独立审查且集成，才可作一次受限真实 POST phase。代码审查重点是无原始 body/任意字符串落盘、固定路径和闭合类型、异常路径同样 hash-only、限速/预算/安全边界回归。既有三次 FAIL 报告保留，不冒充 PASS。

本记录不批准 ChinaBond 替换 ABC 来源、生产 adapter、长期原文保存、SOURCE checkpoint、release/Gate8/Gate9 或 production cleanup；原 source-substitution ACR 仍单独要求。Product/Frontend V1、Implementation Plan V2、需求映射与其他 architecture 正文不变。
