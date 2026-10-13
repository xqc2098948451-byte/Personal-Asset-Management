# 架构基线冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V7` / `FROZEN / PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`; `MANUAL_GIT_GOVERNANCE`。

## ACR-006 审查与发布

用户本轮 Phase 2 批准最小来源角色对齐；[ACR-006](changes/ACR-006-chinabond-abc-source-role.md)把 ChinaBond 列为农行双边报价主候选、ABC 官网安全可访问时 fallback/cross-check。普通 docs-only Work Commit `c19f745dced3933a83509fd830e1a3cebc62416f`，parent `c8cac5d6c31333ff8125e5a9777cf40f0a93f501`。全新独立 Reviewer 对精确 Work SHA：**PASS / 0 findings**。回执 `D:/Asset Manage/continuation-evidence/independent-acr006-c19f745-review-20261013.json`，SHA-256 `de9312d31355dcd8396b2c3d1b05af4ade584a6b6381e151bb29c714d831967b`。

Publication Commit 仅更新本 manifest 与 DEVELOPMENT_STATUS，不修改已审查正文。V6 28份manifest及原 source/work commit保留于 `c8cac5d6c31333ff8125e5a9777cf40f0a93f501:docs/architecture/ARCHITECTURE_MANIFEST.md`；全部直销基金治理链不重开。下表固定29份正文（4 changed、1 new、24 inherited），最终工作树验证commit统一为 `c19f745dced3933a83509fd830e1a3cebc62416f`，继承项原origin由V6 manifest逐项追溯。

## V7 frozen body set

| Path | Git blob SHA | V7 classification |
| --- | --- | --- |
| [README.md](README.md) | `d1e0d0b48fe36d3118e20f3f1e0d3d01e909e0a0` | CHANGED |
| [01-system-architecture.md](01-system-architecture.md) | `0e38d2ee1c124eeccfbfddf347b757471e2e74c4` | INHERITED |
| [02-domain-model.md](02-domain-model.md) | `938714516bf762c4c9f916a1dae2a8b0dd6ad8fb` | INHERITED |
| [03-database-design.md](03-database-design.md) | `c812d2fa464312f37c0fe721e43cf88683f8c853` | INHERITED |
| [04-api-design.md](04-api-design.md) | `613323fa4f3668ea0ed3cb3aab504650923fadc3` | INHERITED |
| [05-market-data-architecture.md](05-market-data-architecture.md) | `fb748566436f594b9d4a9367228eb9d2db4b581d` | CHANGED |
| [06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [07-frontend-architecture.md](07-frontend-architecture.md) | `1baeb11af1478bda385f7189d4a3ca0438f2a7b3` | INHERITED |
| [08-background-jobs.md](08-background-jobs.md) | `28d9955ac7c62034becaadcec06588bd35fa278d` | INHERITED |
| [09-security.md](09-security.md) | `54dd49aec069bd8ca30a3400c1271233862bba0e` | INHERITED |
| [10-testing-strategy.md](10-testing-strategy.md) | `d9739eb33077de11e08472eed4f8c5ade21ba2a9` | CHANGED |
| [11-backup-recovery.md](11-backup-recovery.md) | `463afeb285fe58d31febd50a131260a49abc8fe6` | INHERITED |
| [12-deployment-design.md](12-deployment-design.md) | `73ddddb76cf94df59da1786dee3a9ac7a2e18c4a` | INHERITED |
| [13-requirements-mapping.md](13-requirements-mapping.md) | `91b122e2477671a04672547526e7941280e28899` | INHERITED |
| [adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED |
| [adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED |
| [adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED |
| [adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED |
| [adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED |
| [adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `d88451cfb1568c295c5b7319b5ca7a7a20670f7b` | INHERITED |
| [adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED |
| [adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED |
| [adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `68dd12cab467df027c8e194ec53271f9ffbfa23c` | CHANGED |
| [changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| [changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| [changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| [changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| [changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED |
| [changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | NEW |

## 生效范围

main 集成后只有来源主候选角色生效，SOURCE-05不PASS，production POST/adapter/retained-evidence/schedule不获准。现ACR-002/003/004仍手工隔离assessment-only；需要production transport冻结边界变化时另走最小ACR。UDR-005是有界用户风险接受，terms evidence仍UNRESOLVED，明确禁止优先。SOURCE-06合同字段组合和五类别验收、PublicHTTP/TLS/SSRF、retention/pins原合同不变；Plan V3待独立IPCR-003对齐。

SOURCE-01/02/03/05/06与release/Gate8/Gate9不晋升，production cleanup DISABLED。本manifest为publication metadata，不列入自身正文，也不引用自身/尚未存在publication SHA。
