# 字段级公开来源组合与 ChinaBond 候选评估

日期：2026-10-13（Asia/Shanghai）。起始 main：
`483c94e08e8ff62373705c72708c62e3dea20bdc`。
依据：用户本轮《Source Field Composition + ChinaBond Assessment》指令；
MANUAL_GIT_GOVERNANCE / ARCHITECTURE_BASELINE_V2 / IMPLEMENTATION_PLAN_V2。
这是 docs-only 执行解释和 assessment 边界，不是 SOURCE PASS、运行实现或冻结变更。

## 冻结核对结论

结论为用户指令的情况 A：现有架构允许不同事实来自分别审核的来源，
没有要求单一网站提供一个 instrument 的全部字段；本解释不创建 ACR/IPCR。

| 冻结依据 | 已有规则及其含义 |
| --- | --- |
| [MD-02](../architecture/05-market-data-architecture.md#md-02) | 基金元数据由 CSRC 目录和管理人招募资料核对；债券基础资料由发行人公告与合法登记托管机构同券合同信息支持。不同来源可承担不同事实。 |
| [MD-03](../architecture/05-market-data-architecture.md#md-03) | 分别保存 source/date/semantic/hash，修订追加；冲突保存双方，不能最后抓取覆盖。fallback 的同 instrument/share/currency/date/side 约束仍有效。 |
| [DM-01](../architecture/02-domain-model.md#dm-01)、[DB-02](../architecture/03-database-design.md#db-02) | 市场事实、合同 revision、计算事实与其 evidence/输入引用分别可追溯，不创建无来源的拼装事实。 |
| [RC-03 / RC-04](../architecture/06-risk-calculation-engine.md#rc-03) | 合同/conventions 和双侧报价共同提供计算输入；官方报价收益率与计算收益率分离，缺项/冲突按原规则降级。 |
| [WU-018](../implementation/WORK_UNITS.md#wu-018)、[SOURCE-06](../implementation/LOCAL_ACCEPTANCE_PLAN.md#source-validation-checkpoints) | 允许发行人/财政/政策行公告及合法托管资料，要求逐字段来源、同券完整 schedule 核对及五类覆盖。 |
| [MD-05 / MD-06 / MD-07](../architecture/05-market-data-architecture.md#md-05) | 实际周期、访问许可、精确来源和版本必须验证；required input、revision、conflict、validation/history/body/pin 保护不因组合而解除。 |

`SOURCE checkpoint validates required facts, not single-site completeness.`
同一 instrument 的不同事实可以组成完整 evidence contract；每个参与来源和
事实都须在对应范围通过审核。部分覆盖不是整站失败，也不是完整 checkpoint PASS。
全市场基金池完整性、债券五类范围和多个真实周期要求不减少。

另一个冻结边界明确存在：[WU-017 Security checks](../implementation/WORK_UNITS.md#wu-017)
限定农行已审核匿名渠道；MD-02 的农行 fallback 也限定农行自身渠道。
LOCAL_ACCEPTANCE_PLAN 明确同等合法可靠的技术来源替换仍须 architecture review/ACR。
因此本解释**不批准 ChinaBond 成为 SOURCE-05 主源或替代源**，不改变 WU/DAG/primary ownership。
本轮只允许独立候选 assessment。若其证据支持主源变更，另提交最小 docs-only
source ACR，并按既定 review、freeze/publication/integration 完成后才实施相应 adapter。
Source assessment 的用户授权不等于 production registry approval。

## 事实组合、来源角色与冲突

每个接受事实至少保留：instrument identity、field name/value、unit、provider、
source role、URL/完整 exact target、真实 source business date/quote time（若有）、
UTC fetched_at、raw/body hash 或 immutable evidence reference、parser/version、
validation status、conflict state。缺少的单位或时间明确未知，不以 fetched_at 补填。
一个 assembled input 通过引用各原事实和 revision 组成；不得把所有字段归到一个
虚构来源，不合并不同 instrument/share/currency/side 的记录，也不悄悄消除原日期。
静态合同的 effective revision/date 与报价 business date 分别保留，不能把合同日期
伪装成 quote date，亦不要求两种事实的业务日期机械相同。

| Source role | 可支持的事实与限制 |
| --- | --- |
| AUTHORITATIVE_CONTRACT | 发行人、财政部门、政策行或合法登记托管机构的正式资料；同券有效发行/票息/兑付/schedule/conventions/revision，须核验具体文档权限与有效版本。 |
| PROFESSIONAL_MARKET_AGGREGATOR | 经审核的专业公开汇总来源；候选 ChinaBond 可评估 institution、双侧报价/日期和 identity/basic metadata。网站身份本身不证明每个字段具有合同权威，也不证明显示的收益率来自农行。 |
| CALCULATED | 系统根据已验证输入计算的 YTM、Modified Duration、DV01、cashflow-derived metrics；保留 calculator/version/input manifest，不能称为原始官方事实。 |

上述角色是事实语义和 assessment 分类，不引入数据库 enum、万能事实表、迁移或新状态机。
对于汇总页显示的 yield，先确认其来源/侧向；无法证明为报价机构提供的官方值时，
保留原标签和 provider-reported 事实，不冒称 issuer/bank official YTM。
没有该字段时记录 unavailable；不因此否定整站所有已证实字段，也不以 calculated YTM
填入 official 字段。SOURCE-05 全 11 字段的可得性、缺项及原 Gate 条件仍须如实记录。

同一字段冲突时保留双方值及 provenance，标 CONFLICT，并核对 instrument identity、
effective revision、旧公告、parser/单位/侧向差异。合同来源一般有较高解释权，但
不能凭 provider 名字自动覆盖。未消解前相关计算 NOT_EVALUATED 或遵守原降级规则。
共用 body 不合并 source/日期/语义身份；原 conflict/correction/history/current 引用与
所有 required raw/revision/pin 保护仍服从 MD-06/07 和已决 UDR-004。

## 延迟与真实验证

本系统不是日内交易系统。合理公开报价延迟本身不拒绝来源；保存真实 quote_date、
quote_time、fetched_at 及日期向量，再按 [MD-04](../architecture/05-market-data-architecture.md#md-04)
的 calendar/disclosure 配置判 FRESH/STALE/MISSING/CONFLICT。STALE 不自动判投资风险 RED；
可靠旧值只在既有允许规则内作有日期的估算。未知 calendar/timezone/quote time 时不能
宣称 FRESH 或计算虚假的精确 lag。不得把昨日 quote 改为今日，或以 HTTP/fetch 成功刷新数据日期。
至少两个真实采集时间点才开始描述访问稳定性；同日旧表的两次获取仍不能代替冻结要求的
多个正常报价周期、周末/休市验证及 SOURCE PASS。

## 本轮 assessment 范围与后续准入

首个 ChinaBond target：
`https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/`。
六券仅为 `250420 / 230407 / 250220 / 269953 / 2604106 / 260016`，不创建持仓/金额。
逐券核对 identity、农业银行 institution、用户 buy/sell side、全价/净价与 face unit/currency、
真实 quote date/time、原收益率可得性，以及独立基础资料/合同文档入口。

所有实际请求使用现有 PublicHTTP、完整 literal GET allowlist、public-DNS/SSRF、默认
TLS、redirect 拒绝、MIME/size/body/预算边界。真实 endpoint 只能从给定官方页面/JS
发现并记录链；不猜 URL、不调用隐藏账户接口、不持久化金融 cookie/auth、不绕 CAPTCHA/
反爬、不给 SSRF 放行非公网 IP、不跟随 HTTPS→HTTP。robots 404/缺失既非许可也非全面禁止。
保留所有原请求/失败/body/hash；旧 ADBC503/CDB412/treasury downgrade/404 路径不 brute-force，
四债券域名 DNS RESOLVED 决议不改变。新合法 HTTPS exact 文档可以正常审核。

输出独立 assessment、六券逐字段矩阵、source-level 匿名/HTTPS/stability/delay/permission/
role 矩阵，以及真实时间点和精确 raw hashes。VERIFIED 仅用于满足该事实语义的原证据；
AVAILABLE_NOT_YET_VALIDATED/MISSING/CONFLICT/NOT_APPLICABLE/CALCULATED_ONLY 都明确依据，
不能用不适用标签掩盖未知。未计算不写 CALCULATED_ONLY 冒充实际结果。

若候选仅部分覆盖，按缺口补同券 issuer/MOF/已批准公开资料，不猜惯例。
若遇认证/付费、安全放宽、产品变化、身份未解冲突或冻结禁止，停止受影响范围并报告。
普通字段缺失/延迟/外部不可达不阻止独立 WU-013/014/015 的合法工作。
WU-014 优先 CSRC 集中披露及 gap-specific 官方补漏；目录局部/名称匹配不冒充 complete universe。

本文件独立 review PASS 并普通 merge main 后才开始 ChinaBond 真实请求。
assessment/docs 与将来的 adapter commit 分开。未完成来源准入及必要 source ACR 前，
不进入 ChinaBond production adapter，不声明 WU-017/018 完成。
生产 cleanup 仍禁用；SOURCE/release/deployment Gates 不由本决议、测试或访问成功推断。
