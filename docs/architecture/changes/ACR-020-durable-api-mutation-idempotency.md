# ACR-020 — Durable API Mutation Idempotency Receipt

Status: `CANDIDATE / NOT PUBLISHED`. Target: `ARCHITECTURE_BASELINE_V21`; published predecessor: V20. Date: 2026-10-24 (Asia/Shanghai). Base main: `d6d4928aeea4a765a50d7df062258f4ac5c65f56`.

Authority: Owner 明确授权 WU026 blocker resolution 的 docs / governance / architecture / implementation planning candidate，依 [GOV-02 / GOV-07](../../PROJECT_GOVERNANCE.md) 前瞻修订精确范围。配套 [IPCR-017](../../implementation/changes/IPCR-017-durable-api-mutation-idempotency.md)。本候选不发布 V21/V18，不授权 runtime、model、migration 或 backend test；必须先由 Owner 单独决定 publication，未来实施仍需另行授权。

## 1. 根因、范围与继承

根 STOP：`STOP_WU026_DURABLE_IDEMPOTENCY_GAP`；根因：`NO_DURABLE_TRANSACTION_COMPOSABLE_REQUEST_IDEMPOTENCY_PRIMITIVE`。在 BASE_MAIN：

- `pam.history.models` 没有 client idempotency key / request hash；correction input/output/manifest hash 不等于持久请求去重身份。
- `CoreAudit` 是固定八字段 reference-only payload，Python 与 SQLite trigger 均拒绝额外字段，没有 owner/key 唯一约束，不能作请求 ledger。
- `AccountConfirmation` 与 `StrategyVersion` 的 key/hash 是各自业务私有合同，不得借用或迁移。
- `pam.history.amendments._commit` 自己调用 `run_short_write(write)`；`pam.core.transactions.run_short_write` 要求 outermost transaction、拒绝嵌套及 on_commit hook。

可复核依据为上述 BASE_MAIN 文件、history migrations 0001–0006、core migration 0001；原 STOP 证据保留于 `D:/Asset Manage/wu026-history-api-20261024/`。新候选不重写旧 STOP。

正式候选选择 `DURABLE_SHARED_API_MUTATION_RECEIPT + TRANSACTION_AWARE_DOMAIN_MUTATION_PRIMITIVE`。history 专用 key/hash 字段会污染业务 artifact；session/cache/memory/signed token/challenge 不能证明 crash 后 key 已消费；跨事务持久化不能保证 amendment 与 result 同生共死，均不采用。

继承 `PRODUCT_BASELINE_V7`、`FRONTEND_BASELINE_V4`，无产品或前端语义变更，无 BCR。主要满足既有 SYS-010、HIST-003、HIST-004、OPS-001；不新增 Requirement ID。保持 79 requirements / 44 WUs / 100 direct DAG edges / PROJECT_PROGRESS=28/44，纳入既有 WU026，不新增 WU026A、WU045 或依赖边。

## 2. 最小 shared core persistence

未来允许在 `backend/pam/core/models.py` 新增 `ApiMutationReceipt`，属于 shared persistence infrastructure。它不是 history artifact、arbitrary audit payload、job ledger 或通用 request/response 存储。V1 只有成功结果，无 PENDING / CLAIMED / FAILED lifecycle。

| 字段 | 冻结语义 / 最低约束 |
| --- | --- |
| id | 非空 UUID，独立 immutable receipt identity |
| owner | 非空 owner FK，PROTECT；服务端从当前 authenticated owner 派生 |
| mutation_kind | bounded typed identity；V1 闭集 `HISTORY_SNAPSHOT_AMENDMENT` / `HISTORY_REPORT_AMENDMENT`，最大 64 字符 |
| idempotency_key | 长度 1..128；ASCII fullmatch `[A-Za-z0-9._:-]{1,128}`；不 trim、大小写折叠、截断或 decode |
| request_hash | canonical semantic request 的 SHA-256，64 位 lowercase hex |
| result_kind | bounded typed identity；V1 闭集 `SNAPSHOT_AMENDMENT` / `REPORT_AMENDMENT`，最大 32 字符，与 mutation_kind 严格配对 |
| result_id | exact immutable amendment 的非空 UUID |
| result_hash | exact amendment `manifest_hash`，64 位 lowercase hex；V1 不另选可变或 current-view hash |
| created_at | 实际 successful receipt 创建时间，UTC；不替换原 artifact / preview / correction 时间 |
| schema_version | 显式版本；V1 固定整数 1，绑定本 ACR 的字段、canonicalization、hash 及 typed result 合同 |

DB unique constraint 必须为 `(owner, mutation_kind, idempotency_key)`。artifact identity 在 request_hash 中，不加入唯一键：同 owner/kind/key 指向不同 artifact 必须冲突；不同 mutation_kind 可各自消费同一 key，不跨 kind replay。AccountConfirmation、StrategyVersion、jobs 保持原幂等合同，V1 不强行迁入。

receipt 不保存 request body、response body、raw financial values、任意 JSON metadata、secret、session key、CSRF token、challenge secret 或签名材料。key 必须是客户端生成的不透明非敏感标识，不能承载账户值或秘密；receipt、HTTP样例与日志不回显这些输入。receipt 不记录失败尝试，不承担审计日志功能。V1 不设置 receipt expiry、自动 GC 或 key recycling；session/preview/challenge 过期不能删除已消费 key 的证明。

## 3. Canonical semantic request hash

V1 以固定 `api-mutation-request-v1` typed envelope，复用 `sorted-ascii-json-v1` / SHA-256：sorted keys、紧凑 ASCII JSON、显式 null、禁止 float/NaN，UUID/UTC/decimal 按既有 canonical 合同表示；列表顺序遵循 WU023 preview 的既有语义，不自行重排证据。receipt.schema_version=1 固定该算法，不需新 metadata 字段。

hash 至少绑定：mutation_kind、owner_id、artifact_kind、artifact_id、base_latest_amendment_id、original_effective_view_hash、domain preview_hash、corrected_payload_hash、correction manifest_hash、correction_input_hash、original strategy bindings 以及相关 calculator/rule/schema/canonicalization/hash version bindings。reason、原 preview corrected_at 与证据选择已由 domain preview_hash / manifest hashes 绑定，不用 retry 时刻重建 preview。

owner/kind/artifact 来自服务端已授权 route 与严格一致的 preview；不能信任 body 中另一个 owner 或 kind。domain preview_hash 必须对应提交的原 preview representation，不能只信任客户端随意给出的 hash 字符串。Idempotency-Key 是 unique key，不代替语义 hash。hash 排除 wall-clock retry time、challenge signature spelling、domain token 的签名拼写、session raw key、CSRF secret；签名与 challenge 仍在首次执行独立验证。同一 semantic request 的凭证续期或传输编码变化不应制造新 mutation。

canonical envelope 只短暂用于校验和 hash，不整体写入 receipt；已有 WU023 correction manifest 按其原业务 schema 持久化，不额外复制请求或响应。

## 4. 认证、receipt-first 与首次执行

所有调用（包括 replay）先通过当前 endpoint 的 authenticated owner、normal authorization、有效当前 session、CSRF 与既有限速；执行 bounded key/body/route/preview representation 解析和 canonical semantic hash 验证。receipt 不是匿名 retrieval endpoint，不可绕过 owner/CSRF；数据库或授权不可用时 fail closed。

随后仅一个 outermost `run_short_write(command)` / SQLite `BEGIN IMMEDIATE`，根事务中的顺序冻结如下：

1. 查 `(owner, mutation_kind, idempotency_key)`。
2. 已存在且 request_hash 不同：409 `IDEMPOTENCY_CONFLICT`，无 mutation。
3. 已存在且 hash 相同：按 §6 加载并验证 exact result，返回 replay；不重新执行 amendment，不先做 latest-base / 原 challenge expiry 检查。
4. 不存在：验证 actual latest base 等于 client base、domain preview token、HTTP high-impact challenge（含 owner/session/artifact/base/content/purpose/version/expiry binding），禁止 silent rebase。第一次执行时 receipt/key 不能替代其中任一条件。
5. 调 WU023 transaction-aware amendment primitive，沿用其全部 domain validation，得到一个 exact amendment（同一事务内写一个 HistoryCorrectionRun + 一个 Amendment）。
6. 验证 typed result，创建 immutable ApiMutationReceipt，result_id / result_hash 绑定本次 exact amendment。
7. 一次 commit；任一步失败都 rollback 整个 command，不保留 receipt success 或部分 amendment。

正常读取与 preview 保持 business writes=0，不创建 receipt。future commit 的 business writes 限于既有 correction run + 一个 amendment + 一个 receipt，不写其他业务域、generation 或市场数据。

成功后 same semantic request replay 时，原 preview 即使已不是 latest base、原 challenge 已过期或原 session 已失效，也不重新判断“事务是否曾成功”。调用者必须通过当前有效 owner session/auth/CSRF；跨 session 的同 owner exact retry 不依赖旧 session 原始材料，也不要求把已消费 challenge 重绑定新 session。不存在匹配 receipt 的首次请求仍必须满足全部有效 preview/token/challenge/base 条件。replay 不允许借旧成功结果执行另一次 mutation。

## 5. Transaction ownership 的最小前向修正

未来仅拆分 `pam.history.amendments` 的现有 mutation，不复制第二套业务规则：

- `_commit_in_transaction(...)` 及 snapshot/report 的 in-transaction adapter（规范等价命名允许）要求 `connection.in_atomic_block == True`，由受控的同一 `run_short_write` / BEGIN IMMEDIATE caller 调用；仅有 arbitrary atomic block 不是已证明的写事务协议。
- primitive 不自己 commit、不调用 run_short_write、不开启 nested durable transaction、不 schedule on_commit。owner/token/base/chain/evidence/recompute/hash 的权威检查仍在唯一 domain implementation 中，首次执行在持有 writer 后完成重查。
- 既有 `commit_snapshot_amendment(preview, *, owner_id, token)` / `commit_report_amendment(...)` 保留签名和 standalone 行为，以原 `run_short_write` root wrapper 调同一 primitive。旧 caller 不需要 receipt，不改变其历史 domain contract。
- WU026 shared command 已持有 root 时调用 in-transaction adapter，不能再调原 root wrapper；API 不直接 `objects.create` correction run 或 amendment。

`WU023_PUBLIC_DOMAIN_CONTRACT_CHANGED=NO`；不改变 correction semantics、original strategy/date/source binding、RECOMPUTE_UNAVAILABLE、chain concurrency/evidence rules、hash semantics、immutability 或 GC/replay availability 分离。不修改全局 `run_short_write` 的 outermost、bounded retry、commit-hook 禁止合同。

## 6. Typed result binding 与 exact replay

HISTORY_SNAPSHOT_AMENDMENT 只能指向 owner 相同的 SNAPSHOT_AMENDMENT；report 同理。result_id 为 exact amendment UUID，result_hash 固定为其 `manifest_hash`，服务必须验证结果归属原请求 artifact、类型、owner、immutable manifest/content binding。result_id 不建 generic polymorphic FK；采用 typed identity + closed resolver，不能由输入指定任意 model/table/path。

replay 从该 exact immutable result 重建相同 AmendmentDTO，保留同一 id/hash/original hash/strategy/corrected_at/reason，不返回随后新增 amendment 或当前 corrected view 来替代。`replayed=true`、当前 request_id 等传输字段可变化；exact replay 指同一个业务结果，不要求存 response body 或字节级复用整个 HTTP envelope。

已找到 receipt 的 replay 分支中，所引用 result 缺席、不匹配、损坏、owner/kind/hash/artifact 绑定失败均 `INTEGRITY_FAILURE` / fail closed（API 503 系统完整性不可用），不创建替代 amendment，不改写 receipt，不返回未验证结果；未找到 receipt 则按 §4 的首次执行规则处理。

## 7. Crash consistency、并发与 DB guards

| 情况 | 必须结果 |
| --- | --- |
| Crash / failure before root commit，含 amendment 已 insert、receipt 尚未 insert | 本次新 amendment / correction run / receipt 全无；旧历史不变 |
| Receipt 已 insert、DB commit 前 crash / failure | 本次三者全部 rollback，无 permanent false success |
| Commit success、response 丢失或进程退出 | amendment + receipt 均 durable；重启后 retry 从 receipt exact replay |
| 两个 same key / same semantic request | root writer serialization + DB unique；最多一个 first mutation，另一方读 committed receipt replay |
| 两个 same key / different semantic request | 至多一个 success；另一方在获得 writer 后看到 receipt 返回409；若等待耗尽可按既有 bounded busy 合同503后重试，不能绕过唯一约束 |
| 相同 artifact/base、不同 keys | 仍由 WU023 chain CAS 保证一个 winner；败方 amendment/receipt 均 rollback，不 silent rebase |

保证来自同一 disk SQLite transaction / journal 和既有持久化配置，不来自 application/process/Python lock。`idempotent=True` 只允许完整 rollback 后的 bounded DB-only retry，不代替 durable key。receipt 是 mutation 成功后、同一事务提交前的 result 记录，无持久 pre-claim。禁止先单独成功标记、提交后补写、on_commit 补写或嵌套 root。

未来 migration 必须实施 owner PROTECT FK、owner/kind/key unique、key bounds/ASCII、hash length/hex、schema/kind闭集及配对、合法UUID/UTC、receipt ORM/DB immutable insert/update/delete/replace guards，按既有 core pattern 验证 unsafe connection 配置。polymorphic result 不由 generic FK 保证，服务承担 exact typed validation；本候选不增加 nullable polymorphic FKs 或 cascade/delete 风险。

## 8. Schema、发布与验证边界

`NEW_HISTORY_SCHEMA=NO`：MonthlySnapshot、HistoricalReport、HistoryCorrectionRun、SnapshotAmendment、ReportAmendment 不加 key/hash。`NEW_CORE_SCHEMA=YES`、`FUTURE_CORE_MIGRATION_REQUIRED=YES`：未来 WU026 可新增且仅新增一个 shared ApiMutationReceipt forward migration；actual number/name 按未来实际 graph 决定，不改历史迁移。本 docs wave `MIGRATION_CREATED=NO`、`BACKEND_RUNTIME_MODIFIED=NO`、`BACKEND_TESTS_RUN=NO`、`FULL_BACKEND_RUN=NO`。

本增量在 [API-01 / API-04](../04-api-design.md)、[DB-01 / DB-03](../03-database-design.md) 和 [WU026](../../implementation/WORK_UNITS.md#wu-026) 标记为 candidate；其余已实现 account/strategy endpoint behavior 不变。future crash/restart/concurrency/security/WU023 compatibility gates 详见 IPCR-017，不把本次 docs review 当作 runtime PASS。

Architecture / Security / Implementation 三个 fresh independent reviews 必须绑定同一个实际存在的最终 docs HEAD，全部 PASS / 0 material findings 才能提交 Owner。actual commit、review、candidate push、Git clean 与 evidence hashes 写仓库外证据根 `D:/Asset Manage/wu026-idempotency-governance-20261024/`，不预写自身 SHA 或未来 review 成功。

本波不改 Architecture/Implementation manifests、DEVELOPMENT_STATUS 或 runtime machine map，不声称 ApiMutationReceipt runtime available，不提升已发布版本。`WU026_STATUS=BLOCKED_PENDING_ACR020_IPCR017_PUBLICATION`；`WU027_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER`，不开始 WU027/WU039、scheduler、real source request、main merge/push。完成候选后 STOP，`NEXT_ACTION=RETURN_TO_OWNER_FOR_ACR020_IPCR017_PUBLICATION_DECISION`。
