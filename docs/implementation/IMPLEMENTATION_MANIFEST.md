# 实施计划冻结清单

Project: `Personal-Asset-Management`

Repository: `xqc2098948451-byte/Personal-Asset-Management`

Repository ID: `1403500640`

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / PUBLISHED`

Publication verification: `VERIFIED / INTEGRATED TO MAIN`

Publication Commit: `0213df5e6a6d8ea4fd6e7ed9f9e8477d6588a370`；parent 为上述已核验 freeze work `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2`。

2026-10-12 独立 publication 核验：发布差异仅为本 manifest 与 `docs/DEVELOPMENT_STATUS.md`；Plan V2 9/9、产品 5/5、架构 V2 24/24 冻结 blob 在 freeze / publication / integrated main 全部匹配；`.gpt-codex/**` 和投资研究树保持不变。重算 44 WU、73 唯一 primary mapping、100 direct DAG edges，无环且 44 节点均从 WU-001 可达。此核验只确认 publication 与冻结完整性，不代表 implementation acceptance 或 deployment Gate PASS。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V2`

Governance mode: `MANUAL_GIT_GOVERNANCE`

Framework integration: `SUSPENDED_DUE_TO_BOOTSTRAP_DEADLOCK`

Framework evidence: `ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`

GPT review decision: `IMPLEMENTATION_PLAN_V2 FINAL INDEPENDENT REVIEW PASS`

Freeze work verification: `IMPLEMENTATION_PLAN_V2 FREEZE WORK VERIFIED / PUBLICATION COMMIT AUTHORIZED`

## Reviewed Plan V2 chain

- Authoritative starting main: `d5017e0fe9b6244af30391efe2261dc95308c04c`
- Reviewed semantic HEAD: `40a65aedbf0175cb2cfb47a55e5b82a3feff18cd` — `docs: align implementation plan with retention architecture`
- Plan V2 Freeze Work Commit: `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` — `docs: finalize implementation plan v2`
- Freeze Work parent: `40a65aedbf0175cb2cfb47a55e5b82a3feff18cd`
- IPCR-001: `ACCEPTED / INCORPORATED`

## Immutable Plan V1 lineage

IMPLEMENTATION_PLAN_V1 的冻结正文及历史意义保留在 immutable Git Freeze Work `41f1e1aa12b7055e05381bda63bd262f1ff9644f`。Plan V2 不改写 V1 Git 历史；V2 通过独立 IPCR-001 吸收 ARCHITECTURE_BASELINE_V2 的 retention / safe-GC 实施责任，同时保持未变 WU、金融合同、需求 primary、DAG 与 Gate 纪律。

## Plan V2 frozen body set

Frozen implementation-plan file count: `9`。

下列 SHA 均为 Plan V2 Freeze Work Commit `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` 中的 Git blob object ID，不是文件 SHA-256。Publication Commit 仅更新本 manifest 与 `docs/DEVELOPMENT_STATUS.md`，不再修改这些冻结正文。

| Path | Git blob SHA | Status | Freeze Work Commit |
| --- | --- | --- | --- |
| [docs/implementation/README.md](README.md) | `c4b42628b9f0279830e4e9ae611a4a9596c533c3` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `4fd0eabc5c18061f59c228656f5734f4fbe1f3d8` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `4950fe1cb19457ad032d41f3793adede30b15c27` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `e7f46f793550acb56352bd267de714515c464fc6` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/TEST_GATES.md](TEST_GATES.md) | `70a89fe67071f61c89e7e4ad70d1e7944417e244` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `88c46daa0fcf03789775c68409f2660ce87e5f2d` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/USER_DECISIONS.md](USER_DECISIONS.md) | `d81769f8c63ff3413f9aa5da43aaa20de47664c8` | FROZEN | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |
| [docs/implementation/changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | FROZEN / ACCEPTED / INCORPORATED | `47dd79e1556696bf6ccd95fe5a4e0b043026f1b2` |

本 manifest 是 publication metadata，不列入自身冻结正文集，不引用尚未存在的 publication commit 自身 SHA。

## Verified invariants carried into publication

- WU 定义：44/44。
- Requirement Mapping：73/73 唯一 Requirement ID，每项恰好一个 primary WU。
- Dependency DAG：100 条唯一 direct edge，无环，44 个节点均从 WU-001 可达。
- WU-010 / WU-011 与 authoritative starting main 的对应完整语义逐字一致。
- TEST-06 A–T 完整，Gate1→9 顺序与独立授权边界不变。
- UDR-004 保持 `USER_DECISION_REQUIRED / UNRESOLVED`；未设置 retention 默认天数。
- Retention / GC 尚未实现；market collectors 尚未实现。
- Publication 不代表任何 release/source/deployment Gate PASS，也不代表 server deployment authorization。

## Freeze policy

普通 implementation WU 不得修改上述 Plan V2 冻结正文，也不得在普通实现提交中顺手修改产品、架构或实施计划冻结权威。

后续若需要改变 WU scope、dependency、Requirement primary mapping、Gate 顺序、WU 拆并或验收标准，必须创建独立 Implementation Plan Change Request；若同时影响产品或架构，则分别执行对应 BCR / ACR。各权威层的变更不得混入普通业务实现提交。

## WU execution authority at publication

以下是 publication integration 时点的授权快照；后续每个 WU 的当前事实以 `docs/DEVELOPMENT_STATUS.md` 及其独立测试/review/integration evidence 为准。

本 publication 本身不替代用户执行授权。用户已于 2026-10-12 给出按本冻结计划持续推进的 standing execution authorization；该授权只在每个 WU 的前置依赖、独立 review 与集成条件满足后作用于当前 WU，不跳过冻结 scope、测试、review 或 Gate。

Current authorized Work Unit after Plan V2 publication integration: `WU-010`

WU-001..009: `INTEGRATED / COMPLETED`

WU-010: `AUTHORIZED / NOT STARTED`（在 publication integration 后开始）

WU-011..044: `PLANNED / BLOCKED BY PREDECESSORS / NOT STARTED`；前置 WU review / integration 通过后，在 standing authorization 下按 DAG 继续。

Server deployment: `NOT AUTHORIZED`

Publication 已核验并集成。后续按冻结 DAG、standing execution authorization 与当前 DEVELOPMENT_STATUS 接续；不可将持续执行授权视作 Gate9 server deployment authorization。
