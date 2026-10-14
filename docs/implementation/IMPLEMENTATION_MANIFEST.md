# 实施计划冻结清单

Project: `Personal-Asset-Management`；Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Plan: `IMPLEMENTATION_PLAN_V5` / `FROZEN / PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` / `ARCHITECTURE_BASELINE_V8` / UDR-007；`MANUAL_GIT_GOVERNANCE`。

## IPCR-004 审查与发布

已发布Architecture V8 / ACR-007，main anchor `01e86d6486eaf90e9fd0fbf947fc1c08e27bd3c5`。用户明确批准的最小计划对齐Work `7fc1379fe44c57437c570b682fc043bc5d4e65c6`，parent `01e86d6486eaf90e9fd0fbf947fc1c08e27bd3c5`。新独立精确审查 **PASS /0 material findings**，697项检查；回执 `D:/Asset Manage/continuation-evidence/independent-ipcr004-7fc1379-review-20261014.json` SHA256 `f1b62c28439dbb4ceedf321a09951fa2c837893532f4c9dbb874302729d1b0a0`。43其他WU正文原始内容、44节点/73唯一primary/100direct DAG edges、表图一致无环及Product6/Architecture30冻结blob独立核验。

Publication只改本manifest与DEVELOPMENT_STATUS，不改reviewed bodies。V4旧11正文/manifest及origin链保留于 `01e86d6486eaf90e9fd0fbf947fc1c08e27bd3c5:docs/implementation/IMPLEMENTATION_MANIFEST.md`；V5固定12正文（3 changed、1 new、8 inherited），下表blob均取自精确Work `7fc1379fe44c57437c570b682fc043bc5d4e65c6`。本manifest不列入自身body，不引用自身或尚不存在publication SHA。

## V5 frozen body set

| Path | Git blob SHA | V5 classification |
| --- | --- | --- |
| [README.md](README.md) | `afbdc6b253f4030535c45ec7468e448e106e8b30` | CHANGED |
| [WORK_UNITS.md](WORK_UNITS.md) | `1193289cc76a2b8f44f20f1c6ea2022722e6754a` | CHANGED |
| [DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `45440987ace5d5a8226536ad6a8421042282effa` | INHERITED |
| [REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `4787eb942caba3a02a46810bcc3acbb88c545f7b` | INHERITED |
| [TEST_GATES.md](TEST_GATES.md) | `271e02c387128f718ea816adaf7a6578194fff45` | INHERITED |
| [GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED |
| [LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `1af3d9583433b03152c96e6322aa15e466e98a96` | CHANGED |
| [USER_DECISIONS.md](USER_DECISIONS.md) | `d81769f8c63ff3413f9aa5da43aaa20de47664c8` | INHERITED |
| [changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED |
| [changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | INHERITED |
| [changes/IPCR-003-chinabond-abc-source-role.md](changes/IPCR-003-chinabond-abc-source-role.md) | `4b76effb90940dd59dd98a902cf8cc9c20bc19ee` | INHERITED |
| [changes/IPCR-004-source05-minimum-production-transport.md](changes/IPCR-004-source05-minimum-production-transport.md) | `e9c3dfe3f8bc009dd6cbcbbfd8249dd1e930f2d9` | NEW |

## 不变量与准入

WU-017仅对齐ACR-007固定农行0002单日七字段quote POST/完整原件有条件边界；旧assessment合同、六券仅验证、UDR-005风险非许可、WU-012 BodyStore与原件保护不变。具体完整schema/无敏感验证器/transport仍须精确独立准入；SOURCE-05仍NOT_PASS，分母/币种/日期绑定/时间语义/no-quote/真实normal cycles/holiday等必需证据仍待闭合，不能从请求日期/市场惯例推定。

只有新精确SOURCE-05 PASS与fresh独立零实质审查后实施WU-017，targeted→普通候选/独立code review与补充修复→fresh complete backend regression→普通集成。当前没有runtime/schema/adapter/source registry变更；backend tree与1740测试受测版本相同，本docs publication不新增或继承到变更runtime的full PASS。其他已闭合SOURCE/已完成WU、SOURCE-06/WU-018独立性、五类、44WU/73primary/100DAG/全部Gate不变。

不启用scheduler或destructive cleanup，不批准generic detail POST/其他机构/whole-market或bulk history/登录或paid-auth/security weakening/Release/Deployment/Gate8/Gate9/server access。UDR-006仅以后获准scope的初始上限，未激活或加频。
