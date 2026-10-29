## 2026-10-29 Product V12 分阶段非生产试运行与最新市场输入候选 — 未发布

[UDR-013](decisions/UDR-013-wu042-staged-trial-admission.md) / [BCR-012](changes/BCR-012-latest-market-staged-trial.md) / [ACR-025](architecture/changes/ACR-025-latest-market-staged-trial.md) / [IPCR-022](implementation/changes/IPCR-022-wu042-staged-trial.md)承接Owner“先调整已经冻结wu42，再按新方案执行”的明确授权。目标ProductV12/ArchitectureV26/PlanV23，FrontendV4、79需求/primary、44WU/100边不变；仅经精确独审、普通集成和manifest发布后前瞻生效。以下旧段保留原时点，不作为新候选已发布证明。

NON_PRODUCTION_STAGED_TRIAL_V2只改变非生产观察准入：实际最低准入及独审通过可以记录一次真实S，WU042仍IN_TRIAL_ACCEPTANCE_PENDING、正式40/44。最低集合为未变子系统G1/G2的精确兼容复用、真实本地加密/新空隔离恢复、个人与最新市场分拆及组合/降级恢复、持续备份与容量就绪、可信monitor、核心HTTPS登录/会话/退出/CSRF/读写/重启持久化、共同预算/统一停止/日历月期限、exactRC/操作/部署/集成独审；UNKNOWN/lease=STALE必须先诊断验证。真实G3全部六代码两个推进披露日期周期、完整G4持久化/GC、完整G6工作流与完整G7故障矩阵移入月内，均未豁免、不得预填PASS；全部真实关闭/独审/普通集成后才41/44。WU041已完成，旧feeccbd/cf0ecafd完整seal仅作基底；依Owner要求不重跑已完成全套，新差异仍须定向/安全/恢复/集成验证，不能称新RC完整重测。

个人事实、策略版本、历史/风险、原件/更正链、必要审计及个人恢复点继续保存备份。普通公开输入按精确语义key仅保留/备份最新有效业务日的完整有效代；新代完整校验、接受发布且新包可验证，旧代在有效引用、read/backup与计算排空后安全替代。失败/休市/QDII滞后保留last-good原日期。冻结输出和紧凑摘要保持，缺旧输入的精确重算/趋势诚实NE；低频身份/合同/日历到替代可用，既有不可变来源验证与失败证据独立保留，不以普遍pin暗存全部普通旧行情。禁止直接SQL删除、关闭FK、改写个人历史或运行库覆盖恢复。

S前原截止2026-11-04 09:10:56（Asia/Shanghai）仍有效；真实S后的E为当地加一个日历月，月末无同日取月末，≤31天且记UTC，不重置/任意延期。到E停全部业务、报告并暂停，WU042未完成也不例外。LOCAL_ONLY不变成独立故障域，formalGate5仍BLOCKED_INDEPENDENT_COPY；不自动完成WU039/043/044，不代签Gate8、不授权Gate9或MMA-PREDEPLOY。

沿用/home/pamtest/pam-wu040、pamtest uid1006无sudo、110.42.240.113可信HTTPS/现ACL、合成资产/已准入来源/500GB月套餐，无新费用/来源/真实资产/关机。活动总1008MiB/100%（业务992/99+唯一停止16/1），code/runtime≤4GiB、private≤2GiB、free≥10GiB；monitor/备份/临时作业均计入，共用原唯一停止闭包。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](architecture/changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](implementation/changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

## 2026-10-28 WU040 Phase1完成准入候选 — 未发布

[UDR-010](decisions/UDR-010-wu040-phase1-completion.md) / [BCR-010](changes/BCR-010-wu040-phase1-completion.md) / [ACR-023](architecture/changes/ACR-023-wu040-phase1-completion.md) / [IPCR-020](implementation/changes/IPCR-020-wu040-phase1-completion.md)仅前瞻修订WU039→WU040边：WU039 Phase1代码已受审并集成main，可以满足WU040前置；WU040自身完整验收、审查和普通集成仍必须完成。治理发布不计完成，正式完成后集合只能为WU001–038加WU040，39/44；WU039整体仍未完成。

WU041完整RC/完整冻结功能与前置、79需求/A–T及原Gate条件不变，不自动开始或通过WU041。Gate5仍阻断、独立副本和真实取回未交付，Gate8/9及生产/MMA-PREDEPLOY原门槛不变；无来源、scheduler、业务清理、真实备份恢复、额外费用或期限扩展授权。79需求、primary归属、44WU、100直接边保持。以下旧正文均保留原出版时点，只有新manifest发布后本候选生效。

# 产品硬边界

2026-10-26 **BCR-009 / Product V9 治理候选（未发布）**：Owner 决定 `tencent-pam` 两个月本地备份过渡，见 [UDR-002](decisions/UDR-002-phased-local-backup.md) 与 [BCR-009](changes/BCR-009-phased-local-backup-transition.md)。本地包不是独立故障域备份，不使 Gate5 `BACKUP_RESTORE_PASS`、Gate8/9 或正式生产部署通过。仅可在另获测试部署及实际操作授权后作明确标记的非生产受限观察；两个月从真实 `ACTUAL_OPERATIONAL_START` 起算而非候选提交日。正式产品权威仍为已发布 V8，待本候选独立审查和 Owner 最终集成；以下 V8/旧候选及历史 Gate 文本保留原时点语义。

2026-10-26 prospective candidate: [BCR-008](changes/BCR-008-linux-server-first-acceptance.md) / Product V8, NOT PUBLISHED. Owner 已决定将发布前真实环境验收迁至隔离 Linux 测试环境；下方九个 Gate 的编号与机器标识保留，LOCAL 为历史命名，不再要求 Windows 本地生产式运行。WU043 用户本人通过受控 HTTPS 入口实际使用同一 RC 并明确签署 Gate8；WU044 正式生产部署仍须单独 Gate9。候选未经独立审查、Owner publication 与普通集成前，已发布 V7 仍是当前权威；旧证据和 STOP 不改。

项目：Personal-Asset-Management

Current candidate: `PRODUCT_BASELINE_V4 / NOT PUBLISHED`；[BCR-003](changes/BCR-003-current-use-refresh-maintenance.md)。下述原十三边界及九级 Gate 继续继承；V4 新要求须精确独立审查、冻结与 publication 后生效，不授权本波实施或部署。

以下边界适用于后续架构设计、开发和维护。

1. 系统不是自动交易系统。
2. 禁止执行买入、卖出、申购、赎回。
3. 禁止登录银行、基金、券商账户。
4. 禁止保存金融账户凭证，包括密码、验证码、Cookie、Token。
5. 账户事实只能由用户人工确认。
6. 公开市场数据可以自动采集，但必须标记来源和数据日期。
7. 旧数据不能伪装成最新数据。
8. 获取困难、来源不稳定、业务价值低的数据可以不展示。
9. 数据可靠性优先于页面指标数量。
10. 所有投资策略参数必须可配置，不允许硬编码。
11. 生产系统必须能够在 Codex Desktop 不运行时独立工作。
12. Codex Desktop 只用于开发、测试、维护和部署。
13. 不建立主动通知系统。
14. 基金 / 债券来源按当前已知条件与有界用途准入，无需证明无限未来可用；当前明确禁止优先，未来明确禁止时停止受影响使用、保留最后有效 snapshot 并更换来源或取得有效授权。
15. 外部数据正常采用可配置的自动刷新，手动刷新不是正常投资工作流的必需步骤；实际 cadence 与冻结安全 ceiling 分开，上限内配置调频不改变 Product baseline，本波 scheduler / cleanup 仍禁用。
16. 外部来源必须位于可替换 adapter 后并输出规范化领域数据；失败刷新保留最后有效版本与真实日期 / 状态，不把缺失当零，不静默改写历史。

## SERVER DEPLOYMENT HARD GATE

以下九级门槛从 `PRODUCT_BASELINE_V1` 经 V2 / V3 继承，其顺序与用户权威在 V4 保持不变。任何服务器部署之前必须依次完成以下全部门槛，并另外满足下方机器维护架构前置条件：

1. AUTOMATED_TESTS_PASS
2. LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS
3. REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS
4. LOCAL_DATABASE_PERSISTENCE_PASS
5. BACKUP_RESTORE_PASS
6. FULL_UI_WORKFLOW_ACCEPTANCE_PASS
7. FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS
8. USER_ACCEPTANCE_PASS
9. EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION

Automated tests alone must never authorize server deployment.

本候选生效后，隔离 Linux 测试环境的真实验收是正式生产部署硬门槛，包括生产相近运行环境、真实公开数据采集、数据库持久化、备份恢复、完整 UI 流程及失败 / 降级数据行为验收。Windows 本地生产式运行与本地真实环境验收不再是发布前置。每个 PASS 必须有实际验证证据，不能用自动测试或仅启动服务器替代其余门槛。

`USER_ACCEPTANCE_PASS` 只能由用户本人实际使用受控 Linux 测试环境中的同一 RC 后确认。Codex、GPT 和自动测试不能代替用户验收，也不能代替独立的明确生产部署授权。隔离测试部署须另获限定 host/入口/费用/数据/期限的授权，且不推导真实来源请求、scheduler、备份恢复、GC/retention cleanup 或破坏性故障演练权限；测试部署记录不等于 Gate9。

未来 Architecture / Deployment Baseline 必须固化上述顺序与全部门槛，不能降低或绕过。本次只冻结边界，未执行或宣称上述验收通过；服务器部署仍为 `NOT AUTHORIZED`。

<a id="machine-maintenance-pre-deployment-requirement"></a>
## MACHINE MAINTENANCE PRE-DEPLOYMENT REQUIREMENT

新增独立必要条件 `OPS-DEPLOY-002`：部署前，[机器维护架构 MD](architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md) / [YAML](architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml) 必须已按届时 exact integrated main 与最终部署 topology 生成 / reconcile，完成 code-map / module / path、source-adapter registry、scheduler / configuration 和 deployment topology 核验；fresh 独立 architecture / security / maintainability review 为零实质问题后，须 `FROZEN / PUBLISHED`。实质过时、未知关键绑定或缺证据时，deployment readiness 必须失败。

此要求放入现有 WU-044 的强制前置验收条件，由 WU-040 提供实际 map / reconcile、WU-041 验证，部署前 WU-044 再核对精确 main / topology 与新审查发布证据。不新增 WU 编号或重排既有技术依赖；原 WU-043 前置与 Gate1→9 完整保留。

可以在明确授权下单独进行纯文档维护架构 reconcile / review，但其完成不授予 server access 或 deployment，不代替用户 Gate8 或独立 Gate9。当前仅冻结合同与明确 TBD，不能声称未来最终代码 / 部署拓扑已核验；本波不部署。
