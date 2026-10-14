# IMPLEMENTATION_PLAN_V8 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `IMPLEMENTATION_PLAN_V8` / `FROZEN / PUBLISHED`

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: 用户2026-10-14 OPTION B精确残余角色风险批准 / UDR-009。Product/Frontend V3保持；SOURCE02规则继承不变。

Change record: `IPCR-007`。精确Work `2036a2fd924945fe3c4dbd77a7ede59d37ed22f9`，parent `b34a54fedf18a18a3b569247677f0f9d54e2023a`；fresh独立安全审查收据 `D:/Asset Manage/continuation-evidence/independent-ipcr007-security-review-20261014.json`，原字节SHA256 `bf4c5c18838d28272356b3a9d1d50f8d4d8dd57ab292849ac107346061cf62ac`。结论PASS / zero material findings。

旧manifest/冻结正文留于immutable `b34a54fedf18a18a3b569247677f0f9d54e2023a:docs/implementation/IMPLEMENTATION_MANIFEST.md`。下表每个blob从精确Work取得；继承项origins沿旧manifest逐项追溯。Publication仅更新本manifest/DEVELOPMENT_STATUS，不修改受审正文，也不引用自身或未来SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/implementation/README.md](README.md) | `2bfc55bf561ba37f665475c096fc94338e39b350` | CHANGED |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `2d4cc8c3a9687fe658baac15c70a2ae5c3fa4f31` | CHANGED |
| [docs/implementation/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `45440987ace5d5a8226536ad6a8421042282effa` | INHERITED |
| [docs/implementation/REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `4787eb942caba3a02a46810bcc3acbb88c545f7b` | INHERITED |
| [docs/implementation/TEST_GATES.md](TEST_GATES.md) | `271e02c387128f718ea816adaf7a6578194fff45` | INHERITED |
| [docs/implementation/GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED |
| [docs/implementation/LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `ba76733c8ad80a5ed80e7c9cbc2371ebc54690b7` | CHANGED |
| [docs/implementation/USER_DECISIONS.md](USER_DECISIONS.md) | `d81769f8c63ff3413f9aa5da43aaa20de47664c8` | INHERITED |
| [docs/implementation/changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED |
| [docs/implementation/changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | INHERITED |
| [docs/implementation/changes/IPCR-003-chinabond-abc-source-role.md](changes/IPCR-003-chinabond-abc-source-role.md) | `4b76effb90940dd59dd98a902cf8cc9c20bc19ee` | INHERITED |
| [docs/implementation/changes/IPCR-004-source05-minimum-production-transport.md](changes/IPCR-004-source05-minimum-production-transport.md) | `e9c3dfe3f8bc009dd6cbcbbfd8249dd1e930f2d9` | INHERITED |
| [docs/implementation/changes/IPCR-005-official-snapshot-availability-evidence.md](changes/IPCR-005-official-snapshot-availability-evidence.md) | `771c94410a90fd84330252a6e8cf0ad9fa10874f` | INHERITED |
| [docs/implementation/changes/IPCR-006-source05-one-time-private-quarantine.md](changes/IPCR-006-source05-one-time-private-quarantine.md) | `1fc99acafd1c6f26a358b3ab86159b3af96a6bcd` | INHERITED |
| [docs/implementation/changes/IPCR-007-source05-exact-issueracct-role-risk.md](changes/IPCR-007-source05-exact-issueracct-role-risk.md) | `09959bcf8cc4cad6ac69688158a71f490a33de42` | NEW |

仅精确issuerAcct残余角色风险治理对齐；正式角色UNKNOWN，schema/BodyStore/生产transport/SOURCE05/017未自动准入。SOURCE02/05 NOT_PASS，scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。Runtime未改，无新backend full；历史1740仅原unchanged-tree结果。
