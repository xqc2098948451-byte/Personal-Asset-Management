# IPCR-017 — WU026 Durable Idempotency & Transaction Composition

> **For agentic workers:** 本文是未来实施计划，本轮只做 docs candidate。只有 Owner 发布 ACR-020/IPCR-017 并另行授权 WU026 runtime 后，才能使用 superpowers:executing-plans 按任务执行；禁止从本计划或 checkbox 推定已获实施授权。

Status: `CANDIDATE / NOT PUBLISHED`. Target: `IMPLEMENTATION_PLAN_V18`; published predecessor: V17. Architecture target: `ARCHITECTURE_BASELINE_V21`，当前 published predecessor V20。Base main: `d6d4928aeea4a765a50d7df062258f4ac5c65f56`。Date: 2026-10-24 (Asia/Shanghai)。Spec: [ACR-020](../../architecture/changes/ACR-020-durable-api-mutation-idempotency.md)。

**Goal:** 在既有 WU026 内规划 shared durable API mutation receipt 与 WU023 transaction composition，解除 `STOP_WU026_DURABLE_IDEMPOTENCY_GAP`，不降低 exact replay / conflict / crash consistency 合同。

**Architecture:** `DURABLE_SHARED_API_MUTATION_RECEIPT + TRANSACTION_AWARE_DOMAIN_MUTATION_PRIMITIVE`；同一个 outermost BEGIN IMMEDIATE 中先 receipt lookup，再按需执行既有 amendment primitive，最后 receipt create，与一个 correction run + 一个 amendment 同 commit。成功 receipt 是 immutable result proof，无 durable pre-claim state。

**Tech Stack:** 既有 Python / Django / 本地 disk SQLite DELETE journal / pytest；复用 core.run_short_write、WU023 HistoryView/preview/commit/chain/replay services、WU024 auth/CSRF/error。不引入新的 DB、队列或缓存。

## 1. 范围、版本与当前门禁

主要沿用 SYS-010、HIST-003、HIST-004、OPS-001；WU026 现有 Frozen Requirement IDs 原样保留。PRODUCT_BASELINE_V7 / FRONTEND_BASELINE_V4 不变，无 BCR、新需求、新 WU 或 DAG edge。保持 79 requirements、44 WUs、100 direct DAG edges、WU026 predecessors=`WU023 + WU024`、PROJECT_PROGRESS=28/44。

此前 WU026 frozen contract “无新增 schema / migration” 无法支撑持久幂等。候选前瞻替换为“无新 history schema；仅允许 WU026 使用 shared core ApiMutationReceipt 的一个 forward migration”。不向五类 history artifact 加 key/hash，不借用 CoreAudit、AccountConfirmation、StrategyVersion、job ledger、session/cache/memory/signed-token-only；不迁移成熟 account/strategy 幂等合同。

本轮仅创建 ACR/IPCR、修改 API-01/API-04、DB-01/DB-03 与 WU026 必要字段；不改 published manifests、DEVELOPMENT_STATUS、machine map、backend/runtime/tests/migrations、frontend 或 `.gpt-codex`。当前 `WU026_STATUS=BLOCKED_PENDING_ACR020_IPCR017_PUBLICATION`，WU027 保持 `ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER`，不实现任何下游。

以下任务全部是**未来要求，不是当前执行清单或测试成功声明**。publication 本身也不授权 runtime；future BASE、migration graph 和 Owner scope 必须重新核验。

## 2. Future file / interface map

| 未来文件 | 职责 |
| --- | --- |
| `backend/pam/core/models.py` | 增加且仅增加 ACR-020 §2 的 ApiMutationReceipt 概念模型，不扩展 CoreAudit |
| `backend/pam/core/migrations/<next>_api_mutation_receipt.py` | 一个 shared receipt forward migration、唯一性和 ORM/SQLite guards；actual number 由当时 graph 决定，旧 migration 不改 |
| `backend/pam/core/idempotency.py` 或规范等价 shared module | canonical semantic binding、bounded key、receipt-first root command、typed result resolution；不接收任意 HTTP model/path |
| `backend/pam/history/amendments.py` | 将现有 mutation 提取为 `_commit_in_transaction` 及 snapshot/report adapter，原 root wrappers 兼容保留；不另写 correction engine |
| `backend/pam/api/history.py`、`backend/pam/api/urls.py` | WU026 七条既定 GET/preview/commit route、owner/auth/CSRF/challenge/error/DTO 适配 |
| `backend/tests/core/test_api_idempotency.py` | key/hash/schema/unique/immutability/typed receipt/security 和 forward migration tests |
| `backend/tests/integration/test_history_amendment_idempotency.py` | domain composition、crash/restart/concurrency、exact result binding、旧 wrapper compatibility |
| `backend/tests/api/test_history_contracts.py` | history reads、GC-independent integrity、response/route compatibility |
| `backend/tests/api/test_history_amendments.py`、`test_history_security.py` | amendment replay/conflict/challenge/session/CSRF/owner/security regression |

逻辑接口冻结：shared command 消费 server-bound owner/kind/key + canonical original preview semantic binding，返回 `(exact_amendment, replayed)`；shared module 拥有唯一 root `run_short_write`，first-execution callback 验证 challenge 后调用 domain in-transaction adapter。in-transaction adapter 沿用 `(preview, *, owner_id, token)` 语义并返回 typed amendment，要求受控 BEGIN IMMEDIATE 已在当前 connection 激活，不拥有 transaction、不接受任意 create instructions。

`commit_snapshot_amendment(preview, *, owner_id, token)` / report 公共签名不变，各以一次 run_short_write 包装同一 primitive，standalone caller 无需 receipt。WU026 command 已拥有 root 时只调用 in-transaction adapter；禁止 wrapper-in-wrapper、nested durable transaction、on_commit 和 API 直接创建 correction run/amendment。不修改全局 transaction fundamental。

## 3. Task 1 — Shared receipt schema 与 canonical identity

Files: core/models、一个 forward migration、core/idempotency、tests/core/test_api_idempotency.py。Consumes: ACR-020 §2–3。Produces: immutable receipt 及 server-bound canonical hash/key validation，供 Task 3 root command 使用。

- [ ] 先写 key 边界、owner/kind/key unique、hash格式、typed pair、immutability、forbidden payload、migration preservation 的失败测试；先运行对应最小节点确认缺少 receipt/guard 导致 FAIL，不把环境或 import setup 失败当作功能红灯。
- [ ] 实施十个最小字段：id、owner(PROTECT)、mutation_kind、idempotency_key、request_hash、result_kind、result_id、result_hash、created_at(UTC)、schema_version=1；无 JSON、body、token 或 lifecycle state。V1 kinds 与长度/字符/hex/UUID/UTC/配对规则精确采用 ACR-020，不另设可扩张类型。
- [ ] hash 使用 `api-mutation-request-v1` typed envelope + 既有 sorted-ascii-json-v1/SHA-256，绑定 owner/kind/artifact/base/domain preview/hash/immutable versions；原 preview reason/corrected_at 被 hash 绑定，retry wall time/签名拼写/secret 不入 hash。服务端核对 preview representation 与 declared hashes，禁止只信任客户端 hash。运行相关最小节点直至 PASS。
- [ ] forward migration 验证旧表/行/trigger/index 不变、新 schema 只在 core；DB UNIQUE 和 immutable guards 覆盖 SQL insert/update/delete/replace，不靠 ORM 单独保证；result 不建 generic polymorphic FK。证明无 receipt expiry/GC/key recycling，并提交普通 commit。

## 4. Task 2 — WU023 transaction-aware extraction

Files: history/amendments、tests/integration/test_history_amendment_idempotency.py；复用既有 WU023 tests。Consumes: 当前 domain preview/token/chain/evidence 规则与 core root protocol。Produces: 单一 `_commit_in_transaction` / snapshot/report adapters + 原 standalone wrappers。

- [ ] 先写无 active transaction 拒绝、受控 root 中成功、原 standalone wrapper 行为一致、禁止 nested root/on_commit 的失败测试，运行最小节点确认 FAIL。
- [ ] 仅提取现有 mutation；in_atomic_block=True 是必要条件，支持调用链必须由既有 BEGIN IMMEDIATE root helper 提供；primitive 不 commit、不 run_short_write、不 schedule on_commit。original public wrapper 继续一次 root 调同一 primitive。
- [ ] 所有 authoritative domain owner/token/recompute/base/chain/evidence/hash 检查沿用唯一实现，持有 writer 后重查，rollback 与 AmendmentConflict 行为不变。验证 correction semantics、strategy binding、RECOMPUTE_UNAVAILABLE、chain logic、evidence rules、hash semantics、immutability 不变；snapshot amendment 不自动修改 report。
- [ ] 运行对应 WU023 preview/commit/chain/concurrency/immutable tests 与最小集成节点至 PASS，提交普通 commit；不得复制第二套业务逻辑或扩大历史 schema。

## 5. Task 3 — Receipt-first command 与 WU026 adapter

Files: core/idempotency、api/history、api/urls、integration/API tests。Consumes: Task 1 receipt/hash、Task 2 adapters、既有 WU024 authentication/CSRF/errors。Produces: 一次 root transaction 的 history amendment command，以及原 WU026 七条 route。

- [ ] 先为下表 A–L、same-kind跨artifact冲突、不同kind同key隔离、cross-owner、stale-first/stale-successful-retry 写失败测试，开发期只运行受影响节点确认 FAIL。
- [ ] endpoint 先做当前 authenticated owner/session/authorization、CSRF、bounded key/body/route/preview semantic consistency；错误 envelope 沿用 code/message/field_errors/request_id。shared root 内第一步读 owner/kind/key receipt：same hash exact typed replay；different hash409；无 receipt 才验证 latest base/domain token/HTTP challenge，调用 primitive、建 receipt、一次 commit。
- [ ] 首次执行的 challenge 严格绑定 owner/session/artifact/base/domain preview/content/purpose/version/expiry，不能用 receipt 或 key 替代。成功 replay 不重新执行 domain commit，不先因 stale base/旧 challenge expiry 拒绝；当前有效 owner auth/session/CSRF 始终必需，跨 session 同 owner exact retry 不使用旧 session 原始 key。preview 过期且无 receipt 仍拒绝，不允许伪造 hash 或 challenge 进入首次写入。
- [ ] receipt result_kind/id/manifest_hash、owner、request artifact 与 exact immutable result 全部验证；不匹配返回503 `INTEGRITY_FAILURE`，不创建第二个 amendment、不返回当前 latest view 冒充原结果。same-request replay 返回200、replayed=true、同一 amendment id/hash；不保存 response body，request_id 可变化。
- [ ] 完成其余原 WU026 GET/detail/preview contracts，直接复用 HistoryView 与 WU023 authoritative services。HistoryDTO 原件/更正分开、原 hash/strategy/date/source 不变；GC/PRUNED/replay unavailable 不使合法历史 invalid；无 live-market integrity dependency；GET/preview business writes=0、no-store、owner-only；无 PUT/PATCH/DELETE原件、restore/upload、pin/release API。
- [ ] 正常 commit write scope 只为一个 HistoryCorrectionRun + 一个 Amendment + 一个 receipt；不 bump generation、不写 account/strategy/market/job。运行受影响最小节点至 PASS，提交普通 commit。

## 6. Future crash / restart / concurrency matrix（必须实际测试）

以下 count 指**本次新增记录**，原有历史、receipt 和其他 owner 数据必须保持。fault injection 不得以 mock 返回成功代替真实 disk SQLite commit/rollback；restart 至少用独立 process/新连接重新打开同一 synthetic disk DB，无 session/cache 证据继承。

| ID | 场景 | 断言 |
| --- | --- | --- |
| A | Receipt absent，首次 mutation success | 一个 correction run + 一个 amendment + 一个 receipt 同 commit；exact id/manifest_hash 绑定 |
| B | Amendment create 前 failure | 三者新增数均0，旧数据不变 |
| C | Amendment create 后、receipt create 前 failure | 整个 root rollback，三者新增数均0 |
| D | Receipt create 后、DB commit 前 failure | 整个 root rollback，三者新增数均0，无 false success |
| E | Commit success、response lost | 三者已 durable；retry 200 replay，无第二 mutation |
| F | Same key / same semantic request | 同一 result id/hash，run/amendment/receipt count 不增 |
| G | Same owner/kind/key / different semantic request | 409 IDEMPOTENCY_CONFLICT，不覆盖已消费 key；含同kind不同artifact |
| H | 两次请求间 restart | 独立 process 读取 durable receipt，exact replay，旧 session expiry 不抹去 key proof |
| I | 并发 same requests / same key | 一次 first mutation；其他获得 writer 后 replay；不能仅靠 Python/process lock |
| J | 并发 different requests / same owner/kind/key | 一个 success + 一个409 conflict；测试正常等待可获得writer，busy耗尽另测503及后续retry，无双写 |
| K | Receipt 引用结果缺失、owner/kind/id/hash/artifact tamper | fail closed / INTEGRITY_FAILURE，不修复成第二 amendment；分测 DB guard 拒绝篡改与受控损坏 fixture 下 resolver 拒绝 |
| L | 既有 standalone WU023 commit wrappers | 签名、domain结果、冲突、immutability、recompute/evidence 行为不变；不要求 receipt |

另测同 artifact/base 不同 keys 的 chain race：单 winner，败方无新 run/amendment/receipt；不同 mutation_kind 同 key 各自独立。失败/rollback 后没有已消费结果；同key重试须重新满足首次安全条件。事务是否成功未知时必须先读 durable receipt，不猜测或“补写”成功。

## 7. Future security matrix

- key 长度0/1/128/129、非ASCII/非法字符、重复/歧义 header、UUID/body/hash/重复JSON字段非法输入、route/body owner-kind-artifact不一致；不接受任意 URL/file/path/raw body/upload/restore。
- owner isolation，包括不能 replay 或 resolve 另一 owner 结果；匿名、session expiry、CSRF缺失/错误仍拒绝。授权为当前 owner；raw session/CSRF/challenge/secret 不入 receipt、log或HTTP示例。
- 首次 stale base、domain token tamper、preview hash/content改变、challenge tamper/expiry/cross-session 均拒绝；receipt/key 不能代替 challenge/preview/base。成功后 exact retry 优先识别 receipt，旧 base已前进/旧challenge过期不会抹除成功证明；新 session 同 owner且当前auth/CSRF有效才可replay，绝不以 replay 路径开始新mutation。
- 无 request/response body retention、raw financial values、arbitrary metadata JSON；扫描 receipt schema及日志字段，hash 不代替 key，CoreAudit/account/strategy/job tables 无新增用途。
- 原 current auth middleware、account/strategy write routes、WU024/WU025 API routes、alive 不改；no-store、original immutability、replay availability 与 historical integrity 分离保留。

## 8. Future validation、review 与提交策略

开发期仅 minimal affected tests。未来 candidate 执行 WU026 targeted + core receipt/migration + history/API dependency-cone + security/idempotency/crash/restart/concurrency + fresh independent whole-candidate review，记录 actual counts/failures/errors/skips、source hashes与exact Git tree。Django check、URL resolution、makemigrations --check 预期在提交唯一受审core migration后无额外变更；不得再生成 history migration。

全 backend 本 docs wave 禁止。future WU026 standalone policy 仍 `NO_DEFERRED_TO_API_CLUSTER_GATE`，API cluster full gate 仍在 WU027 exact candidate；future wave 必须重新核对新core migration/extraction是否实际改变 transaction fundamental、global security/auth 或 migration-global contract，若超出本精确新增shared表/兼容extraction则 STOP 返回Owner重新判定门禁，不默默豁免全局回归。

本候选自身只运行 docs/Git validation：diff --check；79 IDs、44 WU、100 direct edges、WU026 predecessors不变；其他WU section语义不改；所有 backend/frontend/ops、旧manifest/status/map/requirement/mapping blobs不变。fresh Architecture / Security / Implementation 三审都必须针对 actual final docs HEAD，PASS / 0 material findings 后普通 push candidate branch，最终clean；本轮不merge/push main。

回退未来API代码不得删除 receipt、重用已消费key、删除已接受amendment或回写原件；schema/data修正仅后续受审forward migration，不通过drop receipt撤销幂等证明。future更正仍追加amendment。新schema和transaction-aware primitive在本波仅 `PLANNED_NOT_IMPLEMENTED`。

本轮成功仅 `WU026_IDEMPOTENCY_GOVERNANCE_CANDIDATE_COMPLETE`，不等于阻塞已发布解决、不等于 WU026 implementation complete。实际HEAD、三审、scope/hash/clean/push证据放 `D:/Asset Manage/wu026-idempotency-governance-20261024/`，不把未来结果预写正文。结束后 `NEXT_ACTION=RETURN_TO_OWNER_FOR_ACR020_IPCR017_PUBLICATION_DECISION`，STOP。
