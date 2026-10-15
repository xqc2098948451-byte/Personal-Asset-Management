# 后台任务与健康观测

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="job-01"></a>
## JOB-01 单实例调度与持久化

Requirement IDs: OPS-001、OPS-003、OPS-007、HIST-001。

独立 Python process 启动 APScheduler 3.11 BlockingScheduler，不在 Web worker 注册任务。schedule定义在运维配置，execution records、last-success和恢复状态由Django ORM保存。MemoryJobStore只用于当次运行的触发器；进程启动从DB配置重建，持久化效果不能依赖内存任务队列。

同一主机单scheduler，启动获取独占进程锁 + SchedulerLease CAS fencing；第二个拒绝运行。每job max_instances=1、coalesce、有限misfire_grace_time，错过时间在启动时按持久化slot补做或记录skip；不积压所有漏跑的行情请求。实例/错过执行参数有明确 [官方语义](https://apscheduler.readthedocs.io/en/3.x/userguide.html)，DB中run幂等和lease属于本系统设计。

JobRun 状态 QUEUED/RUNNING/SUCCEEDED/FAILED/SKIPPED；唯一job_key/scheduled_slot，attempt单独保留；异常/超时释放lease后可重试，fencing过期run不能发布。网络超时、重试次数、rate budget、backoff可调但有上限。未完成的RUNNING在restart标interrupted并从幂等checkpoint恢复。

<a id="job-02"></a>
## JOB-02 任务目录

Requirement IDs: EQ-003、EQ-009、GOLD-004、BOND-003、OPS-004、OPS-005、OPS-006、PORT-005、HIST-001、RISK-007。

以下初始运维cadence可配置，不是冻结业务目标的硬编码。业务新鲜度/再平衡周期读取strategy_version。

| Job | 初始计划 / 输入 | 发布物与失败边界 |
| --- | --- | --- |
| market-reference-refresh | 各源收盘后；scope/version | index/T2 observations，失败不阻塞无关T1 |
| fund-nav-refresh | 已确认披露窗口后日更；QDII按各基金cycle | typed NAV + evidence，旧NAV重抓不变date |
| fund-universe-refresh | 日增量/周full reconcile | S&P/Nasdaq 官方直销当前可申购份额池 manifest；未完整不标complete |
| purchase-constraint-refresh | 营业日/公告变化 | QDII status/limits，仅execution |
| bond-quote-refresh | 交易期约每60分钟+收盘；休市跳过 | 农行双边/date/口径，失败保留old+状态 |
| bond-contract-refresh | 初始、周检查、付息公告变化 | 合同revision/schedule，不覆盖历史 |
| freshness-evaluation | 约每小时及读取前的轻量核对 | 当前DataStatus视图，不修改facts as_of |
| valuation-risk-refresh | facts/strategy generation改变及freshness改变 | 同context run/assessment、resolved事件 |
| monthly-snapshot | 月末cutoff后、次月1–5日确认窗口结束时生成，Asia/Shanghai业务日期 | immutable月末as-of输入；无充分数据也保存明确incomplete状态，不臆造过去事实 |
| semiannual/annual-report | 用户策略的半年检查月与年终cutoff | 引用历史snapshots/原策略，缺月标coverage gap |
| system-health | 约60秒heartbeat/DB轻量检查 | 健康日志/状态，只在系统打开时显示 |
| backup | 每日及发布/维护前 | 一致性备份package + BackupRecord，失败不写SUCCESS |
| restore-verification | 周期隔离演练及部署前 | RestoreTestRecord；不覆盖运行DB，不激活collector |
| MarketDataRetentionJob（架构已冻结，未实现） | 经验证独立 retention policy/cadence、required-history/pins、有限批次/预算 | 合法旧行 GC、body prune、checkpoint/summary、maintenance health；不改账户/历史/刷新日期 |

snapshot 按 period_end 选择市场as_of≤cutoff及用户明确确认as_of≤cutoff的账户revision，confirmed_at必须≤captured_at；1–5日用户可明确确认上月末事实，系统保留真实确认时间，不假装月底已提交。missed slot重启只能使用已有、明确针对该历史日期的事实，不能将今天余额自动倒填上月。未确认模块保留旧确认日期与状态；捕获后再收到更正只能新增amendment。新策略生效事件决定cutoff策略，不能使用cutoff之后生效的版本。

<a id="job-03"></a>
## JOB-03 发布顺序、错误与资源

Requirement IDs: OPS-001、OPS-002、RISK-001、RISK-003、HIST-003。

collector 拉取/解析在事务外，accepted observations短事务发布，先validate再增加generation，再invalidate current valuations；部分失败可保存有出处的个别观测，但完整universe/run不会半成品替换。scheduler不能更新账户确认、资金余额或历史快照正文。

每轮记录scheduled/start/finish、items accepted/rejected、latest source as_of、last success data date、error category/attempt；HTTP success≠source data freshness。任务失败不修改旧日期，不产生GREEN兜底，不发邮件/SMS/Push。DB写锁争用有界延迟重试；磁盘满/权限失败停止发布并标unhealthy，不吞异常。

一个task串行运行主要写入工作，web短写可并行等待；不引入Redis/Celery。QuantLib adapter计算串行或显式锁隔离其全局evaluation date，不能在多个线程共享易变全局日期。

<a id="job-04"></a>
## JOB-04 Observability / System Settings

Requirement IDs: UI-007、OPS-001、OPS-007、RISK-008。

| 健康字段 | 真实依据 | Unknown / degraded |
| --- | --- | --- |
| DB health | 连接、schema version、只读轻量query、容量/锁等待 | DB_ERROR/UNKNOWN，无详细公网响应 |
| scheduler health | heartbeat/lease/进程状态 | 超deadline DEGRADED，不用Web在线推定任务在跑 |
| collector health | 各source的last attempt/result/schema validation | 区分access失败、old-data、parse/permission/conflict |
| last successful market refresh | accepted valid observations及对应data dates | 无新数据时原date保留 |
| last account confirmation | 各模块真实 user confirmation | 模块分别显示，不能取一个时间刷新全部 |
| last snapshot | persisted snapshot/cutoff/coverage | failed/partial明确区分 |
| last backup | BackupRecord成功且包完整 | backup≠restore test PASS |
| last Codex maintenance | 运维明确记录的maintenance事件/release ref | 无记录显示未知，不自动猜测Codex使用时间 |
| market retention maintenance（架构已冻结，未实现） | last run/start/end/status、policy/cutoff、candidate/deleted counts、pruned body count/bytes、protected/skipped reasons、oldest retained date by category/scope、DB/body storage、failure/checkpoint | 未运行/计数未确认显示 UNKNOWN；仅 maintenance/storage，独立于 Investment Risk |

JSON structured logs使用request/run/job/source IDs、耗时和错误分类，屏蔽账户数值、密码、session/CSRF、secret和raw敏感header。native日志按容量/天数轮转，本地文件+System Settings即可；不用外部telemetry/SaaS或告警推送。未审查完整健康报告不宣称生产服务通过验收。

<a id="job-05"></a>
## JOB-05 MarketDataRetentionJob 执行合同

Requirement IDs: OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、OPS-007、UI-007、RISK-001、RISK-002、RISK-003、HIST-003、HIST-004。

未来流程：加载/验证 policy → 固定 run time 计算分类 cutoff → 完整解析所有 pins/窗口/fallback/引用与 backup/read lease → 确定排序候选 → 删前重查 generation/lease/FK 并 bounded batches 删除 → 独立资格剪除无有效引用 body → 检查受影响 FK/integrity/availability → 记录 actual summary/checkpoint → 发布 maintenance health。精确资格、并发和文件 PRUNING 协调见 [ACR-03](changes/ACR-001-market-data-rolling-retention.md#acr-03-确定性-gc-资格与并发保护)、[ACR-07](changes/ACR-001-market-data-rolling-retention.md#acr-07-raw-evidence-metadatabody-与内容寻址)、[ACR-08](changes/ACR-001-market-data-rolling-retention.md#acr-08-配置后台任务与失败)。

使用现有单 scheduler/JobRun/fencing，不另设 scheduler。幂等、有界、retry-safe、短事务；每批主动让出 writer，不把网络/全库检查或文件 IO 放在长写事务。部分已验证提交可保留，未提交批次回滚；失败不误报整体 SUCCEEDED，不修改 market as_of/last-success-data-date。保护变化必须重查，缺配置/未知保护跳过或停止。

删不掉意味着数据仍保留，只发布 maintenance/storage warning，不直接产生 Investment Risk RED、Data Status MISSING/CONFLICT 或 valuation NOT_EVALUATED。误删必要输入/证据、FK/hash 损坏才是 correctness/integrity failure，停止受影响 GC/发布并处理恢复。无每轮 VACUUM；压缩是独立 [DEPLOY-06](12-deployment-design.md#deploy-06) 维护。此处没有 job/scheduler 实现。

<a id="job-06"></a>
## JOB-06 当前用途与可调自动刷新合同

Requirement IDs: OPS-008、OPS-009、OPS-010。依[MD09/10](05-market-data-architecture.md#md-09)区分当前用途准入、adapter capability、生产job注册和激活。job正常自动执行，维护工具可选不成为客户日常依赖；人工账户确认不变。本轮所有production source scheduling与destructive cleanup仍DISABLED。

配置必须记录job_id、enabled、source/adapter/version、cadence/disclosure/calendar规则、hard safety ceilings版本与observability；合法配置低于或等于已冻结安全预算；无效/未知/更激进配置拒绝激活。变更configuration有版本/审计，不改StrategyVersion或旧snapshot；source禁止/不可用时停受影响job，保留last valid及原日期。missed slot/coalesce/retry不得增加source机会或重放已spendslot。

JOB02为初始运维例子，不是永久频率承诺；bond“收盘”仍占同小时/日预算，不新增机会。生产激活仍需WU020依赖013..019已集成、适用source/adapter/transport/BodyStore准入与独立review，且安全激活证据精确绑定配置/RC；source当前能力证明不要求先正式激活WU020。完整观测字段见MD09，并由机器维护架构列每job inputs/outputs/mutex/cadence/dependencies/failure；未实现项必须明确planned。
