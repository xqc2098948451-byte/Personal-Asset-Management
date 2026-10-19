# ARCHITECTURE_BASELINE_V17 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V17` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`

Publication branch: `wu014-close-source02-owner-default-direct-sales-20261019`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。

Aligned local baselines: `PRODUCT_BASELINE_V6` / `ARCHITECTURE_BASELINE_V17` / `IMPLEMENTATION_PLAN_V14`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-19 `CLOSE WU-014 SOURCE02 WITH OWNER DEFAULT DIRECT-SALES POLICY + COMPLETE FORMAL WU-014 RUNTIME CANDIDATE`；原指令字节 SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。Change record: `ACR-016`。仅改变既有WU014/SOURCE02的direct-sales证据要求及关联gate/本轮执行停止点，不改业务分类。

Exact reviewed Work: `2b22eec80320b414f384247495aac41a2ec1e00c`；ordinary parent `2604d623a891ff062008b7572c6c2a6f05c8cca3`。Candidate inventory SHA256 `61f98b1b75c3ef54c8b716cec7a967fe47aa2f4abae54f5a4a9a5af564d61007`。72份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。

以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。

| Review scope | Durable receipt | SHA256 | Result |
| --- | --- | --- | --- |
| Product | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json) | `eb43e1ab72e1b50ff2350b486ea1194ddc1748fba8e1a952001af19664d0cd9b` | PASS / 0 material findings |
| Architecture/security/maintainability | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json) | `50e7c64ad2392bb2ad9d6ff658ab8164f4b57add7530ddabc353ed1edc37c02e` | PASS / 0 material findings |
| Implementation/DAG | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json) | `a93347e6686ef254addbcacd676369ac450db0dba78fadf0f368ea432c8d6822` | PASS / 0 material findings |

Prior published manifest / immutable origin chain: `2604d623a891ff062008b7572c6c2a6f05c8cca3:docs/architecture/ARCHITECTURE_MANIFEST.md`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/architecture/README.md](README.md) | `e9664e1d4143004bee91a40a5a26eaf38463a4b0` | CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `1eea6d45c0b5fc7b7903e7e0cd53b73e4aa674dc` | CHANGED |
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
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `0199e289cdb5f06f8a233dda3a5836f7982c9c3f` | CHANGED |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `2da5494507a791cf4d6b7bde6a3e661da90d8c40` | CHANGED |
| [docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md](changes/ACR-014-linux-unified-source-infrastructure.md) | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED |
| [docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md](changes/ACR-015-source02-eid-unified-formal-source.md) | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | INHERITED |
| [docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md](changes/ACR-016-source02-owner-default-direct-sales.md) | `05fa4cbe777d9a9058fd6d852fb52862b0b6506a` | NEW |

本 scope 41正文（4 changed / 1 new / 36 inherited）；总72正文＝Product10 + Architecture41 + Plan21（9 changed / 3 new / 60 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`保持。仅BCR005明确21个exact code的DIRECT_SALES_ELIGIBILITY允许OWNER_POLICY_DEFAULT（policy_id OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / version V1 / effective2026-10-19），不扩至其他字段/份额。当前explicit official negative > positive > Owner default；Owner保留policy provenance、official_source_claim=false、source_id=null/NOT_APPLICABLE，不造official URL/document locator。58个EID direct-sales保留官方证据；其他八组632格仍official required；九business格711=690EID+21Owner，绝不称official/EID711。availability原basis/五分类不改，manager历史仍仅historical/corroboration/manual reference。

`SOURCE02_STATUS=NOT_PASS`，直至独立closure审查验证79/79 exact mapping、632/632 official-required、direct-sales79/79（58EID+21Owner）、business711/711（690EID+21Owner）、business守恒及当前用途条件，并fresh review PASS/0 material。治理publication不自授SOURCE02/source/transport/BodyStore/runtime PASS。NAV/WU013/SOURCE01独立不改。不得从manager/parent/已知值或额外Owner默认填其他缺格，不继续找manager/第三方。

最终业务freeze保持23parents /79shares /29可购48暂排2不合0未决，INELIGIBLE不因default YES重分类。本治理发布时WU014 runtime=NO；新指令明确closure fresh review PASS后本轮直接继续WU014候选，targeted→fresh独立code/security/maintainability review→最终exact tree fresh full后STOP返回Owner作集成决定，不开始WU016/WU020/下一WU，scheduler/cleanup仍DISABLED，不push/merge。Machine V4冻结基图+固定路径WU014 exact-runtime actual overlay协议按ACR016；overlay须code/tree/hash匹配并同受fresh review/full，缺失/失配MACHINE_MAP_STALE。其他WU/策略/UI/风险、安全/HTTP production/BodyStore/部署Gate不变；本docs-only治理不运行backend full、不把历史1946称fresh。
