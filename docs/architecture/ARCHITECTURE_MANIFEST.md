# ARCHITECTURE_BASELINE_V14 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V14` / `FROZEN / PUBLISHED`

Frontend Baseline: `FRONTEND_BASELINE_V3` / `FROZEN / PUBLISHED` / 本波正文blob继承不变。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: 用户2026-10-15 GOVERNANCE / WU FREEZE WAVE；instruction原字节SHA256 `e3799acb695ca01d90aff24a6e48eb10a9e474eb3e5ba5a0d5e99666fd52fb3c`。

Change record: `ACR-013`。精确共同review Work `03b1be74fd516f4b974922b17cb219b6318e4536`，parent `55695057bc60e0d8fd91d5614db6df7343d2810b`。对应独立Architecture审查PASS / zero material findings：`D:\Asset Manage\governance-freeze-evidence-20261015\independent-architecture-freeze-review-final2.json`，SHA256 `4ff46550aab3a620ceda21f42e4730b5c290d18a23560725f44767adfb445bbc`。全部受影响scope独立PASS0后，本publication原子发布三个manifest；各scope互不代签，review不授予runtime或来源PASS。

旧版本正文与origin chain保留于 `508e325425c84b046af25fc1543e0a10cd9e658f:docs/architecture/ARCHITECTURE_MANIFEST.md`。下表全部blob从exact Work取得，INHERITED逐项与旧manifest相同；旧review/STOP/FAIL/历史不可重写。publication只manifest/DEVELOPMENT_STATUS/发布元数据，不改任何受审正文，不引用自身或未来SHA。候选正文中的CANDIDATE/NOT PUBLISHED只表示原Work创作时点，当前已发布状态以本manifest为准。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/architecture/README.md](README.md) | `261872970e9ec7ad505eb889326f7d69c4b4197f` | CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `116b8ddbebfde7bfe78493dbca075288ea00c3b6` | CHANGED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `a03f99221ea2d95704d680f980a01a704394baf7` | CHANGED |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `befcd2f3256f2ec3ce53162160ba48b01e87b42a` | CHANGED |
| [docs/architecture/09-security.md](09-security.md) | `889cdaff781a33f145725fbf021cc0604d53bc33` | INHERITED |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `bce0e0b75057f1960bf7a871257991a01bea5ab6` | CHANGED |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `aa16f7be6a97e13294876698bb11dd7a9a5d0b60` | CHANGED |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | CHANGED |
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
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED |
| [docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md](changes/ACR-013-current-use-adapters-machine-maintenance.md) | `7de1bb242878b70c62f336ede74a036270743000` | NEW |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `0615c56e1ec03d6b5508d7848e37ac9f2bcc99e0` | NEW |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `7b04e046c4e307224395ca6959cb9f246d4a2bf0` | NEW |

38正文（7changed/3new/28inherited）。当前ProductV4、FrontendV3、ArchitectureV14、PlanV11全部完成治理冻结；总64（8+38+18）须publication后逐blob核验。79需求/primary、44WU/100直接依赖边；维护部署前exact-main门槛落既有WU044，不跳Gate1..9。

SOURCE02/05 NOT_PASS，transport/BodyStore NOT_ADMITTED，014/016/017/020未实现、020 NOT_ELIGIBLE，三个STOP根永久封存。031..038formalFigmaHOLD；scheduler/cleanupDISABLED，Release/DeploymentNOT_PASSED、Gate8/9UNCLAIMED，serverNOT_AUTHORIZED。runtime未改，不跑fresh full；1946仅ccccfc77 unchanged tree历史证据。机器图本波冻结不等于未来最终main/拓扑部署前核对已通过。发布后STOP并返回A–M，下一开发波待用户继续。
