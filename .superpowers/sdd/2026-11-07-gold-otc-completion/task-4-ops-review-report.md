# Task 4 独立运维代码审查

日期：2026-11-08。范围：参数化 operational package 及 Root 打包依赖；不是实际部署批准。

## 结论

- **规格结论：CHANGES_REQUIRED。** 主流程覆盖 Task4 所需的前向封签、0036 单项准入、分相位七角色、受限初采和独立证据状态，但长时间全站停服没有被已批准设计确认为必要或接受。
- **质量结论：CHANGES_REQUIRED。** 存在 2 项 Important，0 项 Critical，0 项独立 Minor；修复并定向复审前不能冻结执行。
- **实际执行结论：NOT_REVIEWED / NOT_APPROVED。** 尚无最终实际 source/UI/authority/baseline/plan/review 绑定。本报告不签发精确执行许可，也不把此前 Root 的 STOP 恢复算作本包证明。

## Important findings

### O1 — 初采期间不必要地保持整个访问服务关闭

位置：`D:/Asset Manage/pam-gold-otc-20261107/publication/controller.py:38`、`:47`、`:60`；`native_host.py:150`、`:176`、`:212`；`contract.py:107`。

当前先停止 scheduler、web、Caddy，完成准入与 actual 七角色后直接运行最多 3000 秒的初采，直到初采和审计完成才恢复三 core。这把原网站的停机窗口扩大为最长约 50 分钟加准入/探针/审计耗时。设计要求唯一 scheduler、有界初采和资源隔离，没有要求 web/Caddy 在整个初采中停机；不能从“允许发布”推定接受这段长停机。

初采的必要互斥是原 scheduler ProcessLock、已过期 lease generation、不运行自然 scheduler、无其他 collection worker，以及原全局 host/PDF/day guards。完成短暂准入和封签切换、actual 图验证后，已具备先启动新 web/Caddy、保持 scheduler 停止的结构条件；只读池页面也能表达部分缺项。这里不建议在迁移中保持旧 web 运转。

最小修复：拆分“全部 core 停止的准入阶段”和“web/Caddy 已恢复但 scheduler 仍隔离的初采阶段”，同步修改 live_gate/worker guard/状态标记和恢复方法；初采前验证新 web/Caddy 的精确身份和可用性，初采后才恢复 scheduler 与原普通 timers。保留失败时原 STOP/finalizer 边界。测试应直接断言初采调用发生时 web/Caddy 已可用、scheduler 未启动，且控制异常不会误恢复 scheduler。若确有必须长停机的依赖，需要先提出具体技术依据和明确的可用性约束，当前代码没有提供该依据。

### O2 — STOP 持久化失败会跳过全部失败保护

位置：`D:/Asset Manage/pam-gold-otc-20261107/publication/native_host.py:254`–`:261`。

STOP 文件的 create-only 写入处在 try/finally 之外。如果磁盘满、I/O 错误，或存在检查后其他保护者恰好创建 STOP 导致 O_EXCL 失败，函数立即退出；停止 core/timers、停止自有 initial unit、释放本控制器冻结的 scheduler 三项都不会执行。独立 ExecStopPost 调用同一个函数，也会遇到同一失败。尤其在 ARMED 后已 SIGSTOP 而 STOP 尚不存在的故障窗口，可能留下冻结进程，或在 initial 子 unit 存活时失去回收动作。

无主机最小故障注入：仅替换 C.write 为抛出 OSError('injected ENOSPC')，其余保护操作替换为内存事件记录。实测输出：
```json
{"probe":"STOP_WRITE_FAILURE","error":"injected ENOSPC","protection_actions":[],"host_operations":0}
```

最小修复：把 STOP 创建本身纳入外层保护 try/finally；持久化失败必须仍尽力停止明确归属的 core/timers、回收精确 initial unit，并最终 thaw/TERM 自有冻结 PID。保留并报告 STOP 写入错误，不能伪称 STOP 已持久化；并发已创建 STOP 应保留既有文件。增加单独覆盖 STOP 写入失败的故障注入，不能只覆盖 systemctl 失败。

## 已核对的优点与边界

| 项目 | 代码审查结果 |
| --- | --- |
| 前向 source overlay | release_builder/prepare_sources 从指定 sealed V17 加载并逐文件验 SHA；仅 A/M 产品 delta，旧 manifest scopes/entries/calendar policy 保留，运行时只做精确锚点扩展，不替换原 RC。 |
| staging 与封签 | source/UI/control 三个固定根 create-only；拒绝路径穿越/链接、额外或缺失 payload、大小超界；plan/review/raw controls/authority/baseline/source/UI 各层绑定，部分失败保留，不自动清理或复用。 |
| prospective / actual | prospective 明确验证新 gold file/setting/table 不存在，仅虚拟 gold binding/未来 unit bytes；保留真实旧 scope 验证、真实 0035/13/12 与独立三 closure。actual 不保留该虚拟层，要求完整 native preflight 与 0036/16/15。 |
| 单项迁移和旧数据 | native MigrationExecutor 必须只有 0036 forward；单 BEGIN IMMEDIATE + 60s/progress fence + authorizer，DDL/record/scope/3defs 同事务。旧 schema、旧 settings、旧 definitions/cursors 全行相等；新 cursor 按实际插入时刻之后的合法槽计算，原 disabled 行保留。个人表只读取 COUNT；初采个人事实不写的保证仍依赖已审产品写路径，不将 COUNT 相等夸大为任意内容的密码学证明。 |
| 原资源、时限和唯一执行 | 原 S/E、STOP、BackupLease、controller、原父 2560MiB/160% 和池 1280MiB/120% 被显式检查。初采使用原 ProcessLock 与过期 generation，不创第二 scheduler；单 512MiB/16tasks transient unit 归入原 collection slice。 |
| typed 初采 | 独立 authority SHA，真实 start 捕获一次；不伪造 18/20 时点；fees→returns→nav 共用 typed activity，限额上界 3000s/133 EID/4 SGE/256MiB/79 PDF、保留 180s 恢复空间；旧 000307 NAV 复用。调用原产品 collector/context，而非另建绕过 host/PDF/day 的运输器。最终 source guard 语义随集中 source fixes 另行复审。 |
| 初采异常与回收 | 初采 systemd Timeout/父 subprocess 异常都会调用 stop_initial，核对精确 plan Description；缺失 typed terminal receipt 明确失败，不重开 once claim。O2 是该保护体系的独立缺口。 |
| 来源部分失败与控制失败 | 完整 worker 的 typed source failure 可记录为 source FAIL，而 publication 仍可继续；control exception/缺 receipt 不冒充成功，并走保护。自然估值、下一自然采集、完整备份保持独立 PENDING。 |
| API 与 decoder/TLS | probe_api 在物理只读边界内执行真实 Owner public pool handler/DB，仅输出市场 wire，并明确标注 process-local；本地 Node 编译实际 TS decoder 与原 ApiError AST，按实际 wire SHA 解码；外部工具使用正常 TLS 信任验证静态树和匿名 403。主机回环跳过 TLS 信任的证明没有冒称外部 TLS PASS。 |

## 本轮验证与身份

只执行本地无主机故障注入和字节校验；未重跑实现者已报告的 58 项测试，未把该报告当本轮重新执行证据。25 个 local-controls-manifest 声明文件的 size/SHA 全部一致，无 mismatch。

- local-controls-manifest.json SHA256：`8e5bcc904b423ebf48248b1fc2050686ee702f8119fc87e1f1091e2c6462c92d`
- release_builder.py SHA256：`74b102eff555bcab8d05ee564b629f46f867bada3ccdb5b9ee978ea9a3e9ade0`
- prepare_sources.py SHA256：`1dca814eeeb70a9e60dd6bc4b9756741b377232c6643be9081d19c3db53b496a`

已阅读 Task4 brief、批准设计、实现报告、HOST_ADAPTER、manifest，以及 operational executable 主链和打包依赖；为确认运维调用边界，仅有限读取产品 typed 初采/scope/ProcessLock 与本地旧 probe runtime。没有重开源代码审查已有四项发现，也没有修改任何实现代码。

## 实际项仍不能验证

尚未验证最终 HEAD/source/UI 构建身份、fresh Linux baseline、最新 Windows coordination claim、精确 authority/effective boundary/实际冻结 plan、原生七角色真正运行、实际 cgroup/systemd/PID 回收、0036 实际落库、真实 HTTP/解析/不可变写入覆盖、实际 Owner wire 解码、外部可信 TLS、自然新输入估值、下一合法自然采集或同月完整备份。

参数化代码修复后仍须对最终冻结字节及上述主机边界做独立精确审查。无 SSH/网络/来源 HTTP、服务控制、数据库迁移、备份/crypto、恢复、清理、关机、checkout/index/HEAD 写入或子代理操作。

