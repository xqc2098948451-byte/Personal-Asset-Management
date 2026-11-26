# 正式运行单元

这些模板面向 `pamtest` 的 systemd 用户实例。正式 Web、账号调度和盘中参考共用 `/home/pamtest/pam-formal-current/backend`，巡检从同一发布根读取脚本。现有部署状态以前次现场回执为准。 [正式切换回执](../../../docs/evidence/formal-public-cutover-20261125.json)

| 路径 | 内容 |
| --- | --- |
| `/home/pamtest/pam-formal-releases/<完整提交 ID>` | 同一版本的 `backend/`、`ops/` 和前端构建产物 |
| `/home/pamtest/pam-formal-current` | 指向已验发布目录的符号链接 |
| `/home/pamtest/pam-formal-runtime` | `venv/bin/python`、`caddy/bin/caddy`、`postgresql/bin/pg_ctl` 及其同目录的 `postgres` |
| `/home/pamtest/pam-formal/config` | 私有 `web.env`、`observer.env`、`Caddyfile` 和 Caddy 配置目录 |
| `/home/pamtest/pam-formal/data` | 现有正式 PostgreSQL 数据目录的模板位置 `postgresql/` 和 Caddy 数据目录 `caddy/` |
| `/home/pamtest/pam-formal/operations` | 由 `pamtest` 持有的 `0700` 正式回执目录 |

`web.env` 使用 `PAM_ENVIRONMENT=formal`、`DJANGO_SETTINGS_MODULE=pam.config.formal` 及正式 Django 配置所需的数据库和密钥变量。`PAM_FORMAL_PG_PORT` 须匹配 `postgresql.conf` 中的正式环回端口，`PAM_FORMAL_WEB_PORT` 须匹配 Caddy 的环回 upstream。`PAM_FORMAL_SCHEDULER_ENABLED=1` 仅在 `pam-formal-scheduler.service` 单元内启用，避免在 `web` 与采集进程开启调度器标志。`PAM_FORMAL_CONN_MAX_AGE` 默认 `0`，设置大于 `0` 时按正式库连接预算评估。`observer.env` 仅需与 `web.env` 一致的 `PAM_FORMAL_ORIGIN`。

Caddy 继续使用受审的证书、监听和静态文件配置。切换前核对 HTTPS 上游、版本化静态文件和低端口权限。盘中参考与巡检由各自计时器触发，沿用 UTC 半小时窗口和五分钟巡检间隔。盘中命令继续执行原采集器静止和正式库绑定检查。

正式切换、回退与清理须按受审流程进行。切换前核对现有单元覆盖配置、运行时真实路径、数据卷、回执目录及旧发布回退点。协调三个后端角色的切换窗口，避免在切换符号链接时开始盘中轮次。由正式运行用户在切换后执行以下只读检查。

```sh
/home/pamtest/pam-formal-runtime/venv/bin/python -B \
  /home/pamtest/pam-formal-current/ops/server/formal/verify_release.py 'FULL_COMMIT_ID'
```

检查覆盖链接目标、三个后端单元已加载的工作目录和启动入口，以及当前主进程的实际目录。盘中角色可在轮次之间没有主进程。发布包指纹、服务健康、HTTPS 和下一轮采集结果需依据各自现场回执核验后再决定清理范围。
