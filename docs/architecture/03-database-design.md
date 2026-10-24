# 数据库逻辑设计

V21 candidate 增量：[ACR-020](changes/ACR-020-durable-api-mutation-idempotency.md) / [IPCR-017](../implementation/changes/IPCR-017-durable-api-mutation-idempotency.md)，`CANDIDATE / NOT PUBLISHED`，仅下述 DB-01/DB-03 标记内容。当前 published Architecture V20 / Plan V17 不变；ApiMutationReceipt 是 future core schema，尚未创建model/migration，下面历史版本/阶段说明保留。

V19 planned schema/lifecycle candidate：[ACR-018 §3–7](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)，`ARCHITECTURE_BASELINE_V19 / CANDIDATE / NOT PUBLISHED`。允许 WU012 shared RawBodyWriteIntent：独立intent_id、source/profile_id/version/validator_binding、method/host/path/request_sha256/explicit context（SOURCE05 quotationDate）、response_sha256/expected size/MIME、captured_at/prepared_at UTC、四态、nullable published evidence identity、适用reason/audit。provenance创建后immutable，response hash不unique，intent publication identity/linkage唯一；四态 PREPARED / PUBLISHED / CLOSED_NO_BODY / BLOCKED_INTEGRITY，最后者为nonterminal保护。完整精确字段/guards以ACR018为准，不存auth/cookies/tokens/issuerAcct business identity/secret。

PREPARED必须在filesystem第一副作用前commit；finalization同一atomic transaction完成RawBody create/get、RawMarketEvidence、复用现有RetentionPin/ProtectionOwner的direct durable SOURCE_VALIDATION body pin、linkage和PUBLISHED。rollback仍PREPARED，不拆成多次commit；N intents共享一RawBody但各有Evidence/provenance/pin。existing data/protection/core generations及guard须纳入intent变化/GC重查，PRUNING不可绕过。未来仅new forward migration（预计0017，依Django实际dependencies），不改0001..0016，本轮不建migration、不变runtime，Product/Frontend及历史WU012接受不变。

ACR-008 / V9 当前补充：FundUniverseSnapshot/manifest 保存 official_source_identity、official_publication_version_date、assessment_cutoff、discovery_method、manifest_version 与 coverage_state；member 保存 exact identity/class/currency/benchmark/target/manager、manager_direct_eligibility、current_availability、evidence_basis、restriction/limit、evidence_date、last_positive_official_evidence_date、current_check_cutoff、checked_sources、explicit_current_positive、absence_rule_used。新 revision 追加，partial refresh 不替换 last accepted complete manifest；current/previous/history/reference/validation/pin 保护不变，无 migration/runtime 在本 ACR 执行。

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="db-01"></a>
## DB-01 存储边界与数值

Requirement IDs: SYS-008、SYS-009、SYS-010、HIST-003、OPS-001、OPS-007。

选择 SQLite + Django ORM，v1 使用 rollback journal DELETE，单机本地磁盘，不用共享网络磁盘、分布式 DB 或 WAL。短读/写事务、busy_timeout 初始 5 秒（运维可调整）、有界重试与幂等键；远端请求/大批解析/QuantLib 计算不能放在写事务中。选择及并发代价见 [ADR-003](adr/ADR-003-database.md)。

逻辑 ID 使用 UUID，金额按币种 minor unit 存整数，份额/NAV/利率/权重按 schema 指定 scale 存整数或规范十进制字符串。进入 Python 后用 Decimal，禁止 SQLite REAL 对金额做可信金融运算；聚合和比较在域层计算。率的内部单位为 fraction，API 明确 unit，界面百分比不反向写浮点。展示舍入与计算精度分离，overflow/非有限数拒绝。

timestamp UTC 保存；as_of_date 保留业务日期、source_timezone / calendar_id。数据状态采用显式四态和 reason；不可评估数值允许 null。主要 facts 分表，审计与快照 JSON 都有版本化 schema，不建万能无来源 facts 表或 transaction ledger。

**ACR-020 / DB-01 candidate durability：** 高影响 API mutation 的 request dedup 必须具有 durable DB identity、canonical semantic request hash 与 immutable result binding，并与 mutation 同一可靠 commit boundary。process memory、session、cache、signed token/challenge alone 不能提供 crash-safe consumed-key 证明；重启或session过期不能丢失已消费key。receipt不存request/response body、secret、raw financial values或任意metadata JSON；它是shared persistence infrastructure，不是金融交易ledger或arbitrary audit payload。现有账户/策略私有幂等合同保留。

<a id="db-02"></a>
## DB-02 实体与关系

Requirement IDs: EQ-003、EQ-004、EQ-006、EQ-008、BOND-002、BOND-005、GOLD-003、CASH-001、CASH-002、UI-006、GOAL-001、HIST-001、HIST-004、RISK-007、OPS-001。

以下是逻辑模型，非已创建的 schema、DDL 或 migration。

| 实体 | 核心字段 / 外键 | 不变量 |
| --- | --- | --- |
| Asset | id、asset_class、display_name、archived_at | 类别四选一，归档不删除历史 |
| FundInstrument | asset_id、fund_code、share_class、currency、manager、benchmark、otc_eligible | 同 share class/币种唯一；基金元数据不等于个人持仓，不能仅凭场外资格推断直销资格 |
| BondInstrumentRevision | instrument_id、code、issuer/type、face_unit、coupon/schedule、maturity、conventions、source_id、evidence_id、as_of_date | 公共合同元数据修订追加，历史保留原版本 |
| InstrumentMetadataRevision | instrument_id、source、as_of_date、created_at、schema_version、payload/status | 身份和基金元数据修订可追踪 |
| Holding / HoldingRevision | owner、instrument_id、bucket、archived_at；revision: units/face、cost、in_transit、confirmation_id、old_revision_id | 身份唯一；当前事实只追加 revision |
| CashPosition / CashPositionRevision | owner、cash_kind；revision: amount、currency、intended_asset、confirmation_id、parent_revision_id | emergency/investment/pending 互斥；intended 不是实际资产分类 |
| DCAPlan / DCAPlanRevision | instrument_id、amount、frequency、active、effective_at、source confirmation | 仅当前计划与修订历史，非逐笔成交 |
| AccountConfirmation | owner、module、period、as_of_date、confirmed_at、source_kind、carry_from_id、payload_hash | 四模块独立确认，carry-forward 必须人确认 |
| AccountChangeAudit | entity/revisions、old/new、timestamp、confirmation challenge ID | 与写事实同事务；不记录交易事件 |
| StrategyVersion / StrategyParameter | version metadata；version_id、key、typed value、unit、schema | 发布后禁止更新/删除；key 在 version 内唯一 |
| StrategyActivation | strategy_version_id、effective_at、created_at、previous_activation_id | 追加事件；同一时点唯一生效选择 |
| GoalDefinition | strategy_version_id、target_age/date、age_reference、assets、expense、return/contribution assumptions、enabled | 与策略版本同属不可变参数，未知假设为 null |
| MarketSource | source identifier、approved host/type、terms_review、calendar、adapter_version、enabled | 未验证适配器不能标 VALIDATED |
| RawMarketEvidence metadata / body lifecycle | source_id、request fingerprint、as_of/fetched_at、content_hash、MIME/type、size、adapter/parser version；独立 body identity/path/availability | 来源/hash 不可变；body 状态 PRESENT/PRUNING/PRUNED 可审计，短期剪除不伪装可用；内容寻址共享 body |
| PublicMarketObservation | instrument_id、source_id、as_of_date、published/fetched/created_at、schema、evidence_id、revision、status/reason | 市场事实父表，无账户余额/金融凭证 |
| NAVObservation | observation_id、unit_nav、cumulative_nav（可空）、currency、share_class、nav_date | 对应唯一父 observation；单位/累计净值不混用 |
| FXObservation | observation_id、base/counter currency、rate、quoted_unit、rate_date、reference_type | 条件估值依赖，保留单位/日期；中间价非可成交价 |
| BondQuote | observation_id、client buy/sell price/YTM、price_type、face_unit、quote_at、availability | 两侧各有缺失/状态，禁止互相填补或交换 |
| IndexObservation / PurchaseConstraintObservation | observation_id、index identity/return type/value；constraint scope/limit/status | 不把 ETF 价格充当指数；约束不改策略 |
| FundUniverseSnapshot | universe_date、source revisions、eligible member IDs、逐份额直销渠道/当前申购资格及证据引用、coverage status、manifest hash | S&P/Nasdaq 官方直销当前可申购范围的完整性独立于来源成功；限额仍可申购不排除，完全暂停暂时排除；持仓/定投独立 |
| ValuationRun / CalculatedMetric | run metadata/compact input identity-digest manifest/generation/strategy/calculation version；metric scope/value/unit/status/as_of/calculated_at；独立 required-input protection lifecycle | calc facts 与 market/account 分离；同 run 一致；current/in-flight 强保护，durable publication 后或 superseded 非历史 run 可解除临时边，非必要 provenance 不强制 live market FK；见 DB-06 |
| RiskAssessment / RiskFinding | run_id、strategy_version_id、investment/data status、rule version、evaluation_coverage、unknown_rules、known_findings；finding scope、current/target/reason/date | 两种状态分字段；保存 RC-02 有序聚合及其评估证据，总体 RED 不代表覆盖完整 |
| ResolvedRiskEvent | finding_id、from/to assessment、resolved_at、resolution_reason | 事件追加，保留历史 |
| MonthlySnapshot / SnapshotItem | period/captured_at/version/input identity/hash manifest/status；item asset/value/weights | 自足 immutable payload/manifest；历史市场身份不强制 live FK；不复制为逐笔交易账本 |
| HistoricalReport | kind、period、snapshot IDs、strategy references、generated_at、payload/hash | 半年/年度明确输入；不同历史策略不混为当前策略 |
| SnapshotAmendment / ReportAmendment | original_id、previous amendment、old/new、corrected_at、optional reason、correction_run_id | 只能追加，原件不可覆盖 |
| BackgroundJobDefinition / BackgroundJobRun | stable key/schedule/config version；run key、status、attempt、start/end、last success/error | 任务重试幂等；失败不更新 market as_of |
| SchedulerLease / Heartbeat | owner token、fencing generation、expires_at、heartbeat_at | 单实例和抢占防重，短 CAS 事务 |
| BackupRecord / RestoreTestRecord | package hash、DB/schema/version、status、created_at；restore checks/results | 备份成功不等于恢复 PASS |
| MaintenanceRecord / SystemSetting | explicitly entered maintenance timestamp/release；ops config versions | 不根据运行状态臆造 Codex 维护记录 |
| Owner / Session / LoginAttempt | Django Auth 与 session，失效/限速字段 | 只一个 owner；无公开注册，无金融凭证 |

<a id="db-03"></a>
## DB-03 事务、约束、索引与不可变性

Requirement IDs: SYS-010、UI-006、HIST-003、HIST-004、RISK-007、OPS-003。

主要外键使用 RESTRICT / PROTECT，不能由普通业务删除级联清除历史策略、持仓、observation 或 evidence。账户/策略/审计/历史原件继续不可变且不受市场 GC；accepted observation/evidence 在存在期间不可静默改写，只有 retention service 验证 [全部资格](changes/ACR-001-market-data-rolling-retention.md#acr-03-确定性-gc-资格与并发保护) 后可删除滚动公开数据。无普通 UI/API delete 或 collector delete 权限。限制 FK 保护真正要求原件的引用，历史 provenance identity/hash 则存入自足 manifest，不建立要求旧行情永存的 live FK。后续实施须配套 DB 不可变性/受控删除约束与测试，不能只靠 UI 隐藏按钮；本轮不创建或修改 schema/DB guards。

确认事务保存确认记录、revision、old/new audit 和 generation；策略事务保存新版本/参数/goal 和激活事件；snapshot 事务写冻结 run 引用与 payload/hash。独立读取输入后计算，写入时进行 generation/lease fencing 校验，不依赖 SQLite 不支持的行级 select_for_update。

唯一键：source/instrument/as_of/payload_hash；strategy_version/key；confirmation request idempotency key；job_key/scheduled_slot；snapshot period/initial kind。源更正作为 revision 追加而不是覆盖；当前源解析器按证据选择有效 revision。索引覆盖 instrument/as_of、module/confirmation date、period、job/status、risk scope和 version。

**ACR-020 / DB-03 candidate ApiMutationReceipt：** future `core.ApiMutationReceipt` 仅含 id(UUID)、owner(PROTECT)、mutation_kind、bounded idempotency_key、request_hash、result_kind、result_id(UUID)、result_hash、created_at(UTC)、schema_version。唯一性为 `(owner, mutation_kind, idempotency_key)`，artifact identity属于semantic hash；request/result hash为64位lowercase SHA-256。V1 typed kinds及配对、key的1..128 ASCII fullmatch、schema、UUID/UTC、hash格式和receipt不可更新/删除/替换均须ORM与DB guards；无PENDING/CLAIMED/FAILED或expiry/key recycling。完整字段/closed kinds以ACR-020 §2/7为准。

result_hash固定为exact amendment manifest_hash，result_id不建generic polymorphic FK，服务必须校验exact result的owner/kind/artifact/id/hash。receipt success与一个correction run+一个amendment同outermost BEGIN IMMEDIATE提交；无receipt先执行业务后补写、无on_commit或nested root。same-request replay先读receipt，不因历史base已前进而重做mutation；typed result缺失或损坏fail closed。core forward migration只新增shared receipt，actual number按未来graph确定；五类history artifact不加key/hash，CoreAudit固定schema不改。本轮不创建或执行migration。

所有金额/比例校验在服务层及 DB 可表达约束两层执行。foreign_keys 每连接启用。大池更新分小批事务，最终用一个 universe manifest 指针发布；失败批次不能宣称完整基金池成功。

<a id="db-04"></a>
## DB-04 历史一致性、容量与迁移

Requirement IDs: HIST-002、HIST-003、HIST-004、OPS-DEPLOY-001。

snapshots/report 保留原 strategy_version_id/hash、必要 instrument conventions revision、account IDs、calculator/rule version 及自足 input identity/date/source/hash manifest。市场 ID 是可追溯逻辑身份，普通 GC 后可只剩 manifest 摘要；历史读取/完整性验证不要求旧 observation/body 存在。要求原件或精确 replay 的 durable 引用必须显式 pin。修正追加 amendment，不用新策略重算覆盖；原件与更正视图均可恢复。

正常历史 manifest 是紧凑证据：output values/statuses/reasons、strategy/calculator/rule/schema versions、source/provenance identities、business dates、semantic/units、canonical leaf digests/summaries、input-set root/hash、output/manifest hash、适用 window boundaries/sample count/adjustment metadata。leaf digest 绑定原输入值，不要求复制完整 normalized row 或 full NAV/index sequence。普通 snapshot/report 不为 replay 默认存完整旧市场时序；完整 rows/series/raw bodies 只由 EXPLICIT_HISTORICAL_EVIDENCE 或其他有效 pin/active requirement 保留，不把时序复制到每份产物。

市场观测按独立运维 retention policy 滚动保留，raw body 内容寻址去重并有独立较短保留策略；最新 accepted fallback、当前估值/风险、required-history 窗口、conflict、pins、source validation、原件依赖与 backup/read lease 全部保护。metadata/hash 与 body 可用性分离。日志轮转无权删除市场证据；只有 retention service 可 GC，备份包清理策略另行配置，不静默删除业务历史。容量、DB锁等待和慢查询作为健康数据，不以事前未测得规模声称性能 PASS。

未来迁移 PostgreSQL 属于技术架构变更，先独立 review、备份恢复、数值尺度与外键/不可变性回归；不是本轮创建迁移。Django ORM 降低迁移难度，但 SQLite 数值和锁语义不能假设与 PostgreSQL 一致。

<a id="db-05"></a>
## DB-05 Retention 保护、迁移与物理容量

Requirement IDs: SYS-010、UI-006、EQ-003、EQ-004、EQ-007、EQ-009、BOND-003、BOND-005、BOND-006、GOLD-004、RISK-001、RISK-002、RISK-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、OPS-007、OPS-DEPLOY-001。

`IMMUTABLE != PERMANENTLY RETAINED`，数据 A/B/C 分类、精确资格和 pin 元信息见 [ACR-02～ACR-06](changes/ACR-001-market-data-rolling-retention.md#acr-02-数据分类)。保护是逻辑/未来持久化一等概念；未知依赖 fail closed。每批短事务重查 policy/protection/data generation 与 lease/fencing，限制 FK 必须持续有效；整个逻辑 observation 及专属从属行原子删除，共享 body 不级联。SQLite/file 剪除采用可恢复 intent，未完成 PRUNING 不宣称 body 存在或清理成功。

既有历史若仍依赖旧市场 live FK/body，在自足证据验证前全部保留/pin；可追加兼容封套，不能改写原 payload/hash。将来模型/迁移需独立授权，不放宽已实现账户/策略守卫。

删除控制逻辑数据量并使 SQLite 空闲页面可重用，文件不一定即时缩小。不每轮 VACUUM，不改 DELETE journal/WAL 或 auto_vacuum。可选压缩是独立维护，需磁盘/健康阈值、可恢复备份和 integrity 前置条件、维护窗口、足够临时空间及失败回退，详见 [ACR-09](changes/ACR-001-market-data-rolling-retention.md#acr-09-sqlite迁移备份与回退) 与 [SQLite 官方说明](https://www.sqlite.org/lang_vacuum.html)。

<a id="db-06"></a>
## DB-06 Calculation run 的 market reference 生命周期

Requirement IDs: OPS-001、RISK-001、RISK-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-DEPLOY-001。

| Run / 所属 CalculatedMetric 阶段 | Market reference / GC 约束 |
| --- | --- |
| CURRENT / IN-FLIGHT | 全部 market inputs 必须有强逻辑保护，解析输入与登记保护在同一一致性边界；GC 不能删除 |
| PUBLISHED INTO DURABLE HISTORY | snapshot/report/risk artifact 先原子提交自足紧凑 manifest/hash并校验绑定；之后才释放只为构建/旧run建立的临时 required-input 边；current、窗口或其他owner保护仍有效 |
| SUPERSEDED NON-HISTORICAL | 完成/放弃的旧run不再current/in-flight且无durable owner要求原件时，经generation/owner重查解除临时边；保留run/metric只保存逻辑provenance identities/hashes，不自动永久pin旧行情，不设要求原件的live FK |
| run/metric 行本身 | 是否清理、保留多久为独立后续生命周期决策；本ACR不授权或实现run/metric行清理 |

required live FK 只对应仍要求原件的明确owner/pin；解除临时边与版本/lease校验协调并审计，immutable run/历史manifest 不因GC改写。durable artifact保留run_id/metric_id不自动传递为全部market行的强引用，仍按artifact紧凑manifest及明确原件owner判断。非历史旧run保留不阻止其他条件均满足的market GC，也不得产生dangling required FK；不能关闭FK或删必要边绕过真实引用。旧schema若仅有无法区分用途的强market FK，须先证明并转换为上述逻辑identity/独立临时保护结构，未验证前fail closed保留，不能直接强删。精确重放pin继续保护完整依赖。见 [ACR run lifecycle](changes/ACR-001-market-data-rolling-retention.md#acr-run-lifecycle)、[TEST-06 / O～T](10-testing-strategy.md#test-06)。
