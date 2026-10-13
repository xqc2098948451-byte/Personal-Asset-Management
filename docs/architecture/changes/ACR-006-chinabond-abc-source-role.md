# ACR-006 — ChinaBond 农行公开双边报价主候选

Type: `ARCHITECTURE CHANGE / DOCS ONLY / SOURCE ROLE`。Authority: 用户本轮 Phase 2，Product V2 / Frontend V2 / Architecture V6。起点为本批决策提交的后继，精确 Work SHA/review/publication 由 architecture manifest 记录。本候选拟形成 Architecture V7；当前是否生效以 manifest 与 main 为准。

## 必要变更

V6 MD-02 限定农行官网为 preferred 且 fallback 也只用农行自身渠道；原 WU-017 security 亦限定农行渠道。因此不能静默把 ChinaBond 接入主源。本 ACR 将 ChinaBond 专业市场披露列为农业银行公开双边报价的优先候选，ABC 官网在安全可访问时作为 fallback/cross-check。产品仍要求农行债市宝公开行情和原11字段；不新增其他机构行情或减少产品字段。

只修改 architecture README、MD-02/03/05、ADR-009 与 testing strategy 的来源角色/验收说明，新增本记录。冻结 Product/Frontend 不改；V6 的 BCR-001/ACR-005 官方直销池规则不重开。对应 IPCR 只对齐现有 WU-017/SOURCE-05；WU-018 继续独立字段组合，WU 编号、DAG、primary ownership 不变。

## 来源与业务事实

ChinaBond 是 provider，农业银行是须逐条证明的 quote institution。保留 instrument/code、每个 field 的 source/role/exact URL/path/hash/date/time/unit/parser/revision/status，汇总供应者不能被伪装成银行官方渠道。投资者 buy=向农行买入，sell=卖回农行；必须确认原字段方向而不能凭字段名猜测。全价标签尚不证明价格分母/每券面额/币种；合同的100元面值也不能直接移植成报价单位。provider-reported yield 和经证实的 bank-reported official YTM 及 calculated YTM 分开。

`curTimeStr` 保持 `TIME_ONLY_UNZONED`。只有官方查询语义明确证明请求报价日期是返回各行的业务日期，并经独立复核，才建立日期绑定；不从 UI、HTTP Date、fetched_at 或请求参数本身推定。不补造时区。无法可靠判 freshness/lag 时不宣称 FRESH，受影响计算 NOT_EVALUATED 或原规则允许的有日期旧值降级。机构、双侧、full-price、价格分母/face unit、币种、业务时间、多个正常周期与休市仍是 SOURCE-05/生产发布前置，现均不因角色变化 PASS。

ChinaBond 无需独自提供 bond contract/conventions。SOURCE-06/WU-018 从实际/current相关 code 出发，以 ChinaMoney/ChinaBond公开披露逐字段组合，发行人/MOF/政策行材料只补具体缺口；不建立全市场合同或惯例数据库。完整 QuantLib-required 字段不足按原规则 NOT_EVALUATED，五类别验收不缩窄。

## 使用、安全与生产边界

[UDR-005](../../decisions/UDR-005-chinabond-bounded-use.md)仅记录 `USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY`；source terms 仍 UNRESOLVED，不能称明确许可。仅个人非商业私有、无转售/公开再分发/API、无全市场/批量历史、最小相关宇宙/必要数据。明确禁止拟议用途的权威条款必须覆盖风险接受并停收。

此 ACR 不把现有手工 assessment-only POST 提升为 production transport，不更改六券固定 selector、closed projection、预算、默认TLS/SSRF/redirect/无Cookie边界。production transport/evidence 合同另行精确 review，冻结边界需变时再 ACR。生产 adapter须 SOURCE-05及前置 WU真实获准、相关 targeted tests及全backend regression实际通过、独立 review后才集成；[UDR-006](../../decisions/UDR-006-initial-collection-cadence.md)初始 schedule 在此之前 DISABLED。

两阶段 Work/Publication 提交，独立 review 与普通 main 集成后仅来源候选角色生效。旧 V6 manifest/正文保留 immutable Git 引用。SOURCE-01/02/03/05/06、release、Gate8/Gate9 不晋升，production cleanup 仍 DISABLED。
