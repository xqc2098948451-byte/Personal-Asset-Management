# 架构基线冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V8` / `FROZEN / PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` / [UDR-007](../decisions/UDR-007-source05-minimum-production-transport.md)；`MANUAL_GIT_GOVERNANCE`。

## ACR-007 审查与发布

用户2026-10-14明确批准最小SOURCE-05生产transport/evidence变更的ACR/IPCR形成、独立审查及零实质问题后的冻结发布。普通Work Commit `566b0845edf33ca64da5071ce9ce447a755aa8e0`，parent `7993b0200fa370f21c0888f52a3d88c131744711`。新独立精确审查 **PASS /0 material findings**，131项检查；回执 `D:/Asset Manage/continuation-evidence/independent-acr007-566b084-review-20261014.json` SHA256 `a9fb51c08b4fd88c28eca45659ff66d4574ab07071284757eb7045a6e0778e9e`。批准记录 `docs/decisions/UDR-007-source05-minimum-production-transport.md` 的Work blob `6d62840990d8bcca52ebdac5bab20afa8a492bb6` 同属该精确审查，不改写UDR-005/006。

Publication只改本manifest与DEVELOPMENT_STATUS，不改reviewed bodies。V7原29正文/manifest及origin链保留于 `7993b0200fa370f21c0888f52a3d88c131744711:docs/architecture/ARCHITECTURE_MANIFEST.md`；V8固定30正文（4 changed、1 new、25 inherited），下表blob统一从精确Work `566b0845edf33ca64da5071ce9ce447a755aa8e0`取得。继承项原origin逐项追溯V7，不引用自身或尚未存在publication SHA。

## V8 frozen body set

| Path | Git blob SHA | V8 classification |
| --- | --- | --- |
| [README.md](README.md) | `e77331bb3d6b51f6527722ef35561b422d2bf410` | CHANGED |
| [01-system-architecture.md](01-system-architecture.md) | `0e38d2ee1c124eeccfbfddf347b757471e2e74c4` | INHERITED |
| [02-domain-model.md](02-domain-model.md) | `938714516bf762c4c9f916a1dae2a8b0dd6ad8fb` | INHERITED |
| [03-database-design.md](03-database-design.md) | `c812d2fa464312f37c0fe721e43cf88683f8c853` | INHERITED |
| [04-api-design.md](04-api-design.md) | `613323fa4f3668ea0ed3cb3aab504650923fadc3` | INHERITED |
| [05-market-data-architecture.md](05-market-data-architecture.md) | `5d784cbd5158a22eafe5d796f8b2c6d71de1d85b` | CHANGED |
| [06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [07-frontend-architecture.md](07-frontend-architecture.md) | `1baeb11af1478bda385f7189d4a3ca0438f2a7b3` | INHERITED |
| [08-background-jobs.md](08-background-jobs.md) | `28d9955ac7c62034becaadcec06588bd35fa278d` | INHERITED |
| [09-security.md](09-security.md) | `54dd49aec069bd8ca30a3400c1271233862bba0e` | INHERITED |
| [10-testing-strategy.md](10-testing-strategy.md) | `b23868334fb3951f211a5ff867a2ea909d03c76f` | CHANGED |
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
| [adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `5a6b9a2cf99e9fc35b4db61c18e0100716543b4c` | CHANGED |
| [changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| [changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| [changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| [changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| [changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED |
| [changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED |
| [changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | NEW |

## 生效边界

普通main集成后仅ACR-007的有条件固定quote POST/完整原件边界生效：单endpoint、农行0002、七字段、单日意图；具体闭合response schema/无敏感验证器与精确transport仍须独立准入。旧ACR-002/003/004手工六券assessment例外不被提升或重释，projection不是raw。SOURCE-05仍NOT_PASS，price basis/currency/date binding/timezone/no-quote/真正normal cycles/holiday等必需语义仍待闭合，只有SOURCE新精确PASS及fresh review零实质问题后实施WU-017，再完成targeted/code review/fresh full及普通集成。

不批准generic detail POST、其他机构、整市场/批量历史、账号/paid/auth、安全弱化、scheduler/cleanup/Release/Deployment/Gate8/Gate9。Product/FrontendV2、五类、DAG、UDR-005风险接受/terms不确定、WU-012 BodyStore/保护、其他已闭合SOURCE和已完成WU均保持原scope。Plan V4须另以最小IPCR-004对齐；本publication不是该IPCR的审查或实现授权。
