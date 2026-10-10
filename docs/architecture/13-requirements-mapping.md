# 冻结需求与架构映射

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `READY_FOR_REVIEW`

<a id="map-01"></a>
## MAP-01 覆盖与权威

Requirement IDs: SYS-001、SYS-002、SYS-003、SYS-004、SYS-005、SYS-006、SYS-007、SYS-008、SYS-009、SYS-010、UI-001、UI-002、UI-003、UI-004、UI-005、UI-006、UI-007、PORT-001、PORT-002、PORT-003、PORT-004、PORT-005、PORT-006、EQ-001、EQ-002、EQ-003、EQ-004、EQ-005、EQ-006、EQ-007、EQ-008、EQ-009、BOND-001、BOND-002、BOND-003、BOND-004、BOND-005、BOND-006、BOND-007、BOND-008、GOLD-001、GOLD-002、GOLD-003、GOLD-004、CASH-001、CASH-002、CASH-003、CASH-004、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006、RISK-007、RISK-008、GOAL-001、GOAL-002、GOAL-003、GOAL-004、HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、OPS-001、OPS-002、OPS-003、OPS-004、OPS-005、OPS-006、OPS-007、OPS-DEPLOY-001。

本表引用[冻结73条需求](../REQUIREMENTS_TRACEABILITY.md)，不修改该冻结表里的Architecture Mapping或Implementation Mapping。架构映射保存在本独立候选目录；所有Implementation Mapping仍为TBD，表示未实施。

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
| OPS-007 | Native local runtime / Linux services | [12-deployment-design.md / deploy-01](12-deployment-design.md#deploy-01) | TBD |
| OPS-DEPLOY-001 | Server deployment authorization gates | [12-deployment-design.md / deploy-04](12-deployment-design.md#deploy-04) | TBD |

<a id="map-02"></a>
## MAP-02 横向约束与验证

SYS-006/007/008/009的禁交易、禁金融凭证/账户API、人工输入和绩效边界是全局约束，不仅约束映射中的单个section。SYS-003/004约束冻结基线和阶段授权；HIST-003约束所有读写历史的组件；RISK-001/003约束所有DTO/chart/card；OPS-DEPLOY-001约束任何未来发布和恢复后重新上线。

验证应解析冻结ID集合与本表集合相等、无重复/未知ID，链接目标section存在且包含该ID，Implementation全TBD；并审阅对应section是否完整满足原需求，不仅计算表格覆盖率。该结构不改写冻结需求。

当前本表与其section为architecture design，下一步GPT独立review，不能直接生成实现映射或业务代码。
