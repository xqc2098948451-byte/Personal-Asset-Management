# 架构基线冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V6` / `FROZEN / PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`; `MANUAL_GIT_GOVERNANCE`。

## V6 变更与独立审查

用户批准的 [BCR-001](../changes/BCR-001-direct-sales-fund-universe.md) 已将 EQ-003 改为基金管理人官方直销当前可申购的中国大陆场外精确份额池。独立 [ACR-005](changes/ACR-005-direct-sales-fund-universe.md) 仅对齐此范围。首个候选 `569872bc83a42dc93fe330625fc76fd356813f09` 经独立审查有两项文档 finding；后继修复 `6c67266c40bfcef5bd37c083b63ddd1407b39461`（parent `569872bc83a42dc93fe330625fc76fd356813f09`）经**全新独立 Codex Reviewer PASS / 0 findings**。最终 review receipt：`D:/Asset Manage/continuation-evidence/independent-acr005-6c67266-review-20261013.json`，SHA-256 `d8ff5d881ed65220267a23fb221378eb7ce8b546ae18ced7806b20a19387f2e6`。首次 finding receipt：`D:/Asset Manage/continuation-evidence/independent-acr005-569872b-review-20261013.json`，SHA-256 `a9d94038e1a77bf647120db170b07368a84079abfe2b3ff8328c8425b075bca2`。

Final Work Commit 的起点为 Product V2 publication `0194b36d91b24b0e70b9e1a3d9638b469b930df4`；后继 Publication Commit 仅更新本 manifest 与 `docs/DEVELOPMENT_STATUS.md`，不修改以下冻结正文。V5 的 27 文件 manifest 及其逐文件 origin commit 保留在 `0194b36d91b24b0e70b9e1a3d9638b469b930df4:docs/architecture/ARCHITECTURE_MANIFEST.md`，V1–V5 的全部历史提交不改写。下表 Git blob 为最终 Work Commit 中真实对象 ID；继承项的原始 source commit 由 V5 manifest 逐项追溯，V6 工作树验证 commit 统一为 `6c67266c40bfcef5bd37c083b63ddd1407b39461`。

## V6 frozen body set

共 28 份正文：10 份 V6 已修改、1 份 V6 新增、17 份 V5 未变继承。

| Path | Git blob SHA | V6 classification |
| --- | --- | --- |
| [README.md](README.md) | `2c3a34c7b8f88daa507b4691481e6d5a01eb99d4` | CHANGED |
| [01-system-architecture.md](01-system-architecture.md) | `0e38d2ee1c124eeccfbfddf347b757471e2e74c4` | CHANGED |
| [02-domain-model.md](02-domain-model.md) | `938714516bf762c4c9f916a1dae2a8b0dd6ad8fb` | CHANGED |
| [03-database-design.md](03-database-design.md) | `c812d2fa464312f37c0fe721e43cf88683f8c853` | CHANGED |
| [04-api-design.md](04-api-design.md) | `613323fa4f3668ea0ed3cb3aab504650923fadc3` | CHANGED |
| [05-market-data-architecture.md](05-market-data-architecture.md) | `e915bac3cd63277f88f4cfac0daf7489e768a407` | CHANGED |
| [06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [07-frontend-architecture.md](07-frontend-architecture.md) | `1baeb11af1478bda385f7189d4a3ca0438f2a7b3` | CHANGED |
| [08-background-jobs.md](08-background-jobs.md) | `28d9955ac7c62034becaadcec06588bd35fa278d` | CHANGED |
| [09-security.md](09-security.md) | `54dd49aec069bd8ca30a3400c1271233862bba0e` | INHERITED |
| [10-testing-strategy.md](10-testing-strategy.md) | `fa7089b1345c16355212ab9164d8de0a0ea9ffdb` | CHANGED |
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
| [adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `6c0e7b572c2819518053e45b0cd45f32423c0218` | CHANGED |
| [changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| [changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| [changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| [changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| [changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | NEW |

## 适用边界

ACR-005 只改变 EQ-003 架构覆盖口径；历史 ACR-001 WU-014 行中的“全市场 coverage”保留原版本记录，当前 V6 按 BCR-001 的官方直销份额池解释。既有 ChinaBond ACR-002/003/004、PublicHTTP/SSRF/TLS、retention/GC 与其独立来源准入均未变。Implementation Plan V2 尚需单独 IPCR；SOURCE-01/02/03/05/06、release/Gate8/Gate9 均未因此 PASS，production cleanup 保持 DISABLED。历史 Framework 仍暂停。

本 manifest 是 publication metadata，不列入自身正文表，也不引用尚不存在的 Publication Commit SHA。
