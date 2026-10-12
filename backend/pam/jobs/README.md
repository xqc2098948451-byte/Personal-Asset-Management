# WU-019 调度基础

本模块提供独立 APScheduler 3.11 `BlockingScheduler` 进程。Web 启动不创建调度器；默认没有任何业务 handler、collector 或 retention job。`MemoryJobStore` 只保存本次进程的触发器，配置、slot、attempt、heartbeat、checkpoint 与结果在 SQLite 中。

在已明确迁移的隔离开发数据库上，使用本 worktree 的受锁环境运行 `python manage.py run_scheduler --log-path <私有日志文件>`。启动不会执行 migration、网络请求或创建业务任务。日志按 1 MiB、3 个备份轮转；该文件应位于私有运维目录。生产部署与完整 release/source Gates 尚未验收。

`SchedulerRuntime(handlers={...})` 仅接受代码显式登记的 handler，未登记的名称不能动态 import，也不能取得采集成功状态。WU-020 再登记经 review 的业务 handler。当前 schedule foundation 使用持久 UTC 起点和有界 interval，错过的多个 slot 合并为一个记录，记录 `coalesced_slots`，启动按 LATEST/SKIP 与有限 misfire grace 处理。正常触发不受启动 SKIP 策略影响。主任务 executor 串行、每 job `max_instances=1`、`coalesce=True`；独立 heartbeat 线程不执行业务任务。

主机锁从实际数据库绝对路径派生，数据库 CAS lease 再提供递增 generation。默认 TTL 30 秒、heartbeat 5 秒；TTL 允许 2–300 秒，heartbeat 必须短于一半 TTL。停机释放自己的 lease，强杀后等待真实 TTL 到期；不得清空 lease/run 表来绕过 fencing。进程重启把旧 owner 的 RUNNING attempt 标成 FAILED/INTERRUPTED，保留原 run、版本、checkpoint 与批次结果。attempt 最多 3 次；有 checkpoint 的中断任务优先恢复。

每次选择 pending 前在有界短事务内整理最多 100 条记录。所选 run 在开始时被拒绝，则在另一个有 fencing 的短事务内只重核该仍 pending 的 run 及当前 definition/settings，避免前页合法 FAILED 长期遮住页外的失效版本。旧版本 FAILED 保留 checkpoint/result/原 attempt 失败原因，run 标记 VERSION_CHANGED 并排除自动恢复；不得重绑定旧 checkpoint，新版本 slot 可独立执行。已持久但未开始的 QUEUED 再核对 misfire grace/启动 SKIP，过期标 SKIPPED。候选查询同时拒绝有界页外尚未整理的过期行，自动 `begin_run(check_schedule=True)` 在实际开始的短事务内再次核对时限，避免等待期间越过 grace。真正已提交的 JobBatch 是恢复依据，空 cursor 也能恢复；不以 cursor 是否为空猜测提交。

`begin_run` 返回 `JobContext`、`JobRunRef`、`FencingToken`，绑定 job config version 和命名的 `SystemSetting` 版本。`SystemSetting` 只容纳非秘密运维参数，不 seed 保留天数、预算或产品策略。JobDefinition 要求的 policy/protection 绑定不能由调用方省略；恢复时显式传入原 run 持久的全部绑定，额外绑定仍有效时可以恢复，并继续核验 definition 必需子集和当前 setting 版本。不存在/已变更的版本、旧 attempt、过期或被替换 lease 均拒绝发布。配置变更须递增版本，不能自动给旧 checkpoint 换版本。

`commit_batch(context, batch_key, checkpoint, mutation)` 在同一个 BEGIN IMMEDIATE 短事务内校验 fencing/版本、执行 DB-only mutation、保存批次实际 `BatchResult`、累计实际计数和 checkpoint。mutation 返回实际影响行/已确认结果的计数，不能预测删除或文件 IO 成功；异常或校验失败全部回滚。重复 batch key 不再调用 mutation、不重复计数，复用 key 而更改 checkpoint 被拒绝。checkpoint 限 4096 UTF-8 字节；计数非负、整数、有界。网络、解析、全库扫描和文件 IO 均应在事务外。任务自己的 data generation/FK/资格/pin 比较仍必须在 publication callback 的同一事务内完成，WU-019 不授予行情删除权限。

handler 必须返回 `JobOutcome(complete=...)`；None 或拒绝的部分结果不能报 SUCCEEDED。失败不推进 last-success 或市场数据日期。文件 PRUNING intent、eligibility、backup/read lease 协调和实际 body/observation 清理由 WU-012/020 负责；这里仅保存有界恢复和结果证据。

`read_health` 返回私有 `HealthSummary`，从 DB/lease/heartbeat 判断状态，空结果/未知计数为 None；Web alive 不能证明 scheduler healthy。磁盘满/锁争用记录本进程 storage error，不能因 DB 无法写入而伪造持久成功。维护信息只来自显式 `record_maintenance` 事件。JSON 日志只接受指定事件/字段，永不记录 exception text、余额、密码、session/CSRF 或 raw header。

回退先停进程并保留全部运行/批次/维护记录，通过正常过期 lease 恢复；需要 schema 回退时另做隔离备份与兼容 review。不能依靠删历史、重置 generation 或无条件降级 migration 来恢复。
