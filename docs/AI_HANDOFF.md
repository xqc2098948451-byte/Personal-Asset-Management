# 跨 AI 维护与发布交接手册（AI Handoff Index）

本文件用于确保**任何新接手的 AI 助手或工程师**都能在 3 分钟内准确掌握本仓库的开发、测试、发布与正式运维边界，避免重复踩坑。

> **安全红线**：本文件与服务器索引绝不记录任何密码、私钥、会话 Token、个人资产金额或原始来源响应。

---

## 1. 仓库地图与入口

| 路径 | 职责 |
| --- | --- |
| `AGENTS.md` | 项目级协作规则与强约束（先读） |
| `PROJECT_CONTEXT.yaml` | 机器校验的模块索引（**严格 ≤ 24 KiB**，修改受管模块必须递增 `revision` 并更新 `summary`） |
| `VERSION` / `docs/CURRENT_VERSION.md` | 仓库版本、正式服务器当前版本和采集排期 |
| `backend/pam/accounts/` | 账户持仓、现金、定投计划、定投自动扣款（`0022_dca_deductions`）、全链路资金闭环（`0023_cash_account_settlements`）与人工确认账本 |
| `backend/pam/authentication/` & `backend/pam/managed_accounts/` | 正式多账号体系、认证中间件白名单（`middleware.py`，含 `ADMIN_PATHS` 与管理员专属监控路由 `MONITOR_PATHS`）、密码重置、受控彻底删号（`account_purge.py`） |
| `backend/pam/calculation/` & `backend/pam/strategy/` | 纯函数估值、债券 YTM/久期/试算/滚动骑乘推荐（`bonds/`）、风险评估、Schema v4 非对称资金管理与策略预设（回测归档见 `docs/research/backtests/`） |
| `backend/pam/market/` & `backend/pam/jobs/` | 基金/债券/黄金/汇率/收益率曲线/持仓基金底仓披露（`0039_fund_portfolio_disclosures`、`enable-fund-portfolio`）与离线指数身份（`fund_index_identity.py`）、公告规则子包（`purchase_notices/`）、FMSA 同步、7×24 错峰排期与正式账户调度运行时 |
| `backend/pam/core/postgresql_guards.py` | 正式库全表防删/防篡改触发器与结构守卫（**严禁破坏或绕过**） |
| `backend/pam/core/security_audit.py` | 结构化安全审计事件白名单（新增写操作事件必须先登记到 `EVENTS`） |
| `backend/pam/backup/schema_compat.py` | 历史备份模式兼容链（**每次新增 `accounts` / `history` / `managed_accounts` / `market` / `strategy` 迁移后必须登记到此文件，否则 CI 备份回放会拦截**） |
| `frontend/src/views/`, `features/` & `charts/` | Vue 3 + TypeScript + Vite 前端（v9「暮山紫霭 / 午夜雾蓝」液态玻璃双主题、ECharts SVG 图表与系统监控血缘/时间轴交互） |
| `ops/local/release_formal.ps1` / `release_android.ps1` | 正式发布脚本。单次 SSH 探测现网基线并执行累计 CI 覆盖门禁；纯后端改动默认复用已上线前端静态产物（可传 `-ForceFrontendBuild` 强制重编）；联动前端改动时复用单次 `npm ci` / `vue-tsc` 与隔离 `dist-android` 输出，启用 Gradle 缓存（可用 `-SkipAndroid` / `-SyncAndroid`）并执行远端 `.release.lock` 锁外解包与阶段 `[TIMING]` 计时 |
| `ops/server/formal/backup_daily.py` | 正式日备、服务器原生恢复、自动滚动保留最近 7 份密文 |
| `ops/local/pull_formal_backup.py` | 可选取回正式日备密文至本机 D 盘并登记核验结果 |

---

## 2. 本地测试与校验命令（Windows）

### 后端（使用锁定虚拟环境，不要污染全局 Python）
- **锁定后端测试 venv**：`D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\backend-venv\Scripts\python.exe`（Windows 下运行 `pytest` 建议追加 `--basetemp=D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\<run_name>`）
- **运行定向单元测试**（在 `backend/` 目录下）：
  ```powershell
  & 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\backend-venv\Scripts\python.exe' -m pytest -q tests/api/test_managed_accounts.py --basetemp=D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\test_tmp -p no:cacheprovider
  ```
- **检查迁移一致性**：
  ```powershell
  & 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\backend-venv\Scripts\python.exe' manage.py makemigrations --check --dry-run
  ```

### 前端
```powershell
npm --prefix frontend run lint
npx --prefix frontend vitest run <受影响测试文件>
npm --prefix frontend run build
```

### 项目索引与运维脚本
```powershell
python ops/project_context.py generate
python ops/project_context.py check
python ops/project_context.py check --base <基线提交SHA>
python -B -m unittest discover -s ops/tests -p test_project_context.py -q
```

---

## 3. GitHub Actions CI

发布前核对标签提交上与本次改动对应的工作流。后端、前端契约检查按改动路径触发。

1. **`Project context consistency`**：校验 `PROJECT_CONTEXT.yaml` ≤ 24 KiB、生成摘要一致、所有变更模块均已递增 `revision`。
2. **`Frontend product contracts`**：启用 `npm` 与 Playwright Chromium 缓存及仅 PR 并发取消，执行 `eslint --max-warnings 0`、类型检查、生产构建、Vitest 与 Playwright 登录冒烟测试。
3. **`Backend product contracts`**：通过 8 个并行分片、`uv` 哈希锁定缓存及 `df -BG` 按需空间检查（启用 `--durations=25` 与仅 PR 并发取消），核对核心计算、定投扣款、公告规则、写入命令、备份兼容性、PostgreSQL 守卫、`test_ci_workflow_contracts.py` 与跨平台 `test_release_android.py`，最后由 `contracts` 门禁汇总。
4. **`Android APK`**（[.github/workflows/android-apk.yml](../.github/workflows/android-apk.yml)，已在 GitHub Actions 禁用自动触发）：正式签名 Release APK 改为本机使用永久签名证书编译（`frontend/android`），同步递增 `versionCode` 后发布至正式服 `/downloads/`（`pam-android-latest.apk` 与 `version.json`，指向 `https://110.42.240.113`）。

---

## 4. 正式服务器架构与运维边界（`ssh tencent-pam`）

- **主机**：`pamtest@110.42.240.113`，公网入口 `https://110.42.240.113`
- **服务器侧索引**：`/home/pamtest/SERVER_INDEX.md`（免翻历史直接查看现场布局）
- **发布路径**：`/home/pamtest/pam-formal-releases/<full-sha>`，当前线上软链 `/home/pamtest/pam-formal-current`（自动保留最近 2 个版本）
- **4 项用户态 systemd 服务**：
  - `pam-formal-db.service`（PostgreSQL 16，端口 `55443`，库名 `pam_formal_published`）
  - `pam-formal-web.service`（Waitress WSGI API）
  - `pam-formal-scheduler.service`（采集与正式账户刷新调度）
  - `pam-formal-https.service`（Caddy HTTPS 入口）
- **独立定时任务**见[现行排期](CURRENT_VERSION.md#现行采集与运维排期)
  - **v4.3.0 正式变更（2026-12-20，全站 UI 重构与盘中参考退役，已双端上线）**：标普 500、纳指 100、上金所 Au99.99 和国际金价 XAU CFD 四路盘中参考已从代码排期、监控和页面移除。`pam-formal-intraday-reference.timer` 与配套 service 已随 `v4.3.0` 正式上线在 `tencent-pam` 停用并清理，不再随模板安装。旧命令入口返回 `SKIPPED / INTRADAY_REFERENCE_RETIRED`，请求数为零。历史记录仍可审计和备份，`/api/v1/market-references/` 仅读取日线参考，不参与估值。
  - 同批 UI 改版重构总览、股票、黄金、债券、现金、策略、历史、设置及账号与系统管理 9 屏界面，统一排版字阶、无边框筛选标签与窄屏导航，移除盘中行情卡片及股票手动导入披露 JSON 入口。仓库及生产双端均已上线 `v4.3.0`（Web + Android `versionCode: 50`），发布状态见[当前版本](CURRENT_VERSION.md)。
  - 本地验收修复了股票和黄金持仓管理控件加载期间点击无响应的问题。[账号删除流程](../backend/pam/authentication/managed_accounts.py)在原有管理员、停用状态及用户名确认检查后，同一事务内清理目标账号的资金状态、储蓄预留和每日资产快照，保留其他账号数据。见[合成账号回归测试](../backend/tests/api/test_managed_accounts.py)。未改历史迁移，未操作现场账号。
  - `pam-formal-capital-services.timer` 每 15 分钟触发一次，投递到期邮件告警并可选同步 FMSA。
  - `pam-formal-observer.timer` 约每五分钟写入 `/home/pamtest/pam-formal/operations/runtime.json`，并同步记录脱敏按日按小时分片 `/home/pamtest/pam-formal/operations/runtime-history/YYYY-MM-DD/HH.json`（单分片 `<= 16 KiB`、`0700/0600` 权限、保留 8 UTC 天）。
  - `pam-formal-storage-guard.timer` 每分钟检查磁盘余量。低于 10 GiB 时登记停采标记。
  - `pam-formal-log-retention.timer` 每天北京时间 05:45 执行日志留存清理。
  - `pam-formal-daily-backup.timer` 每天北京时间 06:05 执行加密备份和服务器原生恢复。
- **数据库角色隔离**：
  - 运行角色：`pam_formal_application`（配置于 `/home/pamtest/pam-formal/config/web.env`，无 `schema public` 建表权限）
  - 引导角色 `pam_formal_bootstrap` 用于受审的迁移、授权及日备结构预置。凭据文件由正式运维账户私有保管。
  - 日备角色 `pam_formal_backup` 按正式库和获准列授予只读权限。日备运行使用该账号，数据库结构变化后按受控流程重新核定。

- **初始基线冻结文档**：`docs/BASELINE_MANIFEST.md`、`docs/BUSINESS_BASELINE.md`、`docs/FRONTEND_BASELINE.md`、`docs/REQUIREMENTS_TRACEABILITY.md` 为项目初期冻结基线参考；日常维护仅更新 `docs/CURRENT_VERSION.md` 与 `docs/DEVELOPMENT_STATUS.md`（早期演练流水归档于 `docs/archive/`）。
- **正式服务器目录边界（严禁删除）**：`pam-formal/`、`pam-formal-runtime/`、`pam-formal-releases/`（现役 + 上一版回滚）、`pam-formal-current`、`SERVER_INDEX.md`，以及 **`pam-formal-staging/config/`（日备引导凭据与加密密钥）与 `pam-formal-staging/backups/`（日备密文与发布暂存根目录）**。

正式备份状态取自 `/home/pamtest/pam-formal/operations/formal-backup-evidence.json`，并同步发布 8 天脱敏事件历史 `/home/pamtest/pam-formal/operations/formal-backup-history.json`（供管理员监控时间轴回溯展示）。

自 `v4.7.1` 上线后，正式日备在日备和本机原生恢复均通过且主回执发布成功后，自动滚动保留最近 7 份密文（每日一份时约 7 天），另保护上线基线和本轮日备。手动 `prune [--keep N]` 共用日备锁。日备与清理无需 D 盘确认，正式 Web 监控仅展示和告警本机备份与恢复验证两项例行状态。API 保留 `formal_backup.independent` 以兼容既有客户端解码，现行双端版本见[当前版本](CURRENT_VERSION.md)。仍可用 `ops/local/pull_formal_backup.py` 按需取回同轮密文到 `D:/Asset Manage/pam-formal-independent-backups`，核对大小和 SHA-256 后登记独立副本。 [备份运行手册](../ops/server/formal/README.md)

---

## 5. 标准发布流程（需用户明确授权「发布」）

1. 更新 `VERSION` 与 `docs/CURRENT_VERSION.md`；
2. 更新 `PROJECT_CONTEXT.yaml`，以任务开始提交执行 `check --base`，并核对 24 KiB 上限。
3. 按授权范围提交变更、创建同名版本标签，将对应版本合并到 `main`。
4. 等待该版本提交的相关 GitHub Actions 通过。
5. 执行 `ops/local/release_formal.ps1 -Version vX.Y.Z`（支持 `$env:PAM_RELEASE_WORK_ROOT` 覆盖默认工作目录）。迁移通过 `-MigrateApps` 指定，首次启用已预置的日备定时器使用 `-EnableDailyBackup`。脚本按现网基线到目标提交的累计 diff 检查前后端 CI 完整性；纯后端改动自动复用现网已验证 `frontend/` 并免除本地前端构建（可用 `-ForceFrontendBuild` 覆盖）；若目标提交含 `frontend/` 改动，将共享同次 `npm ci` / `vue-tsc` 并以隔离 `dist-android` + `--build-cache` 联动 `ops/local/release_android.ps1` 同步发布签名 APK（可显式传 `-SyncAndroid` / `-SkipAndroid`）。远端先在锁外完成临时目录解包与校验，再进 `.release.lock` 复核基线并切换。
6. 核验 `/alive/`、正式发布提交、前端资源、四项核心服务、`version.json`（或通过 `codex-orchestrator` 的 `ops_verify_release` 核对 `androidSyncStatus == "synced"`）和受影响的定时器。将现场结果补入 [开发状态](DEVELOPMENT_STATUS.md)。
