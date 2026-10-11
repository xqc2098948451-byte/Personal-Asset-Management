# ADR-004 Scheduler

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: OPS-001、OPS-007、HIST-001。

## Choice

APScheduler3.11 BlockingScheduler独立Python进程，运行trigger内存化、配置/JobRun/slot/lease由业务DB持久化，单实例、coalesce与max_instances=1。

## Alternatives considered

OS cron/Windows Task Scheduler直接每任务；Celery+Redis；APScheduler4架构。

## Why chosen

跨平台集中调度，共用Django域服务，无queue服务依赖；持久化execution与startup reconcile使重启行为可验收。单instance满足小规模。

## Trade-offs

不是分布式durable queue；必须明确missed slots、进程锁/DB fencing、幂等和错误记录。MemoryJobStore不能被说成持久化任务仓库，数据库恢复协议是本系统职责。

## Migration difficulty

低到中。稳定job contract和JobRun记录可迁移OS定时器/queue；若换APScheduler4需按其API重写触发层并重测misfire/coalescing，不能混用3/4参数。

## Evidence and validation boundary

[APScheduler3.x官方用户指南](https://apscheduler.readthedocs.io/en/3.x/userguide.html)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
