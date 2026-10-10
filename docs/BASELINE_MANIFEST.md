# 基线清单

项目：Personal-Asset-Management

Baseline: `PRODUCT_BASELINE_V1`

Status: `FROZEN`

Frontend Baseline: `FRONTEND_BASELINE_V1`

Governance Mode: `MANUAL_GIT_GOVERNANCE`

本清单使用已存在的 Work Commit 固定五个冻结文件的 Git blob。Publication Commit 只发布此清单、DEVELOPMENT_STATUS 和必要的 README 状态文字，不再修改冻结正文。blob SHA 是 Git blob object ID，不是文件 SHA-256。

Work Commit: `086fcc3a67935604e93594217f654c85a28e72b7`

Work Commit Parent / Pre-work HEAD: `4ff0c748e561477b3d8aacdb15b1ad6e64c413d5`

| Path | Blob SHA | Authority | Status | Source Commit | Work Commit |
| --- | --- | --- | --- | --- | --- |
| [docs/PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) | `3a1db2faf6d051a4750e7c023a666d4880b2c8bc` | MANUAL_GIT_GOVERNANCE、当前权威及 Baseline Change Process | FROZEN | `086fcc3a67935604e93594217f654c85a28e72b7` | `086fcc3a67935604e93594217f654c85a28e72b7` |
| [docs/BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) | `f708a5aa66e5b06850debb9d7f41c35eba790bfb` | 原始 GPT-reviewed 业务需求；正文未改动 | FROZEN | `ed8aa9dfe69a522c8bac8a5c1ae0bd3477482c74` | `086fcc3a67935604e93594217f654c85a28e72b7` |
| [docs/PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) | `eaea846774f661157dea19a69164b65b259cad21` | 产品硬边界与 SERVER DEPLOYMENT HARD GATE | FROZEN | `086fcc3a67935604e93594217f654c85a28e72b7` | `086fcc3a67935604e93594217f654c85a28e72b7` |
| [docs/FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) | `f70af7ddcf1f5f923dffb2fb96f8456417e56ecd` | FRONTEND_BASELINE_V1 页面、字段及交互规则 | FROZEN | `086fcc3a67935604e93594217f654c85a28e72b7` | `086fcc3a67935604e93594217f654c85a28e72b7` |
| [docs/REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `2645c496bd4d3f64b544077a928b1d5f2bd641ec` | 73 条稳定需求 ID、权威来源与冻结状态 | FROZEN | `086fcc3a67935604e93594217f654c85a28e72b7` | `086fcc3a67935604e93594217f654c85a28e72b7` |

`BUSINESS_BASELINE.md` 的业务权威源为原始 GPT-reviewed commit `ed8aa9dfe69a522c8bac8a5c1ae0bd3477482c74`；其 blob 与本次 Work Commit 完全相同。正文中的旧阶段说明是历史过程记录，当前冻结状态由本清单及 DEVELOPMENT_STATUS 表示，不改变原业务含义。

## 范围与不可变性

- 普通 architecture / implementation commit 不得修改上述冻结正文。变更只能走 [Baseline Change Process](PROJECT_GOVERNANCE.md#gov-03-baseline-change-process)，独立 docs-only，用户明确批准、GPT 独立复核并提升版本。
- `docs/investment-framework/**` 不属于 `PRODUCT_BASELINE_V1`；它是独立的 `EVOLVING_RESEARCH_KNOWLEDGE_BASE`，不是 `PRODUCT_REQUIREMENTS_AUTHORITY`。
- `.gpt-codex/**` 保留为 `ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`，不属于本版本冻结文件，不修改、不同步，不声称 Framework 已完成同步或授权。
- 本 manifest 是发布索引，不列入其自身冻结 blob 清单，也不引用自身 SHA；DEVELOPMENT_STATUS 和 README 是阶段状态说明，不替代冻结正文。
- 本次独立核验待 GPT 完成；不开始 Architecture Design、技术选择、任何实现或部署。服务器部署仍为 `NOT AUTHORIZED`，未来必须完成全部本地真实环境验收及明确授权。

Next action: Return PRODUCT_BASELINE_V1 to GPT for independent verification.
