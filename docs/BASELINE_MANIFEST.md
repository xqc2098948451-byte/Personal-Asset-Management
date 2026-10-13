# 产品基线清单

项目：Personal-Asset-Management

Baseline: `PRODUCT_BASELINE_V2` / `FROZEN / PUBLISHED`

Frontend Baseline: `FRONTEND_BASELINE_V2` / `FROZEN / PUBLISHED`

Governance Mode: `MANUAL_GIT_GOVERNANCE`

用户于 2026-10-13 明确批准将 EQ-003 的两个基金池缩为基金管理人官方直销当前可申购的中国大陆场外份额。独立 BCR-001 docs-only Work Commit：`fcd3dfa5f894a9dc3417b4878c045c339a18d3c8`，parent `4aa1525c4ee265620837d1c07d6f95ca2368f0d1`。全新独立 Codex Reviewer 对该精确 SHA 审查 **PASS / 0 findings**。Review receipt：`D:/Asset Manage/continuation-evidence/independent-bcr001-fcd3dfa-review-20261013.json`，SHA-256 `b64b668e5e2b0c920876171a35b858fc05b35422c06ac170713655e4af6a5131`。Publication Commit 只更新本清单、DEVELOPMENT_STATUS 与根 README 状态，不修改以下冻结正文。

| Path | Git blob SHA | Authority | Source / Work Commit |
| --- | --- | --- | --- |
| [docs/PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) | `4a701d11cf48eea4663c5d237a47932eb46a276c` | 当前权威及 Baseline Change Process | `fcd3dfa5f894a9dc3417b4878c045c339a18d3c8` |
| [docs/BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) | `aab6368970c12f94a92744e7a5853ed7c88f165c` | 业务规则，§3.2 按 BCR-001 改变 | `fcd3dfa5f894a9dc3417b4878c045c339a18d3c8` |
| [docs/PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) | `a2c972f2ab073e6c0746dd449b5926d9cc10f57e` | V1 硬边界原义继承，版本说明对齐 | `fcd3dfa5f894a9dc3417b4878c045c339a18d3c8` |
| [docs/FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) | `fda26db0f9e594dd373a14c840efdce7ce608428` | FE-03 直销池与执行状态 | `fcd3dfa5f894a9dc3417b4878c045c339a18d3c8` |
| [docs/REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `0dcc7549db1f34b1503c2abb0232209bbf3b0435` | 73 稳定 ID；仅 EQ-003 规则改变 | `fcd3dfa5f894a9dc3417b4878c045c339a18d3c8` |
| [docs/changes/BCR-001-direct-sales-fund-universe.md](changes/BCR-001-direct-sales-fund-universe.md) | `0cc36d89467821bee24487f62f678600c1ff0864` | 用户批准的 V1→V2 变更记录 | `fcd3dfa5f894a9dc3417b4878c045c339a18d3c8` |

V1 的五文件冻结清单保留于 parent `4aa1525c4ee265620837d1c07d6f95ca2368f0d1:docs/BASELINE_MANIFEST.md`，原始业务审查 commit `ed8aa9dfe69a522c8bac8a5c1ae0bd3477482c74` 及 V1 Work Commit `086fcc3a67935604e93594217f654c85a28e72b7` 均不改写。V2 继承其余产品能力、73 个需求 ID、持仓/定投/QDII/策略/安全边界。`docs/investment-framework/**` 仍为独立研究，`.gpt-codex/**` 仍为归档证据。普通实施不得改动冻结正文；后续架构和实施计划分别经 ACR/IPCR 对齐。此 BCR 不批准 SOURCE-02、任何 release/deployment Gate、生产清理或交易能力。

本 manifest 是 publication metadata，不列入自身正文集合，也不引用尚不存在的 Publication Commit SHA。
