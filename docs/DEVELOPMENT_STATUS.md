> 2026-12-11，完成 Web + Android 双端同步发布闭环并同步安卓端至 `v3.2.6`（`versionCode: 18`）——[release_android.ps1](../ops/local/release_android.ps1) 与 [release_formal.ps1](../ops/local/release_formal.ps1) 打通前端变更自动检测、签名前置校验、自动递增 `versionCode`、`pam-android-latest.apk` 与 `version.json` 原子发布；[test_release_android.py](../ops/tests/test_release_android.py) 6 项及 [test_formal_units.py](../ops/tests/test_formal_units.py) 12 项全通过。线上已同步发布 `v3.2.6` 安卓 Release APK（`versionCode: 18`，SHA-256 `fd63c9d6e462fd190b3b94f9256ee6dbf836e41c7fab18f741f2ea308c296d70`），并联动 `codex-orchestrator` MCP `ops_verify_release` 实测核验双端一致（`androidSyncStatus: "synced"`）。 [现行排期](CURRENT_VERSION.md)

> 2026-12-10，发布 `v3.2.6`（`a5d54b86`）：前端债券行情补齐「10年以上」（`OVER_TEN`）剩余期限筛选按钮——[BondQuotesPanel.vue](../frontend/src/features/bonds/BondQuotesPanel.vue) 在 `termOptions` 恢复「10年以上」选项以对应 [quotes.ts](../frontend/src/features/bonds/quotes.ts) 既有 `years > 10` 过滤逻辑；[quote-filters.spec.ts](../frontend/src/features/bonds/quote-filters.spec.ts) 8 项 Vitest 全通过，已正式切换上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-10，发布 `v3.2.5`（`d47c03b7`）：放宽六家银行合并报价后的引用同步上限——[bond_reference_job.py](../backend/pam/market/bond_reference_job.py) 将 `sync_scope` 中 `BondQuoteCurrent` 边数上限由 `2048` 提高至 `8192`（`(bank, code)` 组合上限提高至 `4096`，唯一债券代码保持 `1024`）并按快照分组校验，解除 6 行 2,430 条报价触发 `BOND_REFERENCE_SCOPE_BOUND`（`JOB_ERROR`）对 `refresh_metrics` 的阻断；[test_chinabond_bank_profiles.py](../backend/tests/market/test_chinabond_bank_profiles.py) 17 项及 `backend/tests/market/` 448 项全通过，发布后已补算全部 2,430 条当前报价指标。 [现行排期](CURRENT_VERSION.md)

> 2026-12-10，发布 `v3.2.4`（`1a00159f`）：修复 `QUOTE_SCHEMA_SECURITY` 触发永久误阻断故障——[quote_capture.py](../backend/pam/market/quote_capture.py) 在校验证书前先保留 `WireResponse`，使传输层在 HTTP 200 安全拒绝时仍可携带 `Retry-After` 反馈并记录 `VALIDATION`（不再因 `feedback=None` 触发 `INVALID_FEEDBACK` 永久 `BLOCKED` 中债主机）；[quote_diagnostics.py](../backend/pam/market/quote_diagnostics.py) 将 `BLOCKED` 加入 `SAFE_CODES`（归类为 `SOURCE05_BLOCKED`）；后端 `test_chinabond_bank_profiles.py` 16 项及 `backend/tests/market/` 447 项全通过，正式上线后已将误阻断的 3 条 `SourceRefreshState` 恢复为 `READY`。 [现行排期](CURRENT_VERSION.md)

> 2026-12-09，发布 `v3.2.3`（`76f8c742`）：修复正式环境六家银行债券报价首次全行采集两项现场阻塞——[source05_security.py](../backend/pam/market/source05_security.py) 在保留农行冻结校验的前提下为非农行放宽已核实的安全字符串长度上限（`traderNameAbbrEn`、`traderNameAbbr`、`bondNameAbbr`、`remTerm`、`remTermEn`）；[confirmed_bonds.py](../backend/pam/market/confirmed_bonds.py) 在多银行串行采集中加入 5.2 秒主机间隔等待并将 `HOST` 纳入 `PolicyRejected` 安全跳过处理。后端 326 项安全、多银行采集、传输与健康回归通过，已正式切换上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-09，发布 `v3.2.2`（`a589620f`）：打通工/农/中/建/交/招六家银行柜台债券串行采集与公告解析器 V6/V7 升级——[official_transport.py](../backend/pam/market/official_transport.py)、[confirmed_bonds.py](../backend/pam/market/confirmed_bonds.py)、[formal_market_handlers.py](../backend/pam/jobs/formal_market_handlers.py)、[quote_diagnostics.py](../backend/pam/market/quote_diagnostics.py) 与 [source_policy.py](../backend/pam/market/source_policy.py) 放行 6 家银行串行捕获并按 `source_id` 独立计配额、诊断与回执（共用中债主机 5 秒间隔）；新增只增不减迁移 `market.0038_chinabond_bank_guards` 与 [postgresql_guards.py](../backend/pam/core/postgresql_guards.py) 扩展 SQLite/PostgreSQL 写入守卫至全部 6 家银行；[purchase_monitor_parser.py](../backend/pam/market/purchase_monitor_parser.py) 升级至 V6/V7，安全排除机构/非个人/非监控份额（如 `T类`、`美元份额`）、支持指定人民币份额恢复、单份额调额、继续暂停提示及跨份额合并限额。后端回归验证 102 项（公告/迁移/发布/V6-V7）与 211 项（多银行采集/守卫/备份兼容，4 项 PG 演练环境变量未设跳过）全部通过，并校验 `PROJECT_CONTEXT.yaml` 通过，已执行 `market` 迁移并正式切换上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-08，发布 `v3.2.1`（`ae822050`）：系统监控接入工/农/中/建/交/招六家银行柜台债券报价数据源，并隐藏「账号管理」「系统监控」冗余页面标题横幅——[system_health.py](../backend/pam/api/system_health.py) 汇总 6 家银行 `SOURCE05*` 策略启用状态、活跃窗口、每日配额与跳过码；前端 [contracts.ts](../frontend/src/features/settings/contracts.ts)、[monitoring.ts](../frontend/src/features/settings/monitoring.ts)、[problem-first.ts](../frontend/src/features/settings/problem-first.ts)、[CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue) 等全面兼容六行数据源与回执汇总；[AccountAdminView.vue](../frontend/src/views/AccountAdminView.vue) 与 [MonitorOverview.vue](../frontend/src/features/settings/MonitorOverview.vue) 将顶部页面 `<h1>` 转为无障碍视觉隐藏。后端系统监控 132 项 `pytest`、前端 `settings` 13 文件 196 项 Vitest 与生产构建通过，已正式切换上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-08，发布 `v3.2.0`（`04028565`）：接入工/农/中/建/交/招六家银行中债柜台债券行情（`0001`/`0002`/`0003`/`0004`/`0171`/`0172`），`BondHolding` 新增 `bank_code` 迁移 `accounts.0024_bond_holding_bank`（存量默认 `ABC`），估值按持仓开户行严格匹配对应银行报价；前端行情页支持多行对比与筛选（仅展示买入全价/YTM/报价时间），同步发布 Android 永久签名 APK `versionCode: 17` 至 `/downloads/` 并正式切换上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-08，发布 `v3.1.3`（`4bdbc91a`）：申购限额 `within_purchase_limit` 未标明不含本数时默认按含本数放行，并将正式日备 `statement_timeout` 放宽至 `600000` 毫秒。 [现行排期](CURRENT_VERSION.md)

> 2026-12-08，发布 `v3.1.2`（`93bdfe1a`）：升级 Android 端应用内自动更新下载、SHA-256 校验与原生安装能力，发布永久签名 APK `versionCode: 16` 至 `/downloads/`。 [现行排期](CURRENT_VERSION.md)

> 2026-12-07，发布 `v3.1.1`：修复系统监控日历修订未决原因（`CALENDAR_REVISION_UNRESOLVED:...`）跨层合同不兼容缺陷——[collection_lane_health.py](../backend/pam/api/collection_lane_health.py) 将 `reason` 规范化为标准错误码并保留明细到 `error_summary`，[contracts.ts](../frontend/src/features/settings/contracts.ts) 为 `collectionCheck.reason` 补充 `laneReason` 向下兼容解码；前后端均已补齐回归测试（前端 `settings` 12 文件 188 项、ESLint 零警告、`vue-tsc` 零报错，后端 `test_formal_collection_health` 回归用例通过）。 [现行排期](CURRENT_VERSION.md)

> 2026-12-07，发布 `v3.1.0`：正式打标汇总 `v3.0.0` 以来全量增量升级（Stage 1–4.4 Bento UI 重构、Android 端永久签名正式包 `versionCode: 15`、登录明文密码清除 `f85c8450`、行情保留清理根因修复 `7a4e740c` 及文档索引同步）。 [现行排期](CURRENT_VERSION.md)

> 2026-12-07，行情保留清理 `INCOMPLETE` 根因修复并上线（commits `e07008d6` / `7a4e740c`）——[market_retention.py](../backend/pam/jobs/market_retention.py) 为 `_body_after` 补充 `effective_date < cutoff` 严格 SQL 预过滤，跳过未到期及不归属于 4 表旧溯源模型的 `RawBody`（如 `FundReturnEvidence`）；[retention.py](../backend/pam/market/retention.py) 将 `RetentionService._pins()` 从 27,864 条 Pin 的 N+1 逐条查库重构为按 `RetentionPolicy`/`Observation`/`RawBody`/`MarketSource` 批量查询并对 `(owner_id, reference)` 去重缓存。保留清理 `pytest` 84 项通过（1 项 Linux `flock` 用例在 Windows 跳过），部署 `7a4e740c` 至 `tencent-pam` 后实测 `market-data-retention` 耗时 `12.663s` 完成（`SUCCEEDED`）；同日核验 `fx-rate-refresh` 10:00 重试已恢复（`data_date: 2026-12-07`），`fund-product-summary-refresh`/`dividend-fee-refresh`/`gold-fee-refresh` 受正式环境周末窗口守卫限制将在 `12-12` 窗口自动复跑。 [现行排期](CURRENT_VERSION.md)

> 2026-12-07，登录安全加固、清理无用资产与 Stage 1–4.4 Bento UI / Android 正式包上线（commits `8c7ce67d`–`1eb22d7e`、`6a48d556`、`f85c8450`）——完成前端 Stage 1–4.4 全面 Bento 视觉重构、移动端底部栏与精简「更多」抽屉、移动端市场参考堆叠卡片、登录页重塑与新版方案一 Android 应用图标（含站内下载二维码与自动更新检查 `6c028dc7`）；安全加固（`f85c8450`）移除 [LoginView.vue](../frontend/src/views/LoginView.vue) 明文密码本地持久化与旧版 `pam.saved_login`（仅保留 `pam.saved_username` 与系统密码管理器自动填充），并使用本机永久签名证书编译发布 `app-release.apk`（`versionCode: 15`）至 `/downloads/`；同步清理 `frontend/src/assets/seasons/`、禁用冗余 `.github/workflows/android-apk.yml` 并裁剪本地/服务器历史构建残留。 [现行排期](CURRENT_VERSION.md)

> 2026-12-06，新增 Capacitor 安卓桌面应用工程与 APK 自动打包（commit `fa7e7f28`）——在 `frontend/` 接入 `@capacitor/core`、`@capacitor/android`、`@capacitor/app`、`@capacitor/status-bar`（[capacitor.config.ts](../frontend/capacitor.config.ts)），在 [client.ts](../frontend/src/api/client.ts) 通过 `CapacitorHttp` 桥接 `VITE_API_ORIGIN` 并自动附带 `Origin`/`Referer` 兼容正式服 HTTPS CSRF 校验（零后端改动）；新增 [android.ts](../frontend/src/features/mobile/android.ts) 实现状态栏主题同步与物理返回键导航，[AppShell.vue](../frontend/src/layouts/AppShell.vue) 在窄屏新增磨砂底部导航栏与安全区适配；新增 [.github/workflows/android-apk.yml](../.github/workflows/android-apk.yml) 自动构建并上传 APK。前端全量 Vitest（99 文件 1,105 项）、零警告 ESLint、`vue-tsc`、生产构建及 `npx cap sync android` 全通过（正式服后端未改动，仍运行 `10c56bbd`）。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，美股指数基金费率 T 类份额兼容修复（commit `10c56bbd`）——[eid_product_summaries.py](../backend/pam/market/eid_product_summaries.py) 与 [eid_product_collection.py](../backend/pam/market/eid_product_collection.py) 复用 [eid_fee_document.py](../backend/pam/market/eid_fee_document.py) 投顾 T 类份额识别规则，在标普500/纳指100费率采集中安全跳过范围外 T 类概要 PDF（不再误报 `EID_SUMMARY_EXACT_SHARE_MISSING`），同时保留合并概要中的 A/C 类份额身份。后端 EID 与费率定向 `pytest` 174 项全通过，已同步部署上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，系统监控紧凑排版优化（commit `374940bb`）——[FormalOperations.vue](../frontend/src/features/settings/FormalOperations.vue) 将「数据库、调度与接口」和「存储、留存与发布」合并为单行 4 格「运行、存储与发布」（同日心跳/租约共用日期、发布与维护时间自动去重、留存明细按需展开），并将「业务与安全汇总」在全量脱敏时收拢为单行 3 格、有真实计数时自动展开。前端监控 Vitest 12 文件 187 项、类型检查与生产构建通过，已同步部署上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，行情留存与红利/黄金费率修复及监控排版第一期（commit `5c5ff5a3`）——[market_retention.py](../backend/pam/jobs/market_retention.py) 按观测类型在 SQL 中按 `cutoff` 预过滤过期记录，消除未到期数据逐条扫描导致的 30 秒超时 `INCOMPLETE`；[eid_fee_document.py](../backend/pam/market/eid_fee_document.py)、[dividend_fee_collection.py](../backend/pam/market/dividend_fee_collection.py)、[dividend_fee_parser.py](../backend/pam/market/dividend_fee_parser.py) 与 [gold_collectors.py](../backend/pam/market/gold_collectors.py) 兼容范围外 T 类份额跳过及合并披露 A/C 身份保留；[FormalOperations.vue](../frontend/src/features/settings/FormalOperations.vue) 统一隐私阈值「暂不汇总」文案。前端 176 项 Vitest 与后端 120 项 `pytest` 通过，已同步部署上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，系统监控补全与正式库授权修复（commit `7f30c1c5`）——修复 `pam_formal_application` 缺少新增表 `history_dailyassetsnapshot`、`market_purchasenoticeoverride` 权限导致的 `/api/v1/system/health/` 503，并为 `pam_formal_bootstrap` 配置 `ALTER DEFAULT PRIVILEGES` 默认授权继承；管理员系统监控（[AdminSystemView.vue](../frontend/src/views/AdminSystemView.vue)、[FormalOperations.vue](../frontend/src/features/settings/FormalOperations.vue)）补齐 PostgreSQL 连接水位、数据库写入耗时与结构状态、调度心跳与租约到期、系统/行情数据代次、行情刷新状态、健康接口耗时与缓存命中、留存任务明细、日资产快照覆盖、安全审计汇总及交易日历详情（`/api/v1/system/settings/?calendar=1`）。前端监控 Vitest 16 文件 199 项、生产构建与新增后端回归测试通过，已同步部署上线。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，发布 `v3.0.0`：全栈架构升级与强制复式记账闭环（commit `04617661`）——统一正式与演练 PostgreSQL 16 连接与 691 项原生守卫校验（`test_trial_backup_outcome.py` 周恢复 SLA 同步为 `3,600s` / `3,630s` / `3,840s` / `3,960s`）；落地声明式采集引擎 [collector_engine.py](../backend/pam/market/collector_engine.py)、[calendar_engine.py](../backend/pam/market/calendar_engine.py)、任务注册表 [job_registry.py](../backend/pam/jobs/job_registry.py)、统一备份 DAG 引擎 [bundle.py](../backend/pam/backup/bundle.py) 与 DRF 强类型端点；补齐静默空抓结构锚点与到期债券报价失效保护；新增 [holding_funding.py](../backend/pam/accounts/holding_funding.py) 将持仓建仓/增本升级为强制复式记账（需绑定 `CASH`、`DCA_RESERVE`/`PENDING_INVESTMENT` 或带现金锚点的 `HISTORICAL`），新增 [clock.py](../backend/pam/core/clock.py) 统一上海业务日并强化写事务代次并发校验与负债末期尾差归集；前端接入 `@tanstack/vue-query 5.95.0`（[query-client.ts](../frontend/src/features/read/query-client.ts)）与共享 [CommandDrawer.vue](../frontend/src/features/commands/CommandDrawer.vue)。前端全量 Vitest（96 文件 1,079 项）与生产构建通过，后端核心回归 `139 passed`（Stage 1 本地 PG 16.15 实测 `65 + 11` 项通过），零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，发布 `v2.0.0`：P0/P1 全量逻辑漏洞修复、历史修订真实重算与架构收敛（commit `7f08181a`）——修复定投双账本重复扣款、偿债与预算高估期初可用现金、排他限额等值放行、零金额分期阻塞按序还款、单侧新债券报价清空试算候选、债券续作超预算填单、`KeepAlive` 后台继续轮询与总览 GET 写日线投影；打通 [amendments.py](../backend/pam/history/amendments.py) 真实指标重算与 [HistoryView.vue](../frontend/src/views/HistoryView.vue) 默认修正视图；新增同日卖出未结算提醒并精简后端手写运行代码 `6,475` 行、前端 `392` 行；已在备份 202 条记录至 `/home/pamtest/pam-formal/operations/manual-backups/backup_2026_11_snapshot_99cba2c7.json` 后安全清理失真的 `2026-11` 月报，以 `2026-12` 作为干净起点。后端 `127 passed`、前端 96 文件 1,079 项 Vitest 与生产构建通过。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，发布 `v1.7.22`：第三期架构演进收官（3.3 + 3.4）——新增零依赖契约单一事实来源 [schemas.py](../backend/pam/api/schemas.py) 与 `export_api_schema` 命令，自动导出 `docs/api-schema.json` 与 `frontend/src/api/generated.d.ts` 并对 6 大核心读取接口做双向校验；新增只增不减人工复核覆写表 `market.0037_purchase_notice_override`（已登记 `schema_compat.py`）、`purchase_notice_override_committed` 审计事件、[purchase_overrides.py](../backend/pam/api/purchase_overrides.py) 接口及管理员监控 [CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue) 内联复核 UI，在不改原始公告与证据的前提下完成长尾公告人工闭环。后端 97 项 pytest、前端 `settings`/`read` Vitest、typecheck、零 ESLint 警告与 Vite 生产构建全通过。 [现行排期](CURRENT_VERSION.md)

> 2026-12-05，发布 `v1.7.21`：第三期架构演进（3.1 + 3.2）——[display_snapshots.py](../backend/pam/api/display_snapshots.py) 与 [display_snapshot_registry.py](../backend/pam/api/display_snapshot_registry.py) 将 `DailyAssetSnapshot`、`BondQuoteRefreshState`、`FundProductSummaryResult` 及债券试算上下文纳入物化读模型失效与注册体系，持久化快照开启时进程内 TTL 缓存自动退让；新增 [pipeline.py](../backend/pam/market/pipeline.py) 抽出 `retry_transient()` 与 `run_items_isolated()` 并接入申购公告与实时净值采集器，消除偶发上游超时中断整轮的问题。后端 `92 + 100` 项定向 pytest、Django 系统检查与索引校验全通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.20`：架构瘦身第二期——抽取共享 [FundPoolTable.vue](../frontend/src/features/read/FundPoolTable.vue) 供美股/A 股红利/黄金三大基金池统一复用；移出 `frontend/src/` 内两份测试 JSON 夹具（共 1,734 行）至 `frontend/tests/fixtures/`；[resource.ts](../frontend/src/features/read/resource.ts) 实现零依赖同 key 并发请求去重（In-flight Coalescing），同时修复保存后刷新测试替身。前端全量 96 个文件 1,077 项 Vitest、390px/1440px 布局基线比对、零 ESLint 警告与 Vite 生产构建全通过，纯前端重构，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.19`：架构止血第一期——[resource.ts](../frontend/src/features/read/resource.ts) 补齐 `onActivated` 钩子，解决 `<KeepAlive>` 保活视图跨页记账后切回的刷新延迟；[formal_runtime.py](../backend/pam/jobs/formal_runtime.py) 定时刷新末尾接入 `ensure_daily_snapshots_for_owners` 兜底同步，杜绝活跃正式账号日线快照断档。后端 36 项资产契约 pytest、前端 19 项缓存/资源 Vitest、零 ESLint 警告与 Vite 生产构建全通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.18`：申购公告解析器升级至 `PURCHASE_MONITOR_NOTICE_V5`（[purchase_monitor_parser.py](../backend/pam/market/purchase_monitor_parser.py)）——跳过仅面向机构/非个人投资者及非监控份额（如 T 类）的专属公告；识别个人投资者明确恢复办理为 `OPEN`、持续暂停提示性公告为 `SUSPENDED`；补齐申购上限调整、恢复大额申购及无份额后缀母基金全份额默认归属规则；递增解析器版本自动触发存量失败公告重解析。后端 120 项公告与解析器测试全通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.17`：热修复 [bonds.py](../backend/pam/api/bonds.py) 债券行情缓存键中 `BondQuoteRefreshState.attempted_at` 字段名笔误（`checked_at → attempted_at`），恢复正式服债券行情页正常读取。零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.16`：后端 `@asset_get`（[common.py](../backend/pam/api/common.py)）对不可变 `ValuationRun.input_manifest` 增加进程内 LRU 缓存，消除 6 大主资产接口重复反序列化；16 张四季水墨背景图全部由 JPG 转为 WebP（总体积 `3,369 kB → 1,209 kB`，降幅 64.1%）；4 个资产页的 `ManualControls` 改为 `defineAsyncComponent` 异步懒加载；放宽 `frontend/package.json` `engines.node` 消除本地 `EBADENGINE` 告警并忽略本地残留目录。后端 36 项资产契约 pytest、前端定向 Vitest、零 ESLint 警告与 Vite 生产构建全通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.15`：性能收官版——ECharts 改为 `echarts/core` 按需注册（仅含 Line/Bar/Pie + Grid/Tooltip/Legend/Title/Dataset + Canvas/SVG，图表+zrender 体积由 `1,176 kB` 降至 `603 kB`，降幅 49%）；[AppShell.vue](../frontend/src/layouts/AppShell.vue) 对 6 大主导航只读视图启用 `<KeepAlive :max="6">`（按账号隔离，退出即销毁）；后端黄金基金池与债券行情补齐 60s 版本缓存。后端 43 项核心 pytest、前端 102 项图表/页面 Vitest、零 ESLint 警告与 Vite 生产构建（`1.33s`）全通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.14`：前端切页流畅度优化——登录后利用 `requestIdleCallback` 静默预加载主导航路由分包、`useResource` 缓存克隆由同步 `JSON.parse(JSON.stringify)` 升级为原生 `structuredClone`、`SeasonalBackdrop` 全屏背景隔离为独立合成层（`contain: strict; will-change: transform`）。前端 Vitest、零 ESLint 警告与 Vite 生产构建全通过，纯前端优化，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.13`：日线快照自动落库接入后端估值发布主链路（`publication.py`），后台定时任务每日更新估值后自动写入 `DailyAssetSnapshot`，无需打开网页；债券页「较基准」移至「市场组合 YTM」后与「较成本」同行展示；管理员监控移除冗余的「运行与运维详情」链接标题。后端 36 项资产契约 pytest、前端定向 Vitest、零 ESLint 警告与 Vite 生产构建全通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-04，发布 `v1.7.12`：新增只增不减日线快照表 `history.0007_daily_asset_snapshot`（已登记备份兼容链），全站资产页上线单行顶部指标排版、绿涨红跌日变化（去债券面额说明）、总览「资产走势」日线细化（近30天/近3月/近6月/使用以来 + 六类资产切换 + Y 轴自适应）与历史报告日线趋势图；债券行情移除 `10年以上` 期限筛选；组合试算与股/金基金池顶部说明条压为单行；组合试算、股票基金池（后端内联批量费率消灭 N+1 + `limit=100` + 子池保活）与历史报告（不可变摘要/回顾缓存 + gzip）全面提速。后端 75 项核心 pytest、前端 96 个文件 1,072 项 Vitest、零 ESLint 警告与 Vite 生产构建全通过。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.11`：红利与黄金滚动公告采集单轮请求上限 `REQUEST_LIMIT` 由 `12` 调高至 `45`（维持 5 秒主机限速与 75 秒窗口安全余量），解决 67 只红利与 18 只黄金母基金因单轮配额偏小长期停在「部分成功」的问题。后端定向 71 项 pytest 通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.10`（`c4a3b11d`）：前端 `element-plus` 改为按需引入（`element-plus` CSS `360 kB → 15.2 kB`、JS `~1,073 kB → 129.7 kB`）；修复前端 `cross-spawn` 高危漏洞（`npm audit` 归零）；`PROJECT_CONTEXT.yaml` 瘦身至 `21.4 KiB`。前端 `eslint --max-warnings 0`、Vitest 与生产构建通过，纯前端与索引优化，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.9`（`0a72e94c`）：管理员监控「详情」新增脱敏排障摘要（失败任务在既有 `JobRun.checkpoint` 记录 ≤160 字符脱敏摘要，红利/美股/黄金公告失败项附带归档标题与日期，展开详情直出）。后端定向 81 项 pytest、前端监控 Vitest 与 Vite 构建通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.8`（`8b1fe790`）：公告解析器升级后自动重解析当日失败的已归档公告（不再沿用旧版失败缓存）；增强 `UNRESOLVED_CUSTOMER_SCOPE` 个人/全体投资者及特定渠道范围识别。后端定向 71 项 pytest 通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.7`（`15695597`）：管理员监控去重（已由采集异常展示的采集任务不再重复弹出「后台任务运行失败」）；增强红利基金公告解析器以兼容 ETF 联接/发起式多份额后缀与分红暂停/恢复句式。后端公告与申购限制定向 103 项 pytest、前端监控 11 个文件 169 项 Vitest 及生产构建通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.6`（`c529b1f7`）：移除总览页与现金页「展示数据已过期」顶部提示横幅；修复历史报告弹窗右侧金额列轻微裁边。前端定向 62 项测试与构建通过，纯前端变更，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.5`（`b501438f`）：历史报告列表与总览月度趋势直接复用轻量摘要（消除 N+1 巨型快照拉取），详情 `?review=1` 去双份大 payload；管理员监控跳过无效 lanes 重算并启用 12 秒短缓存（手动复核带 `refresh=1` 绕过）；历史报告弹窗去重精简；行情保留清理保留完整错误码并补充中文说明。后端定向 129 项测试、前端全量 Vitest 单测及构建通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.4`（`aa7e80c4`）：策略页四组面板与债券现金流时间线彻底去白底对齐全站通透风格；债券页现金流合并回「持仓」页签（精简为持仓/行情/组合试算三页签）；历史报告弹窗重构主标题、净资产高亮 KPI、去花纹低饱和度环图（环心居中总资产）与右侧结构变动明细并排。前端全量 Vitest 单测及生产构建通过，纯前端变更，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-03，发布 `v1.7.3`（`aecfd57d`）：债券页 4+4 指标重排、DV01 降序与期限同色联动、现金流磨砂化与持仓抽屉收紧；计算参数页四卡与控件磨砂化；现金账户修改改为紧凑居中弹窗、余额校对去关闭按钮；历史报告去冗余标题与关闭栏、升级居中宽幅磨砂弹窗与 ECharts 环形/对比/趋势图。前端定向 53 个文件 694 项测试、14 项 Edge Playwright 用例及构建通过，纯前端变更，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-02，发布 `v1.7.2`（`5f1193cd`）：定投新结算份额改为 2 位小数 `ROUND_HALF_UP` 四舍五入以对齐公募 TA 官方回执；定投已确认流水同时展示净值日与确认日。后端定向 41 项与前端现金定向 6 个文件 82 项测试及构建通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-02，发布 `v1.7.1`（`52280da4`）：前后端联动精细报错（400/409 透传结构化 `details` + 前端统一中文两段式指引）；系统监控问题卡量化摘要与详情按原因分组展示；公告解析器兼容 T 类份额笔误、跳过仅机构/非个人投资者公告并补齐红利限额与恢复解析；新建/加仓「扣款现金账户」移至表单底部与减仓/清仓对齐。后端定向 85 项与前端定向 50 个文件 646 项测试及构建通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-02，发布 `v1.7.0`（`00c4c736`）：上线全链路资金闭环（股/债/金新建与加仓可选扣款账户、工资绑定入账账户实发入账防重、固定支出与负债可选扣款账户原子结清/还款）及月报 30 元在途定投对账；新增只增不减迁移 `accounts.0023_cash_account_settlements` 并登记备份兼容链、通过独立 PostgreSQL 16 升级与 691 项守卫核对；后端定向 90 项与前端定向 39 个文件 519 项测试及构建通过。 [现行排期](CURRENT_VERSION.md)

> 2026-12-02，发布 `v1.6.5`（`1db3c704`）：系统监控登记「行情数据保留清理」并归入日常排期首位；修复大型首期月度报告（`2026-11`）解码误报合同不符；移除现金页月度历史趋势图与重复表格；移除全站表单顶部冗余标题文字。前端定向 45 个文件 634 项测试与构建通过，纯前端变更，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-02，发布 `v1.6.4`（`d9c3968a`）：正式账号刷新轮询缩短至 3 秒并配前端保存后有限次快照补查；正式运行时接入月报/半年报/年报自动归档与 `generate_formal_reports` 补算命令；接入每日 05:30 正式行情保留清理；总览缺久期区间时直接展示当前修正久期与配置入口，策略页补充久期字段分组说明；系统监控「采集任务」按排期表重构为 4 组与逐行排期。后端定向 113 项测试、前端定向 36 个文件 466 项测试及构建通过，零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-02，此前已完成 `v1.6.1`（`317ec25d`，管理员监控与账号管理 8 项 UX 优化）、`v1.6.2`（`bc6f0741`，普通账户表单尺寸分级与多页窄屏优化）与 `v1.6.3`（`4b9a9872`，`016452` QDII 双开市日历回退、债券页 4 列 YTM 与融合卡片、现金定投流水按日分页）线上发布，均零数据库迁移。 [现行排期](CURRENT_VERSION.md)

> 2026-12-01 北京时间 14:12，复用正式发布脚本上线 `v1.6.0`（`f414e042`）。核对 HTTPS 入口、Web 和调度器进程路径、数据库、存储守卫及正式日备定时器，均正常。保护性停采未请求。正式库启用 21 个公共采集作业，监控分别显示红利 67 只母基金 / 149 个份额和黄金 18 只母基金 / 43 个份额。核对时两组等待首轮，分别计划在 15:08 和 20:40 开始。三个 GitHub Actions 检查通过。Windows 构建报告 Node 版本告警，正式发布校验通过。零数据库迁移。 [现行排期](CURRENT_VERSION.md)

---

> 更早的 `v1.5.9` 及之前历史发布与演练记录已归档至 [DEVELOPMENT_STATUS_PRE_V16.md](archive/DEVELOPMENT_STATUS_PRE_V16.md)。
