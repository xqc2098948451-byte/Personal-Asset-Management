# IPCR-015 — BodyStore write-intent implementation and admission sequence

Status: `CANDIDATE / NOT PUBLISHED`. Target: `IMPLEMENTATION_PLAN_V16`; published predecessor: `IMPLEMENTATION_PLAN_V15`. Architecture authority: [ACR-018 / V19 candidate](../../architecture/changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)。Product V7 / Frontend V4 继承不变。Base main: `3b0dfd081811c91ef1e3659966bbbbcb4550039e`。本轮仅治理规划，不执行下述 future runtime steps，不创建 migration。

**Goal:** 为新 admitted source raw writer 建立 durable prewrite identity、可幂等恢复的原子 publication 及 fail-closed integrity hold，解决已确认的 unmanaged physical orphan gap。

**Architecture:** `VALIDATE → DURABLE INTENT → BODY WRITE → ATOMIC PUBLICATION`；WU-012 shared foundation 新增概念 RawBodyWriteIntent 和 direct pin，复用唯一 BodyStore 与现有 retention。SOURCE05 首先消费，normal / recovery 共享 finalizer，不实现第二套 store/pin/retention engine。

**Tech stack:** 既有 Django ORM / SQLite 短事务、market guard/generation/retention、受控 private filesystem、registered profile / strict-v1 validator。**Spec:** ACR-018 全文。下述 checklist 全部是未来另获授权的工作，没有 runtime step 在本候选勾选完成。

## 1. Global constraints / graph / Review focus

79 Requirement IDs/primary owners、44 WU、100 direct DAG edges、完成21/44不变。仅前瞻对齐 WU012 foundation 与 WU017 storage gate；WU017 predecessor 仍且仅 WU012，不加 WU018 或其它边，不新增 WU。本 correction 不重置 WU012 历史接受/已集成事实；既有 admitted source 不在本治理中迁移。

当前 GenericOfficialSourceTransport=ADMITTED / production=ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1；BodyStore=NOT_ADMITTED、SOURCE05=NOT_PASS、WU017=NOT_IMPLEMENTED、WU020=NOT_ELIGIBLE。scheduler/cleanup=DISABLED，部署及其 Gates 不因本计划改变。BOND-005 / SOURCE05 field provenance / UI / strategy 及 BCR007、ACR017、IPCR014 历史正文不变，无 BCR。

未来执行顺序：本候选三类 review → **Owner 单独 publication 决定** → 精确治理发布/普通集成 → **未来 runtime 授权** → test-first runtime candidate → targeted/security/crash/concurrency 验证 → fresh 独立 code/security/maintainability review → 最终 exact runtime tree fresh full backend → 独立 BodyStore admission 决定。随后 source-specific adapter / exact bounded observation / fresh SOURCE05 closure review PASS 才可 WU017；不是本波自动继续。BodyStore synthetic admission 不要求真实 ChinaBond call。

优先审查并在 §3 测试的五类失效：

- no-file reconciliation 与 active writer 交错关闭 intent，造成随后无治理身份文件。
- N 同 hash intent 被错误 dedup 成一条 evidence，或一个失败 writer 删除另一方 body。
- intent/DB commit outcome 未知、metadata rollback、SIGKILL/restart 导致重复 publication 或遗漏 pin。
- integrity unknown / path-link / temp 被当成可自动删除或可接受 body。
- direct body pin、unknown owner / explicit release 与 existing GC generations 脱节。

## 2. Future implementation steps（未授权执行）

### A. Shared model / durable preparation / forward migration

Files（future）：`backend/pam/market/models.py`、`guards.py`、现有 DB guard/transaction 绑定、`backend/pam/market/migrations/0017_*.py`（准确序号和 dependencies 由 Django 决定）。Tests 沿现有 `backend/tests/collector/test_retention_foundation.py` 惯例；建议新 `backend/tests/collector/test_body_write_intents.py`，不在本波创建。

Consumes：已验证 exact transport output + registered profile.request_body(explicit context)；不得发新网络请求。Produces：稳定 intent identity / immutable complete provenance / PREPARED commit；准备接口只有 commit 确认成功才把 write authority 交给后续步骤，commit unknown 须查 durable identity。

- [ ] 先编写 §3 preparation/transition/migration tests，运行确认是缺失能力导致 FAIL。
- [ ] 最小实现 RawBodyWriteIntent（ACR018 §3 全字段）、唯一 intent→Evidence publication linkage、受控四态转换；hash 不是 intent unique key。PREPARED 与 BLOCKED_INTEGRITY 属 nonterminal protection。
- [ ] 新增 forward migration 与必要 guards；不修改 0001..0016，不 backfill 虚构历史 intent，不改现有 source behavior。
- [ ] preparation 在 validator/sensitive/provenance gate 之后短事务提交；不调用 BodyStore constructor/write/mkdir/open 等 filesystem mutation，失败零 filesystem。记录 exact request SHA 而非 dict/重序列化 hash；intent 无 issuerAcct/auth/cookies/token/secret。
- [ ] 验证 tests、Django migration dependency/check/no-drift，再作正常 future runtime commit。

### B. Direct body pin / durable owner（shared foundation）

Files（future）：`backend/pam/market/retention.py`、`models.py` / existing generations / guard binding（仅必要处），建议 `backend/tests/collector/test_body_pins.py`。Consumes：已验证 RawBody(PRESENT)、registered ProtectionOwner、versioned policy；Produces：加入调用方 finalization 同一事务的 body pin，而不要求 Observation。

- [ ] 先编写 direct body pin、owner True/False/None、无 policy/错误 body、rollback、release/generation tests；确认 FAIL。
- [ ] 概念 `pin_body(...)` 复用 RetentionPin / ProtectionOwner / PIN_CLASSES / existing generations；不能先自行 commit。SOURCE05 owner=SOURCE05_SOURCE_VALIDATION，SOURCE_VALIDATION / durable=True / body，reference 精确 source/profile/version/validation artifact scope/intent/evidence，无自动 expiry。
- [ ] resolver=True active；False explicitly retired；None/exception unknown fail closed。release 仅 resolver False + explicit audited reason + existing release transaction；TTL/PID/restart/mtime/SOURCE05 PASS 不 release。
- [ ] 验证 existing pin_inputs/PinRelease 行为和 guards 兼容，不伪造 Observation、不增 pin table；运行 targeted 后正常 commit。

### C. Single writer / atomic idempotent finalizer

Files（future）：`backend/pam/market/evidence.py`（唯一 BodyStore，复用 file fsync/atomic replace/readback）、A/B 的 shared helpers/guards，SOURCE05 storage binding 的准确新路径在未来 candidate 定义（不建立 Source05BodyStore）；建议 `backend/tests/collector/test_body_write_publication.py`。

Consumes：A 的 committed PREPARED + exact bytes + B 的 transaction-aware pin；Produces：ACR018 §5 单次 atomic publication，按 intent identity 幂等。

- [ ] 先编写 invalid gate 零效果、每个 publication 效果失败回滚、same-hash / commit outcome tests；确认 FAIL。
- [ ] 严格 gate → PREPARED commit → 同 hash 协调下写入唯一 BodyStore → fsync/replace/readback hash/size/path PASS → atomic RawBody create/get + RawMarketEvidence + direct validation pin + intent linkage + PUBLISHED。
- [ ] 在 filesystem 第一副作用前与 finalization 内重查 intent PREPARED；RawBody(PRUNING) 阻断；PRUNED 复用既有 guarded rebuild。短事务不包含 transport I/O，所有 publication DB effects 同 commit。
- [ ] 新 intent 不按 hash dedup；已有 shared RawBody/file 验证后发布自己的 Evidence/pin。finalizer/retry 同 intent 不重复 create；未知 commit 查询 durable state。不得 catch unlink(final target)，仅 active operation 自己的 private temp 可 best-effort 清理。
- [ ] 验证 rollback 后 PREPARED/file 仍受治理、已提交后未 return 可安全重入、现有 caller 行为不被静默迁移；targeted 后正常 commit。

### D. Explicit reconciliation / read-only root audit / retention coordination

Files（future）：`backend/pam/market/evidence.py` 或按惯例独立 shared lifecycle module、existing `retention.py`/guards/generations；建议 `backend/tests/collector/test_body_write_recovery.py`、`backend/tests/collector/test_body_store_audit.py`。Consumes：durable intents、controlled hash root、existing RawBody/references/pins；Produces：ACR018 §6 的 explicit audited transitions / integrity STOP，不提供 destructive cleanup API。

- [ ] 先编写 §3 全 recovery matrix、SIGKILL equivalent/restart、same-hash writer/reconciler/GC 交错测试，确认 FAIL。
- [ ] 建立可证明的同 hash writer/reconciler/GC 协调，禁止 active writer 尚可写入时 no-file close；安全重查 PREPARED 后 CLOSED_NO_BODY。不能用 TTL/PID/mtime/reboot 判死。
- [ ] valid file 用 C 的同一个 finalizer → PUBLISHED；hash/size/path/link/DB contradiction → integrity hold/STOP。BLOCKED_INTEGRITY 持续保护，无自动 overwrite/delete/redownload/publish 或解封。
- [ ] root audit 只枚举受控 hash paths、校验形状/link/escape/hash 和 DB/nonterminal intent；untracked=UNTRACKED_BODY_INTEGRITY_FAILURE，temp=TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION。与并发写取得一致视图，不 follow link、不自动收编、不删文件。
- [ ] existing retention eligibility 纳入 PREPARED/hold 与完整 reference 检查；创建/转换 intent 使旧 eligibility decision 失效，并在 existing transaction/generation 边界重查。任何 unknown、active intent/hold/pin/required reference 均禁止删除；不是第二 retention engine。
- [ ] 只开放 explicit maintenance/reconciliation call，未来 source operation 可安全检查自己的 pending intent；无后台 job/scheduler/cleanup。targeted/security 后正常 commit。

## 3. Future test-first matrix

所有场景可用 synthetic exact bytes + 本地 private temp root / isolated SQLite；需 strict-v1 的 gate fixture 使用其已审结构，不能扩大 schema。下列是 future requirements，**不是本轮已运行结果**。

| 组 | 触发与必须断言 |
| --- | --- |
| prewrite reject | transport/profile/version/method/host/path/request/date/strict-v1/sensitive/hash/MIME/size/UTC 分别失败 → intent、filesystem、RawBody、Evidence、pin 全0；intent commit failure/unknown 未确认前 filesystem 0 |
| request provenance | hash exact registered request_body bytes；dict repr/不同序列化/错quotationDate拒绝；无 auth/cookies/tokens/issuerAcct business identity；恢复不改 captured_at |
| crash after intent commit before file open | durable PREPARED、无 file/RawBody/Evidence/pin；显式安全协调后 CLOSED_NO_BODY；另测 active writer 交错不能先 close 后写 |
| crash during file write | PREPARED 保留、无不完整 accepted final target；残留 temp 单独报告，不自动 delete/publish；无 target且无DB引用时可安全关闭 intent，temp 问题仍待 explicit reconciliation |
| after fsync before replace | 同前，已 fsync temp 不能当 final target 发布；audit 识别 temp，no destructive cleanup |
| after replace before finalization | PREPARED + valid final file → 重启 explicit reconcile → atomic PUBLISHED，精确hash/size/provenance与durable pin |
| during DB finalization / metadata rollback | 分别在 RawBody、Evidence、pin、linkage、state 写入后故障，所有本事务 effects rollback；intent仍PREPARED，file不删除，reconcile恰好一次发布 |
| after DB commit before return | 重启/重试读取 PUBLISHED，Evidence/pin/linkage 不重复；未知commit同理通过stable identity核实 |
| SIGKILL equivalent / restart | 独立 process/connection 的硬中断无 finally/catch cleanup保障；新process从durable DB+filesystem恢复，不依赖内存flag/PID；覆盖上述各可观察crash点 |
| PREPARED no file | 仅无RawBody/published evidence且协调证明无在途写入 → CLOSED_NO_BODY，无文件删除；missing PRESENT/reference 情况不得关闭掩盖损坏 |
| PREPARED valid / shared body | valid file → PUBLISHED；已有 shared RawBody(PRESENT) →自己的Evidence+pin；原capture/request/date不丢 |
| PREPARED corrupt / unsafe | hash mismatch、size mismatch、symlink、hardlink、reparse/path escape/unknown → BLOCKED_INTEGRITY / STOP，无覆盖、删除、重下载或发布 |
| untracked / temp / PUBLISHED | 无RawBody且无nonterminal intent的final hash → integrity STOP/no delete；unexpected temp独立错误；PUBLISHED重复no-op，link矛盾拒绝假成功 |
| same-hash concurrency | N intents→1 RawBody/file→N Evidence/provenance/pins；不同quotationDate/request/context不合并；A先publish B后publish，B不能删A body；一方crash另一方publish后前者recover仍恰好一次 |
| writer / reconciler / GC races | no-file close与active writer；intent create/transition使旧GC资格失效；PREPARED/hold禁止删；PRUNING阻断、PRUNED guarded rebuild；generation变化重查，unknown fail closed |
| direct pin / owner / release | pre-Observation pin成功且与finalizer原子；pin失败整事务回滚；True/None/exception不release；False+reason+existing transaction才release，合法release审计与idempotent publish兼容 |
| retention / privacy / legacy | existing shared refs/fallback/window/backup/read lease/pins继续保护；untracked不能靠TTL/PID/mtime清理；private root/access control/no API/no logs；旧admitted sources行为和历史tests保留 |
| transitions / migration / durability | 四态guards/immutable provenance/unique intent publication，0017实际依赖与干净/已有DB升级、no edits0001..0016；平台fsync/replace/必要directory durability证明；不引入WRITING等中间态 |

## 4. Candidate-only validation / reviews / stop

本轮执行 git diff --check；从 authoritative mapping/WU headings/DAG direct predecessor table 计算 79/44/100，并与 base 原字节对比 graph/mapping；检查 WORK_UNITS 仅 WU012/WU017 前瞻行和顶部 candidate说明改变，另外42个section原字节不动；从 DEVELOPMENT_STATUS 核验21/44；backend/frontend/ops trees无变，Product/Frontend、manifest、BCR007、ACR017、IPCR014、.gpt-codex 历史无变。不跑 full backend，不创建 runtime tests/migration，不声明 runtime PASS。

exact final candidate HEAD 的 fresh 独立 Product impact / Architecture-security-maintainability / Implementation-DAG review 各须 PASS / 0 material findings；回执在仓库外绑定base/head/blob map，不生成自引用未来SHA。若有material findings，先修正正常新commit，再对最终HEAD重新审查，不能携旧HEAD的PASS前进。

即使全PASS，仍 `ARCHITECTURE_BASELINE_V19 / IMPLEMENTATION_PLAN_V16 = CANDIDATE / NOT PUBLISHED`，不改已发布 manifests/status，不merge/push main、不启动 BodyStore runtime/WU017/WU020。`NEXT_ACTION=RETURN_TO_OWNER_FOR_ACR018_IPCR015_PUBLICATION_DECISION`，然后停止。
