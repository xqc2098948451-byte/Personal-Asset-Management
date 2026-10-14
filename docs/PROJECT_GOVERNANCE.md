# 项目治理

项目：Personal-Asset-Management
Governance Mode: `MANUAL_GIT_GOVERNANCE`
Product Baseline: `PRODUCT_BASELINE_V3`
Frontend Baseline: `FRONTEND_BASELINE_V3`

## GOV-01 当前治理模式与历史证据

本项目暂停使用 gpt-codex-framework 作为执行门禁。Framework 2.13.0（源码 commit `300dfd48167954e1179f821f23157d6a917cd47b`）存在已确认的 first-bootstrap-publication deadlock：本地 bootstrap 可以验证，但普通发布入口依赖 predecessor 或已同步治理状态，且合法 `SYNCED` 又要求真实 verified Result。

现有 `.gpt-codex/**` 的分类为 `ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`。该分类表示保留历史用途，不移动目录：

- 保留全部文件，不删除、不修改，不继续尝试同步 Framework STATE。
- 不伪造 `SYNCED`、`AUTHORIZED`、`COMPLETE`，不制造 Result、PRE、Instruction 或其他授权对象。
- 这些文件不是当前项目继续开发的 authority gate；其历史 pending 状态不能作为当前手工治理流程的阻断门。
- seed commit `4ff0c748e561477b3d8aacdb15b1ad6e64c413d5` 是一次性 out-of-band bootstrap seed，不是 Framework native publication completion，不授权产品实施。

## GOV-02 当前权威来源

当前项目权威来源为：

1. GitHub private repository `xqc2098948451-byte/Personal-Asset-Management`（Repository ID `1403500640`）的 `main` 分支。
2. Frozen Product Baseline：`PRODUCT_BASELINE_V3`，文件及 Git blob 由 [BASELINE_MANIFEST.md](BASELINE_MANIFEST.md) 固定。
3. Frozen Frontend Baseline：[FRONTEND_BASELINE.md](FRONTEND_BASELINE.md)，版本 `FRONTEND_BASELINE_V3`。
4. Product Boundaries：[PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md)。
5. Requirements Traceability：[REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md)。
6. 用户明确批准。
7. GPT 独立复核。

Git main 保存已提交事实；基线规定产品范围；批准和复核规定是否可以进入下一阶段。这些来源需要相互一致，不能用单一 commit、状态文字或自动测试替代必要批准。发生矛盾时停止受影响工作，明确提出待解决事项，不自行扩大范围。

业务权威是 [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md)，原始 GPT-reviewed commit 为 `ed8aa9dfe69a522c8bac8a5c1ae0bd3477482c74`；V2 经 [BCR-001](changes/BCR-001-direct-sales-fund-universe.md) 仅改变 EQ-003 基金池口径，其余业务规则继承原冻结版本。源文档中的 `BUSINESS_BASELINE_READY_FOR_FREEZE` 和当时的后续阶段说明属于历史过程记录；当前冻结状态由 manifest 与 [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) 记录。

当前产品版本的独立复核与发布事实由 [BASELINE_MANIFEST.md](BASELINE_MANIFEST.md) 记录；产品规则变更不单独授权架构、实现或部署。

V3 经 [BCR-002](changes/BCR-002-official-snapshot-availability-evidence.md) 仅调整 EQ-003 的官方快照完整性与当前申购证据依据；其余 V2 规则继承。历史 BCR-001 开放世界/仅当前正面证据旧义以 BCR-002 为准；新 Work 未经独立审查与 publication 不生效。

## GOV-03 Baseline Change Process

普通开发不得修改 Frozen Baseline。任何冻结正文、产品边界、前端规则或冻结需求记录的变更，都必须创建独立 Baseline Change Request：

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

独立核验完成前，Architecture Design、技术选择与全部实现均不开始。服务器部署还必须通过 [Product Boundaries 的全部硬门槛](PRODUCT_BOUNDARIES.md#server-deployment-hard-gate)；自动测试不能单独授权部署。

## GOV-05 投资研究权威隔离

`docs/investment-framework/**` 是 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不是 `PRODUCT_REQUIREMENTS_AUTHORITY`，不属于 `PRODUCT_BASELINE_V1`。

研究可以独立演进，但不能自动改变 product baseline、frontend baseline、asset allocation targets、risk thresholds、business rules 或 strategy defaults。需要将研究结论转成产品规则时，必须先走 GOV-03 的 Baseline Change Request；研究更新不直接授予架构、实现或部署权限。
