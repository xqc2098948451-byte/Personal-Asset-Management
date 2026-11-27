# 跨 AI 维护与发布交接手册（AI Handoff Index）

本文件用于确保**任何新接手的 AI 助手或工程师**都能在 3 分钟内准确掌握本仓库的开发、测试、发布与正式运维边界，避免重复踩坑。

> **安全红线**：本文件与服务器索引绝不记录任何密码、私钥、会话 Token、个人资产金额或原始来源响应。

---

## 1. 仓库地图与入口

| 路径 | 职责 |
| --- | --- |
| `AGENTS.md` | 项目级协作规则与强约束（先读） |
| `PROJECT_CONTEXT.yaml` | 机器校验的模块索引（**严格 ≤ 24 KiB**，修改受管模块必须递增 `revision` 并更新 `summary`） |
| `VERSION` / `docs/CURRENT_VERSION.md` | 当前正式软件版本号与版本变更记录 |
| `backend/pam/accounts/` | 账户持仓、现金、定投计划、定投自动扣款（`0022_dca_deductions`）与人工确认账本 |
| `backend/pam/authentication/` & `backend/pam/managed_accounts/` | 正式多账号体系、认证中间件白名单（`middleware.py`）、密码重置、受控彻底删号（`account_purge.py`） |
| `backend/pam/calculation/` | 纯函数估值、债券 YTM/久期/试算/滚动骑乘推荐（`bonds/`）、资产配置与风险评估 |
| `backend/pam/market/` & `backend/pam/jobs/` | 基金/债券/黄金/汇率/收益率曲线采集、7×24 错峰排期与正式账户调度运行时 |
| `backend/pam/core/postgresql_guards.py` | 正式库 691 项防删/防篡改守卫（**严禁破坏或绕过**） |
| `backend/pam/core/security_audit.py` | 结构化安全审计事件白名单（新增写操作事件必须先登记到 `EVENTS`） |
| `backend/pam/backup/schema_compat.py` | 历史备份模式兼容链（**每次新增 `accounts` / `managed_accounts` / `market` / `strategy` 迁移后必须登记到此文件，否则 CI 备份回放会拦截**） |
| `frontend/src/views/` & `frontend/src/features/` | Vue 3 + TypeScript + Vite 前端（按领域拆分子模块） |
| `ops/local/release_formal.ps1` | 正式服务器标准发布脚本（CI 核验 → 打包上传 → 可选迁移 → 切换重启 → 自动保留最近 2 版 → 验活） |

---

## 2. 本地测试与校验命令（Windows）

### 后端（使用锁定虚拟环境，不要污染全局 Python）
- **锁定后端测试 venv**：`D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\backend-venv\Scripts\python.exe`
- **运行定向单元测试**（在 `backend/` 目录下）：
  ```powershell
  & 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\backend-venv\Scripts\python.exe' -m pytest -q tests/api/test_managed_accounts.py
  ```
- **检查迁移一致性**：
  ```powershell
  & 'D:\AI-Collaboration\work\Personal-Asset-Management-19499e27fbb6\backend-venv\Scripts\python.exe' backend/manage.py makemigrations --check --dry-run
  ```

### 前端
```powershell
npm --prefix frontend run lint
npm --prefix frontend run test -- --run
npm --prefix frontend run build
```

### 项目索引与运维脚本
```powershell
python ops/project_context.py generate
python ops/project_context.py check --base <基线提交SHA>
python -B -m unittest discover -s ops/tests -p "test_*.py" -q
```

---

## 3. GitHub Actions CI（发布前必须全部转绿）

1. **`Project context consistency`**：校验 `PROJECT_CONTEXT.yaml` ≤ 24 KiB、生成摘要一致、所有变更模块均已递增 `revision`。
2. **`Frontend product contracts`**：执行 `eslint --max-warnings 0`、类型检查、生产构建与 Playwright 合约测试。
3. **`Backend product contracts`**：执行后端核心计算、写入命令、历史备份兼容性与 PostgreSQL 守卫测试。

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
  - 定时巡检：`pam-formal-observer.timer` / `pam-formal-observer.service` → 输出 `/home/pamtest/pam-formal/operations/runtime.json`
- **数据库角色隔离**：
  - 运行角色：`pam_formal_application`（配置于 `/home/pamtest/pam-formal/config/web.env`，无 `schema public` 建表权限）
  - 建表/迁移角色：`pam_formal_bootstrap`（仅用于执行 `manage.py migrate` 与新表 `GRANT`，凭据位于 `0600` 权限的 `/home/pamtest/pam-formal-staging/config/bootstrap.private`）
- **严禁删除的历史保留目录**：
  - `/home/pamtest/pam-wu040/data/postgresql-16.15`（原试运行独立历史库）
  - `/home/pamtest/pam-formal-staging/ui-monitor-20261126.index-source.yaqpA7Gs`

---

## 5. 标准发布流程（需用户明确授权「发布」）

1. 更新 `VERSION` 与 `docs/CURRENT_VERSION.md`；
2. 更新 `PROJECT_CONTEXT.yaml`（`generate` + `check --base <上个版本SHA>`，确保 ≤ 24 KiB）；
3. 显式 `git add` 变更文件 → `git commit` → `git tag -a vX.Y.Z` → `git push origin main vX.Y.Z`；
4. 等待全部相关 GitHub Actions CI 100% 转绿；
5. 执行 `ops/local/release_formal.ps1 -Version vX.Y.Z`（若含新增迁移，加 `-MigrateApps "accounts"` 或 `"managed_accounts"`）；
6. 核验 `/alive/`、新前端资源哈希、4 项服务 `active`、`runtime.json` 与根分区磁盘占用。
