# ARCHITECTURE_BASELINE_V17 candidate inventory

Status: CANDIDATE / NOT PUBLISHED / REVIEW PENDING

Source Work: `2604d623a891ff062008b7572c6c2a6f05c8cca3`; candidate inventory SHA256 `61f98b1b75c3ef54c8b716cec7a967fe47aa2f4abae54f5a4a9a5af564d61007`.

正式 manifest 保持原已发布版本；本表只供精确候选审查。exact reviewed Work 与三类 fresh PASS/0-material 回执须在 metadata-only publication 时绑定。

| Path | Candidate Git blob SHA | Classification |
| --- | --- | --- |
| docs/architecture/README.md | `e9664e1d4143004bee91a40a5a26eaf38463a4b0` | CHANGED |
| docs/architecture/01-system-architecture.md | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED |
| docs/architecture/02-domain-model.md | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED |
| docs/architecture/03-database-design.md | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED |
| docs/architecture/04-api-design.md | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED |
| docs/architecture/05-market-data-architecture.md | `1eea6d45c0b5fc7b7903e7e0cd53b73e4aa674dc` | CHANGED |
| docs/architecture/06-risk-calculation-engine.md | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| docs/architecture/07-frontend-architecture.md | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED |
| docs/architecture/08-background-jobs.md | `a4a03bbec2ed39a20ee95738d170dc0768696136` | INHERITED |
| docs/architecture/09-security.md | `fa7bf2aa742f490858041df333046c65725486be` | INHERITED |
| docs/architecture/10-testing-strategy.md | `d5a3c6d19af370df7f1557e7d65e3a243afc1a7a` | INHERITED |
| docs/architecture/11-backup-recovery.md | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED |
| docs/architecture/12-deployment-design.md | `d6cd3370be6c0c62424b44402e41ca0070efc845` | INHERITED |
| docs/architecture/13-requirements-mapping.md | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | INHERITED |
| docs/architecture/adr/ADR-001-backend.md | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED |
| docs/architecture/adr/ADR-002-frontend.md | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED |
| docs/architecture/adr/ADR-003-database.md | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED |
| docs/architecture/adr/ADR-004-scheduler.md | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED |
| docs/architecture/adr/ADR-005-charting.md | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED |
| docs/architecture/adr/ADR-006-native-runtime.md | `dd36228ac1a1c05e78740b43722943e015a8f953` | INHERITED |
| docs/architecture/adr/ADR-007-authentication.md | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED |
| docs/architecture/adr/ADR-008-calculation.md | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED |
| docs/architecture/adr/ADR-009-public-data.md | `8c5a1b3a9b598d73acd2d7a5e797088c3fec05d4` | INHERITED |
| docs/architecture/changes/ACR-001-market-data-rolling-retention.md | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| docs/architecture/changes/ACR-002-chinabond-assessment-post.md | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| docs/architecture/changes/ACR-005-direct-sales-fund-universe.md | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED |
| docs/architecture/changes/ACR-006-chinabond-abc-source-role.md | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED |
| docs/architecture/changes/ACR-007-source05-minimum-production-transport.md | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED |
| docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md | `24bd94922f53112c1d1c6f603b225396f6343715` | INHERITED |
| docs/architecture/changes/ACR-009-source05-one-time-private-quarantine.md | `570c3359d9f4a134309fa987b9de6fec4c383e1e` | INHERITED |
| docs/architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md | `4bfee9609eccb02b1c37241813c486993014cc90` | INHERITED |
| docs/architecture/changes/ACR-011-source05-layered-transport-source-budget.md | `6840df6a353cd3c2643dcd45b1126e26b6cf29ad` | INHERITED |
| docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED |
| docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md | `7de1bb242878b70c62f336ede74a036270743000` | INHERITED |
| docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md | `0199e289cdb5f06f8a233dda3a5836f7982c9c3f` | CHANGED |
| docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml | `2da5494507a791cf4d6b7bde6a3e661da90d8c40` | CHANGED |
| docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED |
| docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | INHERITED |
| docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md | `05fa4cbe777d9a9058fd6d852fb52862b0b6506a` | NEW |
