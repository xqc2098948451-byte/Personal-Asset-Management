> **[历史追溯表归档声明 · 2026-12-05]**：本追溯表保留 2026-10-29 `Product V12` 冻结时的历史映射（含部分早期 `TBD` 占位）；当前代码与模块真实映射以根目录 [PROJECT_CONTEXT.yaml](../PROJECT_CONTEXT.yaml) 与 [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) 为准。

## 2026-10-29 Product V12 需求语义增量候选 — 未发布

Authority：[BCR-012](changes/BCR-012-latest-market-staged-trial.md) / [UDR-013](decisions/UDR-013-wu042-staged-trial-admission.md)，配套[ACR-025](architecture/changes/ACR-025-latest-market-staged-trial.md) / [IPCR-022](implementation/changes/IPCR-022-wu042-staged-trial.md)。目标ProductV12/ArchitectureV26/PlanV23，FrontendV4不变；须精确独审、普通集成及manifest发布后生效。79个稳定Requirement ID、唯一primary归属、44WU/100边均保持；下表只覆盖冲突语义，原行和旧版本事实完整保留。

| 既有需求 | 前瞻增量与验收依据 |
| --- | --- |
| OPS-DEPLOY-001 | 独立非生产NON_PRODUCTION_STAGED_TRIAL_V2最低准入/独审通过可记真实S；WU042仍IN_TRIAL_ACCEPTANCE_PENDING、40/44。完整G3（全部六代码两个推进披露日期周期）/G4/G6/G7在月内实际关闭、独审及普通集成后才41/44。正式Gate1–9定义不改；LOCAL_ONLY不满足正式Gate5，不代签Gate8或授权Gate9。 |
| OPS-001/004/006/010、EQ-010 | 普通输入按精确语义key保留/备份最新有效业务日完整代；新代完整校验接受且备份可验证后，排空有效引用再替代旧代。失败、休市、QDII滞后保留last-good原日期，不以fetched_at或24小时TTL清空；有效低频资料直到兼容替代。 |
| SYS-010、HIST-001..005、RISK-007 | 个人事实、策略版本、风险/历史原件/报告、更正链、必要审计和个人恢复点继续保留备份；冻结产物及紧凑证明保持，个人包不持续携带全部旧普通行情。 |
| EQ-007、RISK-001..003、OPS-002 | 精确旧输入删除后，不能满足的重算/趋势窗口诚实RECOMPUTE_UNAVAILABLE/NOT_EVALUATED，保留原报告，不伪造GREEN；不通过历史pin永久留全量旧行情。独立不可变来源验证/失败证据仍保留。 |
| OPS-007/009、OPS-DEPLOY-002 | 最低准入要求真实持续备份/容量、可信监测、HTTPS认证/CSRF/读写/持久化、预算与统一停止、exactRC/部署/集成审查；来源/作业安全上限、正式MMA-PREDEPLOY与生产授权不放宽。 |

WU041已完成；feeccbd/cf0ecafd完整自动证据仅为基底。依Owner要求不重复已完成全套，G1/G2仅按未变子系统及显式delta兼容复用，新差异做定向/安全/恢复/集成验证，不能称新RC完整重测。最低准入前S/E为空且原2026-11-04 09:10:56上海截止有效；E=实际S上海加一个日历月（≤31天），到E停止/报告/暂停，不自动续期或完成WU039/043/044。既定root/HTTPS/ACL、1008MiB/100%总预算、容量/500GB套餐及无费用/来源/真实资产/关机扩展保持。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](architecture/changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](implementation/changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

## 2026-10-28 WU040 Phase1完成准入候选 — 未发布

[UDR-010](decisions/UDR-010-wu040-phase1-completion.md) / [BCR-010](changes/BCR-010-wu040-phase1-completion.md) / [ACR-023](architecture/changes/ACR-023-wu040-phase1-completion.md) / [IPCR-020](implementation/changes/IPCR-020-wu040-phase1-completion.md)仅前瞻修订WU039→WU040边：WU039 Phase1代码已受审并集成main，可以满足WU040前置；WU040自身完整验收、审查和普通集成仍必须完成。治理发布不计完成，正式完成后集合只能为WU001–038加WU040，39/44；WU039整体仍未完成。

WU041完整RC/完整冻结功能与前置、79需求/A–T及原Gate条件不变，不自动开始或通过WU041。Gate5仍阻断、独立副本和真实取回未交付，Gate8/9及生产/MMA-PREDEPLOY原门槛不变；无来源、scheduler、业务清理、真实备份恢复、额外费用或期限扩展授权。79需求、primary归属、44WU、100直接边保持。以下旧正文均保留原出版时点，只有新manifest发布后本候选生效。

# 需求追踪

2026-10-26 prospective Linux-first candidate: [BCR-008](changes/BCR-008-linux-server-first-acceptance.md) / [ACR-021](architecture/changes/ACR-021-linux-server-first-testing.md) / [IPCR-018](implementation/changes/IPCR-018-linux-server-first-testing.md). OPS-DEPLOY-001 仅前瞻修订验收地点与授权边界，现有 ID、唯一 primary WU044、79 需求、44 WU、100 边不变；已发布旧行在 immutable Git history 保留，候选未发布。

## PRODUCT_BASELINE_V7 SOURCE-05 candidate — 2026-10-19

Authority: [BCR-007](changes/BCR-007-source05-derived-ytm-and-quote-semantics.md)；Status: CANDIDATE / NOT PUBLISHED。仅下表BOND-005 provenance及来源版本修订；79个稳定Requirement IDs/primary ownership保持。FRONTEND_BASELINE_V4已发布正文继承不变，后面的V3/V4 pending/WU016未实施文字仅为历史。当前发布lineage仍ProductV6/ArchitectureV17/PlanV14，最新进度21/44、WU016已集成；本轮不改publication metadata。


## FRONTEND_BASELINE_V4 候选对齐 — 2026-10-19

[BCR-006](changes/BCR-006-frontend-design-finalization.md) 固化用户已确认的 MagicPath「方案 C · 编辑式极简」正式设计。该候选不新增 Requirement ID、不改变 79 个稳定需求总数、primary owner 或 44-WU / 100-edge DAG；只细化既有前端展示/交互约束及设计前置状态。

受影响的既有需求主要包括 UI-001..007、PORT-001..004、EQ-001/003/005/008/009、BOND-001/003/004/005/006、GOLD-001..004、CASH-001..004、RISK-001..008、GOAL-002..004、HIST-001..005、OPS-001..006。具体增量包括：全局取消当前范围内搜索控件、客户可见文案简体中文优先、四套状态语义分离、现金三分类、基金直销 provenance 与申购约束分层、策略区间化展示、风险页取消单一评分、历史“总资产变化”命名，以及设置页四区域信息结构。

当前上游已对齐 metadata seal main `8decd251a431db2eb5e15d7a940a9a7624473c55`（WU-014 sanitized runtime publication anchor 为 `10039d10b0dc11f1b176f1d8b457ae9fe50d7acd`）：WU-014 为 `INTEGRATED / COMPLETED / REMOTE_PUBLISHED`，SOURCE02 在批准的 Owner-policy V1 scope 内已 closed；`632/632` source-required、`711/711` 业务字段及 `23/79/29/48/2/0` 业务状态保持不变。直销资格为 `58 official + 21 OWNER_POLICY_DEFAULT`，后者显示“V1规则默认”，不是监管机构、EID 或基金管理人官网当前官方确认，official negative 优先。WU-016 为 `NOT_IMPLEMENTED`。精确 sanitized candidate 及范围见 [BCR-006 §4A](changes/BCR-006-frontend-design-finalization.md#4a-current-upstream-status)。FRONTEND_BASELINE_V4 仍为 `CANDIDATE / NOT PUBLISHED`；`ARCHITECTURE_FE01_ALIGNMENT_REQUIRED=YES`，单独 ACR 须先于 WU-031..038 runtime 实施。

本候选满足此前 WU-031..038 的 formal frontend design 前置，但不满足其技术前置、不授权实现；各 WU 仍按 WORK_UNITS / DEPENDENCY_GRAPH 的 predecessor、review、测试与普通集成纪律执行。

V6 candidate：[BCR-005](changes/BCR-005-source02-owner-default-direct-sales.md) 仅改变EQ-003的DIRECT_SALES_ELIGIBILITY证据：精确21code可Owner default，其他八组632格仍official required；690EID+21Owner=711业务格，availability双basis与29/48/2/0不变。79稳定ID/FrontendV3继承；三类fresh review及publication前不生效，不自授source PASS。

V5 candidate：[BCR-004](changes/BCR-004-source02-eid-unified-formal-source.md) 仅对齐 EQ-003 的 SOURCE02 正式来源角色；79需求ID不增删，FrontendV3原blob继承。EID-only能力须另行验证，旧记录/版本标记保留原时点；以 manifest 的 exact review/publication 为生效依据。

项目：Personal-Asset-Management

Baseline: `PRODUCT_BASELINE_V7` (candidate; published predecessor V6)

Status: `CANDIDATE / NOT PUBLISHED`

本表为冻结需求建立稳定 ID；来源为本版本业务、前端、产品边界和治理文档。前端来源版本保持 `FRONTEND_BASELINE_V3` 原 blob，纳入 Product V4 而不提升前端版本。来源的章节编号与字段定义共同约束需求，表中摘要不替代来源正文。未变更行的 V1 / V3 来源与 FROZEN 标记保留；EQ-003 经 BCR-001 / BCR-002 至 V3，本次 [BCR-003](changes/BCR-003-current-use-refresh-maintenance.md) 补充发现方法至 V4，五分类 / 双 evidence_basis 不变。六个新稳定 ID 使总数从 73 增至 79；候选须精确独立审查、冻结与单独 publication 才生效，当前已发布状态仍由 manifest 决定。

本 Product 表的 Architecture Mapping / Implementation Mapping 保留 `TBD`，具体责任由独立 architecture / implementation mapping 记录，不能从本表的历史占位符推导当前所有架构与实现尚未开始。经授权建立映射仍须遵守 [Baseline Change Process](PROJECT_GOVERNANCE.md#gov-03-baseline-change-process)，普通开发不得自主修改本冻结正文。

ID 在冻结版本内固定，不重新编号，不复用已删除或已废止的 ID。研究知识库不是产品需求来源。

## SYS

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| SYS-001 | 治理采用 MANUAL_GIT_GOVERNANCE；暂停 Framework 执行门禁，当前权威由 private main、冻结基线、产品边界、需求追踪、用户批准和 GPT 独立复核共同确定。 | [PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) §GOV-01 / GOV-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-002 | .gpt-codex/** 保留为 ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE，不删除、不修改、不继续同步、不制造授权对象，不伪造 SYNCED / AUTHORIZED / COMPLETE。 | [PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) §GOV-01 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-003 | 冻结基线只能通过独立 Baseline Change Request 修改：原因、旧规则、新规则、docs-only、不混合实现、用户明确批准、GPT 独立复核及提升 baseline version。 | [PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) §GOV-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-004 | 普通 architecture / implementation commit 不得修改冻结正文；本次冻结后的独立核验完成前，不开始架构、技术选择或实现。 | [PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) §GOV-03 / GOV-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-005 | 投资研究属于 EVOLVING_RESEARCH_KNOWLEDGE_BASE，不是 PRODUCT_REQUIREMENTS_AUTHORITY，不进入 PRODUCT_BASELINE_V1；改变产品规则必须走 Baseline Change Request。 | [PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) §GOV-05 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-006 | 系统只做资产状态、风险、配置偏离、再平衡检查和历史展示，禁止买入、卖出、申购、赎回、自动交易或自动调仓。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §1 / 10；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 1–2 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-007 | 禁止登录银行、券商、基金账户及其账户 API，禁止保存金融账户密码、验证码、Cookie、Token。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §1 / 2；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 3–4 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-008 | 全部账户事实由用户通过 Web UI 人工确认；第一版不开发 Excel、CSV、PDF、OCR 导入。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §2；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-009 | 不保存完整交易流水，不展示 XIRR、依赖完整流水的精确绩效归因或组合年化收益率；总资产增长不能称为投资收益。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §1 / 13；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 / FE-09 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-010 | 普通账户事实修改保存 old、new、timestamp；持仓份额归零、大幅改成本或现金、归档持仓等高影响操作须二次确认；优先归档 / 停用，不物理删除历史资产。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §2.1 / 2.3 / 2.4；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-11 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| SYS-011 | 项目修改分 MUTABLE、PROTECTED_FROM_AUTONOMOUS_CHANGE、HISTORICAL_IMMUTABLE；当前明确用户授权可在精确 scope 前瞻修改受保护项目规则，仍履行变更记录 / 版本 / 独立审查 / 测试 / 普通集成。项目权威依当前精确用户授权、已发布基线治理、维护架构、实施惯例、自主判断排序，受更高层平台 / 安全 / 法律约束；历史不得重写，不扩张 scope。 | [PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) §GOV-02 / GOV-06 / GOV-07 | PRODUCT_BASELINE_V4 | CANDIDATE | TBD | TBD |

## UI

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| UI-001 | Desktop-first，采用“编辑式极简”浅色金融工作台：左侧固定浅色导航、近白暖灰/中性主画布、白色卡片、蓝色主强调、细边框、小圆角、极轻阴影；选中导航用浅蓝状态，不使用整块深色侧栏，不做交易终端、玻璃拟态、霓虹或高密度盘口风格。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FRONTEND_BASELINE_V4候选增量 / §FE-V4-VISUAL / §FE-01；[BCR-006](changes/BCR-006-frontend-design-finalization.md) | FRONTEND_BASELINE_V4 / BCR-006 | CANDIDATE | TBD | TBD |
| UI-002 | 状态采用克制的颜色 + 中文文字共同表达，重点突出状态、风险、目标、偏离和数据日期；颜色不承担唯一语义。界面不做交易终端、高密度盘口、大面积渐变、玻璃拟态、3D仪表盘或强动效，不突出 Buy / Sell / Trade，无自动交易入口。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-V4-VISUAL / §FE-01；[BCR-006](changes/BCR-006-frontend-design-finalization.md) | FRONTEND_BASELINE_V4 / BCR-006 | CANDIDATE | TBD | TBD |
| UI-003 | 导航顺序固定为总览、股票、债券、黄金、现金、策略、风险、历史、设置；没有独立“数据记录”页面。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FRONTEND_BASELINE_V4候选增量 / §FE-01；[BCR-006 Frontend Design Finalization](changes/BCR-006-frontend-design-finalization.md) | FRONTEND_BASELINE_V4 / BCR-006 | CANDIDATE | TBD | TBD |
| UI-004 | 总览展示当前总资产、数据日期、四大投资资产配置、Investment Risk Status、Data Status、长期目标、待关注事项和总资产月度趋势。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| UI-005 | 策略设置集中管理顶层配置、权益内部区间、债券久期 / YTM、黄金、投资现金、风险容忍、新鲜度、再平衡、长期目标。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| UI-006 | 策略修改先显示 change summary，保存创建新版本，不覆盖历史版本。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07；[BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §2.2 / 7 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| UI-007 | 系统设置不隐含账户连接、导入、主动通知或其他未冻结能力。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-01 / FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## PORT

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| PORT-001 | 四大投资资产为股票、债券、黄金、投资现金；Emergency Cash 计入个人总资产，默认不进入战略投资资产比例分母。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §6 / 7；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| PORT-002 | 顶层默认参考区间为股票 55%–65%、债券 15%–25%、黄金 10%–20%、投资现金 0%–10%；全部前端可配置、版本化，不硬编码。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §7；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| PORT-003 | 股票总配置、权益内部配置、债券久期 / YTM、黄金、现金均采用目标区间 + 风险容忍带，阈值由生效策略参数决定。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §7.1；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| PORT-004 | 目标区间内通常 GREEN，超区间但在容忍带内通常 YELLOW，超容忍带通常 RED；RED 只要求人工检查，不要求交易。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §7.1；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| PORT-005 | 再平衡默认半年一次，4 月和 10 月检查；周期和月份前端可修改。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §10；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| PORT-006 | 再平衡检查按新增资金、票息和自然到期资金、最后出售已有资产的顺序考虑；系统只做 Rebalance Assessment，不自动调仓。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §10；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-07 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## EQ

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| EQ-001 | 股票页面包含总览、持仓基金、定投状态、基金池、执行约束、风险分析；主要使用场外指数基金定投。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03；[BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.1 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-002 | 权益战略桶默认 S&P 500 35%–45%、Nasdaq 100 45%–50%、中国低波红利 10%–20%，口径为权益资产；全部可配置、版本化，不硬编码。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.1；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-003 | S&P 500 / Nasdaq 100 官方直销场外池按当前固定 CSRC 2026-06-30 快照 → 官方 QDII 分类集合精确代码交集 → 合法目标 / ETF 联接 → 完整所需场外份额向量发现；快照 cutoff、官方发文、网页 PubDate 与评估截止分开，未来新增进新 revision。QDII / 名称或混合基金 benchmark 引用不自动证明目标资格。五分类与双 evidence_basis 继承 BCR-002，成功当前检查等前提不变；SOURCE02优先CSRC_EID，管理人依法披露在EID的exact-share字段语义/时点/scope可验时可正式使用，manager网站无强制生产依赖；历史manager不补EID覆盖；仅BCR-005精确21code直销字段允许Owner政策默认，当前official negative>positive>default，Owner不冒充official，其余八组632格强制official，711业务=690EID+21Owner，availability原basis/分类不变。持仓 / 定投独立，正限额不排除，全面暂停临时排除。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.2；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03；[BCR-002](changes/BCR-002-official-snapshot-availability-evidence.md)；[BCR-003](changes/BCR-003-current-use-refresh-maintenance.md)；[BCR-004](changes/BCR-004-source02-eid-unified-formal-source.md)；[BCR-005](changes/BCR-005-source02-owner-default-direct-sales.md) | PRODUCT_BASELINE_V6 | CANDIDATE | TBD | TBD |
| EQ-004 | 中国低波红利只跟踪实际投资基金的当前持仓、当前定投和官方基金净值，不建立全市场池。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.2；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-005 | 股票展示 current market value、total cost、unrealized P/L、unrealized return、bucket weight、target range、distance from target、DCA plan、QDII execution status、purchase suspension、Pending Allocation、execution constraint impact、data date。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-006 | 月度人工确认基金代码、份额、当前总成本、在途金额或份额（若存在）、确认日期。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.3；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-007 | 可计算当前市值、浮动盈亏、浮动收益率、权重、配置偏离及可可靠计算的最大回撤，不要求完整交易流水、不展示 XIRR。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.4 / 13；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-008 | 只保存当前定投计划，不保存逐笔定投成交；定投计划与战略资产目标永久分离。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.5；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-009 | QDII 限购只影响 Execution Status，不改变战略目标、不自动替换基金、不自动产生买入指令。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.5；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| EQ-010 | 基金 NAV 不要求日内实时，使用正常披露周期最新有效官方值，分别保留 nav_date、published_at、fetched_at、snapshot_version、source_id，未知不补造；披露基金持仓保留报告日，不将季度 / 半年 / 年度披露或第三方实时估算冒充官方实时持仓。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §3.6 / 15 | PRODUCT_BASELINE_V4 | CANDIDATE | TBD | TBD |

## BOND

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| BOND-001 | 债券页面包含总览、持仓债券、农行债市宝行情、期限结构、现金流、风险分析、再平衡检查。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| BOND-002 | 第一版范围为国债、地方政府债、国家开发银行债、中国农业发展银行债、中国进出口银行债，暂不重点支持信用债。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §4.1；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| BOND-003 | 核心数据为农行债市宝公开行情与必要债券基础资料；稳定可靠公开参考数据可辅助，其他字段只有稳定可靠获取才展示。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §4.2；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| BOND-004 | 组合展示 market value、portfolio YTM、Modified Duration、DV01、maturity structure、duration contribution、DV01 contribution、coupon/principal cashflow、liquidity status、data date。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §4.3；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| BOND-005 | 11项保留：code/name/type/coupon/remaining maturity/client buy price/client sell price为7项SOURCE_OBSERVED；maturity为1项WU018_SOURCE06_ENRICHED；client buy/sell YTM为2项SYSTEM_CALCULATED；quote date为1项NORMALIZED_VALIDATED_RESULT_SET_CONTEXT。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md#bond005-v7) §4.2；[BCR-007](changes/BCR-007-source05-derived-ytm-and-quote-semantics.md)；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04（V4继承） | PRODUCT_BASELINE_V7 / BCR-007 | CANDIDATE | TBD | TBD |
| BOND-006 | client buy 表示用户向农行买债；client sell 表示用户把债卖给农行；仅为公开报价字段，不构成交易执行入口。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| BOND-007 | Duration target、Duration tolerance、YTM mode、YTM target/reference、YTM tolerance、rebalance schedule 全部可配置，不硬编码历史讨论数值。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §4.4；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| BOND-008 | YTM modes 为 MARKET_MEDIAN、FIXED_RANGE、DISABLED；风险约束优先于收益目标，第一版不展示税务。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §4.4；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-04 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## GOLD

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| GOLD-001 | 黄金页面只跟踪当前投资黄金基金，以定投为主要方式，不建立全市场黄金基金池。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §5；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-05 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| GOLD-002 | 展示 fund、units、total cost、market value、unrealized P/L、unrealized return、current weight、target range、DCA、latest NAV、NAV date、data status、last confirmation。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-05 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| GOLD-003 | 每月人工确认基金代码、份额、当前总成本、在途资金（若存在）。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §5；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-05 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| GOLD-004 | 自动获取当前基金官方净值及必要、稳定可获取的黄金参考行情。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §5；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-05 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## CASH

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| CASH-001 | 现金仅月度人工确认，不实时更新；分类为 Emergency Cash、Investment Cash、Pending Allocation Cash。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §6；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-06 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| CASH-002 | Pending Allocation Cash 可以记录 intended asset / 计划用途，不构成自动配置或交易授权。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §6；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-06 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| CASH-003 | 展示 total cash、emergency cash、expense coverage months、investment cash、pending allocation、intended asset、confirmation date、data status、monthly history。 | [FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-06 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| CASH-004 | 应急现金计入总资产，默认排除于战略投资资产配置比例；展示生活费覆盖月数。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §6 / 7；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 / FE-06 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## RISK

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| RISK-001 | Investment Risk 为 GREEN、YELLOW、RED、NOT_EVALUATED；Data Status 为 FRESH、STALE、MISSING、CONFLICT，两者永久分离。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.1；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-002 | 综合投资风险按当前有效问题最严重等级汇总，不简单平均；STALE 不自动等于投资风险高，可以与 GREEN 同时存在。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.2；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-003 | 关键数据不足以可靠计算风险或分析时必须 NOT_EVALUATED，不能假装 GREEN；NOT_EVALUATED 是不可评估状态，不是风险等级。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.1 / 8.2 / 8.5；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 / FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-004 | 投资风险覆盖配置、债券 / 利率、执行约束、流动性；数据问题通过独立 Data Status 展示，不自动转成投资风险等级。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.3；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-08 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-005 | 风险页面按 RED、YELLOW、INFO 排序；INFO 是信息提示，不是投资风险等级。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.6；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-08 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-006 | 每个风险事项展示 level、module、current value、target/threshold、reason、data date，解释现状和主要来源，不直接发出买卖指令。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.6；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-08 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-007 | 解除风险可标记 resolved 或移出当前风险，并保留历史用于半年 / 年度报告。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.6；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-08 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| RISK-008 | 风险只在用户打开系统时展示；不开发 email、SMS、app push、WeChat push 等主动通知。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.6；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-08；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 13 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## GOAL

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| GOAL-001 | 目标年龄、目标资产、当前生活费、长期收益率规划假设、年度新增投入假设、启用开关均可修改；历史用户背景及 40 岁 / 200 万元不能固定。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §11；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| GOAL-002 | 长期目标展示 current assets、target assets、completion %、remaining time、path status。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §11；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| GOAL-003 | 同时设置长期收益率与年度新增投入假设时可生成规划路径，状态为 AHEAD、ON_TRACK、BEHIND、NOT_EVALUATED；关键参数缺失必须不可评估，不伪造精确预测。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §11；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| GOAL-004 | 目标路径状态与投资风险等级永久分离；目标落后不得自动导致提高投资风险的建议。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §11；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-02 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## HIST

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| HIST-001 | 保存 Monthly Snapshot、Semiannual Rebalance Report、Annual Report，不保存完整交易流水。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §12；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-09 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| HIST-002 | 历史内容包含总资产、四类资产权重、权益桶权重、债券 YTM、duration、DV01、gold、cash、investment risk、data status、long-term goal、strategy version。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §12；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-09 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| HIST-003 | 历史报告使用当时生效策略版本，未来策略不得回写历史判断。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §12；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-09 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| HIST-004 | 历史快照不得直接覆盖，更正使用 correction / amendment，保存 original、corrected、corrected_at、optional reason。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §2.4 / 12；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-09 / FE-11 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| HIST-005 | 允许展示当前成本、市值、浮动盈亏、浮动收益率和总资产历史变化；资产增长不直接认定为投资收益。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §13；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-03 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |

## OPS

| Requirement ID | Requirement | Authority Source | Baseline Version | Status | Architecture Mapping | Implementation Mapping |
| --- | --- | --- | --- | --- | --- | --- |
| OPS-001 | 公开数据采集必须标注来源与数据日期；旧数据不得伪装最新，允许在业务范围内明确标注 STALE 后用于估算。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.5 / 15；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 6–7 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-002 | 数据可靠性优先于指标数量；获取困难、来源不稳定、业务价值低的数据可以不展示。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §15；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 8–9 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-003 | 月度确认默认每月 1–5 日，允许沿用上月并只修改变化；重要债券买卖后可立即人工更新；逾期确认提示数据问题，不直接判投资风险 RED。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §2 / 9；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-004 | 股票 / 黄金市场数据新鲜度默认约 3 个有效交易日，农行债市宝约 2 个交易日；阈值前端可配置，不硬编码。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.4；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-005 | 人工持仓与现金确认新鲜度默认约 40 天；阈值前端可配置，陈旧显示 STALE 和数据日期。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.4；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-006 | QDII 净值按正常 NAV 披露周期判断，判断参数可配置，不机械要求当天数据。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §8.4；[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) §FE-10 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-007 | 所有投资策略参数必须可配置；生产系统未来必须在 Codex Desktop 不运行时独立工作，Codex Desktop 仅用于开发、测试、维护、部署及未来每周远程维护。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §15；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 10–12 | PRODUCT_BASELINE_V1 | FROZEN | TBD | TBD |
| OPS-008 | 基金 / 债券来源依当前已知条件与有界用途准入 CURRENT_SOURCE_USE_ADMITTED_FOR_V1，无需无限未来可用性证明；身份 / 当前数据可得与验证 / provenance / 无访问绕过 / 无当前明确禁止 / adapter 控制均须满足，不等于来源明示许可。未来权威明确禁止时 fail closed 停受影响使用并保留最后有效 snapshot，替换来源或取得有效授权。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §15.1；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 14 | PRODUCT_BASELINE_V4 | CANDIDATE | TBD | TBD |
| OPS-009 | 正常外部数据采用可配置自动刷新，手动刷新非正常投资操作必需；初始保守，依真实运行观测调频。运行 cadence 与策略 / freshness / 冻结安全 ceiling 分离，上限内运维调频无需 Product 变更，改硬上限仍治理；保留现有资源 / 退避限制，本波 scheduler / cleanup 不激活。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §15.3 / 15.5；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 15 | PRODUCT_BASELINE_V4 | CANDIDATE | TBD | TBD |
| OPS-010 | 每外部来源具有可替换 / 有版本 adapter，规范化领域边界隔离 selector / URL / 来源专属结构，记录来源 / adapter / provenance / 验证 / 时间 / 失败；staged candidate 原子发布新 immutable snapshot，失败保留最后有效版本 / 日期并真实降级，缺失不当零，历史按当时数据 / 策略 / 状态且仅追加更正。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §15.2 / 15.4；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) 边界 16 | PRODUCT_BASELINE_V4 | CANDIDATE | TBD | TBD |
| OPS-DEPLOY-001 | 正式生产部署须依次完成 AUTOMATED_TESTS_PASS → LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS → REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS → LOCAL_DATABASE_PERSISTENCE_PASS → BACKUP_RESTORE_PASS → FULL_UI_WORKFLOW_ACCEPTANCE_PASS → FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS → USER_ACCEPTANCE_PASS → EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION。Gate1 为完整自动化；Gate2–7 在隔离 Linux 测试环境对同一 RC 真实验收，LOCAL 仅为历史机器标识；Gate8 用户本人经受控 HTTPS 入口实际使用并明确签署；Gate9 另行批准正式生产 release/host/entry/cost/scope。Windows 本地生产式运行和本地真实验收不再是发布前置；测试部署授权不推导真实来源请求、scheduler、GC/retention cleanup、backup/restore、破坏性故障演练或 Gate9。Automated tests alone must never authorize server deployment。 | [PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) §SERVER DEPLOYMENT HARD GATE；[BCR-008](changes/BCR-008-linux-server-first-acceptance.md) | PRODUCT_BASELINE_V8 | CANDIDATE | TBD | TBD |
| OPS-DEPLOY-002 | 服务器部署前，版本化机器维护架构 MD / YAML 须 reconcile 届时 exact integrated main 与最终 topology，核验代码模块 / 路径、source adapter registry、scheduler / config / deployment topology，通过 fresh 独立 architecture / security / maintainability review 零实质问题并 FROZEN / PUBLISHED；实质过时 readiness 失败。作为现有 WU-044 额外必要验收，不新增 WU 或改变 DAG，不替代原 Gate1..9 与用户独立部署授权。 | [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) §15.6；[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) §MACHINE MAINTENANCE PRE-DEPLOYMENT REQUIREMENT | PRODUCT_BASELINE_V4 | CANDIDATE | TBD | TBD |

需求总数：79（原 73 个稳定 ID 保留，新增 6 个；现有 44 WU / 100 条技术直接依赖边不因本 Product 变更而增加）。
