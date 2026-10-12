# ChinaBond 六券字段覆盖与访问评估

日期：2026-10-13（Asia/Shanghai）。Assessment branch：
`source-chinabond-assessment-20261013`；parent：
`81587e65dcac9cda1477ad58959fa4ea69b02ddb`。
[字段组合决议](../decisions/SOURCE-field-composition-20261013.md) 已由独立 Reviewer
对 `492607ffab44941eb732d5cc085fdf0ae47348e5` 审查 PASS，并普通合入该 parent 后才发请求。
本文件只记录 isolated assessment，不注册业务来源，不实现 adapter，不创建持仓或计算结果。

## 实际请求与当前边界

用户给定完整 target：
`https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/`。
一次完整 literal GET assessment attempt，原 PublicHTTP 在公网 DNS 检查拒绝
`198.18.0.16`；实际 HTTP transport 次数 **0**，无 response/body/HTTP status。
开始 UTC `2026-10-12T19:59:26.473698+00:00`，正常请求内 DNS 检查 UTC
`2026-10-12T19:59:26.601375+00:00`，结束 UTC `2026-10-12T19:59:26.612354+00:00`。
上述时间是失败尝试时间，不是 quote time 或成功 fetched_at。

原客户端、SSRF、TLS verification、redirect 拒绝、MIME/2MiB/单 attempt/host budget
均保持原合同；没有发登录、cookie、验证码、隐藏接口或绕过请求。因未取得页面，
SSR HTML/XHR/JSON/API、农业银行机构过滤、buy/sell side、price basis、单位、币种、
yield 出处、robots/terms、基础资料/规则链接均未能观察。未猜 URL 或继续同 host 的失败请求。
这证明本次访问被本机 DNS 前置条件阻塞，不能证明 ChinaBond 没有这些数据或无法匿名使用。

请求 metadata 位于 WU-017 ignored `.venv/source-chinabond-assessment-20261013/`：
`quote-page-first-result.json` SHA-256
`c80f1dec70974697d7fd437e037d6fad794897eb89ab12d58d87b6629492eb11`。
它不是 raw response body。原 record 的 `default_tls_verified=true` 表示 transport
配置 `verify=True`，不能解释成已完成远端 TLS handshake；独立追加的
`quote-page-first-provenance-clarification.json` 明确实际 TLS/HTTP 均未到达，原 record/script/log 未改。
本轮已向用户请求仅追加 `www.chinabond.com.cn` 与 `eid.csrc.gov.cn` 到现有 DNS blacklist
并应用/重载；尚未收到完成答复，未修改网络配置或重复请求。
此新 host 问题不撤销四个旧债券源 host 的 DNS RESOLVED 决议，旧503/412/HTTP404路径仍不重试。

## Source-level matrix

| Source | Anonymous | HTTPS | Stable | Delay | Permission assessed | Suitable role |
| --- | --- | --- | --- | --- | --- | --- |
| ChinaBond 给定报价页 | NOT_OBSERVED：HTTP前拒绝 | target 为 HTTPS；实际 TLS 未到达 | NOT_OBSERVED：0 HTTP样本 | UNKNOWN：无原 quote timestamp | NOT_ASSESSED：页面/robots/terms 均未取到 | PROFESSIONAL_MARKET_AGGREGATOR 候选；不能批准为 SOURCE-05 主源 |
| MOF/treasury 三份既有公告 | 既有匿名 GET 无 auth/cookie | 既有正常 HTTPS body；accepted 2xx，精确成功 status 未保留 | 只证此窗口三文档，不证报价周期稳定性 | 静态发行文件；不作为 quote time | copyright/公开可见不等于自动采集许可，仍待核 | AUTHORITATIVE_CONTRACT 原文候选；必须补同券 code binding、有效 revision 和缺失惯例 |
| ABC 旧报价渠道 | 未验证，保留原失败 | quote host 默认 TLS 拒绝 unsafe legacy renegotiation | NOT_VALIDATED | 无可测报价 lag | NOT_VALIDATED | 冻结 preferred/fallback 渠道约束未修改 |
| QuantLib | 本轮未运行 | 不适用网络请求 | 本轮未验证新输入 | 不生成报价时间 | 不代替外部来源许可 | CALCULATED；本轮无 calculated metrics |

ChinaBond 只是待验证专业来源；institution=农业银行即使将来取得，也不能把 provider 改写成农行。
SOURCE-05 promotion 与 ABC 降为 fallback 仍须独立 source ACR/必要计划变更。
SOURCE-06 可在冻结已允许的 issuer/合法登记托管角色内补字段，但品牌名不能自动赋予合同权威。

## 延迟观察

| Sample | Attempt time UTC | Actual quote_date / quote_time | Successful fetched_at | Lag / cross-trading-day |
| --- | --- | --- | --- | --- |
| 1 | 2026-10-12T19:59:26.473698+00:00 | UNKNOWN / UNKNOWN | 无成功 body | NOT_EVALUATED |
| 2 | 未执行：等待明确 DNS 恢复答复 | UNKNOWN / UNKNOWN | 无 | NOT_EVALUATED |

无法从失败尝试或 source HTTP Date 补造 quote 时间。两个真实成功时间点才开始评估访问稳定性；
同一旧表的两次成功获取仍不代表多个正常报价周期/休市验证。FRESH/STALE/MISSING/CONFLICT
继续按 frozen calendar/disclosure/fallback 规则，不把延迟自动判 Investment Risk RED。

## 六券覆盖结论与原证据

六券仅是用户确认的 selector：`250420 / 230407 / 250220 / 269953 / 2604106 / 260016`。
全部 ChinaBond 字段因无 raw 保持 MISSING。既有 MOF 三公告给 `269953`、`260016`
同名期次候选的部分合同条款；三原文均不含六个代码，不能据名称把这些条款发布为该 code 的 accepted revision。
原计划的“招标确定”和结果公告值分别留证，不用发布日期/缴款日代替 issue/value/settlement。
不从亿元发行规模推 unit/CNY，不把“节假日顺延”变成已知具名 calendar/完整 business-day convention。

| Bond | MISSING | AVAILABLE_NOT_YET_VALIDATED | VERIFIED |
| --- | ---: | ---: | ---: |
| 250420 | 38 | 0 | 0 |
| 230407 | 38 | 0 | 0 |
| 250220 | 38 | 0 | 0 |
| 269953 | 28 | 10 | 0 |
| 2604106 | 38 | 0 | 0 |
| 260016 | 25 | 13 | 0 |
| Total | 205 | 23 | 0 |

每券 16 quote 字段与22 contract/conventions字段，合计228行。相同概念在不同事实 role 中分别保留。
MISSING 只表示本次未取得所需可验证证据，不断言 provider 没有发布该字段。
所有 candidate 的 accepted_value 为 null；无 VERIFIED、CONFLICT、NOT_APPLICABLE 或 CALCULATED_ONLY。
Calculated 列的 NOT_EVALUATED 仅表示本轮未提供任何计算事实，不意味着身份字段需要计算。
单站缺少 YTM 不否定其他字段；official_yield 当前没有 raw 支持，不能用 calculated YTM 补成官方值。
SOURCE-05/06 均 NOT_VALIDATED；三种用户债类别不代替冻结五类合同覆盖。

| Original document / exact target | Raw SHA-256 | Bytes |
| --- | --- | ---: |
| `https://zwgls.mof.gov.cn/ywgg/202608/t20260819_3995798.htm` | `651d7756a306971b4df20282997c53adbab525e69e9e0a84c78858ea17b2768f` | 19711 |
| `https://zwgls.mof.gov.cn/ywgg/202608/t20260807_3995082.htm` | `8ead5dc5f86c2038899b9d969c9d90c9f9d5ef9823936f9597d405184d08d5a3` | 17613 |
| `https://zwgls.mof.gov.cn/ywgg/202608/t20260814_3995472.htm` | `17c9efbb6bbc91e0049384ae9f41b0c826ba806eb4918bbd574012a95bb5f995` | 16205 |

这些是既有 WU-018 原件，本轮未重取。逐字段 source URL、raw hash、fetched UTC、原文版本、
物理行号/UTF8 byte locator、代码缺失及计划/结果差别见 ignored
`.venv/source-chinabond-assessment-20261013/offline-issuer-coverage/`。
JSON 矩阵 SHA-256：`74fbc34ed3d07636839910a202287c5d79740278b28333fa98d4ca80b0f2d104`；
CSV：`27a1b264e53617d019925702858c484a034753710d766f18b54d00360b5f1e02`；
最终 manifest `evidence-hashes.final.json`：
`237cefb3166bc55b4d79e078dc08c0151a33fe5a675b24591e89b381c5e68eaa`。
首次 manifest 在 builder 结束前捕获未写完的 build.log，原件保留并追加 sealing note；
封口只使用 final manifest，所列 bytes/hash 全匹配。
own Python3.13.16 离线校验 exit0，原018全部55证据文件及 ChinaBond首失败哈希未变。
这不是 SOURCE/运行/Gate PASS；无真实账户、业务DB、source注册、obs、pins、validation window 或 adapter。

## 后续最小 scope 与独立工作

当前 **不进入 WU-017/WU-018 production adapter implementation**。
可直接继续的最小 assessment scope：用户确认两个 exact host DNS 恢复后，经原 PublicHTTP
复检给定页；只从取得的原 HTML/JS 发现公开 HTTPS endpoint，逐完整 literal GET 审核；
验证六 code 的农业银行 institution、真实用户 buy/sell、全价/单位/币种/日期及原 yield 可得性；
robots/terms/匿名使用边界、至少两个成功时间点与多个正常周期另留证。
不因页面缺某字段而丢掉已验证字段，也不把页面 accessibility 当整套 source approval。

证据充足并完成 source ACR 后的最小 quote adapter 建议范围为：已批准 exact GET →
按 verified schema 仅映射农业银行对应 instrument rows → 双侧 availability 与日期/单位/basis
严格验证 → 每 field provenance/修订/冲突保留 → typed staging；不做估值计算、不从另一侧补价。
当前 schema、机构/侧向、单位/时间和访问许可都未观测，该建议不是可以立即登记的运行源。
合同 adapter 另按已允许角色补官方 code binding、effective revision、face/currency/full schedule/
day-count/settlement/calendar/compounding/ex-coupon/irregular/结算日现金流规则，缺项维持 NE。
只使用新合法 HTTPS exact 文档，不重试旧 ADBC503/CDB412/HTTP404失败路径。

[基金集中披露与字段补漏](SOURCE-csrc-central-assessment-20261013.md) 已独立继续：
六基金逐字段旧原件和 SOURCE-03 benchmark map 有新离线核对；EID 等待新域名 DNS 恢复。
WU-013/014/015/017/018 各自 checkpoint 未完成，不发明新 DAG 依赖。
WU-030 仍完成；production cleanup 禁用，SOURCE/release/deployment Gates 仍 unclaimed。

## 六券逐字段 coverage matrix

<!-- MATRIX_FROM_SEALED_OFFLINE_ARTIFACT -->

| Bond | Role / Field | ChinaBond | Issuer/MOF | Other approved source | Calculated | FinalStatus |
| --- | --- | --- | --- | --- | --- | --- |
| 250420 | quote.bond_code | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.bond_name | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.bond_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.original_term | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.remaining_maturity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.investor_buy_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.investor_sell_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.quote_institution | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.quote_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.quote_time | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.official_buy_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.official_sell_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.price_basis | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.face_value_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | quote.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.maturity_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.issue_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.value_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.accrual_start_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.face_value_per_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.coupon_rate_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.coupon_frequency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.redemption_structure | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.nominal_cashflow_dates | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.complete_cashflow_schedule | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.document_revision_and_effectivity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.day_count_variant | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.settlement_evaluation_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.payment_calendar | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.business_day_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.compounding | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.ex_coupon_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.include_settlement_date_cashflows | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.irregular_period_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250420 | contract.change_revision_lineage | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.bond_code | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.bond_name | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.bond_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.original_term | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.remaining_maturity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.investor_buy_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.investor_sell_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.quote_institution | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.quote_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.quote_time | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.official_buy_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.official_sell_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.price_basis | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.face_value_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | quote.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.maturity_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.issue_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.value_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.accrual_start_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.face_value_per_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.coupon_rate_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.coupon_frequency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.redemption_structure | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.nominal_cashflow_dates | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.complete_cashflow_schedule | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.document_revision_and_effectivity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.day_count_variant | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.settlement_evaluation_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.payment_calendar | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.business_day_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.compounding | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.ex_coupon_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.include_settlement_date_cashflows | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.irregular_period_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 230407 | contract.change_revision_lineage | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.bond_code | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.bond_name | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.bond_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.original_term | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.remaining_maturity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.investor_buy_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.investor_sell_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.quote_institution | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.quote_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.quote_time | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.official_buy_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.official_sell_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.price_basis | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.face_value_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | quote.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.maturity_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.issue_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.value_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.accrual_start_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.face_value_per_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.coupon_rate_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.coupon_frequency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.redemption_structure | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.nominal_cashflow_dates | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.complete_cashflow_schedule | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.document_revision_and_effectivity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.day_count_variant | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.settlement_evaluation_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.payment_calendar | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.business_day_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.compounding | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.ex_coupon_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.include_settlement_date_cashflows | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.irregular_period_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 250220 | contract.change_revision_lineage | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.bond_code | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.bond_name | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2026年记账式贴现（五十三期）国债" (discount53_plan:L215) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | quote.bond_type | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "贴现债" (discount53_plan:L217) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | quote.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.original_term | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "182天" (discount53_plan:L217) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | quote.remaining_maturity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.investor_buy_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.investor_sell_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.quote_institution | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.quote_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.quote_time | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.official_buy_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.official_sell_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.price_basis | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.face_value_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | quote.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.maturity_date | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2027-02-25" (discount53_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.issue_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.value_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.accrual_start_date | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2026-08-27" (discount53_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.face_value_per_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.coupon_rate_type | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "贴现债" (discount53_plan:L217) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.coupon_frequency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.redemption_structure | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "按面值偿还" (discount53_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.nominal_cashflow_dates | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — {"nominal_redemption_date":"2027-02-25","adjustment_literal":"节假日顺延"} (discount53_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.complete_cashflow_schedule | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.document_revision_and_effectivity | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — {"document_number":"财办债〔2026〕181号","signed_date":"2026-08-18","publication_meta":"2026-08-19 17:08:00","effective_instrument_revision":null} (discount53_plan:L213) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.day_count_variant | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.settlement_evaluation_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.payment_calendar | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.business_day_convention | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "节假日顺延" (discount53_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 269953 | contract.compounding | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.ex_coupon_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.include_settlement_date_cashflows | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.irregular_period_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 269953 | contract.change_revision_lineage | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.bond_code | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.bond_name | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.bond_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.original_term | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.remaining_maturity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.investor_buy_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.investor_sell_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.quote_institution | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.quote_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.quote_time | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.official_buy_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.official_sell_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.price_basis | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.face_value_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | quote.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.maturity_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.issue_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.value_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.accrual_start_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.face_value_per_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.coupon_rate_type | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.coupon_rate | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.coupon_frequency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.redemption_structure | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.nominal_cashflow_dates | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.complete_cashflow_schedule | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.document_revision_and_effectivity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.day_count_variant | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.settlement_evaluation_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.payment_calendar | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.business_day_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.compounding | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.ex_coupon_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.include_settlement_date_cashflows | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.irregular_period_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 2604106 | contract.change_revision_lineage | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.bond_code | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.bond_name | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2026年记账式附息（十六期）国债" (coupon16_plan:L216, coupon16_result:L213) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | quote.bond_type | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "固定利率附息债" (coupon16_plan:L218, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | quote.coupon_rate | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "1.66%" (coupon16_result:L215, coupon16_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | quote.original_term | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "10年" (coupon16_plan:L218, coupon16_result:L215) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | quote.remaining_maturity | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.investor_buy_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.investor_sell_full_price | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.quote_institution | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.quote_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.quote_time | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.official_buy_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.official_sell_ytm | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.price_basis | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.face_value_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | quote.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.maturity_date | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2036-08-15" (coupon16_plan:L221, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.issue_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.value_date | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.accrual_start_date | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2026-08-15" (coupon16_plan:L221, coupon16_result:L215) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.face_value_per_unit | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.currency | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.coupon_rate_type | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "固定利率附息债" (coupon16_plan:L218, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.coupon_rate | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "1.66%" (coupon16_result:L215, coupon16_plan:L220) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.coupon_frequency | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "半年" (coupon16_plan:L221, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.redemption_structure | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "2036年8月15日偿还本金并支付最后一次利息" (coupon16_plan:L221, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.nominal_cashflow_dates | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — {"recurring_coupon_days":["2月15日","8月15日"],"nominal_redemption_date":"2036-08-15","adjustment_literal":"节假日顺延"} (coupon16_plan:L221, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.complete_cashflow_schedule | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.document_revision_and_effectivity | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — {"plan_number":"财办债〔2026〕168号","plan_signed_date":"2026-08-03","plan_publication_meta":"2026-08-07 09:00:00","result_number":"国债业务公告2026年第134号","result_signed_date":"2026-08-14","result_publication_meta":"2026-08-14 16:15:00","effective_instrument_revision":null} (coupon16_plan:L214, coupon16_result:L14) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.day_count_variant | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.settlement_evaluation_convention | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.payment_calendar | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.business_day_convention | MISSING / no raw | AVAILABLE_NOT_YET_VALIDATED — "节假日顺延，下同" (coupon16_plan:L221, coupon16_result:L216) | MISSING / no raw | NOT_EVALUATED / 未运行计算 | AVAILABLE_NOT_YET_VALIDATED |
| 260016 | contract.compounding | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.ex_coupon_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.include_settlement_date_cashflows | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.irregular_period_applicability | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
| 260016 | contract.change_revision_lineage | MISSING / no raw | MISSING | MISSING / no raw | NOT_EVALUATED / 未运行计算 | MISSING |
