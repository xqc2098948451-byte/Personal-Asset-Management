# 架构基线冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V5` / `FROZEN / PUBLISHED`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`; `MANUAL_GIT_GOVERNANCE`。

## 审查、冻结正文与历史

用户授权的 ACR-004 将评估选择器 `2604106` 纠正为 `2604103`，并为既有 `curTimeStr` 加入闭合安全投影；精确 work `e08e93bb2804865279de9ca7938a3fa90176e982`（parent `d4f8cc8d646517a5e668724c2d66ac90ff211878`）由全新独立 Reviewer 审查 PASS、0 findings。Review receipt：`D:/Asset Manage/continuation-evidence/independent-acr004-e08e93b-review-20261013.json`，SHA-256 `87cc64050c667d604540fd2d4644f444724f239766993f980f6ccf370c28e9eb`。本 V5 publication 仅修改 manifest 和 DEVELOPMENT_STATUS；正文候选阶段文字是 work 时点记录，以本 manifest 发布状态为准。V4 freeze 保留在 parent Git 历史中。

用户授权 ACR-003 将 ChinaBond 两个隔离 POST 的响应原文改为 hash-only 与闭合六券投影；精确 work `d63e5eb29bf251a189bc4b9801e8338fa04a3f01`（parent `9c6a1ba375055c649c2dda189d9442c26e8ca5d3`）由全新独立 Reviewer 审查 PASS、0 findings。Review receipt：`D:/Asset Manage/continuation-evidence/independent-acr003-d63e5eb-review-20261013.json`，SHA-256 `508cd58e09e807cb623a7a757149a50dfb37d1eda6b1697cdc3f9b12135ab287`。本 V4 publication 仅修改 manifest 和 DEVELOPMENT_STATUS；正文候选阶段文字为 work 时点记录，以本 manifest 发布状态为准。V3 freeze 保留在 parent Git 历史中。

此前V3 publication：用户2026-10-13 NEXT EXECUTION PHASE授权两端点assessment-only查询POST；独立review精确work `d223365d77c73044fdea0db126ace6dee62d056b` PASS。work parent `c78c0823d9ab8151bc43bd4f6a82870c8527702d`。当时publication仅修改manifest和DEVELOPMENT_STATUS，固定正文未再修改。正文中candidate/pending措辞是该work的历史阶段；本manifest记录其复核后冻结发布状态，不把候选措辞冒充未执行review。

Review receipt: `D:/Asset Manage/continuation-evidence/independent-acr002-d223365-review-20261013.json`; SHA-256 `bbf973e054ca6ac06a31914943e672dd40a28d18792a6525e9c21d528d6837dc`。

原V2 freeze `1fa3e58695436987b9c9b8dec66db1dfb2368253`与完整原manifest在parent `c78c0823d9ab8151bc43bd4f6a82870c8527702d:docs/architecture/ARCHITECTURE_MANIFEST.md`保留。原V1 freeze `40ac128992fcc1d756534fae35723ed394db5a61` / publication `0b5eb32cfec2cdcbef0d4dc2fbaac8d0a2f53ca7`不变；不改写任何旧历史。新manifest只引用已存在work/origin，不自引用publication SHA。

## V5 frozen body set

27正文：2 V5变更、1 V5新增、24 V4不变继承。Git blob SHA是Git object ID，source/work为已存在提交；全部blob逐项核对work `e08e93bb2804865279de9ca7938a3fa90176e982`，继承项同时核对原V4 manifest。manifest不是自身正文。

| Path | Git blob SHA | Frozen status | Origin / work commit | Classification |
| --- | --- | --- | --- | --- |
| [docs/architecture/README.md](README.md) | `abe05c5ed8fcf04358bcfc8e7fd488844f95f706` | FROZEN | `e08e93bb2804865279de9ca7938a3fa90176e982` | V5_CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `f5237e18771ced6f4159f6ba378d4d9a0b6316c2` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `cd7a352d71a48328b62c3c81d22badb39e4505f2` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `9e620a1eed333f43739961ae327d04fb034f91b7` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `eedc0eda8a005ed7ecb14545b3b473ae1eebe13f` | FROZEN | `e08e93bb2804865279de9ca7938a3fa90176e982` | V5_CHANGED |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `72cef5bf31a15de29f64c01cd7789d2fa5187885` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/09-security.md](09-security.md) | `54dd49aec069bd8ca30a3400c1271233862bba0e` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `a096927821391c0e0ca01247c1fbb196284a97d4` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `463afeb285fe58d31febd50a131260a49abc8fe6` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `73ddddb76cf94df59da1786dee3a9ac7a2e18c4a` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `91b122e2477671a04672547526e7941280e28899` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | FROZEN | `1fa3e58695436987b9c9b8dec66db1dfb2368253` | V2_INHERITED_UNCHANGED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `4e66f505535990096af0c22ab5984c349acc9653` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `a0d909ae9304d4b8124749e5ebc4af66d217928e` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `d88451cfb1568c295c5b7319b5ca7a7a20670f7b` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8995818c85ff70dca3228e26a991e73d2922e1ae` | FROZEN | `40ac128992fcc1d756534fae35723ed394db5a61` | V2_INHERITED_UNCHANGED |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | FROZEN | `d223365d77c73044fdea0db126ace6dee62d056b` | V3_NEW |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | FROZEN | `d63e5eb29bf251a189bc4b9801e8338fa04a3f01` | V4_NEW |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | FROZEN | `e08e93bb2804865279de9ca7938a3fa90176e982` | V5_NEW |

## 适用边界

仅[ACR-002](changes/ACR-002-chinabond-assessment-post.md)两个精确固定POST的手工隔离查询assessment例外；响应证据适用[ACR-003](changes/ACR-003-chinabond-assessment-safe-projection.md)的hash-only及闭合投影，[ACR-004](changes/ACR-004-chinabond-corrected-selector-time.md)只纠正六券选择器和 `curTimeStr` 的严格投影。PublicHTTP GET/生产source角色/MD-05准入保持，新评估代码另行精确SHA测试和独立review/集成后才能作真实POST。source替换须单独ACR；新合同不批准ChinaBond主源、permission、polling、WU-017 production adapter、数据库写入或source Gate。

Product/Frontend V1、Implementation Plan V2的9正文/44节点/100边/73主映射、24个继承architecture正文、archive和运行代码本次保持。implementation普通提交不得改27冻结正文；架构变更走独立ACR，业务规则走BCR。历史Framework继续暂停。cleanup DISABLED，SOURCE-01/02/03/05/06 NOT_VALIDATED，release/Gate8/Gate9未声明。当前完成WU/授权见[DEVELOPMENT_STATUS](../DEVELOPMENT_STATUS.md)。
