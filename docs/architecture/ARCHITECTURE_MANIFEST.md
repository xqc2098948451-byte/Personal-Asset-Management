# 架构基线冻结清单

项目：Personal-Asset-Management

Repository: `xqc2098948451-byte/Personal-Asset-Management`

Repository ID: `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`

Governance mode: `MANUAL_GIT_GOVERNANCE`

Framework integration: `SUSPENDED_DUE_TO_BOOTSTRAP_DEADLOCK`

Framework evidence: `ARCHIVED_BOOTSTRAP_GOVERNANCE_EVIDENCE`；不修改STATE，不制造Framework授权对象。

GPT decision: `ARCHITECTURE_BASELINE_V2 — FINAL INDEPENDENT REVIEW PASS`

Freeze work verification: `ARCHITECTURE_BASELINE_V2 FREEZE WORK VERIFIED / PUBLICATION COMMIT AUTHORIZED`

Publication verification: `PENDING GPT VERIFICATION`

## Reviewed architecture chain

- Initial ACR candidate: `5e97dac0590ed8b099d11ce6644493d48017680e` — `docs: define rolling market data retention architecture`
- Independent-review correction / reviewed semantic HEAD: `f159bc7f3bf18c4aaaf4751677ba68821a90b2dd` — `docs: tighten retention integrity and lifecycle boundaries`
- Architecture V2 Freeze Work Commit: `1fa3e58695436987b9c9b8dec66db1dfb2368253` — `docs: finalize architecture baseline v2`
- Freeze Work parent / pre-work HEAD: `f159bc7f3bf18c4aaaf4751677ba68821a90b2dd`
- Authoritative main at publication work: `234d0888aad8786b2e1f024b87d15e8736566f2c`；本次只推送feature branch，不合并main。

## Immutable Architecture V1 lineage

- ARCHITECTURE_BASELINE_V1 Freeze Work: `40ac128992fcc1d756534fae35723ed394db5a61`
- ARCHITECTURE_BASELINE_V1 Publication: `0b5eb32cfec2cdcbef0d4dc2fbaac8d0a2f53ca7`

原V1正文及发布记录由上述immutable Git提交保留。本V2 manifest区分新增冻结正文和原V1不变继承正文，不改写既有发布历史。

## Architecture V2 frozen body set

Frozen architecture file count: `24`（README、13份编号架构文档、9份ADR、ACR-001）。

Classification: `13 V2_CHANGED / 11 V1_INHERITED_UNCHANGED`。

全部24个文件在V2中均为FROZEN；下列SHA为Git blob object ID，不是文件SHA-256。所有blob均核对V2 Freeze Work Commit `1fa3e58695436987b9c9b8dec66db1dfb2368253`。V2变更正文origin为该freeze work；继承正文origin为V1 Freeze Work `40ac128992fcc1d756534fae35723ed394db5a61`，在V2 freeze work中仍是同一blob。

本manifest是publication metadata，不计入自身冻结正文集，不引用尚未存在的publication commit自身SHA。Publication Commit仅修改本manifest和DEVELOPMENT_STATUS，不修改24个已固定正文。

### V2 changed frozen blobs — 13

| Path | Git blob SHA | V2 frozen status | Decision status | Origin / freeze work commit |
| --- | --- | --- | --- | --- |
| [docs/architecture/README.md](README.md) | `a2d339cb6f3c9b1ec70bca7402c90bb1a5320388` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `f5237e18771ced6f4159f6ba378d4d9a0b6316c2` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `cd7a352d71a48328b62c3c81d22badb39e4505f2` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/03-database-design.md](03-database-design.md) | `9e620a1eed333f43739961ae327d04fb034f91b7` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `09fb315b1ddffcccd67fce2779b80fc45e377af1` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `72cef5bf31a15de29f64c01cd7789d2fa5187885` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/09-security.md](09-security.md) | `54dd49aec069bd8ca30a3400c1271233862bba0e` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `a096927821391c0e0ca01247c1fbb196284a97d4` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `463afeb285fe58d31febd50a131260a49abc8fe6` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `73ddddb76cf94df59da1786dee3a9ac7a2e18c4a` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `91b122e2477671a04672547526e7941280e28899` | FROZEN | — | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | FROZEN | ACCEPTED / INCORPORATED | `1fa3e58695436987b9c9b8dec66db1dfb2368253` |

### V1 inherited unchanged blobs — 11

以下11个文件从ARCHITECTURE_BASELINE_V1不变继承到V2，保留原blob及原freeze origin；九份ADR的决策状态均保持ACCEPTED。

| Path | Git blob SHA | V2 frozen status | Decision status | Origin / freeze work commit |
| --- | --- | --- | --- | --- |
| [docs/architecture/04-api-design.md](04-api-design.md) | `4e66f505535990096af0c22ab5984c349acc9653` | FROZEN | — | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `a0d909ae9304d4b8124749e5ebc4af66d217928e` | FROZEN | — | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `d88451cfb1568c295c5b7319b5ca7a7a20670f7b` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8995818c85ff70dca3228e26a991e73d2922e1ae` | FROZEN | ACCEPTED | `40ac128992fcc1d756534fae35723ed394db5a61` |

## 冻结与变更规则

- 普通implementation commit不得修改上述24个Frozen Architecture Baseline正文，无论其来源为V2变更还是V1继承。
- ACR-001是ARCHITECTURE_BASELINE_V2的ACCEPTED / INCORPORATED架构变更记录，其正文同样FROZEN。
- 后续架构变化必须创建独立Architecture Change Request，独立批准和复核，不能混入普通业务实现提交。
- 产品业务规则、产品边界、前端业务规则或冻结需求的变化仍须走[项目治理GOV-03](../PROJECT_GOVERNANCE.md#gov-03-baseline-change-process)的Baseline Change Request；ACR不能替代BCR。
- 九份ADR保持原V1已接受决策并不变继承到V2；ACCEPTED不表示实现已完成、依赖已安装、runtime已验证或server deployment已授权。
- 本publication只记录架构冻结事实，不表示retention/GC或market collectors已实现，不声明部署Gate通过，不授予任何Work Unit或server deployment权限。
- Frozen Product文件、产品BASELINE_MANIFEST、docs/implementation/**、.gpt-codex/**、投资框架和code/tests/locks保持不变；Framework集成继续暂停，历史证据不作为新授权。

## 当前项目阶段与停止点

Implementation plan: `IMPLEMENTATION_PLAN_V1 / FROZEN`

Implementation Plan amendment: `AMENDMENT REQUIRED FOR ARCHITECTURE_BASELINE_V2 BEFORE NEXT WORK UNIT`

Implementation progress: `WU-001 through WU-009 INTEGRATED`

Current authorized Work Unit: `NONE`

WU-010: `NOT AUTHORIZED`

Server deployment: `NOT AUTHORIZED`

当前事实状态见[DEVELOPMENT_STATUS](../DEVELOPMENT_STATUS.md)。本轮不修改Implementation Plan；后续retention相关amendment必须是单独、经复核的变更。

Next action: Return ARCHITECTURE_BASELINE_V2 publication to GPT for verification. After verification, prepare a separate Implementation Plan amendment for ACR-001 impacts. Do not merge main. Do not amend Implementation Plan yet. Do not begin WU-010.
