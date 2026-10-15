# ARCHITECTURE_BASELINE_V13 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V13` / `FROZEN / PUBLISHED`

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: 用户2026-10-15 consolidated next-wave instruction，原字节SHA256 `d54bcf81375105be6afad59fbe2db3c063bb61d58c87c450dba31d763d74884e`。Product/Frontend V3保持。

Change record: `ACR-012`。精确Work `5aa3cc4598090cd6ac5576904cd763001e55c7e4`，parent `fb7890233265379f43e9f3931f7ed6882383581a`，fresh独立security review PASS / zero material findings。回执 `D:/Asset Manage/next-wave-evidence-20261015/independent-acr012-security-review-final.json`，SHA256 `04d69532598cb409803119356376c8f51a05d3371d4557abbea11dc5ab93f88f`。原fb789023的两项FAIL及回执原样保留，普通修正不改历史。

旧V12/34正文及manifest保留于 `31a50569c70233d7d88fd3fdc775677ae5c768e0:docs/architecture/ARCHITECTURE_MANIFEST.md`。全部blob从exact Work取得；31 inherited沿旧manifest追溯origin。本publication只manifest/DEVELOPMENT_STATUS，不修改受审正文或引用自身/未来SHA。OptionA仅治理接受；对应Plan另行对齐，运行实现尚未开始。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/architecture/README.md](README.md) | `076f2f95b45c36220d5095b04f877948d3f227f2` | CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `0e38d2ee1c124eeccfbfddf347b757471e2e74c4` | INHERITED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `02feda05f31e6971f2aeb28598eda6c905cb7b5f` | CHANGED |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `28d9955ac7c62034becaadcec06588bd35fa278d` | INHERITED |
| [docs/architecture/09-security.md](09-security.md) | `889cdaff781a33f145725fbf021cc0604d53bc33` | CHANGED |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `3426b00d483fa004e35084a09112f40e2566109f` | INHERITED |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED |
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
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | NEW |

35正文（3 changed / 1 new / 31 inherited）。固定SQLite先消费机会与post-persist/post-TLS最终时间授权为新合同；两个旧STOP分支永久封存，新runtime root计数0。transport/BodyStore NOT_ADMITTED，SOURCE02/05 NOT_PASS、014/016/017/020未实施，031..038formalFigmaHOLD。scheduler/cleanupDISABLED，Release/DeploymentNOT_PASSED、Gate8/9UNCLAIMED，serverNOT_AUTHORIZED。runtime未改，无fresh full；1946仅旧exact-tree历史证据。
