# BCR-003 — 当前有界来源、自动刷新、机器维护与精确授权

Type: `BASELINE CHANGE REQUEST / DOCS ONLY`。Candidate: `PRODUCT_BASELINE_V4 / NOT PUBLISHED`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。Authoritative starting main：`508e325425c84b046af25fc1543e0a10cd9e658f`。

Authority：用户 2026-10-15 `GOVERNANCE / WU FREEZE WAVE` 明确授权必要 frozen / protected 项目治理文件的变更、独立审查、冻结及普通发布。原始指令 SHA256 `e3799acb695ca01d90aff24a6e48eb10a9e474eb3e5ba5a0d5e99666fd52fb3c`。本授权仅覆盖治理冻结，不含 runtime、来源探测、scheduler / cleanup、服务器操作或下一 runtime 波。

## 冻结前实际影响

在 baseline 编辑之前，只读核验 starting main 与 origin/main 一致、clean worktree、59 frozen bodies（Product 7 + Architecture 35 + Plan 17）且 blob mismatch=0；现有 44 WU、73 唯一 primary requirement、DAG table / Mermaid 均 100 直接边且集合一致。完整原文影响清单保存在仓库外 `D:/Asset Manage/governance-freeze-evidence-20261015/impact-inventory.md`、`impact-inventory-detailed.json`、`impact-inventory-mechanical.json`，绑定该 starting main。编号通过现有 manifest 与全部 Git 历史 paths 核验：BCR 最大002、ACR 最大012、IPCR 最大009；本次分别使用003 / 013 / 010。

实际冻结正文没有明确写“证明无限未来持续可用”，也没有规定正常操作必须手动刷新。MD-03 明确 initial cadence 可调，JOB-02 也已说明运维 cadence 可配置；失败保留旧有效数据及追加历史同样已有基础。真实缺口是 terms / recurring-use 准入缺少明确当前有界含义、自动刷新尚未作为正常产品模式明确冻结、统一可替换 adapter 合同及维护架构 / 部署前验证缺失。GOV-03 已允许用户批准后 BCR 改冻结基线，不是永久不可改变；需要补充三类修改权限、精确 scope override 与明确 authority 顺序。本变更前瞻澄清 / 补齐要求，不虚构删除旧有明确规则，也不改历史记录。

## 当前来源、基金范围与正常运行

新工程准入名称为 `CURRENT_SOURCE_USE_ADMITTED_FOR_V1`：按当前已知条件、有界用途、当前数据可得 / 可验证 / provenance、无访问绕过、无当前明确禁止、可替换 adapter、可配置自动刷新和 fail-safe snapshots 验收。不要求来源永久不变或无限未来可用；当前 / 将来明确禁止仍优先，停止受影响用途并保留最后有效 snapshot。用户有界风险接受不冒充来源明示许可。ChinaBond 非商业私有用途、Option A 与现有 transport / schema / source-budget / BodyStore / 业务门槛不放宽。

EQ-003 保持 BCR-002 固定官方快照范围、五分类与双 evidence_basis、成功当前官方检查条件。当前 CSRC《公募基金产品索引（截至20260630）》的 cutoff 2026-06-30、官方发文字段2026-07-19、网页 PubDate / generated 2026-08-22 19:47:19 分开。发现方法明确为官方 QDII-first 精确代码交集 → 合法目标 / ETF 联接 → 完整所需场外份额向量；简称“QDII”或全球混合基金 benchmark 引用不是目标资格。EID 是高优先级官方法律 / 披露 adapter 候选，不替代管理人当前自身直销事实、不将其页面结构固化进业务域。

基金 NAV 依正常披露周期最新有效官方值，无日内实时要求；nav_date / published_at / fetched_at / source_id / snapshot_version 分开，披露持仓保留报告日、不当作实时持仓。公开外部数据以自动低频刷新为正常模式，客户不依赖手动刷新；cadence 为运维配置，可依真实观测在冻结 ceiling 内调整，不改变 Product baseline。既有 08–19 / ≤1 opportunity 每小时 / ≤12 每日与更严格 source / host / backoff 限制保留为 ceiling，而非请求目标。snapshot 失败保留原有效版本 / 日期和真实状态，缺失不当零，历史按当时数据 / StrategyVersion / 状态保存、更正仅追加。

## 权限与机器维护

GOV-06 / GOV-07 将当前规则分成 `MUTABLE`、`PROTECTED_FROM_AUTONOMOUS_CHANGE`、`HISTORICAL_IMMUTABLE`。精确当前用户授权可以前瞻改变指定 protected 项目项，须影响分析 → 变更记录 → 版本 → 独立审查 → freeze / publication；实施若适用还须另有范围授权、必需测试与普通集成。授权不扩张到全部规则，不改历史，不越过更高层平台 / 安全 / 法律约束。

正式机器维护 artifact 为 [MD](../architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md) / [YAML](../architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml)。版本化覆盖系统 / 代码 / 领域 / 来源 / 数据流 / freshness / snapshot-storage / scheduler-config / tests / recovery / topology / workflow，并区分实际、计划与 TBD；不保存 secret。未来实质 runtime / topology 变化须更新。

新增 `OPS-DEPLOY-002` 为 WU-044 部署前额外硬条件：按届时 exact integrated main 和最终 topology reconcile，核验模块路径 / source adapter registry / scheduler-config / deployment topology，fresh independent architecture-security-maintainability review 零实质问题后 `FROZEN / PUBLISHED`；实质过时即 readiness 失败。WU-040 提供 map / reconcile，WU-041 验证，WU-044 部署前再绑定 fresh 证据。保留 WU-043 前置、44 节点 / 100 技术边、Gate1..9 全顺序及用户 Gate8 / 独立 Gate9；不新增 WU-045。当前合同冻结与最终部署前现时核验是不同证据，当前不宣称后者完成。

## 需求、文件与继承

六个新 ID（已核验未占用）：SYS-011 scoped authority；OPS-008 current-use；OPS-009 normal automatic / configurable cadence；OPS-010 adapter / snapshot；EQ-010 NAV / disclosed-holdings dates；OPS-DEPLOY-002 machine maintenance gate。旧 73 稳定 ID 不删不重编号，合计79；EQ-003 追加前瞻发现方法。战略区间 / 容忍带、双状态、无交易 / 无账户登录、人工账户确认、两可购 evidence_basis 与当前事实证据要求不变。

Product V4 共8正文：PROJECT_GOVERNANCE、BUSINESS_BASELINE、PRODUCT_BOUNDARIES、REQUIREMENTS_TRACEABILITY 四份 changed；本BCR一份 new；FRONTEND_BASELINE 与旧 BCR-001 / BCR-002 三份 inherited。Frontend V3 未改变客户字段 / 状态 / 导航 / 工作流，无需提升版本，前端业务实现不动。旧 published Product V3 正文及 manifest 保留于 starting main 精确 Git 引用。

Architecture 另以 [ACR-013](../architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md) / V14，Plan 另以 [IPCR-010](../implementation/changes/IPCR-010-current-use-refresh-maintenance.md) / V11 对齐；各记录须各自精确独立审查并有自己的 manifest / review / publication 绑定，不能由本 BCR 自动认定已生效。本 docs-only 波允许在所有 scope 审查均零实质后，以同一 metadata-only publication 原子发布三个受影响 manifest，再普通 main 集成；逻辑 change records 和审查边界仍独立，不在阶段间实施 runtime。

## 审查、发布与停止

本 Work 不含 runtime，验证范围为精确 diff / 旧ID保持及79总数 / links-anchors / traceability / frozen inheritance / DAG / manifests / Git diff-check；runtime tree 不变不跑无必要完整 backend 回归。1946 PASS 仅属于旧 backend tree `ccccfc77c8c7a7dc78e59707830e12bdd15d677d` 的历史证据，不称本波新运行。

精确 Work → fresh independent review 零实质问题 → freeze → metadata-only Product publication → 普通 main 集成 / remote / frozen blob 核验；publication 不修改受审正文，不引用自身 / 未来 SHA。Architecture / Plan 对齐全部完成后返回本波冻结包并停止，不自动恢复运行开发。

SOURCE-02 / SOURCE-05 继续 `NOT_PASS`。SOURCE-02 完整官方 QDII / target / shares 与当前事实仍有缺口；SOURCE-05 transport / BodyStore 仍 `NOT_ADMITTED`，10 REQUIRED_BLOCKING、cycles0、TIME_ONLY_UNZONED 不变。全部三个 STOP transport root（含最新 Work `59d11fa5cc9578b16ae37e64aaaf5ca679715cff` / backend `1615f002fd05c9b3cd991cc58100077f566e4409`）及全部 FAIL / receipts 原样保留，本波不建新 root。WU-014 / 016 / 017 / 020 未实施，020 `NOT_ELIGIBLE`；031..038 formal Figma `HOLD`。scheduler / cleanup `DISABLED`，Release / Deployment `NOT_PASSED`，Gate8 / Gate9 `UNCLAIMED`，server `NOT_AUTHORIZED`；`.gpt-codex/**` 不改。
