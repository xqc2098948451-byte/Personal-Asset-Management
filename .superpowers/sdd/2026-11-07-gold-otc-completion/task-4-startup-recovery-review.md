# Task 4 已准入恢复精确包独立审查

审查时间：2026-11-08 03:17 UTC。审查者：independent-agent:/root/gold_ops_review。

## 判定

- 规格：PASS。质量：PASS。本轮没有 Critical、Important 或 Minor 发现。
- 决定：APPROVED_EXACT_GOLD_RECOVERY，仅绑定下列冻结包及原样 controls，允许经实时门禁的新 stage / launch、已准入服务恢复和未消耗的一次初采。
- 不允许重放 r2/r3、重复准入/迁移、改写旧 Gold scope 或游标、扩额、补跑 backup/crypto、清理旧证据或关机。本批准不是实际启动、初采来源、自然任务或完整备份的 PASS。

## 实际封签

| 对象 | SHA-256 / 身份 |
|---|---|
| 包 | publication/actual-ebb9b3b-r4 |
| plan.json | 6631c00a68d5fc1083ebb05016f42e159a8ae481797add4db14b6d233edddbf9 |
| source commit | ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc |
| release manifest | 90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc |
| authority.json | 179fcfb43c3eb1775464ca86278e6a3b06078d45ebbef55ad5310ef78c8b1b93 |
| before.json | fa953ef5ff56ee9ebd2b4f8872f147f7a980a0b3758e3b0ae1e94acdd207c687 |
| Root transport_recovery_exact.py | d73f5c913722833667204d79152182652976077cae08f08d5950b3e4982d1010 |
| 旧 Gold config | 682253cf2e6c89297a40a8ba44982122094d2f94f51b7dc273d1f1defd11fae9 |
| 原 STOP | 46314d1457970f5bbd5f652492dda9fb93d603db446fd93dbcc2bb1615e843fa |

独立逐字核对 22 controls 及 257 release 文件封签；控制源码与冻结副本一致。相对 r3，仅 observer_runtime.py、backup_runtime.py 改变，其余 255 文件（含 runtime.py）完全相同；manifest 的 Gold scope 保持原 dict，effective_from 仍为 02:38:54.429607Z。native_common、native_process、initial_dml、probe_api 与已审 r3 字节相同，未重审其未变实现或整套产品源码。

before.json 精确等于 03:12:05.678063Z 只读基线文件：原 STOP 存在，3 core / 5 timer 停止，0036、16 definitions / 15 enabled、once=0、Gold revisions=0、DB integrity 正常。新 created_at=03:12:56.975884Z；business=04:12:56.975884Z；audit=04:17:56.975884Z。时间未倒填 Gold effective，原 S/E 未延长。实际执行仍须通过代码内重新观测，不能把此冻结基线当成执行时状态。

## 主要控制审查

1. **独立恢复操作和写集。** `recovery/contract.py:13`、`entry.py:16` 只接受新 operation/decision。`stage.py:16` 仅创建新 source/control 两根，严查前序 manifest、完整文件集合及只有两个 reader 的差异；不传输新 UI、不修改 Caddy、不含 admission.py 或 migration_ddl.py。`native_host.py:131` 对七 unit 仅允许旧 source 路径/manifest SHA 的精确替换，资源和其他字节不变。既有 UI/Caddy 继续绑定 2e5/r3。

2. **先保护到期，再解除精确 STOP。** `controller.py:18`–`:36` 顺序是已准入只读门禁、原 expiry timer 恢复、七角色 pin、资源核对、独立冷 reader 前缀、原 STOP 归档、实际七角色与完整 standalone guard。`native_host.py:323` 起验证原 expiry service/timer 原字节、无 drop-in 与原 S/E；不延长 E。`:342` 起的 STOP 归档同时绑定内容 SHA、size、device、inode、mtime_ns，要求归档目标不存在；rename 原文件并 fsync 两目录，读回原字节，未丢弃失败证据。

3. **冷入口证明不被 runtime 预装掩盖。** `cold_check.py:15` 在每个独立子进程中先确保没有 pam 模块，observer/backup 前缀不先调用 native install；guard 模式实际调用 observer.main guard --check-only 并要求 allowed=true。`role_preflight.py:61` 的 reader 分支同样先运行真实 reader 前缀，之后才进入所需的其他只读证明。只读边界仍禁止 SQL/文件写、网络和子进程；七角色及 guard 结果在 `startup-proofs.json` create-only 持久化后才启动网页。前缀证明未冒充 backup callback 或实际 crypto。

4. **先恢复可用性，再执行初采。** `controller.py:40`–`:60` 在初采前验证 web/Caddy 实际 PID、manifest、资源、HTTPS 静态字节和匿名 403；scheduler 与普通 timers 保持停止。初采完成且审计通过才启动 scheduler，要求新 generation/heartbeat fence，然后恢复 timers。不会再次让初采独占整站至多 50 分钟。

5. **已准入数据与原预算不动。** `native_host.py:290` 每个恢复门禁核对 migrations、完整 sqlite_schema、16/15、Gold 原 config SHA 与 setting 全行、旧控制证据；scheduler 恢复前所有定义和游标全行、原过期 lease 必须等于 before。恢复后仅允许正常 scheduler 的 next_slot/last_success 字段变化。初采过程继续使用已审进程内 DML fence，禁止个人事实/定义/DDL 修改，允许 Owner 并发合法个人写；没有个人表 COUNT 误判。`contract.py:122` 的新 authority 绑定旧 plan/manifest/STOP/config、新 source/manifest、原 S/E；真实 UTC 起始、typed once、000307 复用、最多 133 EID / 4 SGE / 256 MiB / 79 PDF / 3000 秒，实际 deadline 取较早上限。已有 host/PDF/day guards 代码未变。

6. **失败和独立 finalizer。** `native_host.py:252` 中 STOP 持久化失败不会跳过 core/timer stop、initial stop/reap、原 expiry 保留，各项错误汇总。恢复路径不 freeze 进程，因此没有待 thaw 的 frozen core。`controller.py:70` 的独立 finalizer 不依赖业务窗口，除精确 COMPLETE 外保留保护态；没有重试初采或自动重放恢复。实际父 slice 2560 MiB/160%、collection 1280 MiB/120% 和七角色资源仍分别核对。

7. **每日 timer 不补跑 crypto。** `native_host.py:364` 只在旧 timer SHA、今日 LastTrigger、Persistent=yes、原 service 启动时间和当前 inactive/failed、原用户 stamp mtime 全部吻合且当地时间已过 04:00 时恢复每日 timer；随后要求 next 为明日 03:10、LastTrigger 和 service 状态不变。缺证据则保持 daily paused，记录 PENDING_PAUSED_NO_CATCHUP_PROOF。核对实际旧 timer 原文为每日 Asia/Shanghai 03:10；代码没有直接启动 backup service/restore/crypto。旧备份 UNKNOWN 不升级。

8. **Root 传输。** 新 transport 与已审原 transport 的可执行差异仅 import recovery 路径；另有说明文字变化。仍绑定精确 review/plan/controls、当前协调文件 SHA、唯一部署 owner，stage/launch 无自动重试。远端 bootstrap UID1006、私有父路径、无 symlink、O_EXCL/O_NOFOLLOW 新建并核验 stage_entry 原字节后 exec；新 ebb 前缀不覆盖旧失败 runner。launch 保留原有 systemd 父资源限额和独立 ExecStopPost finalizer。

## 验证与未核验边界

读取实现报告、ROOT-HANDOFF、18 项针对性测试实现及 admitted-recovery-green.log（18 passed in 1.63s）；未重跑 18/58/33/17/14/8 套件。本轮执行本地只读封签检查、transport 精确 diff、authority/实际 unit 与 timer 字节核对，并对真实冻结文件做纯 payload/review binding 验证。此前两个 reader 的独立审查 PASS 由 task-4-startup-readers-review.md 承接，不重复读取整 Source/factory。

未执行主机/SSH/来源 HTTP/服务启停/backup/crypto/删除/关机，也未修改实现代码。真实 systemd stage、目录 fsync、七角色、独立 guard、web/PID/TLS、initial once/来源结果、进程回收、scheduler fence、timer 恢复均须由本精确包实际执行证据确认。Owner API wire 的实际 TypeScript decoder 和外部严格 TLS 仍是 Root 后续验收项；本地 listener 的未验证证书 HTTPS 不冒充外部 TLS。自然 valuation/下一自然 slot 和 full backup 保持原证据等级。
