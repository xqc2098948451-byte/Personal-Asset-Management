# ACR-018 — BodyStore durable write-intent and crash reconciliation lifecycle

Status: `CANDIDATE / NOT PUBLISHED`. Target: `ARCHITECTURE_BASELINE_V19`; published predecessor: `ARCHITECTURE_BASELINE_V18`. Base main: `3b0dfd081811c91ef1e3659966bbbbcb4550039e`. Date: 2026-10-20 (Asia/Shanghai).

Authority: Owner 的 SOURCE-05 / WU-012 BODY STORE DURABLE WRITE-INTENT + ORPHAN RECOVERY GOVERNANCE 决定。配套 [IPCR-015 / Plan V16](../../implementation/changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md)。本轮仅 docs/governance；不创建 model/migration，不实施 runtime，不发布 manifest，不合并或 push main。Product V7 / Frontend V4 原样继承，`NO_PRODUCT_SEMANTICS_CHANGE / NO_BCR_REQUIRED`。

## 1. 问题、范围与当前状态

已确认 `STOP_BODYSTORE_ORPHAN_LIFECYCLE_DESIGN_GAP`：现有 `backend/pam/market/evidence.py::archive` 调用唯一 `BodyStore.write` 后才提交 metadata。metadata rollback 或 durable file write 后、RawBody / RawMarketEvidence / pin publication 前 process interruption，可留下 content-addressed final file，而三类 DB 记录均为 0；现有 retention 无法发现、保护、治理该 physical orphan。

`ORPHAN_ROOT_CAUSE=FILESYSTEM_BODY_CAN_BECOME_DURABLE_BEFORE_ANY_DURABLE_GOVERNANCE_IDENTITY`。本变更是 WU-012 shared evidence/storage foundation 的 forward architecture correction，不否定旧 WU-012 当时 tests/acceptance，不改写历史 STOP、FAIL、ACR-017 或 IPCR-014。未来新 admitted source raw writer 必须采用本 lifecycle；既有 admitted sources 不在本 docs wave 静默迁移或改变行为。

本候选不授予准入；当前状态精确继承指定 base：

| Key | Value |
| --- | --- |
| GENERIC_OFFICIAL_SOURCE_TRANSPORT_STATUS | ADMITTED |
| PRODUCTION_TRANSPORT_STATUS | ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1 |
| BODYSTORE_STATUS | NOT_ADMITTED |
| SOURCE05_STATUS | NOT_PASS |
| WU017_STATUS | NOT_IMPLEMENTED |
| WU020_STATUS | NOT_ELIGIBLE |
| PROJECT_PROGRESS | 21/44 |

仅 storage lifecycle architecture / 实施顺序改变；BOND-005、SOURCE05 field provenance、策略目标、用户界面及 Product/Frontend 正文不变。79 Requirement IDs、44 WU、100 direct DAG edges 不变，无新增 WU/dependency。

## 2. 冻结顺序与 pre-write gate

正式采用 `DURABLE_PREWRITE_INTENT + RECOVERY_TO_PUBLICATION + FAIL_CLOSED_INTEGRITY_HOLD`：

`VALIDATE → DURABLE INTENT → BODY WRITE → ATOMIC PUBLICATION`。

1. 已准入 transport 成功返回 exact response bytes。
2. 核对 exact registered profile/version、source、method/host/path、explicit request context 与 request identity。
3. strict SOURCE05 schema/security validator PASS，sensitive scan PASS；保留既有 exact issuerAcct 例外范围及禁止业务使用约束。
4. 验证 exact response SHA256、MIME、size、transport captured_at UTC。
5. 在短 DB transaction 持久化 `PREPARED` intent，所有恢复所需 provenance 已 durable。
6. intent transaction commit 确认成功后，才允许开始 filesystem side effects，包括本操作的目录/temp/target 创建及第一字节写入。
7. 唯一 `backend/pam/market/evidence.py::BodyStore.write(exact bytes)`：file fsync + atomic replace + exact readback SHA256/size/path integrity PASS；目标平台需要的 directory durability 也须在未来实现验证中证明，不以 readback 代替持久化证明。
8. 一个 atomic DB finalization transaction 完成 §5 全部效果。
9. commit 成功后才是 accepted stored evidence；return 本身不构成 acceptance。

核心 invariant：`EVERY BODY FILE CREATED BY THE ADMITTED WRITER MUST HAVE A DURABLE PREWRITE INTENT BEFORE THE FIRST FILESYSTEM BYTE IS WRITTEN`。physical file 可暂时没有 RawBody，但至少有 durable PREPARED intent。intent commit 失败/结果未知时不得写 filesystem，须先通过 durable identity 确认既有事务结果；不能猜测成功。无效 response 必须 `0 intent / 0 filesystem / 0 RawBody / 0 RawMarketEvidence / 0 pin`，不得 intent 后再 validator。

## 3. 通用 RawBodyWriteIntent 与 request identity

允许新增概念模型 `RawBodyWriteIntent`（具体命名遵项目惯例），归 WU-012 shared foundation；SOURCE05 本波未来首先消费。它不存 body，不是新 BodyStore 或新 retention engine。`SINGLE_GENERIC_BODY_STORE=YES / WU012_BODY_STORE_REUSED=YES / SECOND_GENERIC_STORE=PROHIBITED`。禁止 Source05BodyStore、GenericBodyStoreV2、第二 content-addressed root/store。

最小持久字段必须足以脱离进程内对象独立审计、恢复：

| 字段组 | 最低内容 / 约束 |
| --- | --- |
| identity | intent_id（独立稳定身份）；source identity；同一 intent 的恢复/重试不得制造第二份 publication |
| profile / validator | profile_id、profile_version、validator_binding（精确版本）；创建前 PASS 的验证身份/证据绑定，不将 future schema 当已批准 |
| request | HTTP method、host、path、request_sha256、explicit request context；SOURCE05 至少 explicit quotationDate |
| response | response_sha256、expected body size、MIME；hash/size 为 exact bytes 的预期值 |
| time | transport captured_at UTC、prepared_at UTC；不得用恢复时刻覆盖 capture provenance |
| lifecycle | state；published evidence identity（publication 前 nullable）；适用的 terminal/reconciliation reason 与审计关联 |

provenance/预期内容字段创建后不可变；合法 state/linkage 只通过受控事务转换，不允许任意 ORM 更新绕过 guard。published evidence identity 一对一绑定本 intent，Evidence 反向关联必须唯一且一致；response hash 在 intent 中**不唯一**。N intents 可共用一个 hash，各自 provenance 不合并。

SOURCE05 exact identity 为 `CHINABOND_ABC_0002` / profile version `1` / validator `S05-REAL-OBSERVED-STRICT-v1` / `POST` / `www.chinabond.com.cn` / `/dbiw/getCashAndNewIssueBondQuotation`。七字段恰好 quotationDate、traderCode、bondFeature、bondNameAbbr、remTerm、sortInfoForFirstTab、sortInfoForSecondTab；traderCode=0002，其余固定值/值域继承 registry。request SHA256 必须直接基于 `backend/pam/market/official_profiles.py::RegisteredProfile.request_body(explicit quotationDate)` 的 exact deterministic bytes，与 transport 本次发送身份一致；禁止 hash dict repr、unordered object 或重新序列化另一格式。explicit context 是查询上下文，不自动成为 normalized quote_date；ACR-017 的五条件日期及其它业务 provenance 不变。

不得持久化 auth、cookies、tokens、secret material 或 issuerAcct business identity；intent 不包含 issuerAcct 字段/值，不把该字段用作 identity/join/业务输出。raw bytes 仍只受既有 exact-v1 私有 evidence 例外及安全/terms 合同约束，本 ACR 不扩大允许保存的响应范围。

## 4. 最小状态机与协调

| State | 含义 / 合法转换 |
| --- | --- |
| PREPARED | validator 已 PASS、provenance durable，filesystem publication 未完成或完成状态未知；可受控转 PUBLISHED / CLOSED_NO_BODY / BLOCKED_INTEGRITY |
| PUBLISHED | §5 同事务完成，精确 evidence linkage 存在；重复 finalization/reconciliation 为 idempotent no-op，不重复 evidence/pin |
| CLOSED_NO_BODY | 显式 reconciliation 确认 no file 且无 RawBody / published evidence 后审计关闭；不授权再写，重试新操作须重新通过 gate |
| BLOCKED_INTEGRITY | hash/size/path/link 或 DB/reference reality 不可证明；nonterminal integrity hold，继续治理/保护 hash，STOP，不自动恢复、重写、发布或删除 |

不新增 WRITING / FSYNCING / RENAMING 等 crash timing 状态。CLOSED_NO_BODY/PUBLISHED 为正常终态；BLOCKED_INTEGRITY 不视为已释放的终态。解除 integrity hold 需要后续明确、受审的 reconciliation 决定，本 V1 不提供自动解封路径。

未来实现必须让相同 hash 的 writer、explicit reconciler 与 existing retention service 共享可证明的协调边界：短 DB 事务重查 state、body availability、references 和 generations；覆盖 filesystem 操作间隙的互斥/等价 fencing 必须在 crash/restart/concurrency tests 中证明。进程锁可作为协调机制，**PID 是否存活不是 lifecycle 判据**。不能仅凭时间/一次 no-file 观察关闭仍可能写入的 active intent。

reconciler 只有在与 writer 串行化、确认无合法在途写入后，才可 CLOSED_NO_BODY；writer 在第一 filesystem side effect 前和 finalization 内必须重查自身 intent 仍 PREPARED。不能出现 reconciler 先关闭、旧 writer 随后创建无 nonterminal identity 的文件。相同边界禁止 GC 在 PREPARED/hold 存在时删除目标；读取审计与 concurrent write/publication 也须取得一致视图，不能把合法短暂状态误判成 untracked。

## 5. normal path / atomic publication

intent PREPARED commit → BodyStore.write → exact SHA256/size/path 验证 → 一个短 DB transaction：

- create/get 唯一 shared RawBody，验证 identity/size/availability 与 filesystem 一致；PRUNING 阻断，PRUNED 的重建只能复用 existing guarded lifecycle，不能直接覆盖状态或绕过 prune coordination。
- create 本 intent 的 RawMarketEvidence，保留 exact source/request/capture provenance；需要的字段可经 intent linkage 审计，不按 body hash 折叠 evidence。
- direct body pin：`SOURCE_VALIDATION / durable=True / target_kind=body`，owner / reference 见 §7。
- bind exact intent → published evidence（包括 pin/validation artifact 的可审计关联）。
- mark intent `PUBLISHED`。

以上必须同一 atomic transaction / 同一 commit。禁止 RawBody 已提交但 Evidence 未提交、Evidence 已提交但 validation pin 未提交、intent=PUBLISHED 但 evidence/pin 不存在。失败全部回滚，本操作 intent 仍 PREPARED；若 RawBody 原由其他成功操作创建，它及其 evidence/pin 不受本次回滚影响。file 可以存在并由该 intent 治理，后续恢复 publication。未知 commit outcome 通过 intent 稳定身份查询，不盲建第二份。

normal 与 recovery 复用同一个 idempotent finalizer；幂等键是 intent identity，不能是 response hash。PUBLISHED no-op 核验已保存 linkage 一致；缺失/矛盾不得静默补新 evidence 或宣称成功，合法后续 pin release 则须具有 §7 的审计记录。

## 6. explicit recovery / root audit matrix

正式策略 `RECOVERY_TO_PUBLICATION`，不是 blind delete。PREPARED 创建前已经验证 exact transport/request/schema/security/hash/MIME/size/UTC；恢复时 exact bytes 与 durable hash 一致，才证明它是原先已验证内容。恢复仅完成 durable raw evidence publication，不重新猜业务语义、不重新下载、不归一化 Observation，也不自动批准 SOURCE05。profile/validator 历史绑定及完整 provenance 必须可核验，缺失/不一致 fail closed，不猜当前版本。

| Durable / physical reality | 必须动作 |
| --- | --- |
| PREPARED + no final file + no RawBody / published evidence | 在 §4 安全协调和 explicit reconciliation 中审计 CLOSED_NO_BODY；无 destructive file action |
| PREPARED + final file + exact hash/size/path/link PASS | 与 normal path 相同 idempotent atomic finalization → PUBLISHED |
| PREPARED + valid existing shared RawBody(PRESENT) / file | 验证 shared body 和自己 provenance，发布自己的 Evidence + pin → PUBLISHED |
| PREPARED + corrupt/hash mismatch/size mismatch/symlink/reparse/hardlink/path escape 或 integrity unknown | BLOCKED_INTEGRITY；no overwrite / no delete / no redownload / no publication |
| PREPARED + missing file 但 RawBody(PRESENT)/published references 存在，或 PRUNING/其它矛盾 | integrity/coordination STOP；不得 CLOSED_NO_BODY 掩盖 missing PRESENT，保留治理身份 |
| PUBLISHED | 幂等 no-op，不增 Evidence/pin，不覆盖 capture provenance；矛盾按 integrity STOP |
| CLOSED_NO_BODY | 幂等关闭，不写文件；若发现异常文件/reference 则 integrity STOP |
| BLOCKED_INTEGRITY | 保持 hold，等待明确受审处置，不能 TTL/PID 自动清除 |
| untracked final hash file | UNTRACKED_BODY_INTEGRITY_FAILURE；admission / reconciliation STOP，no auto delete |
| unexpected / crash-left temp artifact | TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION；不作为正式 hash target 自动发布，本 V1 不自动 destructive cleanup |

global storage invariant：physical content-addressed body 若存在，必须至少有 RawBody / RawMarketEvidence 治理身份，或 nonterminal durable intent（PREPARED / BLOCKED_INTEGRITY）。legacy accepted bodies 有原 DB 身份即可，不伪造历史 prewrite intent。发现无身份文件只报 integrity failure，不补造已验证 provenance。

允许新增 read-only/fail-closed BodyStore root audit primitive：只枚举受控 hash paths、检查路径形状、真实 link/path 安全与 hash、交叉核验 RawBody 或 nonterminal intent；发现 unexpected temp/非预期路径记录失败，不 follow link/逃逸根、不删除未知 artifact。root audit 不创建/修改文件，不自动收编 untracked body，不能成为 cleanup scheduler；admission/reconciliation 的未知或失败必须 STOP。

## 7. direct raw-body pin 与 retention

当前 `pin_inputs(... require_body=True)` 要求 normalized Observation；pre-WU017 不得伪造 Observation。允许 WU-012 新增概念 `pin_body(...)`，直接保护已验证 RawBody identity，复用 **RetentionPin、ProtectionOwner、PIN_CLASSES、existing retention generations、PinRelease / existing release transaction**；不创建第二 pin table/engine。

SOURCE05 finalization 必须原子建立 `pin_class=SOURCE_VALIDATION / durable=True / target_kind=body / owner=SOURCE05_SOURCE_VALIDATION`（规范等价名可用）。reference 精确绑定 source/profile/version/validation artifact scope 和自己的 intent/evidence；不得设自动 expiry 替代 explicit release。pin_body 要允许加入 finalization 当前事务，不能提前独立 commit，验证 PRESENT/body identity/owner/policy，沿既有 protection generation/guard/audit 协议注册。

owner resolver：`True=active/required`；`False=explicitly retired`；`None=unknown/failure → FAIL CLOSED`。pin release **同时要求 resolver 明确返回 False、explicit audited release reason、existing release transaction**。Owner 指令中 “explicit retired=False” 按该三值 resolver 合同解释为 resolver result=False，不是设置 retired flag=False。TTL、PID、restart、mtime、文件年龄、SOURCE05 PASS 本身均不能将 owner 自动变 False 或释放 pin。

任何 body 不得因一个 intent 失败而删除，尤其存在 RawBody(PRESENT)、其他 PREPARED intent、BLOCKED_INTEGRITY hold、其他 PUBLISHED evidence/pin/reference 时。catch 中 unlink(final body_path) 不是 orphan lifecycle。即便终止一个 intent，同 hash 的其它 intent/request/quotationDate/capture provenance 必须保留：`N intents → 1 RawBody/content-addressed file → N distinct RawMarketEvidence/provenance records`，每个 publication 都有其所需 pin。

existing retention 唯一删除边界继续有效：有 PREPARED/hold 的 hash 不 eligible；读取完整 intent/reference/owner 结果并在删除事务内重查相同 data/protection/core generation 或等效已证明 guards。创建/转换 intent 等影响资格的操作必须使旧资格失效；unknown/incomplete checks 不删。不存在 intent 不单独授予删除权，其余原 pin/fallback/history/backup/read-lease/PRUNING 合同照常全部成立后才可按现有 lifecycle 删除。此波不执行任何 GC。

## 8. temp、隐私与禁止事项

BodyStore 内 `hash.<uuid>.tmp` 是未 publish private temporary artifact；同一 active operation 可 best-effort 清理自己的未发布 temp。crash 残留 temp 与正式 content-addressed target 分开审计，本 V1 不自动删除 stale temp。final target 永远走 intent lifecycle，不以异常 unlink 代替。

PREPARED / BLOCKED body 仍是 private source evidence，受 privacy/access control/terms/operator-controlled root/hash verification 约束；未形成 Evidence 不代表解除约束，不公开、不经 API 暴露、不把内容带入日志/审查回执。本 ACR 不修改现有 transport profile、安全阈值、terms 许可或 issuerAcct 残余角色风险边界。

禁止 best-effort exception unlink(final target)、TTL orphan deletion、PID-based recovery、background cleanup scheduler、second generic BodyStore、untracked filesystem scan-and-delete。只允许 explicit maintenance/reconciliation call，或未来安全边界内 source storage operation 检查自己 pending intents；不启动后台 job，scheduler/cleanup 均 DISABLED，不新增 WU。

## 9. future implementation / tests / admission

future runtime candidate 可新增 RawBodyWriteIntent、必要 DB transition guards、direct body pin 与受控 finalization/reconciliation/audit；使用新 forward migration（预计下一 0017，依 Django 实际 dependencies），不得改 0001..0016。本治理不创建 migration。existing BodyStore 根保持唯一，legacy sources 行为本波不迁移。

最低 future test-first matrix 见 [IPCR-015 §3](../../implementation/changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md#3-future-test-first-matrix)：intent commit前失败零 filesystem；commit后/file open前、during write、fsync后/replace前、replace后/finalization前、DB transaction中、commit后/return前 crash；metadata rollback、SIGKILL equivalent、restart recovery；concurrent same-hash / 一方crash另一方publish；完整 §6 recovery matrix；direct pin、unknown owner、release 和 generation/GC 竞态。全部可使用 synthetic body，`REAL_CHINABOND_REQUEST_REQUIRED_FOR_BODYSTORE=NO`。

准入仍分离：Generic transport ADMITTED → BodyStore 独立 ADMITTED → source-specific adapter / exact bounded observation → fresh SOURCE05 final closure review → SOURCE05 PASS → WU017。BodyStore PASS 不自动等于 SOURCE05 PASS，不启动 WU017/020；其余 source/date/YTM/normalized semantics 继承已发布 ACR-017。

## 10. exact candidate review / STOP

最终 exact candidate HEAD 要求三类 fresh 独立 review：Product impact（NO_PRODUCT_SEMANTICS_CHANGE / NO_BCR_REQUIRED）、Architecture/security/maintainability（prewrite identity、recovery、concurrency、pin/retention、privacy、无 scheduler/silent delete）、Implementation/DAG（状态机可实施、migration/crash matrix、44 WU/100 edges、不启动017）；每类 PASS / 0 material findings。审查回执绑定 exact SHA、base、changed blobs，置于仓库外，修正后使用正常新 commit 并重新核验最终 HEAD。

候选验证：git diff --check；79 Requirement IDs / 44 WU / 100 direct edges / 21/44；runtime trees、manifest、Product/Frontend、ACR017/IPCR014 历史正文不变。无需 full backend，本波不把 planned contract 计作 implemented。全部 review PASS 后仍只形成 REVIEWED GOVERNANCE CANDIDATE；`PUBLICATION_PERFORMED=NO / MAIN_MERGED=NO / MAIN_PUSHED=NO`。`NEXT_ACTION=RETURN_TO_OWNER_FOR_ACR018_IPCR015_PUBLICATION_DECISION`，然后停止，不继续 BodyStore runtime 或 WU017。
