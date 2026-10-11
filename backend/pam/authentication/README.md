# WU-002 Authentication & Security Shell

仅实现认证安全壳。身份唯一来源为 Django 内置 `auth.User`，固定用户名 `owner`。
用户表必须恰好只有一个有效 owner；多用户或无效 owner 时服务端失败关闭。
没有 admin、注册、Web 密码恢复、bearer token、资产或详细健康接口。

## 本机受控命令

在仓库根目录的 PowerShell 中运行。使用已核验 Python 3.13.16 环境，数据库默认位于
Git 忽略目录 `ops/local/.artifacts/auth.sqlite3`，不在静态 Web 根目录。
WU-003 继续在同一文件扩展 core schema。`PAM_DB_PATH` 为 canonical 数据库配置；
`PAM_AUTH_DB_PATH` 兼容旧环境变量，同时指定不同路径时拒绝启动。默认文件不改名、不自动移动。
首先通过受控本机秘密渠道向进程环境注入稳定 `PAM_SECRET_KEY`；真实 key 不放在命令参数或 Git 中。
迁移必须显式执行；应用启动不会自动迁移。

```powershell
New-Item -ItemType Directory -Path 'ops/local/.artifacts' -Force | Out-Null
& 'backend/.venv-current/Scripts/python.exe' 'backend/manage.py' migrate
& 'backend/.venv-current/Scripts/python.exe' 'backend/manage.py' bootstrap_owner
# 遗忘或更换密码时，由有本机权限的 operator 执行：
& 'backend/.venv-current/Scripts/python.exe' 'backend/manage.py' recover_owner
```

两个 owner 命令均使用 `getpass` 交互输入并确认密码，不接受密码参数；终端不能隐藏输入时拒绝。
Django 标准密码验证器要求至少 12 字符，并排除常见、纯数字和与用户名相似的密码。
仅启用 `Argon2PasswordHasher`，实际编码为 `argon2$argon2id$...`。
bootstrap 在 SQLite `BEGIN IMMEDIATE` 事务中重新检查空用户表，防止并发建立两个 owner。
recover 原子更新密码并删除所有 DB session；Django 本身的 session auth hash 也会拒绝旧密码会话。
没有为使用者创建真实 owner 或选择真实密码；测试凭据仅供临时测试数据库使用。

保留 WU-001 的 dev/test `PAM_SECRET_KEY` 注入机制。默认随机 key 只在单进程生命期有效；
该缺省仅可用于匿名 alive/CSRF 引导和 WU-001 冒烟。未显式注入 key 时 owner 命令拒绝，
login/logout/session 和 protected 资源返回 `503 AUTH_UNAVAILABLE`，不允许以随机 key 启用认证。
operator 必须在重启/多个进程中注入同一稳定 key，以维持 session 和 IP HMAC bucket 连续性；
不可将真实 key 写入 Git、命令参数或日志。secret 轮换需后续受控流程，不属于本 WU。

## HTTP contract

路径沿用项目 trailing slash；所有响应 `Cache-Control: no-store`。

| Endpoint | 请求 | 成功响应 | 失败 |
| --- | --- | --- | --- |
| `GET /alive/` | 匿名，无需 DB/session 解析 | `200 {"status":"alive"}` | 其他方法 405；非允许 host 400 |
| `GET /auth/csrf/` | 匿名同源 | `200 {"csrfToken":"<masked token>"}`，设置 CSRF cookie | 其他方法 405 |
| `POST /auth/login/` | JSON `username/password`，CSRF cookie + `X-CSRFToken` | `200 {"authenticated":true}`，轮换 session key 与 CSRF secret | 400 非法输入；403 CSRF/统一凭据失败；429 临时冷却；503 临时 DB 故障 |
| `POST /auth/logout/` | owner session + CSRF | `200 {"authenticated":false}`，删除 DB session/cookie | 403 未登录/CSRF；其他方法 405 |
| `GET /auth/session/` | owner session | `200 {"authenticated":true}` | 403 未登录/失效/非 owner；其他方法 405 |

session 查询选择匿名 403，保持匿名例外只限 alive、CSRF 引导与 login；不暴露 owner 名、
session ID/hash、DB 信息或系统细节。前端未来根据 machine code 处理登录状态，无需前端 guard 承担权限。
错误 envelope 为 `code/message/field_errors/request_id`；request ID 服务端生成，不接受客户端值。
核心 code：`AUTH_REQUIRED`、`OWNER_REQUIRED`、`SESSION_EXPIRED`、`CSRF_FAILED`、
`INVALID_CREDENTIALS`、`LOGIN_COOLDOWN`、`INVALID_REQUEST`、`INVALID_CONTENT_TYPE`、
`INVALID_HOST`、`METHOD_NOT_ALLOWED`、`AUTH_UNAVAILABLE`。
不存在用户名和密码错误都返回同一凭据失败，不把 Django/SQLite 异常内容发给客户端。

## CSRF 与默认权限

启用 `CsrfViewMiddleware`；匿名 login 另使用 `csrf_protect`，不依赖 DRF 的匿名认证行为。
全局 owner middleware 对所有已解析写视图调用 Django 标准 CSRF 检查，覆盖 DRF callback 的
`csrf_exempt` 标记；token、Origin 和 HTTPS Referer 仍由 Django 校验，没有自制 CSRF。
DRF 默认 `SessionAuthentication` + `IsOwner`；全局 middleware 同时保护普通 Django 视图。
所有可解析资源默认要求 owner；未注册路径仍为 404。测试专用 protected API 不进入生产 URL 表。

## 持久化限速与会话

SQLite `journal_mode=DELETE`、foreign keys、5 秒 busy timeout、`transaction_mode=IMMEDIATE`；不启用 WAL。
认证部分仍为 Django auth/contenttypes/session migrations 和 `authentication/0001_initial.py`；
WU-003 增加同库 core migration，见 [core 持久化协议](../core/README.md)。
`LoginAttempt` 每个维度/key 一个唯一计数行：failures、last_attempt_at、cooldown_until；不是逐次日志。
account 单 bucket 包含所有用户名尝试，避免换用户名/IP 绕过单 owner 限制。
IP 仅取真实 `REMOTE_ADDR`，存储带 secret 的 HMAC-SHA256，不保存原始 IP、输入用户名或密码。
不读取任意 `Forwarded`/`X-Forwarded-For`，无 Redis 或内存计数器。

一次事务包含阈值判断、Django 凭据检查及两维状态更新；SQLite 写锁跨线程/进程串行化，
Argon2 验证也在该短事务内。等待超过 busy timeout 返回 503，失败状态不会部分更新。
第 N 次错误凭据返回 403 并建立 cooldown，之后请求返回 429 + `Retry-After`。
account cooldown 优先，不给被阻断请求分配新 IP 行。冷却结束重置；失败窗口无活动后重置；
成功清理 account 与当前 IP 失败计数，保留其他 IP 的冷却。超过一天/失败窗口且已无有效冷却的 IP 行清理。
单 owner 方案有全局写锁吞吐限制；生产参数与 proxy trust 仍需后续 runtime Gate 验证。

DB session cookie 仅为 opaque session ID，`HttpOnly`、`SameSite=Lax`。
每次有效 owner 请求在服务端检查 `_pam_started_at`/`_pam_last_seen`，并将 DB/cookie expiry
限制为 idle 和剩余 absolute 生命周期中较短者；活动仅续 idle，不重置 absolute。
缺失/非法/未来时间戳失败关闭；logout、密码变化、DB expiry 及服务端超时均拒绝旧 cookie。
同一 owner 再登录也显式轮换 key；仅成功验证密码后才建立新的 absolute 起点。
响应阶段 session 保存也有错误边界：并发撤销返回 `403 SESSION_EXPIRED`；临时写锁返回
`503 AUTH_UNAVAILABLE`，不输出 HTML/traceback，释放写锁后旧有效 session 可继续使用。

## 开发/测试配置

以下为开发测试安全值，尚未确定最终生产参数。

| 环境变量 | 默认 | 含义 |
| --- | --- | --- |
| `PAM_ENVIRONMENT` | `development` | 仅 development/test，生产 runtime 未实现 |
| `PAM_AUTH_DB_PATH` | 忽略目录 auth.sqlite3 | operator 指定私有认证 DB 文件 |
| `PAM_TRANSPORT_MODE` | `loopback_http` | 可选 `https`，同时启用 session/CSRF `Secure=True` |
| `PAM_SESSION_IDLE_SECONDS` | 1800 | 服务端 idle 上限 |
| `PAM_SESSION_ABSOLUTE_SECONDS` | 28800 | 服务端 absolute 上限 |
| `PAM_LOGIN_ACCOUNT_LIMIT` | 5 | account 有界失败阈值 |
| `PAM_LOGIN_IP_LIMIT` | 10 | IP 有界失败阈值 |
| `PAM_LOGIN_COOLDOWN_SECONDS` | 300 | 临时 cooldown |
| `PAM_LOGIN_FAILURE_WINDOW_SECONDS` | 900 | 无新失败后计数重置窗口 |

整数值必须为正。HTTPS cookie 配置测试不代表 HTTPS Gate 或证书信任已通过。
同源 CORS 无开放例外；`nosniff`、`Referrer-Policy: same-origin`、`X-Frame-Options: DENY`。
CSP 默认 self-only，禁止 object、非 self base/form 和 framing；仅 style 允许 inline，
以兼容冻结 Vue/Element Plus/ECharts 的样式，script 仍受 self 限制。生产 runtime 可进一步收紧。

## 验证

```powershell
Set-Location backend
& '.venv-current/Scripts/python.exe' -m pytest -q
& '.venv-current/Scripts/python.exe' manage.py check
& '.venv-current/Scripts/python.exe' manage.py makemigrations --check --dry-run
& '.venv-current/Scripts/python.exe' -m pip check
```

pytest 认证集成测试始终创建、迁移真实临时 SQLite 文件，不使用 mock auth store/in-memory DB。
包含 owner 并发创建、CSRF、默认权限、Cookie、会话生命周期、双维限速并发与真实 Waitress HTTP。
原 WU-001 的 15 项后端回归保持原样；前端和依赖锁无变更。
测试结果只作为 WU-002 候选评审证据，不宣称 WU 完成、生产安全参数已确定或任何部署 Gate 已通过。
