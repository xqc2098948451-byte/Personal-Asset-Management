# 逻辑 API 契约

V21 candidate 增量：[ACR-020](changes/ACR-020-durable-api-mutation-idempotency.md) / [IPCR-017](../implementation/changes/IPCR-017-durable-api-mutation-idempotency.md)，`CANDIDATE / NOT PUBLISHED`，仅下述 API-01/API-04 标记内容。当前已发布 Architecture V20 / Plan V17 不变；新 shared receipt 尚未实现，须单独 publication 及未来 WU026 runtime 授权。下方既有 baseline/status 文字保留原阶段记录。

ACR-008 / V9 当前补充：fund-pool 只读 DTO 必须同时公开 eligibility/current_availability 和 evidence_basis、官方快照/版本/发布日/评估截止/coverage及逐份额证据日期和限制。两种 CURRENTLY_AVAILABLE 不得合并为无差别当前准确确认；无证、检查失败、冲突为 UNRESOLVED。客户可读标签按 FE-03，不显示内部 SOURCE ID。

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `FROZEN`（架构基线已冻结，尚未实施）

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="api-01"></a>
## API-01 协议、认证与错误

Requirement IDs: SYS-006、SYS-007、SYS-008、SYS-009、SYS-010、RISK-001、RISK-002、RISK-003、OPS-001。

以下为未来逻辑 contract，未创建 endpoint 或 OpenAPI executable spec。API 前缀 /api/v1，同源 cookie session + CSRF，不使用浏览器持久化 bearer token。所有资产/策略/健康 API 要求单 owner 登录；Django 标准 login view 在匿名登录时也校验 CSRF。权限在服务端实施，不能靠前端 route guard。

通用查询结果包含 data、request_id、run_id（如有）、strategy_version_id、calculated_at、input dates、字段级 provenance/validity。每项 metric 为 value（规范 decimal 字符串或 null）、unit、as_of_date、source kind/reference、data_status、not_evaluated_reason。Investment Risk 和 Data Status 分开；不得用“无错误”推定 GREEN，null 不转 0。

所有返回 overall Investment Risk 的资源共用 [RC-02 聚合契约](06-risk-calculation-engine.md#rc-02)：可靠 RED 优先；否则适用关键规则未知为 NOT_EVALUATED；否则有 YELLOW 为 YELLOW；否则 GREEN。NOT_EVALUATED 不是严重度，不能覆盖可靠 RED。响应同时分别包含 data_status、evaluation_coverage、unknown_rules、known_findings；worst_known_risk 是补充信息，不替代总体状态，不能只返回它而隐藏未知关键规则。总体 RED 也须保留部分覆盖及具体未知原因。

写请求包含 base_revision/data_generation、Idempotency-Key，策略或高影响操作包含 preview_id/content_hash/challenge。分页使用稳定 id/date 排序；列表响应不能隐含官方直销当前可申购份额池的 coverage 已完成。

**ACR-020 / API-01 candidate durable idempotency：** Idempotency-Key 不仅是客户端 header。WU026 的高影响 mutation 未来使用 shared core ApiMutationReceipt，持久化 canonical semantic request SHA-256 和 typed immutable result binding，与 owning mutation 在同一个 outermost BEGIN IMMEDIATE 内原子提交。唯一键为 `(owner, mutation_kind, idempotency_key)`；same key/same semantic request exact replay，same key/different semantic request 返回409 `IDEMPOTENCY_CONFLICT`。不能用 process memory/session/cache、signed token alone、CoreAudit 或其他业务私有幂等表替代。receipt 不保存请求/响应 body、金融原值、secret 或任意 metadata JSON；不强行改造已实现 account/strategy endpoints。

所有首次请求与 replay 均须当前 owner authentication/session、normal authorization、CSRF。根事务先查 receipt；匹配成功结果时验证 exact owner/kind/result identity/manifest hash 后 replay，不重复 mutation，也不先因旧 preview base已前进或旧challenge过期拒绝已成功的网络重试。无 receipt 才验证 latest base、domain token、preview/content hash 和 session-bound challenge。crash-before-commit 为无本次 amendment/receipt；commit 后 response 丢失或重启仍可从 durable receipt replay。结果绑定损坏 fail closed，不补建第二结果；具体 hash/安全/事务顺序以 ACR-020 §3–7 为准。

错误 envelope 为 code/message/field_errors/request_id，无账户余额/秘密日志。400 输入非法，403 未登录或权限/CSRF失败（使用可区分机器 code，客户端不无限登录跳转），404 不存在，409 revision/version/内容冲突，429 限速，503 系统暂不可用。个别数据缺失通常返回 200 + MISSING/NOT_EVALUATED，不把正常降级变成全页崩溃。

<a id="api-02"></a>
## API-02 只读资源

Requirement IDs: UI-004、EQ-005、BOND-004、BOND-005、GOLD-002、CASH-003、RISK-006、GOAL-002、HIST-002、UI-007。

| Contract | 核心响应 / 查询 | 约束 |
| --- | --- | --- |
| GET /overview | 总资产、日期向量、四资产权重及现金拆分、两种状态、evaluation_coverage、unknown_rules、known_findings、目标、待关注、月度趋势 | 同 run/strategy；总体按 RC-02；不将资产增长标收益 |
| GET /holdings | 当前各模块人工持仓、成本、确认日期、revision、归档筛选 | 不返回交易流水 |
| GET /equity | 三桶、持仓、DCA、实际/目标/偏离、执行影响、NAV、日期 | 完整 FE-03 展示字段 |
| GET /equity/fund-pool?bucket= | S&P/Nasdaq 管理人官方直销当前可申购场外份额与 metadata、直销/限额/暂停证据、coverage/source | 中国低波红利拒绝基金池模式；无官方直销资格不得入当前可申购池 |
| GET /bonds | 持仓、估值、YTM、duration、DV01、期限/贡献、再平衡检查 | 字段逐项可降级，不展示税务 |
| GET /bonds/quotes | 农行两侧 price/YTM、11 字段、报价日期/类型与来源 | client buy/sell 不反转，无交易入口 |
| GET /bonds/cashflows | 按 instrument/日期的预计票息和本金、输入合同版本、coverage | 预测现金流不是成交记录 |
| GET /gold | 当前投资基金的 FE-05 全部字段、NAV/确认日期、状态 | 不提供全市场黄金池 |
| GET /cash | 三类现金、计划用途、覆盖月数、确认日期、历史 | 月度事实；intended 不变成实际持仓 |
| GET /strategies, /strategies/current, /strategies/{id} | 不可变版本、完整 typed parameters、change summary | 新版本不覆盖旧版本 |
| GET /risk?current_or_resolved= | 两种状态、worst_known_risk、evaluation_coverage、unknown_rules、known_findings（每项保留六字段）、resolved history | 总体按 RC-02；RED/YELLOW/INFO 排序；resolved 不进入当前聚合 |
| GET /goals?strategy_version_id= | 目标定义、当前/目标资产、完成度、剩余时间、规划路径/假设/状态 | 当前或明确历史版本，不能建议增加风险 |
| GET /history, /history/snapshots/{id}, /history/reports/{id} | monthly/semiannual/annual、当时策略和状态、原件/更正链 | 原件 immutable，不重算覆盖 |
| GET /system/health | DB/scheduler/collectors/refresh/confirmation/snapshot/backup/maintenance | 登录保护，缺失记录显示“尚无记录” |
| GET /system/settings | 生效运维配置摘要、source验证状态、软件/数据版本 | 不返回 secret，策略修改走 versions |

/auth/login、/auth/logout、/auth/session 和 CSRF 引导为应用登录流程；注销只用 POST + CSRF。/health/live 仅可返回进程 alive，无详细数据库/账户/collector信息。无 Bank/Broker/Fund-account API、导入、交易、主动通知或完整 ledger resource。

<a id="api-03"></a>
## API-03 人工确认与审计

Requirement IDs: SYS-008、SYS-010、EQ-006、GOLD-003、CASH-001、OPS-003。

| Contract | Request / Response | 行为 |
| --- | --- | --- |
| GET /manual-confirmations/context?module&period | 上月/当前事实、revision、确认日期、carry-forward可用项 | 只读，不刷新确认日期 |
| POST /manual-confirmations/preview | module、period、as_of、changed fields、carry_forward、base revisions | 返回完整 old/new、校验、high-impact项、payload hash、preview ID/有效期 |
| POST /manual-confirmations/commit | preview ID、exact hash、base revisions、high-impact challenge response、idempotency key | 有高影响项须完成独立确认；一个短事务写新 facts/audit/confirmation |
| POST /holdings/{id}/archive/preview 与 /commit | holding revision、摘要及确认 challenge | 归档不物理删除历史，不创建卖出成交 |

股票/黄金输入代码、份额、总成本、在途资料；债券输入 instrument code、面额/份数、成本、确认日期；现金输入分类/金额/计划用途。公开报价/NAV 和 coupon conventions 不通过这些账户命令伪装成市场事实。DCA 当前计划可在股票/黄金模块同一人工事实流程更新，不保存逐笔成交。

carry-forward 复制草稿并显式显示所有沿用字段；用户本人 commit 后才标新确认。客户端重试使用同 idempotency key；相同 key 不同内容返回 409，不重复审计或扣减余额（本系统不执行资金扣减）。过期 preview、旧 revision、被归档资产、合计冲突均重新预览。

<a id="api-04"></a>
## API-04 策略、目标、快照更正

Requirement IDs: UI-005、UI-006、GOAL-001、HIST-003、HIST-004。

POST /strategies/preview 输入完整候选参数及 base_version，返回单位/区间/可行性校验、旧新差异和 change summary。POST /strategies 创建新 immutable version 与 activation；没有更新旧版本正文的 PUT/PATCH/DELETE。goal/freshness/rebalance 的修改都是策略版本的一部分，/goals 不独立覆盖当前定义。

POST /history/snapshots/{id}/amendments/preview 与 /commit（报告同理）绑定原件和最新 amendment revision，返回 original/corrected/corrected_at/optional reason 及原历史 strategy_version_id。不可直接 PUT 原 snapshot/report。修正要保留旧数据，并明确派生报告是否另需新 amendment；不得自动用当前策略回写。

**ACR-020 / API-04 candidate amendment commit：** snapshot/report commit 分别使用 `HISTORY_SNAPSHOT_AMENDMENT` / `HISTORY_REPORT_AMENDMENT` 的 shared durable receipt；receipt、一个 HistoryCorrectionRun、一个对应 Amendment 同 root transaction commit/rollback。根命令调用 WU023 transaction-aware primitive，原 standalone root wrapper 保留，不允许 nested run_short_write 或 API 直接创建 amendment。receipt 不进入 history payload，不改变 original hash/strategy/date/source、correction/evidence/recompute/chain规则。

Idempotency-Key 不能替代 challenge、domain preview token/hash、content binding 或首次执行的 explicit latest base；preview/GET不写receipt。成功 exact retry 返回同一 amendment id/manifest_hash 与 `replayed=true`，不重做preview或取当前latest结果；跨session同owner重试仍要求当前有效auth/CSRF，不要求旧challenge重新有效。receipt result缺失或绑定不一致返回503 `INTEGRITY_FAILURE`，不再次执行；无receipt的 stale-first request仍返回409 chain conflict。此增量仅为候选，原 account/strategy endpoint behavior 不变。

系统管理仅可修改运维允许项（调度/保留参数等版本化配置），不能任意提供 URL、上传 PDF/CSV、覆盖数据库、设置金融凭证或绕过 source 验证。Restore 是离线运维过程，不设浏览器备份文件导入接口。

<a id="api-05"></a>
## API-05 展示字段完整性与契约测试

Requirement IDs: EQ-005、BOND-004、BOND-005、GOLD-002、CASH-003、GOAL-002、HIST-002、RISK-006。

API DTO 使用冻结 FE-03/04/05/06 对应字段清单作为契约测试输入；缺失字段必须显式 null/reason，不静默删掉冻结页面项目。Optional low-reliability metric 可以标不可用，不能误报 FRESH 或改变基本导航。接口 schema version、units、quote side、as_of_date、strategy_version 和 immutable history 都有正反向测试。

实际接口契约、序列化器、响应样例和测试代码只在之后获得实施授权的 Work Unit 创建。本架构不声称 endpoint 已可调用。
