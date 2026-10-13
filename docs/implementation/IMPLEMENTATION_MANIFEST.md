# 实施计划冻结清单

Project: `Personal-Asset-Management`；Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Plan: `IMPLEMENTATION_PLAN_V3` / `FROZEN / PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` / `ARCHITECTURE_BASELINE_V6`；Governance: `MANUAL_GIT_GOVERNANCE`

## IPCR-002 决策、审查与历史

用户批准 [BCR-001](../changes/BCR-001-direct-sales-fund-universe.md)，架构 [ACR-005](../architecture/changes/ACR-005-direct-sales-fund-universe.md) 已审查发布。独立 [IPCR-002](changes/IPCR-002-direct-sales-fund-universe.md) 仅将旧“全市场场外池”实施责任对齐为管理人官方直销、当前面向中国大陆个人可申购的精确份额池。首候选 `bd9133817003a8bfac087efb99f4537471c565ba` 经独立审查有一项个人资格 finding；修复 Work Commit `fb2bde460adcc0e7b663e0bd901b4bc284e5d2b2`（parent `bd9133817003a8bfac087efb99f4537471c565ba`）经**全新独立 Codex Reviewer PASS / 0 findings**。最终 review receipt：`D:/Asset Manage/continuation-evidence/independent-ipcr002-fb2bde4-review-20261013.json`，SHA-256 `e800ea39a0f59f2147fc5446506b67c87a1759672ebaa407d2c3d924d76a2b47`。首次 finding receipt：`D:/Asset Manage/continuation-evidence/independent-ipcr002-bd91338-review-20261013.json`，SHA-256 `414082d720c31b76c7678dc70f910333384bc78c707ebc932eda83256236997a`。

起点为 Architecture V6 publication `fe4cf67f6f3307982ed66e707e5c10a482d546f3`。Plan V2 原 9 份正文、逐项 source/work commit 和 publication 验证保留于 `fe4cf67f6f3307982ed66e707e5c10a482d546f3:docs/implementation/IMPLEMENTATION_MANIFEST.md`；V1/V2 immutable Git 历史不改写。V3 最终工作树验证 commit 为 `fb2bde460adcc0e7b663e0bd901b4bc284e5d2b2`；继承项 source commit 可由 V2 manifest 追溯。Publication Commit 仅更新本 manifest 与 `docs/DEVELOPMENT_STATUS.md`，不修改冻结正文。

## V3 frozen body set

共 10 份正文：6 份 V3 修改、1 份新增、3 份 V2 未变继承。以下 SHA 均为最终 Work Commit 中的 Git blob object ID。

| Path | Git blob SHA | V3 classification |
| --- | --- | --- |
| [README.md](README.md) | `90816204df899a0923afea4e0fddaacfc261df2c` | CHANGED |
| [WORK_UNITS.md](WORK_UNITS.md) | `c3c6fb677691f898ea4a6ab4015d351340c02bab` | CHANGED |
| [DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `45440987ace5d5a8226536ad6a8421042282effa` | CHANGED (display name only; edges unchanged) |
| [REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `4787eb942caba3a02a46810bcc3acbb88c545f7b` | CHANGED |
| [TEST_GATES.md](TEST_GATES.md) | `271e02c387128f718ea816adaf7a6578194fff45` | CHANGED |
| [GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED |
| [LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `f554284d70bac241cacf656950bb96ce982aa3b1` | CHANGED |
| [USER_DECISIONS.md](USER_DECISIONS.md) | `d81769f8c63ff3413f9aa5da43aaa20de47664c8` | INHERITED |
| [changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED |
| [changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | NEW |

## 冻结不变量与权限

44 个 WU、73 个唯一 Requirement primary mapping、100 条 direct DAG edges，WU-014 仍是 EQ-003 唯一 primary，Gate1→9 顺序不变。当前 WU 进度及已解决的用户决定以 [DEVELOPMENT_STATUS](../DEVELOPMENT_STATUS.md) 为准；V2 历史正文中的当时阶段/UDR 状态不能覆盖现行批准。SOURCE-01 NAV 准入独立，SOURCE-02 仍 `NOT_VALIDATED`，旧 40 candidate / 61 share/ETF 行须在本 V3 集成后才重分类。SOURCE-03/05/06、release/Gate8/Gate9 未因本 IPCR 晋升。生产 cleanup 仍 DISABLED，服务器部署未获授权。普通 WU 实施不得修改这些冻结正文；后续变化仍走独立 IPCR。

本 manifest 为 publication metadata，不列入自身正文集合，也不引用尚不存在的 Publication Commit SHA。
