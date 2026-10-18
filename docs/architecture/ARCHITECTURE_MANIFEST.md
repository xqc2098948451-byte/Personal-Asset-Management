# ARCHITECTURE_BASELINE_V16 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V16` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`

Publication branch: `source02-eid-unified-source-20261018`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。

Aligned local baselines: `PRODUCT_BASELINE_V5` / `ARCHITECTURE_BASELINE_V16` / `IMPLEMENTATION_PLAN_V13`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-18 `SOURCE02 CSRC EID UNIFIED FORMAL SOURCE CONSOLIDATION`；原指令字节 SHA256 `4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a`。Change record: `ACR-015`。只改变既有 WU014 / SOURCE02 的来源角色。

Exact reviewed Work: `5496857183af852718b53a43e79e2adb8be2d918`；ordinary parent `5f208c4e0b0378fa6bf72f52b783c8dab241803b`。Candidate inventory SHA256 `3c8164d3933afe1fe6f0f453a3b057f14a8dd59b6d90a7d796d51945a85339e4`。69份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。

以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。

| Review scope | Durable receipt | SHA256 | Result |
| --- | --- | --- | --- |
| Product | [SOURCE02-EID-GOVERNANCE-20261018-product-review.json](../work-units/SOURCE02-EID-GOVERNANCE-20261018-product-review.json) | `0e70771add540ee959e2bef5cda0be3a01acea55538f2d2f35023b70f3aaa12d` | PASS / 0 material findings |
| Architecture/security/maintainability | [SOURCE02-EID-GOVERNANCE-20261018-architecture-review.json](../work-units/SOURCE02-EID-GOVERNANCE-20261018-architecture-review.json) | `419a9ca988c359e5224a0157aefcc00c72a833ad2a918947a558e66aff5294c8` | PASS / 0 material findings |
| Implementation/DAG | [SOURCE02-EID-GOVERNANCE-20261018-implementation-review.json](../work-units/SOURCE02-EID-GOVERNANCE-20261018-implementation-review.json) | `721bf32d2f30d8903b5fa0b62ebee1d0742cd3cee163b074d9beb81b72c7a0a5` | PASS / 0 material findings |

Prior published manifest / immutable origin chain: `5f208c4e0b0378fa6bf72f52b783c8dab241803b:docs/architecture/ARCHITECTURE_MANIFEST.md`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/architecture/README.md](README.md) | `e479ca65ab34e3e0ee4f593f74e8a591ab1a74d4` | CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `055b904d1d9549a6f1a1bce4c91e41de52e70114` | CHANGED |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `a4a03bbec2ed39a20ee95738d170dc0768696136` | INHERITED |
| [docs/architecture/09-security.md](09-security.md) | `fa7bf2aa742f490858041df333046c65725486be` | INHERITED |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `d5a3c6d19af370df7f1557e7d65e3a243afc1a7a` | INHERITED |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `d6cd3370be6c0c62424b44402e41ca0070efc845` | INHERITED |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | INHERITED |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `dd36228ac1a1c05e78740b43722943e015a8f953` | INHERITED |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8c5a1b3a9b598d73acd2d7a5e797088c3fec05d4` | INHERITED |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| [docs/architecture/changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED |
| [docs/architecture/changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED |
| [docs/architecture/changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED |
| [docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md](changes/ACR-008-official-snapshot-availability-evidence.md) | `24bd94922f53112c1d1c6f603b225396f6343715` | INHERITED |
| [docs/architecture/changes/ACR-009-source05-one-time-private-quarantine.md](changes/ACR-009-source05-one-time-private-quarantine.md) | `570c3359d9f4a134309fa987b9de6fec4c383e1e` | INHERITED |
| [docs/architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md](changes/ACR-010-source05-exact-issueracct-role-risk.md) | `4bfee9609eccb02b1c37241813c486993014cc90` | INHERITED |
| [docs/architecture/changes/ACR-011-source05-layered-transport-source-budget.md](changes/ACR-011-source05-layered-transport-source-budget.md) | `6840df6a353cd3c2643dcd45b1126e26b6cf29ad` | INHERITED |
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED |
| [docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md](changes/ACR-013-current-use-adapters-machine-maintenance.md) | `7de1bb242878b70c62f336ede74a036270743000` | INHERITED |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `4b9c8962ec32e4b2405679f75e71d51b845658bd` | CHANGED |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `fdc3c169b1afa4e2822ed39d00cfe928d843e829` | CHANGED |
| [docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md](changes/ACR-014-linux-unified-source-infrastructure.md) | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED |
| [docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md](changes/ACR-015-source02-eid-unified-formal-source.md) | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | NEW |

本 scope 40正文（4 changed / 1 new / 35 inherited）；总69正文＝Product9 + Architecture40 + Plan20（9 changed / 3 new / 57 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`，`MANAGER_PRODUCTION_DEPENDENCY=NO`。EID 中基金管理人依法披露且 exact scope / 字段语义 / 时点可验证的字段可作为正式来源；披露主体与平台分开。manager 网站历史证据保留为 historical/corroboration/manual reference，不填 EID-only coverage。方向不是 EID 能力或许可声明。

`SOURCE02_STATUS=NOT_PASS`；EID-only 711格 / 79份额完整性、当前用途适用条件与 fresh source accuracy review 尚无本清单授予的结论。缺格须明确，不从旧 manager / parent / 业务已知值补齐。治理 PASS 不等于 SOURCE02 / transport / BodyStore / runtime admission。NAV 仍属 WU013 独立 scope。

最终业务freeze保持23 parents / 79 exact shares / 29可购 / 48暂排 / 2不合 / 0未决。WU014 runtime=NO；WU016 started=NO；WU020 started=NO；scheduler/cleanup DISABLED。其他WU、策略、UI、风险、Linux运输/安全/HTTP production授权边界、既有其他来源准入与部署Gate不变。runtime树未改，本治理不运行backend full、不把旧1946称fresh；本轮停于EID source coverage/review结论。
