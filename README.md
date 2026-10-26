# Personal-Asset-Management

2026-10-26 Linux-first 治理候选：已发布权威仍为 Product V7 / Architecture V21 / Implementation Plan V18，进度 WU001–WU038 集成（38/44）。[BCR-008](docs/changes/BCR-008-linux-server-first-acceptance.md)、[ACR-021](docs/architecture/changes/ACR-021-linux-server-first-testing.md)、[IPCR-018](docs/implementation/changes/IPCR-018-linux-server-first-testing.md) 拟将正式发布前的 Gate2–7 真实验收迁至隔离 Linux 测试环境，Gate8 用户本人使用，Gate9 单独批准正式生产部署。候选未发布、未运行 Linux Gate、未访问或部署服务器；下方旧版本/状态行属历史时点，最新事实见 [开发状态](docs/DEVELOPMENT_STATUS.md)。

这是个人资产状态看板、风险诊断和再平衡检查系统。

- `PRODUCT_BASELINE_V3` 已冻结发布（前端 `FRONTEND_BASELINE_V3`）；EQ-003 的官方快照与申购 evidence_basis 规则见 [冻结文件与 blob 清单](./docs/BASELINE_MANIFEST.md)及 BCR-002。
- governance = `MANUAL_GIT_GOVERNANCE`，规则见 [PROJECT_GOVERNANCE.md](./docs/PROJECT_GOVERNANCE.md)。
- `.gpt-codex/**` 保留为 bootstrap audit evidence（`ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`）；Framework integration 暂停，不作为当前执行门禁。
- `ARCHITECTURE_BASELINE_V10` 与 `IMPLEMENTATION_PLAN_V7` 已冻结发布；已集成 WU 与各项后继门槛见 [当前开发状态](./docs/DEVELOPMENT_STATUS.md)。开发按冻结 DAG 及逐 WU 的来源、测试、独立审查和集成门槛执行。
- SOURCE02 [v10新规则评估候选](./docs/work-units/SOURCE02-user-alignment-assessment-20261014.md)仍 NOT_PASS：82已评估精确行，22当前正面/0无限制依据/22临时排除/18不合资格/20未决，另5missing；全目标关系映射及recurring-use未齐。该revision不是生产manifest，fresh独立审查pending；WU014/016/020未实施。
- 生产系统未来部署到 Linux 服务器；本候选生效后须在隔离 Linux 测试环境完成 [全部部署硬门槛](./docs/PRODUCT_BOUNDARIES.md#server-deployment-hard-gate) 的真实 Gate2–7、用户本人 Gate8，以及独立正式生产 Gate9。测试部署许可不等于 Gate9，Windows 本地生产式验收不再是前置。
- Codex Desktop 未来用于每周远程维护。

## 投资研究知识库

长期投资思想、AI 产业周期、资本周期与风险监测框架：

- [独立投资研究知识库与治理边界](./docs/INVESTMENT_RESEARCH.md)

研究已迁移至独立私有仓库 `xqc2098948451-byte/Investment-Research-Knowledge-Base`，角色为 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不属于 `PRODUCT_BASELINE_V1`，不是产品需求权威或应用 runtime dependency。研究可独立演进；转为产品规则须经明确 Owner decision 和适用 BCR / ACR / IPCR。

本次用户决策对齐与单次私有来源证据结果见[2026-10-14执行返回包](docs/work-units/SOURCE-USER-ALIGNMENT-RETURN-20261014.md)；两来源仍NOT_PASS，当前生产准入/业务前端/Release门槛未升级。
