# 2026-10-28 当前治理与实施入口

已发布政策为Product V10 / Architecture V24 / Plan V21，Frontend V4不变；本地正式发布、远端核验待完成。按Owner最新决定，已受审集成的WU039 Phase1可满足WU040前置，当前工程验收和集成仍待收口，进度仍38/44。WU040真实完成后才更新为39/44；WU039整体、Gate5独立副本、完整RC自动化、用户验收及正式生产门槛不因此通过。详见[开发状态](docs/DEVELOPMENT_STATUS.md)和三份manifest。

下方README为此前历史入口，旧版本/来源/未实施文字保留其原时点，当前事实以上方和开发状态最新段为准。

---

# Personal-Asset-Management

个人资产状态看板、风险诊断和再平衡检查系统。当前正式完成 **WU001–WU038，38/44（86.36%）**；Product V9 / Architecture V23 / Implementation Plan V20 / Frontend V4 为已发布基线。

- 已集成能力：登录与安全、资产事实/版本/审计、策略配置、估值与风险/目标/再平衡、基金与债券数据适配、调度与保留机制、历史快照/报告/更正，以及总览、股票、债券、黄金、现金、策略、风险、历史、设置九个页面。代码能力已实现不表示当前试用环境已启用真实来源或调度。
- WU039 Phase 1 本地备份/隔离恢复代码已集成 main 并远端发布；独立副本未交付，WU039 整体与 Gate5 尚未完成。
- [受限浏览器测试版](https://110.42.240.113)已运行，后端 `f52c8b7`、前端 `520dd56`；候选尚未集成 main。页面风格与 17 个折叠分组已更新，信息和策略字段保留。
- 本轮前端 **311 项 Vitest + 59 项 Playwright** 全部通过，类型检查/lint/build 通过；后端全 **3473 项现有用例已核对覆盖：3470 通过、3 项 Windows 专属跳过并已另行补测通过**。采用分段、精确等价继承和定向重验，单进程全量 PASS 未建立。正式 Gate1–9 尚未由本轮申报通过，生产未授权。
- 测试环境使用合成数据，限制来源 IP，scheduler 和真实采集未启用；自动到期为 **2026-11-04 09:10:56（北京时间）**。
- 最新 WU039–044 状态和剩余工作见 [开发状态](docs/DEVELOPMENT_STATUS.md)，完整结果与覆盖边界见 [本轮整体测试报告](docs/work-units/OVERALL-TESTS-STATUS-20261028.md)。
- 治理方式为 [MANUAL_GIT_GOVERNANCE](docs/PROJECT_GOVERNANCE.md)；`.gpt-codex/**` 仅保留为归档审计证据。冻结文件清单见 [Product](docs/BASELINE_MANIFEST.md)、[Architecture](docs/architecture/ARCHITECTURE_MANIFEST.md)、[Implementation](docs/implementation/IMPLEMENTATION_MANIFEST.md)。

## 投资研究知识库

长期投资思想、AI 产业周期、资本周期与风险监测框架：

- [独立投资研究知识库与治理边界](./docs/INVESTMENT_RESEARCH.md)

研究已迁移至独立私有仓库 `xqc2098948451-byte/Investment-Research-Knowledge-Base`，角色为 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不属于 `PRODUCT_BASELINE_V1`，不是产品需求权威或应用 runtime dependency。研究可独立演进；转为产品规则须经明确 Owner decision 和适用 BCR / ACR / IPCR。

2026-10-14的历史来源评估见[当时执行返回包](docs/work-units/SOURCE-USER-ALIGNMENT-RETURN-20261014.md)；其中NOT_PASS仅代表当时结论，当前实施与准入状态以[开发状态](docs/DEVELOPMENT_STATUS.md)最新段为准。
