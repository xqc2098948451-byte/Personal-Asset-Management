# Personal-Asset-Management

这是个人资产状态看板、风险诊断和再平衡检查系统。

- `PRODUCT_BASELINE_V2` 已冻结发布（前端 `FRONTEND_BASELINE_V2`）；EQ-003 的官方直销基金池规则见 [冻结文件与 blob 清单](./docs/BASELINE_MANIFEST.md)及 BCR-001。
- governance = `MANUAL_GIT_GOVERNANCE`，规则见 [PROJECT_GOVERNANCE.md](./docs/PROJECT_GOVERNANCE.md)。
- `.gpt-codex/**` 保留为 bootstrap audit evidence（`ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`）；Framework integration 暂停，不作为当前执行门禁。
- Architecture Design 尚未开始，当前没有授权开始业务代码开发。
- 生产系统未来部署到服务器；Server deployment requires local real-environment acceptance，须完成[全部部署硬门槛](./docs/PRODUCT_BOUNDARIES.md#server-deployment-hard-gate)、用户本人验收及明确部署授权。
- Codex Desktop 未来用于每周远程维护。

## 投资研究知识库

长期投资思想、AI 产业周期、资本周期与风险监测框架：

- [docs/investment-framework/README.md](./docs/investment-framework/README.md)

该目录是独立演进的 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不属于 `PRODUCT_BASELINE_V1`，不是产品需求权威；后续可以持续由 GPT / Codex 追加研究观点与阶段性判断。研究转为产品规则须走 Baseline Change Request。
