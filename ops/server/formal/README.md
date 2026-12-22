# 正式运行单元

这些模板面向 `pamtest` 的 systemd 用户实例。正式 Web 和账号调度共用 `/home/pamtest/pam-formal-current/backend`，巡检从同一发布根读取脚本。现有部署状态以前次现场回执为准。 [正式切换回执](../../../docs/evidence/formal-public-cutover-20261125.json)

| 路径 | 内容 |
| --- | --- |
| `/home/pamtest/pam-formal-releases/<完整提交 ID>` | 同一版本的 `backend/`、`ops/` 和前端构建产物 |
| `/home/pamtest/pam-formal-current` | 指向已验发布目录的符号链接 |
| `/home/pamtest/pam-formal-runtime` | `venv/bin/python`、`caddy/bin/caddy`、`postgresql/bin/pg_ctl` 及其同目录的 `postgres` |
| `/home/pamtest/pam-formal/config` | 私有 `web.env`、`observer.env`、`Caddyfile` 和 Caddy 配置目录 |
| `/home/pamtest/pam-formal/data` | 现有正式 PostgreSQL 数据目录的模板位置 `postgresql/` 和 Caddy 数据目录 `caddy/` |
| `/home/pamtest/pam-formal/operations` | 由 `pamtest` 持有的 `0700` 正式回执目录 |

`web.env` 使用 `PAM_ENVIRONMENT=formal`、`DJANGO_SETTINGS_MODULE=pam.config.formal` 及正式 Django 配置所需的数据库和密钥变量。`PAM_FORMAL_PG_PORT` 须匹配 `postgresql.conf` 中的正式环回端口，`PAM_FORMAL_WEB_PORT` 须匹配 Caddy 的环回 upstream。`PAM_FORMAL_SCHEDULER_ENABLED=1` 仅在 `pam-formal-scheduler.service` 单元内启用，避免在 `web` 与采集进程开启调度器标志。`PAM_FORMAL_CONN_MAX_AGE` 默认 `0`，设置大于 `0` 时按正式库连接预算评估。`observer.env` 仅需与 `web.env` 一致的 `PAM_FORMAL_ORIGIN`。

Caddy 继续使用受审的证书、监听和静态文件配置。切换前核对 HTTPS 上游、版本化静态文件和低端口权限。巡检间隔仍为五分钟。盘中参考行情已退役，不再安装对应服务或计时器。旧计时器调用新版命令时返回跳过，不发起请求。存量主机的计时器停用须单独受审。

其余公共市场采集由正式调度租约认领，单轮以独立 systemd 单元在 `pam-formal-collection.slice` 运行。保留原来源、交易日和周末排期。接续时沿用核验过的公开证据，并在正式库按新槽追加回执。旧试运行调度和数据库应保持停止。

临时暂停使用运维目录的 `FORMAL_MARKET_COLLECTION_STOP`。如需同日只放行原排期的一个槽，在同一私有目录原子安装 `0600` 的 `formal-market-single-round.json`，格式为 `{"kind":"PAMFormalMarketSingleRoundV1","slot":"2026-11-26T10:00:00+00:00"}`。槽使用带 `+00:00` 的整点或半点 UTC，限制按该槽的北京时间日期生效。确认正式调度支持单轮限制后再移走市场暂停标记。该日其他公共槽跳过，账号刷新继续，次日新槽自动恢复原排期。

`pam-formal-storage-guard.timer` 每分钟检查正式数据盘与采集目录所在盘的余量。任一低于 10 GiB 时，在私有运维目录建立 `STOP_REQUESTED`，拦截正式市场采集。磁盘恢复后标记仍保留，按受控恢复流程处理。正式巡检（`pam-formal-observer.timer`）每五分钟在写回 `runtime.json` 的同时，按 UTC 日期与小时写入脱敏历史分片 `runtime-history/YYYY-MM-DD/HH.json`（严格限制 `<= 16 KiB`、`0700/0600` 权限、仅含服务状态/TLS/内存与磁盘字段并保留 8 天），供管理员监控时间轴读取；写入异常独立隔离，不影响告警与停采判断。正式发布脚本安装并验证保护单元。

正式日备 `pam-formal-daily-backup.timer` 每天 06:05（北京时间）执行。首次启用前，用候选发布根和正式 Web 环境执行 `python -B -m ops.server.formal.backup_daily provision` 授予专用账号列级只读权限并核定正式结构。执行 `python -B -m ops.server.formal.backup_daily run` 可补跑当前槽。发布使用 `release_formal.ps1 -Version <版本> -EnableDailyBackup` 接通定时器。正式表结构变更后，按授权使用同入口 `refresh-schema` 重新核定结构和只读权限。

日备使用单次只读 PostgreSQL 快照，清除密码、会话、激活与重置凭证及正式能力密钥。在独立的服务器原生 PostgreSQL 校验恢复表内容和数据库守卫。密文、历史回执和工作目录保存在正式 staging 私有目录，监控回执 `formal-backup-evidence.json` 及脱敏 8 天事件历史 `formal-backup-history.json`（`<= 16 KiB`，不含摘要路径）写入正式运维目录。服务器保留 10 GiB 磁盘最低余量。

日备与本机原生恢复均为 `VERIFIED` 且主回执发布成功后，自动滚动保留最近 7 份密文（每天一份时约 7 天）。按修改时间、文件名降序取前 7 份，另保护上线基线和本轮日备摘要对应的密文。仅清理备份目录直属、文件名为 64 位小写十六进制摘要加 `.age` 的普通文件，跳过符号链接、`receipts/` 和其他子目录。自动清理失败记录 `FORMAL_BACKUP_PRUNE_FAILED`，已发布的核验结果保持有效。手动执行 `python -B -m ops.server.formal.backup_daily prune [--keep N]` 使用同一把锁和摘要保护，N 为正整数，默认 7，失败返回非零。

正式监控仅对本机备份和本机恢复验证告警。日备和清理均无需 D 盘独立副本确认。需要额外副本时，仍可在 Windows 执行 `ops/local/pull_formal_backup.py` 取回同轮密文至已批准的 D 盘路径，核对大小、SHA-256 后登记回执。

在运维目录准备原来源策略、私有的 `collection-data/raw-bodies` 与 `collection-data/tmp` 目录。用服务器原生证据库导出的公共日历基线核对 SHA-256，停止正式调度后，用候选代码执行 `manage.py configure_formal_collection activate --database <正式库> --calendar-seed <私有归档> --calendar-sha256 <摘要>`。同一声明重试使用同一份归档。检查正式库、Web 和两个计时器后启动正式调度，待旧租约过期并核对新代次。按原自然窗口检查正式 JobRun、源原件及数据表。

需要回退时，先让正式采集退出其当前窗口，停止调度，再执行同一命令的 `withdraw --database <正式库>`。撤回收单并禁用公共作业，保留已发布证据。恢复旧应用路径后重新启动账号调度。原生来源如处在未完成状态，保留该状态并在再次启动公共采集前核对。

正式切换、回退与清理须按受审流程进行。切换前核对现有单元覆盖配置、运行时真实路径、数据卷、回执目录及旧发布回退点。协调 Web 和调度器的切换窗口。正式运行用户在切换链接或重启调度器前，用候选后端和正式环境执行 `manage.py check_formal_release_idle`。检查发现正在运行的采集、90 秒内到期的公共任务或活动采集单元时，等待当轮结束后再复查。切换后执行以下只读检查。

```sh
/home/pamtest/pam-formal-runtime/venv/bin/python -B \
  /home/pamtest/pam-formal-current/ops/server/formal/verify_release.py 'FULL_COMMIT_ID'
```

检查覆盖链接目标、两个后端单元已加载的工作目录和启动入口，以及当前主进程的实际目录。发布包指纹、服务健康、HTTPS 和下一轮采集结果需依据各自现场回执核验后再决定清理范围。

## 运维日志保留 30 天

以 `pamtest` 身份将 `--log-dir` 指向专用的日志目录。可重复传入该选项，工具只检查各目录的直接子项。请把数据库、备份、回执和证据目录留在清理范围之外。工具忽略软链接、硬链接和包含数据库、备份、证据等受保护名称片段的文件。Linux 删除前会临时申请独占文件租约，以跳过仍处于打开状态的日志。清理目录应由运行账户控制，日志写入端应在轮转后关闭旧文件。 [Linux 文件租约](https://man7.org/linux/man-pages/man2/F_SETLEASE.2const.html)

默认按修改时间保留 30 天，恰好达到截止时间的文件仍保留。允许的名称为 `*.log`、`*.log.*` 和 `*.jsonl`。`--days` 最小为 1，JSON Lines 日志至少保留 30 天。实际清理需要支持文件租约的 Linux 文件系统。先从包含该工具的发布根预览。

```sh
cd "$HOME/pam-formal-current"
"$HOME/pam-formal-runtime/venv/bin/python" -B -m ops.server.formal.log_retention \
  --log-dir "$HOME/pam-formal/logs" --days 30 --dry-run --json
```

JSON 摘要中的 `scanned` 统计扫描到的普通文件，`pruned` 和 `freed_bytes` 分别统计清理文件数和文件字节数。预览时这两项为预计值。非 Linux 主机可预览文件名、类型和时间，打开状态须在 Linux 核对。

模板每天在北京时间 05:45 由用户实例运行，错过时段后于计时器再次启动时补跑。默认目录为 `$HOME/pam-formal/logs`，目录不存在时服务跳过。正式启用前核对专用目录和预览结果，将服务和计时器复制到 `~/.config/systemd/user/`。若使用其他日志目录，同步调整服务中的 `ConditionPathIsDirectory` 和 `ExecStart`。经授权后执行以下命令启用并核对排期。

```sh
systemctl --user daemon-reload
systemctl --user enable --now pam-formal-log-retention.timer
systemctl --user list-timers pam-formal-log-retention.timer
```

主机默认命名空间的 journal 由 root 单独配置。经主机变更授权后，在已审发布目录运行 `sudo sh ops/server/formal/install_journald_30d_retention.sh`。脚本在 `/etc/systemd/journald.conf.d/pam-retention.conf` 设置 `[Journal]` 的 `MaxRetentionSec=30day`。重复运行会保留相同配置并重启 `systemd-journald.service`。管理员可通过 `systemd-analyze cat-config systemd/journald.conf` 核对最终生效顺序及 `MaxRetentionSec`，并通过 `systemctl is-active systemd-journald.service` 核对服务状态。该设置适用于主机默认 journal 中的全部服务，journald 按归档文件清理。 [journald 配置参考](https://www.freedesktop.org/software/systemd/man/latest/journald.conf.html)

## 资本服务

正式发布验证末段安装并启用用户级 `pam-formal-capital-services.timer`。首次启动约 2 分钟后触发，此后每 15 分钟运行一次
`manage.py run_capital_services --auto-sync-fmsa`，沿用正式 backend 和私有 web.env。
未设置 PAM_FMSA_BASE_URL 和 PAM_FMSA_TOKEN 时跳过同步，仅配置其中一项会报告配置失败。
邮件由 PAM_EMAIL_ALERTS_ENABLED 控制，启用时配置 PAM_SMTP_USER、PAM_SMTP_PASS 和 PAM_ALERT_TO。

用 `systemctl --user status pam-formal-capital-services.timer` 核对排期，用
`journalctl --user -u pam-formal-capital-services.service` 核对 JSON 统计。
每轮最多认领 32 条，失败 10 分钟后重试，第五次失败进入 FAILED。终态失败或同步失败使命令非零退出。
健康页按服务区分 DISABLED、NEVER_RUN、HEALTHY、STALE、FAILED。心跳超过 45 分钟视为过期。
空队列正常轮询只更新心跳，最近投递成功时间与终态失败记录独立保留。
