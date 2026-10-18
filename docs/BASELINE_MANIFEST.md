# PRODUCT_BASELINE_V5 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `PRODUCT_BASELINE_V5` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`

Publication branch: `source02-eid-unified-source-20261018`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。

Aligned local baselines: `PRODUCT_BASELINE_V5` / `ARCHITECTURE_BASELINE_V16` / `IMPLEMENTATION_PLAN_V13`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-18 `SOURCE02 CSRC EID UNIFIED FORMAL SOURCE CONSOLIDATION`；原指令字节 SHA256 `4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a`。Change record: `BCR-004`。只改变既有 WU014 / SOURCE02 的来源角色。

Exact reviewed Work: `5496857183af852718b53a43e79e2adb8be2d918`；ordinary parent `5f208c4e0b0378fa6bf72f52b783c8dab241803b`。Candidate inventory SHA256 `3c8164d3933afe1fe6f0f453a3b057f14a8dd59b6d90a7d796d51945a85339e4`。69份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。

以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。

| Review scope | Durable receipt | SHA256 | Result |
| --- | --- | --- | --- |
| Product | [SOURCE02-EID-GOVERNANCE-20261018-product-review.json](work-units/SOURCE02-EID-GOVERNANCE-20261018-product-review.json) | `0e70771add540ee959e2bef5cda0be3a01acea55538f2d2f35023b70f3aaa12d` | PASS / 0 material findings |
| Architecture/security/maintainability | [SOURCE02-EID-GOVERNANCE-20261018-architecture-review.json](work-units/SOURCE02-EID-GOVERNANCE-20261018-architecture-review.json) | `419a9ca988c359e5224a0157aefcc00c72a833ad2a918947a558e66aff5294c8` | PASS / 0 material findings |
| Implementation/DAG | [SOURCE02-EID-GOVERNANCE-20261018-implementation-review.json](work-units/SOURCE02-EID-GOVERNANCE-20261018-implementation-review.json) | `721bf32d2f30d8903b5fa0b62ebee1d0742cd3cee163b074d9beb81b72c7a0a5` | PASS / 0 material findings |

Prior published manifest / immutable origin chain: `5f208c4e0b0378fa6bf72f52b783c8dab241803b:docs/BASELINE_MANIFEST.md`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/PROJECT_GOVERNANCE.md](PROJECT_GOVERNANCE.md) | `272f4c2e7b8580e0ccf86be2ac4468a174a3cb77` | INHERITED |
| [docs/BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) | `392a6e50f51811c13a73599d4ae595cf21ac4649` | CHANGED |
| [docs/PRODUCT_BOUNDARIES.md](PRODUCT_BOUNDARIES.md) | `c65f86852351d52d8499aa7293891709e53aa47c` | INHERITED |
| [docs/FRONTEND_BASELINE.md](FRONTEND_BASELINE.md) | `e6b4ea661c6f45e20ad2402f18c773d8cd1fc67d` | INHERITED |
| [docs/REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | `af373e4b7778a07d43baa7c615184c4ba387d52d` | CHANGED |
| [docs/changes/BCR-001-direct-sales-fund-universe.md](changes/BCR-001-direct-sales-fund-universe.md) | `0cc36d89467821bee24487f62f678600c1ff0864` | INHERITED |
| [docs/changes/BCR-002-official-snapshot-availability-evidence.md](changes/BCR-002-official-snapshot-availability-evidence.md) | `5c623f9ca6d3431469a824647618af1e70edf93e` | INHERITED |
| [docs/changes/BCR-003-current-use-refresh-maintenance.md](changes/BCR-003-current-use-refresh-maintenance.md) | `d2be87ee05a008b29a9de023a02bcc533fd4adf6` | INHERITED |
| [docs/changes/BCR-004-source02-eid-unified-formal-source.md](changes/BCR-004-source02-eid-unified-formal-source.md) | `a2d346a1408549728d6638a5393832a2cc7541f1` | NEW |

本 scope 9正文（2 changed / 1 new / 6 inherited）；总69正文＝Product9 + Architecture40 + Plan20（9 changed / 3 new / 57 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`，`MANAGER_PRODUCTION_DEPENDENCY=NO`。EID 中基金管理人依法披露且 exact scope / 字段语义 / 时点可验证的字段可作为正式来源；披露主体与平台分开。manager 网站历史证据保留为 historical/corroboration/manual reference，不填 EID-only coverage。方向不是 EID 能力或许可声明。

`SOURCE02_STATUS=NOT_PASS`；EID-only 711格 / 79份额完整性、当前用途适用条件与 fresh source accuracy review 尚无本清单授予的结论。缺格须明确，不从旧 manager / parent / 业务已知值补齐。治理 PASS 不等于 SOURCE02 / transport / BodyStore / runtime admission。NAV 仍属 WU013 独立 scope。

最终业务freeze保持23 parents / 79 exact shares / 29可购 / 48暂排 / 2不合 / 0未决。WU014 runtime=NO；WU016 started=NO；WU020 started=NO；scheduler/cleanup DISABLED。其他WU、策略、UI、风险、Linux运输/安全/HTTP production授权边界、既有其他来源准入与部署Gate不变。runtime树未改，本治理不运行backend full、不把旧1946称fresh；本轮停于EID source coverage/review结论。
