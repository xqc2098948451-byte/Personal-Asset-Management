# 冻结需求与架构映射

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

<a id="map-01"></a>
## MAP-01 覆盖与权威

Requirement IDs: SYS-001、SYS-002、SYS-003、SYS-004、SYS-005、SYS-006、SYS-007、SYS-008、SYS-009、SYS-010、UI-001、UI-002、UI-003、UI-004、UI-005、UI-006、UI-007、PORT-001、PORT-002、PORT-003、PORT-004、PORT-005、PORT-006、EQ-001、EQ-002、EQ-003、EQ-004、EQ-005、EQ-006、EQ-007、EQ-008、EQ-009、BOND-001、BOND-002、BOND-003、BOND-004、BOND-005、BOND-006、BOND-007、BOND-008、GOLD-001、GOLD-002、GOLD-003、GOLD-004、CASH-001、CASH-002、CASH-003、CASH-004、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006、RISK-007、RISK-008、GOAL-001、GOAL-002、GOAL-003、GOAL-004、HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、OPS-001、OPS-002、OPS-003、OPS-004、OPS-005、OPS-006、OPS-007、OPS-DEPLOY-001。

本表引用[冻结73条需求](../REQUIREMENTS_TRACEABILITY.md)，不修改该冻结表里的Architecture Mapping或Implementation Mapping。73行主映射保持，ACR-001新增下方横向影响映射；主表Implementation Mapping仍为TBD，仅为架构阶段记录，不能据此推断已集成WU的实际状态。

覆盖73/73，unmapped requirements=NONE。映射不是测试PASS或实现完成声明，每行所指section必须有实际设计内容；整体约束还适用于所有模块。

| Requirement ID | Architecture component | Architecture document / section | Implementation Mapping |
| --- | --- | --- | --- |
| SYS-001 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-002 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-003 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-004 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-005 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-006 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-007 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-008 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-009 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| SYS-010 | Manual confirmation / Account audit | [02-domain-model.md / dm-04](02-domain-model.md#dm-04) | TBD |
| UI-001 | Web Shell / Fixed router | [07-frontend-architecture.md / fe-01](07-frontend-architecture.md#fe-01) | TBD |
| UI-002 | Overview / Typed status / Charts | [07-frontend-architecture.md / fe-02](07-frontend-architecture.md#fe-02) | TBD |
| UI-003 | Web Shell / Fixed router | [07-frontend-architecture.md / fe-01](07-frontend-architecture.md#fe-01) | TBD |
| UI-004 | Overview / Typed status / Charts | [07-frontend-architecture.md / fe-02](07-frontend-architecture.md#fe-02) | TBD |
| UI-005 | Strategy preview / Immutable versioning | [02-domain-model.md / dm-05](02-domain-model.md#dm-05) | TBD |
| UI-006 | Strategy preview / Immutable versioning | [02-domain-model.md / dm-05](02-domain-model.md#dm-05) | TBD |
| UI-007 | Governance / System boundaries | [01-system-architecture.md / as-01](01-system-architecture.md#as-01) | TBD |
| PORT-001 | Allocation denominator / Cash provenance | [02-domain-model.md / dm-03](02-domain-model.md#dm-03) | TBD |
| PORT-002 | Strategy-backed range / tolerance risk rules | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| PORT-003 | Strategy-backed range / tolerance risk rules | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| PORT-004 | Strategy-backed range / tolerance risk rules | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| PORT-005 | Rebalance assessment / Execution constraints | [06-risk-calculation-engine.md / rc-05](06-risk-calculation-engine.md#rc-05) | TBD |
| PORT-006 | Rebalance assessment / Execution constraints | [06-risk-calculation-engine.md / rc-05](06-risk-calculation-engine.md#rc-05) | TBD |
| EQ-001 | Asset pages / Frozen-field DTOs | [07-frontend-architecture.md / fe-03](07-frontend-architecture.md#fe-03) | TBD |
| EQ-002 | Asset buckets / Current DCA plans | [02-domain-model.md / dm-02](02-domain-model.md#dm-02) | TBD |
| EQ-003 | Official public-source adapters / Coverage | [05-market-data-architecture.md / md-02](05-market-data-architecture.md#md-02) | TBD |
| EQ-004 | Official public-source adapters / Coverage | [05-market-data-architecture.md / md-02](05-market-data-architecture.md#md-02) | TBD |
| EQ-005 | Asset pages / Frozen-field DTOs | [07-frontend-architecture.md / fe-03](07-frontend-architecture.md#fe-03) | TBD |
| EQ-006 | Monthly manual confirmation / Carry-forward | [02-domain-model.md / dm-04](02-domain-model.md#dm-04) | TBD |
| EQ-007 | Reliable valuation / Performance boundary | [06-risk-calculation-engine.md / rc-01](06-risk-calculation-engine.md#rc-01) | TBD |
| EQ-008 | Asset buckets / Current DCA plans | [02-domain-model.md / dm-02](02-domain-model.md#dm-02) | TBD |
| EQ-009 | Rebalance assessment / Execution constraints | [06-risk-calculation-engine.md / rc-05](06-risk-calculation-engine.md#rc-05) | TBD |
| BOND-001 | Asset pages / Frozen-field DTOs | [07-frontend-architecture.md / fe-03](07-frontend-architecture.md#fe-03) | TBD |
| BOND-002 | Bond instrument conventions / Quote-side model | [06-risk-calculation-engine.md / rc-03](06-risk-calculation-engine.md#rc-03) | TBD |
| BOND-003 | Official public-source adapters / Coverage | [05-market-data-architecture.md / md-02](05-market-data-architecture.md#md-02) | TBD |
| BOND-004 | Bond portfolio calculator / Graceful degradation | [06-risk-calculation-engine.md / rc-04](06-risk-calculation-engine.md#rc-04) | TBD |
| BOND-005 | Bond instrument conventions / Quote-side model | [06-risk-calculation-engine.md / rc-03](06-risk-calculation-engine.md#rc-03) | TBD |
| BOND-006 | Bond instrument conventions / Quote-side model | [06-risk-calculation-engine.md / rc-03](06-risk-calculation-engine.md#rc-03) | TBD |
| BOND-007 | Bond portfolio calculator / Graceful degradation | [06-risk-calculation-engine.md / rc-04](06-risk-calculation-engine.md#rc-04) | TBD |
| BOND-008 | Bond portfolio calculator / Graceful degradation | [06-risk-calculation-engine.md / rc-04](06-risk-calculation-engine.md#rc-04) | TBD |
| GOLD-001 | Asset buckets / Current DCA plans | [02-domain-model.md / dm-02](02-domain-model.md#dm-02) | TBD |
| GOLD-002 | Asset pages / Frozen-field DTOs | [07-frontend-architecture.md / fe-03](07-frontend-architecture.md#fe-03) | TBD |
| GOLD-003 | Monthly manual confirmation / Carry-forward | [02-domain-model.md / dm-04](02-domain-model.md#dm-04) | TBD |
| GOLD-004 | Official public-source adapters / Coverage | [05-market-data-architecture.md / md-02](05-market-data-architecture.md#md-02) | TBD |
| CASH-001 | Monthly manual confirmation / Carry-forward | [02-domain-model.md / dm-04](02-domain-model.md#dm-04) | TBD |
| CASH-002 | Allocation denominator / Cash provenance | [02-domain-model.md / dm-03](02-domain-model.md#dm-03) | TBD |
| CASH-003 | Asset pages / Frozen-field DTOs | [07-frontend-architecture.md / fe-03](07-frontend-architecture.md#fe-03) | TBD |
| CASH-004 | Allocation denominator / Cash provenance | [02-domain-model.md / dm-03](02-domain-model.md#dm-03) | TBD |
| RISK-001 | Risk Engine / Separate Data Status | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| RISK-002 | Risk Engine / Separate Data Status | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| RISK-003 | Risk Engine / Separate Data Status | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| RISK-004 | Risk Engine / Separate Data Status | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| RISK-005 | Risk Engine / Separate Data Status | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| RISK-006 | Risk Engine / Separate Data Status | [06-risk-calculation-engine.md / rc-02](06-risk-calculation-engine.md#rc-02) | TBD |
| RISK-007 | Risk lifecycle / Resolved history / No push | [06-risk-calculation-engine.md / rc-07](06-risk-calculation-engine.md#rc-07) | TBD |
| RISK-008 | Risk lifecycle / Resolved history / No push | [06-risk-calculation-engine.md / rc-07](06-risk-calculation-engine.md#rc-07) | TBD |
| GOAL-001 | Versioned GoalDefinition | [02-domain-model.md / dm-05](02-domain-model.md#dm-05) | TBD |
| GOAL-002 | Goal scenario calculator / Independent path status | [06-risk-calculation-engine.md / rc-06](06-risk-calculation-engine.md#rc-06) | TBD |
| GOAL-003 | Goal scenario calculator / Independent path status | [06-risk-calculation-engine.md / rc-06](06-risk-calculation-engine.md#rc-06) | TBD |
| GOAL-004 | Goal scenario calculator / Independent path status | [06-risk-calculation-engine.md / rc-06](06-risk-calculation-engine.md#rc-06) | TBD |
| HIST-001 | Snapshot / Historical report / Amendment engine | [02-domain-model.md / dm-06](02-domain-model.md#dm-06) | TBD |
| HIST-002 | Snapshot / Historical report / Amendment engine | [02-domain-model.md / dm-06](02-domain-model.md#dm-06) | TBD |
| HIST-003 | Snapshot / Historical report / Amendment engine | [02-domain-model.md / dm-06](02-domain-model.md#dm-06) | TBD |
| HIST-004 | Snapshot / Historical report / Amendment engine | [02-domain-model.md / dm-06](02-domain-model.md#dm-06) | TBD |
| HIST-005 | Reliable valuation / Performance boundary | [06-risk-calculation-engine.md / rc-01](06-risk-calculation-engine.md#rc-01) | TBD |
| OPS-001 | Public observation validation / Raw evidence | [05-market-data-architecture.md / md-03](05-market-data-architecture.md#md-03) | TBD |
| OPS-002 | Public observation validation / Raw evidence | [05-market-data-architecture.md / md-03](05-market-data-architecture.md#md-03) | TBD |
| OPS-003 | Monthly manual confirmation / Carry-forward | [02-domain-model.md / dm-04](02-domain-model.md#dm-04) | TBD |
| OPS-004 | Calendar / Disclosure-aware Freshness | [05-market-data-architecture.md / md-04](05-market-data-architecture.md#md-04) | TBD |
| OPS-005 | Calendar / Disclosure-aware Freshness | [05-market-data-architecture.md / md-04](05-market-data-architecture.md#md-04) | TBD |
| OPS-006 | Official public-source adapters / Coverage | [05-market-data-architecture.md / md-02](05-market-data-architecture.md#md-02) | TBD |
| OPS-007 | Isolated Linux test runtime / future production services; Windows development optional | [12-deployment-design.md / deploy-01](12-deployment-design.md#deploy-01) | TBD |
| OPS-DEPLOY-001 | Server deployment authorization gates | [12-deployment-design.md / deploy-04](12-deployment-design.md#deploy-04) | TBD |

<a id="map-02"></a>
## MAP-02 横向约束与验证

SYS-006/007/008/009的禁交易、禁金融凭证/账户API、人工输入和绩效边界是全局约束，不仅约束映射中的单个section。SYS-003/004约束冻结基线和阶段授权；HIST-003约束所有读写历史的组件；RISK-001/003约束所有DTO/chart/card；OPS-DEPLOY-001约束任何未来发布和恢复后重新上线。

验证应解析冻结ID集合与本表集合相等、无重复/未知ID，链接目标section存在且包含该ID，Implementation全TBD；并审阅对应section是否完整满足原需求，不仅计算表格覆盖率。该结构不改写冻结需求。

当前工作副本为ARCHITECTURE_BASELINE_V2冻结正文，ACR-001已ACCEPTED/INCORPORATED；已发布V1仍由原manifest/Git引用定义。下一步返回GPT验证freeze work，不更新实现映射、不生成业务代码或发布manifest。

<a id="map-03"></a>
## MAP-03 ACR-001 retention 横向影响映射

以下29个ID均在原73条内，无新增/删除/改写需求；此表不替换上方73行主映射，不能将主/横向表合计为需求数量。原section仍满足原规则，下列section补充其存储/维护正确性实现契约。

| Affected Requirement IDs | Frozen architecture section | 保持的需求 / 存储影响 |
| --- | --- | --- |
| SYS-003、SYS-004 | [AS-06](01-system-architecture.md#as-06) | 冻结/发布/授权分离，不改Product/Plan/manifest，不实施 |
| SYS-008、SYS-010、UI-006 | [AS-06](01-system-architecture.md#as-06)、[DB-05](03-database-design.md#db-05) | 人工账户事实、审计、不可变策略不受市场GC |
| UI-007、OPS-007 | [DEPLOY-06](12-deployment-design.md#deploy-06)、[JOB-05](08-background-jobs.md#job-05) | 既有System Health运维字段/配置，无新导航/通知；独立可选压缩 |
| EQ-003、EQ-004、EQ-007、EQ-009、BOND-003、BOND-005、BOND-006、GOLD-004 | [MD-06](05-market-data-architecture.md#md-06)、[DB-05](03-database-design.md#db-05) | 原公开源/范围/份额/quote side与估值不变；rolling分类/当前universe/reference保护 |
| RISK-001、RISK-002、RISK-003 | [MD-06](05-market-data-architecture.md#md-06)、[JOB-05](08-background-jobs.md#job-05) | latest STALE及required-history保护；普通cleanup失败只维护告警，双状态不改 |
| RISK-007、HIST-001、HIST-002、HIST-003、HIST-004 | [DM-07](02-domain-model.md#dm-07)、[DB-06](03-database-design.md#db-06)、[DB-05](03-database-design.md#db-05)、[BR-05](11-backup-recovery.md#br-05)、[SEC-05](09-security.md#sec-05) | 冻结历史紧凑digests/root/hash/原策略与amendment；current/run发布/旧run逻辑引用边界，合法PRUNED与意外缺席区分 |
| OPS-001、OPS-002、OPS-004、OPS-005、OPS-006 | [MD-06](05-market-data-architecture.md#md-06)、[SEC-04](09-security.md#sec-04)、[TEST-06](10-testing-strategy.md#test-06) | 来源/date/reliability/freshness；私有证据safe-path/唯一GC，pins/body生命周期、A～T及并发恢复 |
| OPS-DEPLOY-001 | [TEST-06](10-testing-strategy.md#test-06)、[BR-05](11-backup-recovery.md#br-05)、[SEC-05](09-security.md#sec-05) | 独立Gate3保护、完整retained/pinned/PRESENT restore及合法PRUNED预期缺席，真实Gate/授权不被架构冻结代替 |

独立评审修正显式核对affected集合与上一候选相同29个ID，SEC-04/05补齐同一存储/恢复要求，未新增冻结需求；原73行主映射逐行保持。后续WU-026/038/040影响已补入ACR-12，仍不改Implementation Plan。

Implementation Plan影响仅记录于 [ACR-12](changes/ACR-001-market-data-rolling-retention.md#acr-12-后续-implementation-plan-影响表)。docs/implementation/**不修改，涉及WU均不因本表获得执行权限。

<a id="map-04"></a>
## MAP-04 ProductV4增量映射

旧73稳定ID/映射语义保留，当前79需求=73既有+以下6新要求；上方73/73是旧架构阶段范围，不代表新版本漏掉6项。无新增产品前端能力/版本。

| Requirement ID | Architecture component | Architecture document / section | Implementation Mapping |
| --- | --- | --- | --- |
| SYS-011 | Exact-scope project authority and history | [AS-07](01-system-architecture.md#as-07) / PROJECT_GOVERNANCE | PlanV11对应增量映射，不宣称实现完成 |
| OPS-008 | Bounded current source admission | [MD-09](05-market-data-architecture.md#md-09) / [MD-10](05-market-data-architecture.md#md-10) | PlanV11对应增量映射 |
| OPS-009 | Configured normal automatic refresh | [JOB-06](08-background-jobs.md#job-06) / MD09 | PlanV11对应增量映射 |
| OPS-010 | Replaceable adapter / atomic immutable snapshot | [AS-07](01-system-architecture.md#as-07) / MD09 | PlanV11对应增量映射 |
| EQ-010 | Official NAV and report-date separation | [MD-09](05-market-data-architecture.md#md-09) | PlanV11对应增量映射 |
| OPS-DEPLOY-002 | Current machine-maintenance hard gate | [DEPLOY-07](12-deployment-design.md#deploy-07) / [TEST-07](10-testing-strategy.md#test-07) | PlanV11 WU040/041/044合同 |

这6项以及EQ003/OPSDEPLOY001原约束须在后续所属WU和完整RC保留可核对测试/证据；当前只冻结合同，旧primary所属WU已集成不自动证明新要求已实现或完整需求已闭合。
