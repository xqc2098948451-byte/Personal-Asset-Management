# ARCHITECTURE_BASELINE_V9 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V9` / `FROZEN / PUBLISHED`

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: 用户 2026-10-14 明确决策及已发布前置基线。

Change record: `ACR-008`。精确 Work `650459e27ce9df5b9b22b36640917943936bdbea`，parent `6f9329e9d351bd3a938de474f38f88b1e7676bd6`；独立审查回执 `D:/Asset Manage/continuation-evidence/independent-acr008-650459e-review-20261014.json`，SHA256 `d7aeb9e78942cab7a0c3ef6675d8fe12baccc48585ee581e061e18e57901037f`。
审查结论由该回执固定为 PASS / zero material findings；publication 仅更新 manifest / DEVELOPMENT_STATUS，不修改 reviewed bodies。
旧已发布 manifest/版本正文及 origin chain 保留于 `6f9329e9d351bd3a938de474f38f88b1e7676bd6:docs/architecture/ARCHITECTURE_MANIFEST.md`；下表每个 blob 均从精确 Work 取得，继承项原 origin 逐项追溯旧 manifest。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/architecture/README.md](README.md) | `234c2c89ebb6a147271a0fbd13177dd60d0f0445` | CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `0e38d2ee1c124eeccfbfddf347b757471e2e74c4` | INHERITED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | CHANGED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | CHANGED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | CHANGED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `9da67e5eb5a9f7b194a2c578441fda84f4b9d6ca` | CHANGED |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | CHANGED |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `28d9955ac7c62034becaadcec06588bd35fa278d` | INHERITED |
| [docs/architecture/09-security.md](09-security.md) | `54dd49aec069bd8ca30a3400c1271233862bba0e` | INHERITED |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `935cf6d4b8271b66044974cd7c65e20bc28f2465` | CHANGED |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `463afeb285fe58d31febd50a131260a49abc8fe6` | INHERITED |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `73ddddb76cf94df59da1786dee3a9ac7a2e18c4a` | INHERITED |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `91b122e2477671a04672547526e7941280e28899` | INHERITED |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `d88451cfb1568c295c5b7319b5ca7a7a20670f7b` | INHERITED |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `b2b895a5e96d182935c9d3686792707bff922c74` | CHANGED |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| [docs/architecture/changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED |
| [docs/architecture/changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED |
| [docs/architecture/changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED |
| [docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md](changes/ACR-008-official-snapshot-availability-evidence.md) | `24bd94922f53112c1d1c6f603b225396f6343715` | NEW |

本 manifest 不属于自身冻结正文，不引用自身或尚不存在的 publication SHA。
本 publication 不是 SOURCE PASS、生产实现、scheduler/cleanup、Release/Deployment/Gate8/Gate9 或服务器授权；runtime 未改，历史同树1740 PASS仅保留原证据。
