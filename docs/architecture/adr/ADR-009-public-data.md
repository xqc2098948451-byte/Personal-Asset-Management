# ADR-009 Public-source adapters

ACR-009 / V10 evidence acquisition：UDR-008的一次未知完整JSON只进入private local quarantine，具体安全工具须独立review；严格运输/预算不变。仅离线真实schema/字段角色与全内容敏感性审查，未经新审查不进BodyStore/production、不改K02或开始017。

ACR-008 / V9 当前补充：[BCR-002](../../changes/BCR-002-official-snapshot-availability-evidence.md) 的最新适用官方发布快照固定 manifest 完整性，未来变化追加 revision。资格与证据依据分开，当前官方正面或完整前提下成功检查无后来限制均可申购；不能推断失败访问/未证个人直销。来源复用许可仍独立；不声称用户决策即 source-granted permission。

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: EQ-003、EQ-004、GOLD-004、BOND-003、BOND-005、OPS-001、OPS-002。

## Choice

官方匿名公开源优先，逐source适配，HTTPX同步client（timeout/资源限制）、typed observations、immutable raw evidence/版本化source registry；不依赖第三方付费源或金融登录。

[ACR-006](../changes/ACR-006-chinabond-abc-source-role.md)将 ChinaBond 专业市场源设为农业银行公开双边报价主候选，ABC 官方匿名渠道在安全可访问时 fallback/cross-check。只改变技术来源角色，仍按农行 instrument/institution/投资者两侧与价格单位验收。ChinaBond provider 与 quote institution 分开，SOURCE-06 合同证据独立；有界用户风险接受不改写 source terms，不批准 production POST 或来源 PASS。

[ACR-007](../changes/ACR-007-source05-minimum-production-transport.md)是另经UDR-007批准的最小有条件运输/evidence变更：只有固定农行0002报价端点、单日/七字段匿名POST；旧六券手工投影不提升为raw，generic detail POST不准入。完整原件须严格JSON MIME、闭合schema/无敏感字段验证及独立review，未知字段fail closed，使用WU-012 BodyStore/pins。PublicHTTP安全/预算及实际连接公网边界必须验证，禁止安全弱化。该边界发布仍不等于SOURCE-05 PASS、WU-017实现或schedule授权；各语义与实现测试/review/full回归前置保留。

## Alternatives considered

第三方聚合/AKShare作为唯一权威；付费数据SaaS；统一无来源数据表。

## Why chosen

来源日期/份额/单位/许可/冲突可逐项核查，数据故障不会污染账户facts。HTTPX提供可隔离transport方向适合contract fixtures，但来源稳定性必须额外live验证。

## Trade-offs

逐管理人核对直销份额及当前申购状态的完整性成本高；农行11字段匿名可得性与指数许可尚未验证，不能承诺稳定API。可能缺增强数据，按可靠性优先降级；核心缺失阻止相应Gate。

## Migration difficulty

低到中。新source通过相同observations/evidence contract，不覆盖旧证据；换HTTP client较低成本，换数据许可/provider需要独立验证，付费/外部依赖需用户决策。

## Evidence and validation boundary

[HTTPX官方](https://www.python-httpx.org/)、[基金披露渠道](https://www.csrc.gov.cn/csrc/c106256/c1653985/content.shtml)、[农行匿名公开入口](https://ewealth.abchina.com/Bond/)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
