# 领域模型与账户确认

ACR-008 / V9 当前补充：FundInstrument 精确身份/class/currency/benchmark或target与个人管理人直销资格、current availability、evidence_basis 分开。CURRENTLY_AVAILABLE 支持 OFFICIAL_CURRENT_POSITIVE 或 NO_CURRENT_RESTRICTION_PUBLISHED；后者必须满足 [BCR-002](../changes/BCR-002-official-snapshot-availability-evidence.md) 全部前提，检查失败/冲突未决，完全暂停临时排除，明确资格失败 INELIGIBLE。

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="dm-01"></a>
## DM-01 三类事实与来源

Requirement IDs: SYS-008、OPS-001、OPS-003、RISK-001、RISK-003。

| 类型 | 领域对象 | 来源 / 时间 / 状态 |
| --- | --- | --- |
| ACCOUNT FACT | HoldingRevision、CashPositionRevision、DCAPlanRevision、AccountConfirmation | source=USER_MANUAL 或 USER_CARRY_FORWARD_CONFIRMATION；as_of_date、confirmed_at、created_at、revision_id；Data Status 按真实确认日期计算 |
| MARKET FACT | NAVObservation、BondQuote、InstrumentMetadataRevision、IndexObservation | source_id、source_url、as_of_date、published_at（若源有）、fetched_at、created_at、raw_evidence_id、Data Status |
| CALCULATED FACT | ValuationRun、CalculatedMetric、RiskAssessment、GoalAssessment | source=calculator_name/version；calculated_at、as_of_date、input_manifest、strategy_version_id、Data Status 与不可评估原因 |

created_at / fetched_at 不能冒充市场数据日期或账户确认日期。CalculatedFact 的 as_of_date 为输入日期的保守摘要，还必须保留各输入日期向量，不声称异步市场价格是在同一时点采样。数值未知用 null + reason，不用 0。

每个重要事实可从页面 metric → run → 输入 revision/observation identity → source/evidence metadata/hash 追踪。当前计算所需输入受保护；历史产物保存自足 manifest，GC 后旧市场 identity 可只剩固化摘要，body availability 明确 PRESENT/PRUNING/PRUNED，不假装能打开已剪除原文。当前数据状态随时钟和生效 freshness 配置重评，历史快照保存生成时状态。原始证据公开且不可静默改写，不含金融账户信息；生命周期见 [MD-06～MD-08](05-market-data-architecture.md#md-06)。

<a id="dm-02"></a>
## DM-02 资产、权益、债券、黄金与定投

Requirement IDs: EQ-002、EQ-003、EQ-004、EQ-005、EQ-006、EQ-008、EQ-009、BOND-002、BOND-005、BOND-006、GOLD-001、GOLD-002、GOLD-003、CASH-001。

Asset 的类别为 equity、bond、gold、cash；FundInstrument 的份额类别、币种、管理人、跟踪标的和场外资格来自公开元数据。S&P 500/Nasdaq 100 的基金池逐份额限定中国大陆个人可经管理人官方直销当前申购的场外份额；直销渠道与当前申购状态须有管理人官方证据，第三方代销不计入。申购限额仍允许新增申购时只作执行约束，完全暂停新增申购时暂不入当前可申购池。中国低波红利与黄金 watch scope 仅用户实际投资基金；现有持仓与定投不随基金池资格变化删除。

Holding 保存身份和归档状态，HoldingRevision 保存当前人工确认的基金份额 / 债券面额、总成本、在途信息和日期；这不是逐笔成交。Fund quantity 用基金份额，Bond quantity 用人民币面额，同时保留原始“份数”和每份面额来源，不能混用价格单位。

DCAPlan 是当前计划的版本化账户事实（基金、金额、频率、生效日期/启用状态），不是订单或成交；与 StrategyParameter 的目标区间分离。QDII public purchase status/limit 只形成 Execution Status 和计划执行影响，不能改目标、替换基金或下单。

农行 client buy = 用户向农行买债；client sell = 用户把债卖给农行。数据模型同时保存两侧价格与 YTM，不能按银行视角反转字段；报价页无交易操作。

<a id="dm-03"></a>
## DM-03 现金口径与 Pending Allocation

Requirement IDs: PORT-001、CASH-001、CASH-002、CASH-003、CASH-004、EQ-009。

记 settled equity/bond/gold 市值为 E/B/G，应急现金为 Ce，主动投资现金为 Ci，待配置现金为 Cp。现金记录分类互斥，Cp 有可空 intended_asset（含权益桶），保留用户确认来源。默认：

- personal_total = E + B + G + Ce + Ci + Cp。
- strategic_base = E + B + G + Ci + Cp；Ce 默认排除。
- 四资产实际权重为 E/base、B/base、G/base、(Ci+Cp)/base，合计 1；现金子项必须分别展示。
- Cp 物理上仍是现金，不能将其提前加到 intended_asset 的实际市值，也不能同时计入 cash 和 intended asset。
- 同时提供 active_cash=Ci、pending_cash=Cp 及“待配置/执行受阻”归因。现金实际偏离依旧采用冻结策略的目标与容忍带；含 Cp 的偏离不得笼统描述为“长期主动投资现金超配”，不能为了说明执行约束而豁免偏离或降低风险。
- 有 intended_asset 的计划用途仅说明未配置敞口；不能生成交易指令。QDII 限额仅影响执行状态。

此为物理持有、实际权重与偏离归因的分离，不改变四资产目标区间。若用户未来希望排除 Cp、虚拟分配 Cp 到目标资产或另设风险豁免，必须先走 BCR。

在途金额/份额是持仓的已确认补充事实：每个金额只能有一个计价 owner，使用关联引用避免与现金重复。未收到份额不得用预计份额冒充已持有。若在途归属、是否已包含在现金/总成本无法由用户事实明确，标记 CONFLICT，并使依赖总额/比例的计算 NOT_EVALUATED，不擅自推定资金归属。上式仅用于不存在未解决在途重复的输入集。

<a id="dm-04"></a>
## DM-04 统一确认与高影响修改

Requirement IDs: SYS-008、SYS-010、EQ-006、GOLD-003、CASH-001、OPS-003、UI-006。

默认每月 1–5 日在对应资产页面进入共享确认表单，显示上月及当前事实、数据日期和范围。carry-forward 仅复制为草稿；只有用户明确确认才产生新 AccountConfirmation 和 revision，scheduler 不自动替用户确认。每个模块独立确认，未确认模块保留原日期与 STALE，不能因另一个模块确认而刷新全部事实。

流程：读取 revision/generation → 编辑变化 → 服务端校验并生成变更摘要 → 高影响二次确认 → 单一短事务保存 old/new/timestamp + 新 revision + confirmation → 使相关当前计算失效。债券重要买卖后可即时走相同机制，不需要交易流水。

高影响条件包括份额归零、归档和大幅成本/现金修改；大幅阈值来自可配置输入校验策略，安全缺省是在无法判定时要求二次确认，不能绕过。确认 token 绑定用户/session、内容 hash、旧 revision、有限有效期和单次用途，不能用布尔 confirmed=true 代替真正预览后的确认。

归档记录和历史事实不物理删除。普通当前事实更新生成新 revision，不在历史快照中回写；历史修正使用 amendment 流程。并发过期编辑返回 409，展示最新事实后重新预览，不能覆盖其他已确认修改。

<a id="dm-05"></a>
## DM-05 策略与目标

Requirement IDs: UI-005、UI-006、PORT-002、PORT-003、PORT-005、BOND-007、BOND-008、GOAL-001。

StrategyVersion 包含 schema_version、参数内容 hash、created_at、effective_at、parent_version_id、change_summary。版本正文 immutable；StrategyActivation 追加激活事件，形成当前生效指针。历史仍指向自己的 strategy_version_id，不把当前指针当成历史版本。

参数包括 top-level/equity ranges、两侧 tolerance、duration/YTM controls、gold/cash、freshness calendar/disclosure rules、rebalance schedule、goal。沿用产品冻结参考值作为可修改初始配置；风险阈值未获用户配置时不能伪造默认数值。区间单位/上下界有 schema，分配区间必须存在合计 100% 的可行解（sum lower ≤ 1 ≤ sum upper），不自动重写用户区间。

GoalDefinition 随策略版本不可变，保存可修改目标年龄/当前年龄基准日期或目标日期、目标资产、生活费、收益率/投入假设和 enabled；不要求精确出生日期，不固定历史年龄或 200 万元。仅参数修改不调用交易能力。

<a id="dm-06"></a>
## DM-06 历史与更正

Requirement IDs: HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、RISK-007。

MonthlySnapshot 保存 period、captured_at、strategy_version_id、calculation_version、input_manifest 和冻结展示 payload。SemiannualRebalanceReport/AnnualReport 引用明确 snapshot IDs 和当时判断；新策略不触发历史重算覆盖。

历史产物在普通市场 GC 后必须仍可读、不可变、绑定原策略/算法/date/source、hash 可校验且 amendment-safe。正常紧凑 manifest 固化输出值/status/reason/coverage、strategy/calculator/rule/schema versions、业务日期、source/provenance identities、semantic/unit information、compact canonical leaf digests/summaries、input-set root/hash、输出/manifest hash，以及适用窗口边界/样本数/调整元信息。叶 digest 可绑定原值，不等于保存完整 normalized row 或历史序列；普通 snapshot/report 默认不得为 exact replay 复制整段 NAV/index time series。历史市场身份不强制 live row/body 留存；完整 normalized rows/series/raw bodies 仅在 EXPLICIT_HISTORICAL_EVIDENCE 或其他有效 pin/active requirement 要求时保留。完整契约见 [ACR-05](changes/ACR-001-market-data-rolling-retention.md#acr-05-历史产物独立证据契约)。

SnapshotAmendment 追加 original_snapshot_id、previous_amendment_id（若有）、原值/更正值、corrected_at、optional reason、输入证据以及所用原历史策略。需要重算时形成独立 correction run，并记录算法版本；旧 payload 永久保留。报告更正也是新增 amendment，不覆盖原报告，页面区分原始/更正视图。

ResolvedRiskEvent 引用旧 finding 和 assessment，记录解除时间与原因；策略变更导致不适用与市场恢复使用不同原因，不伪装为行情改善。历史数据日期和当时 Data Status 是历史事实，不由今天的 freshness 配置回写。

历史 artifact integrity 与完整重执行旧计算分开：精确 replay 需要显式 pin 全部必要输入/证据与版本；GC 后缺原输入就标明 unavailable，不使用新数据或新策略填旧 run。更正若需重算但原输入不可取得，只有明确可验证更正输入时才追加 correction run/amendment，否则说明不能重算。原件及其 hash 不改；pin 不属于个人业务历史清理授权。

<a id="dm-07"></a>
## DM-07 ValuationRun / CalculatedMetric 引用生命周期

Requirement IDs: OPS-001、RISK-001、RISK-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004。

CURRENT / IN-FLIGHT run 的全部 market inputs 有强逻辑保护。发布进 snapshot/report/risk 历史时，durable artifact 必须先提交并验证 DM-06 紧凑 manifest/hash，之后才可释放仅服务于旧 run 的临时 live-input 保护；若 run 仍是 current 或另有窗口/pin，保护继续。

SUPERSEDED NON-HISTORICAL run 及所属 CalculatedMetric 即使保留，也只需逻辑 market provenance identities/hashes，不因 run/metric 行存在永久 pin 每个旧行情。immutable manifest 从一开始将 provenance identity 与临时 required-input 边分开；经一致性校验/审计解除临时保护不得改原 payload/hash。仅明确 durable owner/pin 需要原件时保留 required live FK，否则不得留下要求已 GC 行的悬空 FK。run/metric 行本身的未来清理是独立生命周期决策，本 ACR 不实现。见 [ACR run lifecycle](changes/ACR-001-market-data-rolling-retention.md#acr-run-lifecycle)。
