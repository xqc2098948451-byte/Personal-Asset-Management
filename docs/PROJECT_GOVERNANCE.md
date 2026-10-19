# 项目治理

项目：Personal-Asset-Management
Governance Mode: `MANUAL_GIT_GOVERNANCE`
Product Baseline: `PRODUCT_BASELINE_V4 / CANDIDATE / NOT PUBLISHED`
Frontend Baseline: `FRONTEND_BASELINE_V3`

本次 [BCR-003](changes/BCR-003-current-use-refresh-maintenance.md) 依据用户 2026-10-15 明确授权建立治理冻结候选；原始指令 SHA256 `e3799acb695ca01d90aff24a6e48eb10a9e474eb3e5ba5a0d5e99666fd52fb3c`。当前已发布版本仍以 manifest 为准。V4 须经过精确 Work 独立审查、冻结及单独 publication 才生效；本波仅治理，不授权 runtime、来源探测、scheduler/cleanup 或部署。下述 V1–V3 与初始阶段说明保留各自历史时点，不恢复当时已被后续事实替代的阶段状态。

## GOV-01 当前治理模式与历史证据

本项目暂停使用 gpt-codex-framework 作为执行门禁。Framework 2.13.0（源码 commit `300dfd48167954e1179f821f23157d6a917cd47b`）存在已确认的 first-bootstrap-publication deadlock：本地 bootstrap 可以验证，但普通发布入口依赖 predecessor 或已同步治理状态，且合法 `SYNCED` 又要求真实 verified Result。

现有 `.gpt-codex/**` 的分类为 `ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`。该分类表示保留历史用途，不移动目录：

- 保留全部文件，不删除、不修改，不继续尝试同步 Framework STATE。
- 不伪造 `SYNCED`、`AUTHORIZED`、`COMPLETE`，不制造 Result、PRE、Instruction 或其他授权对象。
- 这些文件不是当前项目继续开发的 authority gate；其历史 pending 状态不能作为当前手工治理流程的阻断门。
- seed commit `4ff0c748e561477b3d8aacdb15b1ad6e64c413d5` 是一次性 out-of-band bootstrap seed，不是 Framework native publication completion，不授权产品实施。

## GOV-02 当前权威来源

GitHub private repository `xqc2098948451-byte/Personal-Asset-Management`（Repository ID `1403500640`）的 `main` 保存已提交项目事实；各 manifest 固定已发布基线和精确正文 blob。[产品基线](BASELINE_MANIFEST.md)、[前端基线](FRONTEND_BASELINE.md)、[产品边界](PRODUCT_BOUNDARIES.md)、[需求追踪](REQUIREMENTS_TRACEABILITY.md)、用户授权和独立审查回执共同提供证据；单一 commit、状态文字或自动测试不替代必要授权与审查。

在更高层平台、安全及适用法律约束之下，项目治理的适用顺序为：

1. 当前用户对精确项目范围的明确授权。
2. 当前已发布项目基线与治理规则。
3. 已发布的 [Machine Maintenance Architecture](architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md)。
4. 实施惯例。
5. Codex 自主技术判断。

用户指令仅在明确 scope 内可前瞻替代受保护项目规则，依 GOV-06 / GOV-07 执行；没有精确授权的冲突仍停止受影响工作并说明，不自行扩大范围。独立审查是工程控制，不因该顺序而被省略。

业务权威是 [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md)，原始 GPT-reviewed commit 为 `ed8aa9dfe69a522c8bac8a5c1ae0bd3477482c74`；V2 经 [BCR-001](changes/BCR-001-direct-sales-fund-universe.md) 仅改变 EQ-003 基金池口径，其余业务规则继承原冻结版本。源文档中的 `BUSINESS_BASELINE_READY_FOR_FREEZE` 和当时的后续阶段说明属于历史过程记录；当前冻结状态由 manifest 与 [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) 记录。

当前产品版本的独立复核与发布事实由 [BASELINE_MANIFEST.md](BASELINE_MANIFEST.md) 记录；产品规则变更不单独授权架构、实现或部署。

V3 经 [BCR-002](changes/BCR-002-official-snapshot-availability-evidence.md) 仅调整 EQ-003 的官方快照完整性与当前申购证据依据；其余 V2 规则继承。历史 BCR-001 开放世界/仅当前正面证据旧义以 BCR-002 为准；新 Work 未经独立审查与 publication 不生效。

## GOV-03 Baseline Change Process

普通开发不得自主修改 Frozen Baseline。用户可以按 GOV-07 明确授权精确受保护范围的治理变更；任何冻结正文、产品边界、前端规则或冻结需求记录的变更，都必须创建独立 Baseline Change Request：

- 明确变更原因、受影响 Requirement ID、旧规则与新规则。
- 仅做 docs-only change，不与架构或业务实现混合提交。
- 获得用户明确批准，并由 GPT 独立复核；两项完成前不得以新规则实施。
- 提升 baseline version，保留旧版本的 immutable Git 引用，禁止覆盖旧版本定义或改写已发布历史。
- 同步更新需求追踪和 manifest 的文件版本、blob SHA 与 source/work commit；受到影响的前端基线也必须提升版本。
- 使用独立普通 Git 提交和真实远端验证，发布后确认被冻结正文与 manifest 完全匹配。

正常 architecture / implementation commit 禁止偷偷修改 Frozen Product Baseline。策略参数的用户配置及其运行期版本历史属于已冻结的产品功能，不等同于改变产品规则；改变可配置项的含义、约束或产品默认规则仍须走 Baseline Change Request。

## GOV-04 阶段与提交规则

当前工作只冻结文档。使用普通 Git，不使用 Framework publication，不授予产品实施权限。

冻结采用两阶段提交：Work Commit 固定正文；Publication Commit 只发布 manifest、DEVELOPMENT_STATUS 和必要 README 状态文字，不再修改冻结正文。manifest 记录每个冻结文件的 blob SHA 及已存在的 source/work commit，不引用自身 SHA。

提交前检查差异、基线一致性和文件范围；提交后核对 commit parent、冻结 blob 与实际 GitHub main。禁止 force push、rebase published main 或 amend published history。

本波在治理独立审查、冻结和发布完成后停止并返回；不自动开始下一 runtime 波。服务器部署还必须通过 [Product Boundaries 的全部硬门槛](PRODUCT_BOUNDARIES.md#server-deployment-hard-gate) 和当前机器维护架构前置条件；自动测试或治理发布不能单独授权部署。

## GOV-05 投资研究权威隔离

投资研究已迁移至独立私有仓库 [xqc2098948451-byte/Investment-Research-Knowledge-Base](https://github.com/xqc2098948451-byte/Investment-Research-Knowledge-Base)，角色为 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不是 `PRODUCT_REQUIREMENTS_AUTHORITY`，不属于 `PRODUCT_BASELINE_V1`；仓库边界与迁移锚点见 [INVESTMENT_RESEARCH.md](INVESTMENT_RESEARCH.md)。

外部 research repo 不是 runtime dependency；Personal-Asset-Management 的 build / test / deploy 不得依赖其实时可访问性。研究结论转为产品规则须回到本项目，经明确 Owner decision 和适用 BCR / ACR / IPCR。

研究可以独立演进，但不能自动改变 product baseline、frontend baseline、asset allocation targets、risk thresholds、business rules 或 strategy defaults。需要将研究结论转成产品规则时，必须先走 GOV-03 的 Baseline Change Request；研究更新不直接授予架构、实现或部署权限。

## GOV-06 项目修改权限分类

| 类别 | 修改边界 |
| --- | --- |
| `MUTABLE` | Codex 可在现有明确授权实施范围内修改；仍遵守适用测试、审查与普通集成流程。 |
| `PROTECTED_FROM_AUTONOMOUS_CHANGE` | Codex 不得自主改变的当前项目规则，包括冻结 Product / Architecture / Plan、安全假设、来源政策、scheduler 启用规则、部署架构与受保护配置；当前明确用户授权可按 GOV-07 改变精确范围。 |
| `HISTORICAL_IMMUTABLE` | 历史事实及证据不得重写，包括旧 FAIL、STOP 候选、审查回执、旧已发布基线正文、历史投资快照及 Git 历史；更正或新决定仅追加版本与证据。 |

当前治理工作副本可按已授权变更生成新版本；旧已发布版本的精确 Git 内容属于历史不可变。公开市场 observation/body 的合法 retention 生命周期仍按独立冻结合同处理，不把本分类误作取消已授权 GC 或允许修改旧观测。`.gpt-codex/**` 继续按 GOV-01 封存不改。

## GOV-07 精确用户授权与工程控制

当前明确用户指令可以把一个 `PROTECTED_FROM_AUTONOMOUS_CHANGE` 项目的精确范围从 `NOT_AUTHORIZED` 转为 `AUTHORIZED_FOR_EXACT_SCOPE`。Codex 不得仅因旧项目规则被冻结而拒绝该已授权范围；也不得把一次精确授权推广到其他冻结规则或系统动作。

执行顺序为：用户授权 → 识别受保护边界和影响 → 创建 BCR / ACR / IPCR → 前瞻 supersede 旧 governing rule → 新 baseline / version → 精确独立审查 → 冻结 / 发布 → 若另获实施授权才实施 → 必需测试 → 普通集成。批准回答是否可以改变该边界，不豁免影响分析、变更记录、版本化、独立审查、适用 targeted/security 测试、runtime 变化时完整回归、普通集成与状态更新。

新决定不能删除历史 FAIL、覆盖旧已发布正文、改旧快照或改写 Git；旧规则以 `SUPERSEDED` 的历史版本保留。当前指令不允许绕过平台 / 安全约束、忽略适用法律或静默扩大 scope。本节定义授权与工程控制规则，不作为各 SOURCE、WU 或 Frontend 状态的永久时点快照；当前状态以 [BASELINE_MANIFEST](BASELINE_MANIFEST.md) 与 [DEVELOPMENT_STATUS](DEVELOPMENT_STATUS.md) 的最新权威段为准，后续经审查并发布的新状态可以前瞻替代这里引用的时点事实。2026-10-19 当前边界为：`SOURCE02 = CLOSED_FOR_APPROVED_WU014_OWNER_POLICY_V1_SCOPE`，`WU-014 = INTEGRATED / COMPLETED / REMOTE_PUBLISHED`；`SOURCE05 = NOT_PASS`，WU-017 所需 transport / BodyStore 仍 `NOT_ADMITTED`，`WU-016 / WU-017 / WU-020` 尚未实现且 `WU-020 = NOT_ELIGIBLE`。scheduler / destructive cleanup 继续 `DISABLED`，Release / Deployment `NOT_PASSED`，Gate8 / Gate9 `UNCLAIMED`，服务器 `NOT_AUTHORIZED`。`FRONTEND_BASELINE_V4 = FROZEN / PUBLISHED / REMOTE_PUBLISHED`，formal frontend design HOLD 已 `SATISFIED`；`WU-031..038 = DESIGN_APPROVED / WAITING_FOR_TECHNICAL_PREDECESSORS / NOT_AUTHORIZED`，且 `ARCHITECTURE_FE01_ALIGNMENT_REQUIRED=YES`，须在相关 runtime implementation 前完成独立 ACR。
