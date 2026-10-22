# IPCR-016 — SOURCE05 strict-v2 minimal implementation candidate

> **For agentic workers:** Use superpowers:executing-plans inline; one fresh independent whole-branch security review after the complete targeted matrix.

Status: `CANDIDATE / NOT PUBLISHED`. Target: `IMPLEMENTATION_PLAN_V17`; published predecessor: V16. Base main: `afb0bd238e14b01ad6617cad643a9aa201e4bab2`. Architecture authority/spec: [ACR-019](../../architecture/changes/ACR-019-source05-exact-newissue-schema-security-extension.md)。Owner 已明确授权 governance + implementation candidate；不要求或执行 main publication。

**Goal:** 使用既有安全结构元数据增加 exact newIssue validation，保留 cash/v1 合同和业务隔离。

**Architecture:** 同一 pure validator 按两个固定版本选择独立 pinned resource；v2 只新增 newIssue OBJECT 和唯一 exact K02 path。当前 wire validator 绑定 v2，raw provenance 版本 2 与历史版本 1 严格并存；不改 storage/network lifecycle。

**Tech Stack:** 既有 Python 3.13 / Django / pytest / SQLite / Linux 验证环境；不加依赖。

## Global constraints / review focus

无 live request；不使用原 live validation DB；synthetic only。无 BCR / Product / Frontend / WU DAG 变化，21/44；SOURCE05 NOT_PASS，WU017 NOT_IMPLEMENTED。不改 v1 resource、transport/network/coordinator、BodyStore/intent lifecycle、retention/pins、models、历史 migrations 或 adapter projection。

重点复核：v1 历史证据与 current v2 不可交叉绑定；newIssue 两行逐字段 exact 类型/NULL/长度与嵌套；两个 exact K02 例外无 normalization、全量 value scan 不 short-circuit；newIssue 与 issuerAcct 不泄漏到 DTO/log/业务；所有受保护 runtime blobs 不变。测试分别覆盖历史/current source 共存、逐字段 mutation、两列表敏感值、纯 newIssue/cash混合 adapter、base diff。

## Task 1: Governed exact contract

Files: ACR-019、本 IPCR、`docs/work-units/SOURCE05-newissue-structural-metadata-20261021-v2.json`。

Consumes: 已有 metadata bytes/hash、Owner 精确授权。Produces: 无字段值的 frozen metadata，供 tests 和 resource 推导。

- [ ] 校验 metadata SHA256、55 paths、110 occurrences、2 OBJECT 和 issuerAcct exact STRING/non-null/11。
- [ ] 创建最小候选治理与本计划；不更新 published manifests/status。Expected: metadata identity PASS，governance docs-only commit。

## Task 2: Test-first exact validator and binding

Create: `backend/tests/collector/test_source05_strict_v2.py`、`backend/pam/market/data/source05-shape-v2.json`。Modify: `source05_security.py`、`official_profiles.py`、`registry.py`、`adapters/chinabond_abc.py`（仅绑定/provenance guards），必要 current-version test expectations；新增 `migrations/0018_source05_strict_v2_binding.py`，仅 version/validator insert predicate，历史0017不改；`test_source05_v2_binding_migration.py` 验证 upgrade/data/其余trigger不变。

Consumes: Task 1 metadata、unchanged v1 profile。Produces: unchanged `validate_source05_response(...) -> SecurityResult` API，固定 v1/v2 dispatch；current binding v2、raw version2、historical raw1/v1 exact validation。

- [ ] 先写 v2 positive、immutable history、adapter isolation tests；运行 `python -m pytest tests/collector/test_source05_strict_v2.py -k 'two_rows or raw_versions or never_projected' -q`。Expected: 在 v1-only gate/current binding 上 FAIL（非 import/setup 错误）。
- [ ] 从 metadata 逐字段生成 v2 resource；v1 cash/root/scalars 保持逐项相等；独立 SHA256 pin；增加仅 v2 的 newIssue path；保留全量扫描。
- [ ] 最小前瞻绑定/provenance guards；historical raw1/v1 保持 clean/recovery 可读，不重写已有数据。最小前向绑定迁移同步 SQLite guard，只允许 source1/v1、source2/v2；测试证明所有 lifecycle trigger SQL 原样。Expected: 上述 minimal tests GREEN。
- [ ] 覆盖所有 required newIssue fields missing/type、STRING max、wrong nesting/path、NULL/type/length/pattern/decode、其他 K02、完整敏感值、cash drift、v1 非空 newIssue 仍拒绝、empty newIssue 仍接受、结果无字段值；adapter 只 cash、无 Observation/quote output。
- [ ] 开发只运行失败相关的 minimal tests；完成后 commit。Expected: local minimal PASS，protected runtime diff 为空。

## Task 3: One final matrix, independent review, one full backend

Files: 无新增 production behavior；执行证据保存在独立私有工作目录，不发布未准入状态。

Consumes: Task 2 exact commit/tree。Produces: 可审阅 candidate HEAD、fresh targeted/review/full receipts。

- [ ] 一次完整 SOURCE05 matrix：`python -m pytest tests/collector/test_source05_security.py tests/collector/test_source05_strict_v2.py tests/collector/test_source05_v2_binding_migration.py tests/collector/test_raw_evidence_spec.py tests/collector/test_chinabond_abc_adapter.py tests/collector/test_body_write_intents.py tests/collector/test_body_write_publication.py tests/collector/test_body_write_recovery.py tests/collector/test_body_store_audit.py tests/collector/test_body_pins.py tests/collector/test_body_intent_migrations.py tests/collector/test_official_transport.py tests/collector/test_source_refresh_policy.py -q`。Expected: PASS / exit0；记录 actual collected/passed/skipped。
- [ ] fresh independent security reviewer 检查 BASE..HEAD、ACR/IPCR、metadata 与证据；解决 material findings。Expected: 0 material findings。
- [ ] review 不改代码后，在隔离 Linux synthetic test DB 对最终 runtime tree 运行一次 `python -m pytest -q`。Expected: PASS / exit0，完整 collected/passed/failed/errors/skipped receipt；不得重跑 full。
- [ ] 核对 protected blobs、main/origin main=BASE、candidate clean，记录 FINAL_CANDIDATE_HEAD。Expected: candidate only，no main merge/push、no live、SOURCE05 NOT_PASS / WU017 NOT_IMPLEMENTED / 21/44。

到此停止，返回 Owner 做 strict-v2 integration/admission 决定。checkbox 是执行前计划，不是已完成声明；实际完成证据以候选 commit 和本轮回执为准。
