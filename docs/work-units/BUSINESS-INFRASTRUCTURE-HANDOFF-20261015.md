# 业务闭合 → 下一阶段输入合同

本文件为用户 BUSINESS-FIRST SOURCE CLOSURE WAVE §40–42 的声明式业务输入输出合同。起点 main `86b34227271d217252a3f3ec87839359a4297e39`。作者版等待 fresh independent exact-Work review；最终受审状态另由发布索引绑定。

**INFRASTRUCTURE_PHASE = NOT_READY**。基金完整 target/required-share universe 尚未证明；债券八项仍有精确官方文档路径，只有正常发布周期明确属于最终真实观察要求。两个领域合同可供继续研究，但业务门槛尚未满足。本轮无论结果都 STOP，不启动实现，也不创建新的 transport runtime/design root。

## 基金业务输入输出

| 合同 | 必需输入/输出与验收边界 |
| --- | --- |
| UniverseAnchor | 固定14,170主码、原索引版本/hash、cutoff `2026-06-30`、官方发文字段 `2026-07-19`、网页 generated/PubDate `2026-08-22 19:47:19`；后者不补时区。索引是范围锚点；不要求它同时提供类型、目标、份额、净值或当前销售状态。 |
| CandidateCoverage | EID官方query/corpus范围、全部同义词/关系检索、分页证明、exact fixed-code join、旧307/13relations/历史缺失向量对账和negative controls。搜索命中仅生成候选；未读范围明确标记，不能冒充法律non-target。要发布完整target universe，必须补齐不会遗漏隐藏名称/ETF关系的覆盖证明。 |
| TargetRelation | exact主码、法律全名、法律QDII属性、直接跟踪指数或合法target-ETF/feeder链、SP500/NASDAQ100、管理人、法律文档版本/hash/页行、有效期及cutoff适用性。混合benchmark引用、名称相似或搜索命中均不替代法律目标关系。 |
| RequiredShare | 仅从已确立target展开：parent/share code、class、明确币种、OTC/listed、fund/share生效与转换/增设历史、管理人/目标关系、证据。cutoff后新增只入未来revision；listed ETF不制造OTC sibling。中报零余额省略不能当作份额终止证据。 |
| AvailabilityAssessment | 每条required share的exact identity/class/currency/legal target、大陆个人及管理人自身直销资格、当前官方成功检查的范围/as-of、最后正面证据、后续限制/冲突。eligibility与evidence_basis分开；旧82历史集合与最终required集合分开。 |
| NAVObservation | exact share/class/currency、有限正值Decimal unit NAV、明确 `nav_date`、适用时独立 `published_at`、`fetched_at`、source/version/provenance及calendar/schedule依据。不要求日内实时；未知日期/时区不推算，缺calendar不伪造FRESH。既有held-NAV合同不因新文档自动换源或准入。 |
| FundUniverseCandidate / snapshot | scope manifest、目标/份额/当前状态完整性、source/adapter/output-contract版本、data-status与日期向量、validation/provenance。证明不足产生PARTIAL/MISSING/CONFLICT，不发布空的完整universe，不覆盖最后已接受完整版本。 |

CSRC/EID负责官方法律属性/披露/NAV/变更等证据；管理人官方来源负责精确法律补充、本人直销资格及当前销售条件。来源角色已选定，不重新开展一般性的替代来源选型。单一EID `fundType` 或名称检索均不能声明全体法律QDII/target完整。

Availability保持冻结taxonomy：`OFFICIAL_CURRENT_POSITIVE`；成功完成有界当前官方检查且全部前置资格已证明、无后来限制/冲突时的 `NO_CURRENT_RESTRICTION_PUBLISHED`；`TEMPORARY_CURRENT_EXCLUSION`；`INELIGIBLE`；`UNRESOLVED`。低的正限额本身不排除入池；全暂停属于temporary。403/timeout/TLS/WAF/空模板/打不开PDF/冲突均不构成absence。每条输出必须携带证据基础，不能默认UNKNOWN或自动可购。

本轮target-first是研究优先级调整。冻结 [Plan V12/IPCR011](../implementation/changes/IPCR-011-linux-unified-source-infrastructure.md) task5 与 WU014 中官方QDII精确完整性/固定代码交集前置要求不改；`FUND_BUSINESS_COMPLETE`、`SOURCE-02 PASS`、adapter/runtime准入是不同门槛。

## 债券业务输入输出

以 [BondQuote合同](BOND-DOMAIN-CONTRACT-20261015.json)、[九项审计](BOND-BUSINESS-20261015.json)、[条款矩阵](BOND-TERMS-APPLICABILITY-20261015.json) 和 [条件性观察矩阵](BOND-OBSERVATION-MATRIX-20261015.json) 为精确来源；本文件不复制或扩张raw schema。

| 合同 | 必需输入/输出与验收边界 |
| --- | --- |
| RequestIntent | 继承已审exact HTTPS POST profile、七个string字段、ABC/0002及五个空筛选器；`requested_date`只表示请求日。日期变换/非空筛选器/新方法/历史返回保证均未由本文件授权。**本轮不执行请求**。 |
| StructuralValidation | 既有 `S05-REAL-OBSERVED-STRICT-v1` 仍为 `ADMITTED_EXACT_V1_STRUCTURE_ONLY`，以[后续结构准入](SOURCE05-exact-schema-security-admission-20261014.md)为准；旧NOT_ADMITTED候选文件保留历史。UTF-8 strict JSON、2MiB、unknown/duplicate/nonfinite拒绝及既有类型/深度/节点/array约束不变。新null/type/key/sentinel需另审，不能靠domain合同放宽。 |
| NormalizedBondQuote | exact bond code、ChinaBond、核验ABC/0002、当前已接受exact cash/full-price scope CNY；investor buy=`sellDirtyPrice`、sell=`buyDirtyPrice`；FULL_PRICE/PER_100_FACE_VALUE。价格数值存在只是观察事实，不足以证明可交易、当前可用或新鲜。 |
| 日期/时间 | `requested_date`、`row_business_date`、`publication_time`、`publication_timezone`、`fetched_at`独立。日期NOT_ESTABLISHED和TIME_ONLY_UNZONED显式带原因/证据；无date+zone不拼datetime、不计算source lag。请求策略Asia/Shanghai不是curTimeStr时区证据。 |
| Side / quote / freshness | 使用domain合同的显式enum和带原因/证据的状态。可表达AVAILABLE_TWO_SIDED/BUY_ONLY/SELL_ONLY、NO_CURRENT_QUOTE、SUSPENDED、UNAVAILABLE以及freshness各态，但raw mapping仍WITHHELD。当前不得由null/0/空行/假日自动推导；不得以默认UNKNOWN掩盖遗漏输入。 |
| Result envelope | rows、empty-undifferentiated、transport failure、schema/security rejection、semantic-undetermined分开。空cashBondList不合成每只持有券的零价/暂停/无报价；UI“暂无符合条件的数据”不决定API业务原因。 |
| Provenance / privacy | endpoint/profile版本、请求意图、response reference/hash、captureUTC、row locator、institution label、日期字段观察、mapping证据版本。`issuerAcct`只有精确结构风险例外，禁止进入业务身份/join/估值/展示/normalized provenance；不保存其值。响应引用服从未来独立storage准入，本合同不授权BodyStore或新raw留存。 |

日期/时区/状态/freshness缺口可以准确表达，但这种 observational representation 不等于完整业务snapshot可接受。没有语义闭合不能通过“结构PASS”或“HTTP200”推进SOURCE-05。

`NORMAL_CYCLE_ACCEPTANCE_CONTRACT`只认可同一精确债券/ABC范围、可辨认且独立绑定的真实source publication event。fetched_at变化、hash/transport变化、价格不同或模拟资料都不算。仅S05-R08已证明需要真实经验性证据，其余八项保留精确dbiw字段/异常/保留合同文档路径；条件性观察方案不冒充文档路径已穷尽。未来如获单独授权，仍须先满足条款和transport/adapter/storage/schema准入，再按去重的有限总cap执行；本轮不执行任何场景。

条款状态 `RESIDUAL_TERMS_UNCERTAINTY`：ABC3.2.7需与1.1/8.1/8.2的party/签约生效范围共读，匿名不证明签约也不证明豁免；ChinaBond第三方再使用与附条件非商业浏览/下载的界限未精确澄清。继续withhold新的ABC报价调用、重复采集、运行用规范化/留存、snapshot发布、历史扫取和再分发。静态研究可继续；这不是对独立基金工作或通用编码的全局禁令。本轮本来也没有基础设施编码授权。

## 共同成功语义与发布合同

| 层次 | 成功能证明什么 | 不足以证明什么 |
| --- | --- | --- |
| Transport/access | 在另行准入的网络/安全/profile与预算内完成一次请求响应，给出typed outcome与真实时间。 | 不证明领域身份/语义、当前数据、SOURCE PASS或snapshot成功。 |
| Source validation/normalization | source-specific schema/privacy/identity/date/unit/currency/domain gates针对声明scope通过，形成staged candidate。 | 不证明current pointer已经发布，不授权storage，也不把partial当complete。 |
| Snapshot publication | 完整验证的immutable版本及current pointer原子发布，附source日期、provenance及适用job ownership/fence。 | 不重写历史，不将运维访问时间替代source freshness。 |

源业务成功标记只能在规定的完整验证与发布链成功后前移；source data date只由真实source date推进。HTTP200或重抓旧NAV不更新 `last_success_data_date`。失败保留最后有效snapshot及原日期；可更新collector health/attempt/error和真实STALE/SOURCE_UNAVAILABLE/PARTIAL/MISSING/CONFLICT/NOT_EVALUATED，missing不能当0。失败、失去lease、empty-undifferentiated或半写candidate均不覆盖旧完整版本。历史报告继续绑定原数据/StrategyVersion；更正只追加revision/amendment。retention/pin/backup/BodyStore独立合同仍有效。

Refresh仅继承已冻结 [Architecture V15/ACR014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md) / Plan V12，**不在此设计或实现**：fund_refresh/bond_refresh共用schema、独立状态/配置/预算/退避/metrics；相同初值Asia/Shanghai `08:00:00..19:00:00` inclusive、minimum3600秒、同local date/hour最多一次、最多12/day、`enabled=false`。每个实际底层请求包括分页都消费机会；host间隔/更严格Retry-After不放宽。cadence不是业务freshness TTL，不改变StrategyVersion，不激活scheduler。

## Gate与停止条件

`FUND_BUSINESS=PARTIAL`；`BOND_BUSINESS=PARTIAL`；`INFRASTRUCTURE_PHASE=NOT_READY`。完整计数/份额/当前状态缺口和静态债券文档缺口仍在，不能用“合同写好了”替代证据。后续研究可依精确缺口开展；若之后业务READY，也只构成下一波输入，仍需用户之后指令才进入实现。

SOURCE-02/05仍NOT_PASS；Transport/BodyStore NOT_ADMITTED；WU014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；scheduler/cleanup DISABLED；Figma PENDING/WU031..038 HOLD；Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED、Server NOT_AUTHORIZED。所有历史STOP根只读封存。本合同和此次review不改变这些门槛。

完整A–N返回与本轮业务事实绑定在 [BUSINESS-FIRST-SOURCE-RETURN-20261015.md](BUSINESS-FIRST-SOURCE-RETURN-20261015.md)，review/publication/final-main-seal另绑定exact Work。**本轮到此业务材料、审查和普通文档集成后STOP。**
