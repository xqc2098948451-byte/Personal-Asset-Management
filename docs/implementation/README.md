# IMPLEMENTATION_PLAN_V1 — Implementation Plan

Plan: `IMPLEMENTATION_PLAN_V1`

Status: `READY_FOR_REVIEW`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V1`

本文件仅为实施规划；所有未来WU均为PLANNED / NOT AUTHORIZED / NOT STARTED。本轮不创建或执行应用、schema、migration、collector、测试、依赖锁、运行环境、服务或部署。

**Goal:** 把冻结的个人资产状态、风险、配置偏离、再平衡与历史系统拆成44个可单独测试、提交和review的WU。

**Architecture:** 保留Python模块化单体、同源Vue SPA、SQLite、独立scheduler和公开source adapter。计算显式输入、三类事实分离、不可变版本/历史以及九级部署Gate全部沿用冻结架构。

**Tech Stack:** Python3.13、Django5.2 LTS、受维护且兼容的DRF3.x、Waitress3、SQLite DELETE、Vue3/TypeScript/Vite/Element Plus2/ECharts6、APScheduler3.11、HTTPX、QuantLib受控adapter、pytest/Vitest/Playwright、Caddy2、age。精确版本/hash在未来WU-001兼容/安全核查后锁定，不将DRF3.18.x评审参考当永久唯一版本。

**Spec:** 下列30份已读取的冻结权威；原文、manifest和Git blob未修改。GPT决策由本轮用户提供：ARCHITECTURE_BASELINE_V1 — FREEZE PUBLICATION VERIFIED。

**Execution constraint:** 规划review通过也不直接执行；每次仅在具体WU得到明确执行授权后进入测试→最小实现→验证→独立commit→GPT review。执行者必须读取该WU和冻结Spec；本轮提交push后停止。

Repository: `xqc2098948451-byte/Personal-Asset-Management`，Repository ID: `1403500640`，Governance: `MANUAL_GIT_GOVERNANCE`。

Pre-work HEAD: `0b5eb32cfec2cdcbef0d4dc2fbaac8d0a2f53ca7`

Framework integration: `SUSPENDED_DUE_TO_BOOTSTRAP_DEADLOCK`；.gpt-codex仅历史evidence，不作执行门禁、不修改、不同步、不制造授权对象。

## 文档索引

| 文档 | 用途 |
| --- | --- |
| [WORK_UNITS](WORK_UNITS.md) | 44个WU的完整scope、接口、测试、验收、回退、证据和决策点 |
| [DEPENDENCY_GRAPH](DEPENDENCY_GRAPH.md) | 精确前置表、完整DAG、可并行条件和原22阶段映射 |
| [REQUIREMENT_MAPPING](REQUIREMENT_MAPPING.md) | 73/73计划映射、唯一primary和supporting WUs |
| [TEST_GATES](TEST_GATES.md) | 每WU测试门槛与完整RC九级Gate的区别 |
| [GIT_WORKFLOW](GIT_WORKFLOW.md) | 每WU独立branch/worktree、测试、GPT review、merge |
| [LOCAL_ACCEPTANCE_PLAN](LOCAL_ACCEPTANCE_PLAN.md) | 早期兼容、逐source checkpoint、本地Gate2–7真实顺序 |
| [USER_DECISIONS](USER_DECISIONS.md) | 四个未决点的时机；用户验收和部署授权隔离 |

## Global Constraints

- 本轮只修改docs/implementation/**与docs/DEVELOPMENT_STATUS.md；实现、测试文件、venv/node_modules、lock、Docker和服务均不创建。
- 普通implementation WU不得改五份产品冻结文件、产品manifest、23份架构冻结文件或架构manifest；冻结记录里的旧阶段文字按历史保留，新权限来自当前用户指令。
- 产品业务规则变化STOP并独立Baseline Change Request；架构变化STOP并独立Architecture Change Request/review，不能夹在实现提交中。
- SYS-001..SYS-009、OPS-007、OPS-DEPLOY-001是全局约束，所有WU均受约束；mapping中的primary/supporting表示落实与验证责任，不豁免其他WU。
- 禁交易/自动调仓、金融账户登录/API/凭证、账户文件导入、主动通知、完整交易流水、XIRR和组合精确年化；账户事实必须用户人工确认。
- 所有投资目标/容忍/freshness/再平衡/goal参数可配置且版本化；冻结参考值仅可修改seed，缺必要容忍或假设不能补造业务默认。
- 风险聚合按可靠RED→适用关键未知NOT_EVALUATED→YELLOW→GREEN；Data Status、Goal Path及INFO独立；null不能转0。
- Pending仍为现金且只计一次；Emergency默认排除战略分母；在途归属冲突不可推定；历史绑定原策略/算法/输入，修正只能追加。
- Windows原生本地运行从WU-001开始验证；Node只构建，完整运行脱离Codex Desktop；不引入Docker、Redis、WAL或新主要技术线。
- 公开源逐项验证许可/匿名访问/date/unit/coverage；fixture PASS不是live source PASS。所有source checkpoints和部署Gate当前NOT RUN，server deployment NOT AUTHORIZED。

## Review Focus

| 失败条件 / 应有行为 | 测试所属WU |
| --- | --- |
| Pending、在途重复或缺FX：不能虚拟分配、双计或假定汇率1；相关总额/比例NE | WU-008、015、021、024、031、035 |
| 部分风险覆盖：可靠RED优先且未知继续披露，无RED时关键未知阻止YELLOW/GREEN | WU-009、025、028、031、036、041 |
| 债券buy/sell、面额、净全价、现金流缺项：逐指标降级，不用子集冒充完整组合 | WU-010、011、017、018、033 |
| 晚到确认/新策略/新算法：cutoff与原策略不可回写，更正链保留原件 | WU-022、023、026、037、039 |
| 官方来源可访问但不完整或过旧：HTTP成功不代表date/全市场/T1可靠，不能跳Gate3 | WU-012至020、032、038、042 |

## 冻结输入读取清单

| Frozen input | 使用方式 |
| --- | --- |
| [docs/PROJECT_GOVERNANCE.md](../PROJECT_GOVERNANCE.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/BASELINE_MANIFEST.md](../BASELINE_MANIFEST.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/BUSINESS_BASELINE.md](../BUSINESS_BASELINE.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/PRODUCT_BOUNDARIES.md](../PRODUCT_BOUNDARIES.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/FRONTEND_BASELINE.md](../FRONTEND_BASELINE.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/REQUIREMENTS_TRACEABILITY.md](../REQUIREMENTS_TRACEABILITY.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/01-system-architecture.md](../architecture/01-system-architecture.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/02-domain-model.md](../architecture/02-domain-model.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/03-database-design.md](../architecture/03-database-design.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/04-api-design.md](../architecture/04-api-design.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/05-market-data-architecture.md](../architecture/05-market-data-architecture.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/06-risk-calculation-engine.md](../architecture/06-risk-calculation-engine.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/07-frontend-architecture.md](../architecture/07-frontend-architecture.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/08-background-jobs.md](../architecture/08-background-jobs.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/09-security.md](../architecture/09-security.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/10-testing-strategy.md](../architecture/10-testing-strategy.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/11-backup-recovery.md](../architecture/11-backup-recovery.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/12-deployment-design.md](../architecture/12-deployment-design.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/13-requirements-mapping.md](../architecture/13-requirements-mapping.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-001-backend.md](../architecture/adr/ADR-001-backend.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-002-frontend.md](../architecture/adr/ADR-002-frontend.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-003-database.md](../architecture/adr/ADR-003-database.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-004-scheduler.md](../architecture/adr/ADR-004-scheduler.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-005-charting.md](../architecture/adr/ADR-005-charting.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-006-native-runtime.md](../architecture/adr/ADR-006-native-runtime.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-007-authentication.md](../architecture/adr/ADR-007-authentication.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-008-calculation.md](../architecture/adr/ADR-008-calculation.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-009-public-data.md](../architecture/adr/ADR-009-public-data.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/ARCHITECTURE_MANIFEST.md](../architecture/ARCHITECTURE_MANIFEST.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/README.md](../architecture/README.md) | 只读；以冻结manifest/当前HEAD核对 |

五份产品blob与产品manifest5/5一致；架构manifest23/23 blob一致。公开源可得性、用户具体基金、平台binary、TLS trust、介质/密钥和真实RPO/RTO仍是未来验证/决策，规划不声称已通过。

Next action: Return IMPLEMENTATION_PLAN_V1 to GPT for independent review.
