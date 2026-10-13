# SOURCE-06 通用部分事实合同 — PASS 候选

Status: `PASS_CANDIDATE / PENDING FRESH EXACT-SHA INDEPENDENT REVIEW`。当前 SOURCE-06 仍 NOT_VALIDATED，尚不实施或批准 WU-018。本候选依据用户 §7.1–7.6、冻结 Architecture V7 / Plan V4，以及独立剩余准则审查；不是把旧六券×22表的完整度当作 PASS 定义。

## 精确准入范围

拟准入 ChinaMoney/CFETS 匿名公开上市公告的 **VENUE_REPORTED_DATED_LISTING_FACT** 角色：同一原件的 code、证券全称/简称、发行人，以及原文明确给出的面额、发行/续发行事件、票息形式/数字/频率、起息和兑付日期等。每字段保留原标签、字面单位、原件哈希、精确 URL、parser/version、td 定位符、公告日期和法律生效状态。公告显示的无时区时分仅为原文，不变成 UTC。`元` 不擅自正常化为 CNY，`实际/实际` 不选定具名日计数变体，`到期/贴现` 不伪装成 FIXED。

来源角色解释已有冻结依据：ACR-006 明确“以 ChinaMoney/ChinaBond公开披露逐字段组合，发行人/MOF/政策行材料只补具体缺口”。最新独立边界回执 `D:/Asset Manage/continuation-evidence/independent-source06-field-role-boundary-20261014.json`，SHA256 `89fc9af7e38bf76adc9974c7da98a07041dee50f3549b70db78b9d33a011f675`，确认无需为有限 venue-reported 字段另造 ACR。此解释不把 listing 变成完整发行人合同，不改变 primary 发行人规则，也不扩张 assessment-only ChinaBond POST。

## REQUIRED / OPTIONAL / 未解决项矩阵

| 准则 | 候选证据与实际检查 | 未解决与降级 / 是否阻断候选范围 |
| --- | --- | --- |
| S06-R01 通用代码路径与五类别筛选 | 外部 executable source-contract assessment 的逻辑不含六券业务白名单；代码集合为 quote candidate codes 与 protected codes 的并集。按已批准 document registry 绑定同代码原件，否则自动入队并明确 MISSING；真实新增地方债/进出债使用相同 parser/dispatcher。显式已分类信用债 fixture 安全 EXCLUDED；未知发行人不靠代码前缀或名称猜测分类，有同码原件仍 MISSING/queued 并保留 revision。 | 当前验证输入来自用户 bootstrap 与公开代表券，绝不冒称真实 SOURCE-05 accepted snapshot。生产接收器/持久队列由 WU-018 实施。新代码缺批准原件时继续 MISSING/queued；不发动任意 URL 或全市场搜索。SOURCE-05 非新增技术 DAG 前置。 |
| S06-R02 精确身份与字段 provenance | 七份真实原件逐一 code/name/issuer/date/label/hash 绑定；七个跨代码反例均拒绝。国家开发银行原文保留自身旧名括注；类别由确切发行人别名而非数字代码推定。 | 230407 目前缺批准同券原件，保持 identity MISSING，不由旧 coupon 投影组成合同；只阻断该券的合同指标，不丢弃其用户输入/quote。 |
| S06-R03 revision/effectivity | 不可覆盖的 dated fact revisions；按 requested as-of 排除未来公告，保留早版本和全部 provenance，同日不同事实/跨发行人冲突保留并阻止选择。真实发行/续发行字段分别保存，不能把续发行日/价变为首发日/价。 | selected disclosure revision 与 current legal contract revision 明确分离；后者在此全部 UNKNOWN/null，受影响指标 NE。不宣称已验证完整当前法律修订链；UNKNOWN 不被激活。历史引用由 C 类 revision 保存。 |
| S06-R04 五类别真实支持 | 五类均有同一实际 parser 路径：269953/260016 国债，2605682 地方债，250220 国开，250420/2604103 农发，2603001 进出。新增两券不创建持仓。 | 不是五类全部现金流可算的宣称；类别路由与字段路径为必需，所有券22字段齐全为非必需。 |
| S06-R05 缺项与 unsupported form | 所有部分 revision 明确列 currency、redemption、complete schedule、day-count variant、settlement/payment/calendar/compounding/ex-coupon/reference-period/current effectivity 缺口；YTM/duration/DV01/cashflow 分别 NE。身份、已知事实及外部 quote 引用仍保留。 | 实际 BondCalculationInput 和 QuantLib 调用均0。不使用构造器的本金100、除息0等默认值作为来源事实。 |
| S06-R06 条件财务事实/人工 schedule | 不宣称完整 schedule。复用已发布的260016原 MOF 名义20日期人工核对作为有限历史规则；它不等于调整后完整金额/日历/参考期间。旧14个历史接受事实和各自 scope 不改。 | 真实 complete-input 分支未 live validated；缺 convention 只阻断其相关指标。若后续输入证据齐全，仍须完整人工 schedule 核对与显式 revision/input binding，不能继承本次0调用。 |
| S06-R07 精确请求/安全/来源角色 | 七份原件均由原 PublicHTTP 已取得：五份复用旧安全原件，新增两个 literal GET 实测200。默认TLS/SSRF/redirect/无账户契约未变；不复试旧失败、不新增POST。 | 只申请本字段角色的有界私有本地用途准入，不称 source-granted license；有明确权威禁止即停受影响收集。Generic ChinaBond production POST 仍越出冻结边界，本候选不使用它。 |
| S06-R08 C类/validation/history保护 | 独立 scratch DB 中七件 required 原件均建立 owner 声明的 durable SOURCE_VALIDATION body pins；测试截至2028即使1日body TTL仍全保护。dispatcher保留从当前quote消失但protected的260016；所有新旧fact revisions保留。 | validation window 直到source review/implementation/RC实际依赖显式退休；TTL、进程退出和普通集成均不释放。WU-018须把生产 C revision/current/history/required body 接入 WU-012 resolver；不赋予任意删除权限。 |

可选非阻断项：wall-clock publication timestamp、每券全部22字段、实时SOURCE-05报价/用户持仓金额、每类成功QuantLib数值、完整全市场合同库。以上不通过扩大范围填补。若独立 Reviewer 认为本通用 manifest/queued-MISSING 路径或 dated fact revision 尚不足以满足所列必需项，候选维持 NOT_PASS；不自晋升。

## 真实 coverage 与有限验证

| 代码 | 实际原件 / 类别 | 当前合同 / complete input |
| --- | --- | --- |
| 250420 | E03同券续发行 listing / ADBC；原E05历史付息事实保留 | UNKNOWN / 0 |
| 230407 | 当前无批准同券 listing；旧投影仅历史候选 | MISSING / 0 |
| 250220 | E04同券续发行 listing / CDB；原E06无签署信息事实不升级 | UNKNOWN / 0 |
| 269953 | E01 listing / TREASURY；原E11 MOF历史事实保留 | UNKNOWN / 0 |
| 2604103 | E10 listing / ADBC、贴现形式忠实保存 | UNKNOWN / 0 |
| 260016 | E02 listing / TREASURY；原E08/E12/E13历史规则保留 | UNKNOWN / 0 |
| 2605682 | 26山东债67，2026-06-23 CFETS listing / LOCAL_GOVERNMENT | UNKNOWN / 0 |
| 2603001 | 26进出绿色债01，2026-06-22 CFETS listing / EXIMBANK | UNKNOWN / 0 |

执行 evidence root：`D:/Asset Manage/continuation-evidence/source06-closure-20261014/`。`generic_checkpoint_v2.py` SHA256 `7b5d07f51ae2cebeda1c8dc11fa0b9e258cb6189028a55002dbd3642f32e3ef5`；一次实际离线运行 exit0，7个真实同券原件、5类别和14组正反验证（含7个跨代码拒绝）。结果 `generic-checkpoint-v2.json` SHA256 `394126b0f1faf633a5abd407d4d0aeef2fbf5b3e0cc700fe2280a4956e71314e`；repository JSON为该报告副本，Git行尾须按内容核对，不把working-copy字节哈希冒称Git字节哈希。

`source06-validation-protection-v2.json` SHA256 `d09f5b88027b68c466cba08b68bbce5d13ce8ea4f64afa6f0e33131ecef0f10d`：新的独立 scratch DB 明确仅有 checkpoint owner、无其他业务依赖，完成该测试数据库的 protection declaration 后 `_base` 正对照为 ELIGIBLE，七个2028 body候选均精确因 SOURCE_VALIDATION 拒绝；7个body pins未释放、application DB changes=0、scheduler/cleanup DISABLED。原 v1 仅因未完成 protection declaration 拒绝，不能证明 pin-specific 分支，保留该验证限制不冒称成功。既有六券132行CSV与14/37/81历史计数保留不改。此前 source/PASS/Gate 全部历史判断保留，不重写。

后续仅在本精确候选新独立审查零 material findings 后晋升 SOURCE-06，并立即执行 WU-018：冻结五类别通用 quote/protected-code 接口，C类 immutable revision、字段来源/冲突/effectivity选择、精确NE与 WU-012保护接口；targeted/independent/full实际PASS后再集成。不得让静态合同误套2交易日报价阈值。

## 21c2bf3 审查修正

原候选未知类别与范围外合并，Reviewer 实测同码原件未知主体被错误 EXCLUDED。v2 区分 UNRESOLVED 与显式已分类范围外，未知主体保留事实并 MISSING/queued。原候选、原外部脚本/报告与 FAIL 证据全部保留；本补充未变更 required 原件或七个 durable validation pins。新候选仍须新精确 SHA 审查，未自行晋升。
