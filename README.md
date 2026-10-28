# Personal-Asset-Management

个人资产状态看板、风险诊断和再平衡检查系统。当前正式完成 **WU001–WU038，38/44（86.36%）**；Product V9 / Architecture V23 / Implementation Plan V20 / Frontend V4 为已发布基线。

- 已集成能力：登录与安全、资产事实/版本/审计、策略配置、估值与风险/目标/再平衡、基金与债券数据适配、调度与保留机制、历史快照/报告/更正，以及总览、股票、债券、黄金、现金、策略、风险、历史、设置九个页面。代码能力已实现不表示当前试用环境已启用真实来源或调度。
- WU039 Phase 1 本地备份/隔离恢复代码已集成 main 并远端发布；独立副本未交付，WU039 整体与 Gate5 尚未完成。
- [受限浏览器测试版](https://110.42.240.113)已运行，后端 `f52c8b7`、前端 `520dd56`；候选尚未集成 main。页面风格与 17 个折叠分组已更新，信息和策略字段保留。
- 本轮前端 **311 项 Vitest + 59 项 Playwright** 全部通过，类型检查/lint/build 通过；Linux 后端正在分段覆盖全部现有套件（原进程因观察工具冲突中断，续段运行中）。正式 Gate1–9 尚未由本轮申报通过，生产未授权。
- 测试环境使用合成数据，限制来源 IP，scheduler 和真实采集未启用；自动到期为 **2026-11-04 09:10:56（北京时间）**。
- 最新 WU039–044 状态和剩余工作见 [开发状态](docs/DEVELOPMENT_STATUS.md)，完整结果与覆盖边界见 [本轮整体测试报告](docs/work-units/OVERALL-TESTS-STATUS-20261028.md)。
- 治理方式为 [MANUAL_GIT_GOVERNANCE](docs/PROJECT_GOVERNANCE.md)；`.gpt-codex/**` 仅保留为归档审计证据。冻结文件清单见 [Product](docs/BASELINE_MANIFEST.md)、[Architecture](docs/architecture/ARCHITECTURE_MANIFEST.md)、[Implementation](docs/implementation/IMPLEMENTATION_MANIFEST.md)。

## 投资研究知识库

长期投资思想、AI 产业周期、资本周期与风险监测框架：

- [独立投资研究知识库与治理边界](./docs/INVESTMENT_RESEARCH.md)

研究已迁移至独立私有仓库 `xqc2098948451-byte/Investment-Research-Knowledge-Base`，角色为 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不属于 `PRODUCT_BASELINE_V1`，不是产品需求权威或应用 runtime dependency。研究可独立演进；转为产品规则须经明确 Owner decision 和适用 BCR / ACR / IPCR。

本次用户决策对齐与单次私有来源证据结果见[2026-10-14执行返回包](docs/work-units/SOURCE-USER-ALIGNMENT-RETURN-20261014.md)；两来源仍NOT_PASS，当前生产准入/业务前端/Release门槛未升级。
