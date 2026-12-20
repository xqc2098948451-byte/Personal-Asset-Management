# 当前版本与采集窗口

**仓库软件版本 v4.3.0** · [版本规则](VERSIONING.md)

## 现行正式环境

正式服务器待切换运行 `v4.3.0`（当前在线基线为 `v4.2.4` / commit `7dfcf3e5`，Web `v4.2.4` 与 Android `4.2.4` / `versionCode: 49`）。在 `v3.2.6` 全栈架构重塑与六行债券采集底座之上，近期已累计完成：

- **`v4.3.0`（全站 9 屏界面重构、排版响应升级与四路盘中参考行情全面退役）**：零数据库迁移、零修改既有金融计算与定价公式——**盘中参考行情与采集退役**：移除 [FundAssetWorkspace.vue](../frontend/src/features/read/FundAssetWorkspace.vue) 对 `/api/v1/market/references/` 的调用及参考卡片组件，退役 [collection_schedule.py](file:///D:/AI-Collaboration/projects/Personal-Asset-Management/backend/pam/jobs/collection_schedule.py) 排期、监控健康告警、[formal_reference_schedule.py](../backend/pam/market/formal_reference_schedule.py) 与 `pam-formal-intraday-reference.*` 模板（旧定时命令调用改为零请求跳过 `SKIPPED / INTRADAY_REFERENCE_RETIRED`，保留历史表审计与备份兼容及 `gold-returns` Au99.99 基准）；**全局排版与壳层体系**：在 [theme.css](../frontend/src/theme.css)、[styles.css](../frontend/src/styles.css)、[asset-bento.css](../frontend/src/features/read/asset-bento.css) 与 [AppShell.vue](../frontend/src/layouts/AppShell.vue) 移除 `Bahnschrift`、改用 `Segoe UI Variable` 分级字阶与无边框轻量筛选胶囊，落地桌面端 `196px ↔ 58px` 整栏折叠与移动端 `390px` 紧凑 5 标签底栏；**全站 9 屏界面深度重构**：重排管理员双窗口（[AccountAdminView.vue](../frontend/src/views/AccountAdminView.vue)、[AdminSystemView.vue](../frontend/src/views/AdminSystemView.vue)、[console.css](../frontend/src/features/settings/console.css) 全中文控制台与图形化血缘/24h 曲线）、投资者总览（[OverviewView.vue](../frontend/src/views/OverviewView.vue)）、历史报告（[HistoryView.vue](../frontend/src/views/HistoryView.vue)）与计算参数（[StrategyView.vue](../frontend/src/views/StrategyView.vue)）；优化股票（[EquityView.vue](../frontend/src/views/EquityView.vue)、[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue) 移除手动导入披露 JSON、新增指数重合与 Top-5 集中度进度条）、债券（[BondsView.vue](../frontend/src/views/BondsView.vue) 期限分布与风险贡献上下单列）、黄金（[GoldView.vue](../frontend/src/views/GoldView.vue)）及现金（[CashView.vue](../frontend/src/views/CashView.vue)）视图，同步修复账号删除事务清理（[managed_accounts.py](../backend/pam/authentication/managed_accounts.py)）与持仓管理按钮加载等待就绪问题。

- **`v4.2.4`（Skydive 巡检修复 · 普通用户端隐私/交互可读性与管理后台拓扑/回放精修）**：零数据库迁移、零修改金融公式——**普通用户端与接口修复**：新增 [PrivateAmountInput.vue](../frontend/src/features/overview/PrivateAmountInput.vue) 将策略试算（[AllocationWorkbench.vue](../frontend/src/features/strategy/AllocationWorkbench.vue)、[PortfolioTrial.vue](../frontend/src/features/strategy/PortfolioTrial.vue)）、债券试算（[BondPortfolioTrial.vue](../frontend/src/features/bonds/BondPortfolioTrial.vue)）与人工确认表单（[ManualFactFields.vue](../frontend/src/features/manual/ManualFactFields.vue)、[ManualConfirmationDrawer.vue](../frontend/src/features/manual/ManualConfirmationDrawer.vue)）的敏感金额/份额输入迁移为 `type="text"` 失焦脱敏 `****`，彻底消除浏览器「保存密码」弹窗，同步修复 [format.ts](../frontend/src/features/read/format.ts) `amount(..., 'fund_units')` 份额明文泄漏及 [StrategyView.vue](../frontend/src/views/StrategyView.vue) 切换资金来源 `mode` 或离开执行标签页时未清理临时 `HYPOTHETICAL_INFLOW`/`handoff`/`simulation` 草稿的问题（同时保持 `PortfolioTrial` 自动保存连续性）；修复 [fund_product_summary.py](../backend/pam/api/fund_product_summary.py) 与 [PortfolioHoldingsOverview.vue](../frontend/src/features/overview/PortfolioHoldingsOverview.vue) 在 `/overview` 投资持仓初始化时未传 `?code=` 触发 `400 FEE_CODE_NOT_ADMITTED` 报错（显式传入非法 `?code=` 仍拒绝 `400`）；完善 [RepaymentCoverage.vue](../frontend/src/features/finance/RepaymentCoverage.vue) `BUDGET_CASH_OR_BOND_INPUT_UNSET` 等枚举中文指引、[RiskTimeline.vue](../frontend/src/features/risk/RiskTimeline.vue) 折叠标题资产/范围标识，以及 [BondsView.vue](../frontend/src/views/BondsView.vue)、[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue)、[PeriodReport.vue](../frontend/src/features/history/PeriodReport.vue) 核心指标简洁中文释义；**管理后台交互与状态恢复**：[MonitorOverview.vue](../frontend/src/features/settings/MonitorOverview.vue) 首屏优先问题卡补充移动端 `定位血缘` / `执行追踪` 直达按钮；[monitor-options.ts](../frontend/src/charts/monitor-options.ts) 与 [PipelineTopology.vue](../frontend/src/features/settings/PipelineTopology.vue) 修复 5 列拓扑视口自适应与 `重置视角`、新增节点关键词 `<input type="search">` 检索、高对比度历史回放提示横幅（含 `返回实时`）及可读中文分页 `注册来源` 列表；[MonitorTimeline.vue](../frontend/src/features/settings/MonitorTimeline.vue) 与 [AdminSystemView.vue](../frontend/src/views/AdminSystemView.vue) 同步 `window`/`metric`/分桶游标至 URL 查询与历史状态以支持整页刷新恢复。

- **`v4.2.3`（系统监控数据血缘拓扑全栈升级 · 1–3 阶段）**：零数据库迁移、零修改金融公式并保持既有 `system-read-v1` / `system-monitor-v1`（及旧版 Android APK）兼容——**第一阶段（运行级实证血缘与排障精确化）**：[system_health.py](../backend/pam/api/system_health.py) 与 [collection_lane_health.py](../backend/pam/api/collection_lane_health.py) 为来源/通道/未恢复故障（`today.unresolved`）补齐 `producer_job_key`、`evidence_run_id`、`run_id` 与 `observed_at`，禁用无本轮回执银行与共享作业时间戳巧合伪造 `OBSERVED` 实线；新增 [monitor_lineage.py](../backend/pam/api/monitor_lineage.py) 由后端统一下发 `collectors.lineage` 清单（覆盖共享/拆分公告与 22:20 复核、6 家银行与 `SOURCE06` 正式/试行绑定、底仓披露与收益/黄金/红利来源、账户估值多对一汇聚边及核心服务链路）；[contracts.ts](../frontend/src/features/settings/contracts.ts)、[PipelineTopology.vue](../frontend/src/features/settings/PipelineTopology.vue) 与 [CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue) 透出基金底仓覆盖计数及待补状态；[RunTracePanel.vue](../frontend/src/features/settings/RunTracePanel.vue) 支持超出首页分页的 `run_id` 直查详情，[monitor_trace.py](../backend/pam/api/monitor_trace.py) 兼容 `PAM_PG_COLLECTION_DATA_ROOT`/`PAM_FORMAL_OPERATIONS_ROOT`，[monitor-topology.ts](../frontend/src/features/settings/monitor-topology.ts) 与 [AdminSystemView.vue](../frontend/src/views/AdminSystemView.vue) 排除停用实体、隔离共享作业对健康兄弟数据集误标、展示多异常来源并补齐 `DAILY_SNAPSHOT_MISSING`；**第二阶段（服务端聚合减负与时间线 v2 / 历史语境对齐）**：`system_health.py` 以窗口与批量聚合消除 `_jobs()` N+1 查询，正式管理员接口通过 `compact_sources` 下发 `channel_groups` 摘要并结合 [system_monitor.py](../backend/pam/api/system_monitor.py) + [urls.py](../backend/pam/api/urls.py) 新增按需分页接口 `/api/v1/system/monitor/sources/`；[monitor_timeline.py](../backend/pam/api/monitor_timeline.py) 保留默认 `v1` 精确结构并在 `v=2`（[MonitorTimeline.vue](../frontend/src/features/settings/MonitorTimeline.vue)）拆分任务与来源请求耗时/计数、扩展 `calendar`/`fx-rate`/`UDR015_CLOSING_YIELD`/`EID_PRODUCT_SUMMARIES`/`fmsa_sync`/`email_alerts` 与 `SOURCE06_REFERENCE_*`、标出桶内曾失败后恢复与截断/覆盖限制；[monitor-series.ts](../frontend/src/features/settings/monitor-series.ts) 剥离实时故障服务标签并单列未匹配历史实体，明确「当前目录上的历史时段回放」；**第三阶段（5 列重心排布画布与跨栈契约守门）**：[middleware.py](../backend/pam/authentication/middleware.py) 注册 `system-monitor-sources` 独立 ACL，[monitor-options.ts](../frontend/src/charts/monitor-options.ts) 与 `PipelineTopology.vue` 采用 5 列布局、双向重心排序与缩放平移/重置视角并接入 `indexEdges` `O(V+E)` 预建索引，补充 [test_lineage_contract_parity.py](../backend/tests/api/test_lineage_contract_parity.py)、[test_system_monitor_sources.py](../backend/tests/api/test_system_monitor_sources.py) 与 [test_monitor_lineage.py](../backend/tests/api/test_monitor_lineage.py)。

- **`v4.2.2`（红利与黄金公告自动解析规则升级 · `PURCHASE_MONITOR_NOTICE_V6_2`）**：零数据库迁移、零修改冻结回放版本（`V6_1` 与 `V7` 保持原样，且严格维持仅 `V7` 含跨份额合并限额，不向定投/扣款链路输出伪单份额限额），在 [contracts.py](../backend/pam/market/purchase_notices/contracts.py)、[purchase_monitor_parser.py](../backend/pam/market/purchase_monitor_parser.py)、[parser.py](../backend/pam/market/purchase_notices/parser.py) 及 [v62.py](../backend/pam/market/purchase_notices/v62.py)、[v62_caps.py](../backend/pam/market/purchase_notices/v62_caps.py)、[v62_gold.py](../backend/pam/market/purchase_notices/v62_gold.py)、[v62_tables.py](../backend/pam/market/purchase_notices/v62_tables.py) 升级默认解析版本为 `PURCHASE_MONITOR_NOTICE_V6_2`：自动覆盖机构/非个人投资者（含多份额前缀及取消限额）、未在持 `T`/`Y` 类及费率优惠活动过滤、新发日常开放、富国/汇添富/华安/华夏/景顺长城/银河/鹏扬/长城/泰康/太平/华宝/申万菱信/嘉实/易方达/诺安单份额限额/恢复/续停提示/短期闭市日历及诺安 2026 境外节假日表，同时严格保持「合并计算/合计」跨份额限额及歧义条款为 `PENDING` 交由人工核对。上线后现网 `V6_1` 遗留 `PENDING` 项将通过 `_parser_upgrade` 在下一常规窗自动复用本地原件重跑消警。

- **`v4.2.1`（QDII 申购公告解析与红利基金 T 类费率概要折行解析修复）**：零数据库迁移修复 4 项现网采集失败/异常——**申购状态/限额公告解析（[fund_announcements.py](../backend/pam/market/fund_announcements.py)、[calendars.py](../backend/pam/market/purchase_notices/calendars.py)、[holidays.py](../backend/pam/market/purchase_notices/holidays.py)）**：扩展博时 `2026` 境外主要市场节假日 `016055` 纳指与 `050025` 标普只读排除路径（含 `I类` / `博时基金管理有限公司` 页脚兼容），精准识别博时/广发/华泰柏瑞/建信仅针对未纳入人民币在持范围 `T` 类投顾份额的公告（含 `T(人民币)`、折行 `交易代码` 表格与 `T类...暂停` 正文），并落地万家 `019441` 全渠道 `5` 元限额（`ALL_CHANNELS`/`SEPARATE`/不含本数）、国泰 `160213` 恢复限额 `10.00` 元（`ALL_CHANNELS`/`含10.00元`）、广发 `270042` `A/C/F` 分档限额（`5.00`/`200.00` 元）与华泰柏瑞 `019524` `A/C/I/T` 合并计算 `5` 元限额（`COMBINED`）；**红利产品概要费率（[eid_fee_document.py](../backend/pam/market/eid_fee_document.py)）**：补齐 `2026-11-30` T 类概要 PDF 新增的 9 类两行折行后缀与同门兄弟份额（`021375`/`021376`、`025388`/`025389` 及单独 `T` 折行 `024252`/`030169`）恢复识别（零放松既有身份/日期校验）。

- **`v4.2.0`（全项目审查双向优化：绩效近似提示、通用 CSV 对账、乐观并发锁、FMSA 去重与体验精修）**：零数据库迁移完成客户与开发者/SRE 全套优化——**客户体验与分析（[performance.py](../backend/pam/calculation/performance.py)、[RealPerformance.vue](../frontend/src/features/overview/RealPerformance.vue)、[portfolio_scenarios.py](../backend/pam/calculation/portfolio_scenarios.py)、[fund_portfolio_scope.py](../backend/pam/market/fund_portfolio_scope.py)、[fund_portfolio_projection.py](../backend/pam/calculation/fund_portfolio_projection.py)、[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue)）**：跨缺失估值日存在外部资金流时显式标注 `twr_is_approximated` 与「含缺日估值近似」，压力情景过滤 `holding_revision` 防定投异常，纳入初始零份额确认定投基金并清理 PDF 换行中文空格、补齐双份额同发行人 `issuer_groups`、Target ETF `report_type` 精确匹配、`run_id` 联动刷新与「重新核验披露」入口；**对账、现金与导出（[generic_csv.py](../backend/pam/accounts/statements/parsers/generic_csv.py)、[reconciler.py](../backend/pam/accounts/statements/reconciler.py)、[StatementReconciliationDrawer.vue](../frontend/src/features/manual/statements/StatementReconciliationDrawer.vue)、[CashSchedule.vue](../frontend/src/features/cash/CashSchedule.vue)、[CashflowForm.vue](../frontend/src/features/cash/CashflowForm.vue)、[export.py](../backend/pam/api/export.py)、[LedgerExport.vue](../frontend/src/features/history/LedgerExport.vue)、[BondPortfolioTrial.vue](../frontend/src/features/bonds/BondPortfolioTrial.vue)）**：新增 `generic_csv_v1` 通用 CSV 对账解析与平局 `AMBIGUOUS` 冻结防错配，校验资金日程 5 路 `data_generation` 一致性（错配时暂停汇总与 `.ics` 导出），补齐定投撤回内联确认、`dca_deductions` 导出范围与债券试算隐私掩码失焦保护；**性能、并发与 SRE 治理（[dca_deduction.py](../backend/pam/accounts/dca_deduction.py)、[api/dca_deductions.py](../backend/pam/api/dca_deductions.py)、[formal_runtime.py](../backend/pam/jobs/formal_runtime.py)、[fund_portfolio_collection.py](../backend/pam/market/fund_portfolio_collection.py)、[CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue)、[pull_formal_backup.py](../ops/local/pull_formal_backup.py)、[drawer-helpers.ts](../frontend/src/features/manual/drawer-helpers.ts)）**：消除定投流水 N+1 查询并增加 `409` 乐观并发锁，`_fingerprint_facts()` 过滤 `capital.fmsa` 易变 `fmsa_id`/`fetched_at` 消除 `ValuationRun` 日内无意义膨胀，采集监控失败详情按 `request_key` 去重并分离 `earliest_retry_at`，本地拉备新增 `OVERDUE`/`--require-current` 门禁，抽离人工确认抽屉纯辅助函数。

- **`v4.1.0`（按已核验跟踪指数汇总对比跨指数重合度与覆盖口径精修）**：零数据库迁移新增双层指数分组模型——**后端计算（[fund_index_identity.py](../backend/pam/market/fund_index_identity.py)、[fund_portfolio_projection.py](../backend/pam/calculation/fund_portfolio_projection.py)、[fund_portfolio_read.py](../backend/pam/api/fund_portfolio_read.py)）**：从离线校验的美股/红利目录解析唯一已核验跟踪指数（遇 `review_flag` 或冲突降级单列），在保留原有 `look_through`、Top 10 穿透与 21 组原始 `pairs` 基础上新增 `index_groups`、`index_pairs`（含篮子重合下限 `overlap_lower_bound`、组合共同暴露下限 `portfolio_common_exposure_lower_bound` 与成员对范围，缺披露保持 `null`）及 `ungrouped_funds`（`proxy` 组同步独立隔离），并补充 [test_fund_portfolio_projection.py](../backend/tests/calculation/test_fund_portfolio_projection.py) 与 [test_fund_portfolio_overlap.py](../backend/tests/api/test_fund_portfolio_overlap.py) 回归用例；**前端界面（[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue)、[fundOverlap.ts](../frontend/src/features/equity/fundOverlap.ts)）**：首屏改为「指数间重合提醒」（把标普 500 × 纳指 100 的 6 组重复基金对收敛为 1 张指数对比主卡，零重合与未对比指数组折叠）、区分采集完整度与重仓占比说明（「已获取全部 N 只……已识别重仓占权益组合 XX%」）、强化右上角 `.pill` 对比度并将同指数产品配置及原始基金逐对明细收进可展开折叠栏。

- **`v4.0.1`（持仓穿透面板展示精简与 `161130` 目标 ETF 列边界修复）**：零数据库迁移优化股票页与解析边界——**展示精简（[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue)、[fundOverlap.ts](../frontend/src/features/equity/fundOverlap.ts)、[EquityView.vue](../frontend/src/views/EquityView.vue)）**：移除 `AUTO`/`MANUAL`、英文状态码及重复 7 张披露大卡等冗余信息，改为顶部单行总览 + 基金中文名温和待更新提示 + 仅高亮正重合基金对（`0.00%` 零重合折叠）+ 实际穿透底层持仓 Top 10（附市场标签与中文基金贡献明细），并将各持仓基金披露表与高级手动 JSON 导入折叠收起；**解析修复（[fund_portfolio_parsers.py](../backend/pam/market/fund_portfolio_parsers.py)）**：针对 `TARGET` 表左对齐换行名称跨列场景调整相邻列边界（经 `tencent-pam` 现网 `161130` 真实三季报 PDF 验证通过，识别目标 ETF `159696` 权重 `0.9305`），补充 [test_fund_portfolio_parsers.py](../backend/tests/market/test_fund_portfolio_parsers.py) 坐标回归用例。

- **`v4.0.0`（持有股票基金底层持仓公开披露自动接入、2 跳穿透核对与监控拓扑联动 · 大版本升级）**：新增数据库迁移 [0039_fund_portfolio_disclosures.py](../backend/pam/market/migrations/0039_fund_portfolio_disclosures.py)（4 张不可变披露/尝试/结果表 `Market`）、独立正式准入开关 `formal-fund-portfolio-v1`（[configure_formal_collection.py](../backend/pam/jobs/management/commands/configure_formal_collection.py) `enable-fund-portfolio` / `disable-fund-portfolio`）、证监会 EID（`eid.csrc.gov.cn`）`FB030`/`FB010` 季报/年报隔离 PDF 解析与严格在持/联接份额范围门禁（[fund_portfolio_scope.py](../backend/pam/market/fund_portfolio_scope.py)、[fund_portfolio_resolver.py](../backend/pam/market/fund_portfolio_resolver.py)、[fund_portfolio_parsers.py](../backend/pam/market/fund_portfolio_parsers.py)、[fund_portfolio_collection.py](../backend/pam/market/fund_portfolio_collection.py)）、持仓/定投提交事务后自动唤醒（[confirmation.py](../backend/pam/accounts/confirmation.py) `transaction.on_commit(wakeup)`）、按 `published_at <= valuation_date` 时点门禁与 2 跳联接穿透且绝不将前十大归一至 100% 的穿透计算引擎（[fund_portfolio_projection.py](../backend/pam/calculation/fund_portfolio_projection.py)、[fund_portfolio_read.py](../backend/pam/api/fund_portfolio_read.py)）、`POST /api/v1/equity/overlap/` 自动在持模式与 `GET /api/v1/equity/portfolio-disclosures/`（[equity.py](../backend/pam/api/equity.py)），以及股票页「底层持仓重合与集中度」自动穿透展示与系统监控血缘/排期接入（[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue)、[EquityView.vue](../frontend/src/views/EquityView.vue)、[CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue)、[monitor-topology.ts](../frontend/src/features/settings/monitor-topology.ts)）。

- **`v3.13.0`（债券独立复核、压力情景比较、基金穿透与全站依据收敛 · 工作包 E–H）**：零数据库迁移、零生产定价与历史快照改写完成工作包 E–H 收口——**工作包 E（债券结果独立离线复核）**：新增 [bond_verification_vectors.py](../backend/tests/calculation/bond_verification_vectors.py) 与 [test_bond_independent_verification.py](../backend/tests/calculation/test_bond_independent_verification.py)，脱离生产适配路径独立构造 `Decimal` 50 位闭合折现与原生 `QuantLib` 基准，覆盖贴现/平价/溢价、负收益率、闰年、付息日前后、双边报价方向（`CLIENT_BUY` / `CLIENT_SELL`）、对齐排期交叉比对与多批次部分卖出 `cost_xirr` 残差守恒；**工作包 F（压力情景比较）**：新增 [portfolio_scenarios.py](../backend/pam/calculation/portfolio_scenarios.py) 与只读接口 `POST /api/v1/portfolio/trial/scenarios/`（[api/portfolio_trial.py](../backend/pam/api/portfolio_trial.py)，同批绑定及 `409` 上下文错配校验、`session.modified = False`），输出 `BASELINE`、6 个月未来工资中断、`+150BP` 逐券精确重定价（固定利率回款不变、缺条款标记 `SKIPPED`）、权益 `-40%`（未卖出不扣现金）及组合冲击「继续 / 暂停未来定投」双列比较，前端落地 [scenarioComparison.ts](../frontend/src/features/strategy/scenarioComparison.ts) 与 [ScenarioComparison.vue](../frontend/src/features/strategy/ScenarioComparison.vue)（[StrategyView.vue](../frontend/src/views/StrategyView.vue) `#scenario-comparison`）并修复切换账号/登出/跨批时 [PortfolioTrial.vue](../frontend/src/features/strategy/PortfolioTrial.vue) 与 [AllocationWorkbench.vue](../frontend/src/features/strategy/AllocationWorkbench.vue) 草稿彻底清理；**工作包 G（基金披露重合度与集中度）**：新增 [fund_overlap.py](../backend/pam/calculation/fund_overlap.py) 与只读预览接口 `POST /api/v1/equity/overlap/`（[equity.py](../backend/pam/api/equity.py)）及前端 [fundOverlap.ts](../frontend/src/features/equity/fundOverlap.ts)、[FundOverlapPanel.vue](../frontend/src/features/equity/FundOverlapPanel.vue)（[EquityView.vue](../frontend/src/views/EquityView.vue) `#fund-overlap`），强制估值日前披露门禁、单列未知权重（绝不将前十大归一至 100%）与代理分组（无披露保持中性未知）；**工作包 H（全站页面整合与 H4 证据对账）**：完善 [OverviewView.vue](../frontend/src/views/OverviewView.vue) 关注项一行口径、估值日与「查看依据」直达链路并阻止过期/未知结果呈绿色安全态，[BondsView.vue](../frontend/src/views/BondsView.vue) 补充 XIRR/YTM/`CLIENT_SELL`/久期口径与情景直达，[HistoryView.vue](../frontend/src/views/HistoryView.vue) 明示冻结历史不回填现时情景与披露，同步核对 [PROJECT_CONTEXT.yaml](../PROJECT_CONTEXT.yaml) 待办证据引用。

- **`v3.12.0`（三层财富变动归因、绩效口径对齐与下一笔分配拆解/偿债对比 · 工作包 C+D）**：零数据库迁移、零冻结计算与历史快照改写完成工作包 C 与工作包 D——**工作包 C（解释本期财富变化）**：在 [presentation.ts](../frontend/src/features/history/presentation.ts) 新增纯 `BigInt` 动态精度 `wealthBridge()`（严格区分净资产变动桥、总资产+真实在途+现金差额桥与 `F+I+R` 现金流拆解，单列模拟在途不计入合计，缺据保持 `null`），接入 [PeriodReport.vue](../frontend/src/features/history/PeriodReport.vue) 并全量受隐私遮罩约束；强化 [RealPerformance.vue](../frontend/src/features/overview/RealPerformance.vue) `CNY`/累计 `TWR`/年化 `ACT/365 MWR` 标签，校验基准起止日对齐、币种与仅价格指数条件（未对齐不叠加，绝不隐含跨币种或跨期超额）。**工作包 D（下一笔资金为什么这样分）**：在 [asymmetric_capital.py](../backend/pam/calculation/asymmetric_capital.py) 重构共享 `_allocation_plan` 并新增 `scale_handoff_legs()`（最大余数法五腿分摊与 `cash = H - A`）及 `explain_allocation_plan()`（含现有现金 parity 自检与假设流入测算）；在 [calculation/portfolio_trial.py](../backend/pam/calculation/portfolio_trial.py) 新增 `simulate_coverage()` 输出试算前后偿债覆盖对比（遇未指定债券卖出合同时拒绝虚构现金流返回 `BOND_SELL_CONTRACTS_UNSPECIFIED`）；在 [api/portfolio_trial.py](../backend/pam/api/portfolio_trial.py) 与 [urls.py](../backend/pam/api/urls.py) 新增 `GET/POST /api/v1/portfolio/trial/plan/` 并在 `POST /api/v1/portfolio/trial/` 支持 `include_coverage`（POST 显式设 `session.modified = False` 保持只读）；前端新增 [trialPlan.ts](../frontend/src/features/strategy/trialPlan.ts) 与 [PlanSteps.vue](../frontend/src/features/strategy/PlanSteps.vue)，升级 [AllocationWorkbench.vue](../frontend/src/features/strategy/AllocationWorkbench.vue)、[PortfolioTrial.vue](../frontend/src/features/strategy/PortfolioTrial.vue) 与 [StrategyView.vue](../frontend/src/views/StrategyView.vue) 支持「现有现金 / 假设新增流入 H」切换、可展开 4 步约束拆解、部分可执行金额 `0 < A <= E` 精确分腿填入及试算前后偿债覆盖对比（[wealth-plan.spec.ts](../frontend/tests/wealth-plan.spec.ts)）。

- **`v3.11.0`（资金变动只读对账清单与偿债阶梯余额时间轴 · 工作包 A+B）**：零数据库迁移、零冻结计算改写落地工作包 A 与工作包 B——**工作包 A（只读资金变动与在途核对）**：新增 [cash_reconciliation.py](../backend/pam/calculation/cash_reconciliation.py) 与 `GET /api/v1/cash/reconciliation/`（[cash.py](../backend/pam/api/cash.py)），按 `generation` 完整回放冻结账本后分类筛选与分页，明确分列**模拟投资**、**绑定定投扣款**与**持仓在途输入**三类来源，并提供 11 项数据充分性检查（缺依据保持 `UNKNOWN`）；**工作包 B（逐日偿债余额时间轴与跨页定位）**：在 [liabilities.py](../backend/pam/calculation/liabilities.py) 为 `forecast_liabilities()` 增设默认关闭的可选轨迹收集与 `coverage_timeline()` 一致性复核（新增 `GET /api/v1/finance/coverage/timeline/`），严格区分同日先还后收带来的**日内还款后余额/缺口**与后续工资/债券净回款后的**日终余额**，在首个未知定投月份截断且不补零；前端 [CashView.vue](../frontend/src/views/CashView.vue) 新增 `资金对账` 标签页（[CashReconciliation.vue](../frontend/src/features/cash/CashReconciliation.vue)），[RepaymentCoverage.vue](../frontend/src/features/finance/RepaymentCoverage.vue) 新增 ECharts SVG 无插值阶梯余额图（[options.ts](../frontend/src/charts/options.ts) `kind="step"`）与可展开每日资金来源表，并打通 [OverviewView.vue](../frontend/src/views/OverviewView.vue) 缺口与 [HoldingCashflowsPanel.vue](../frontend/src/features/bonds/HoldingCashflowsPanel.vue) 债券未来现金流直达 `#repayment-timeline` 的跨页定位。

- **`v3.10.0`（官方基金对账单只读核对底座与工作台 · Cycle 1–2）**：零数据库迁移、零原始敏感信息留存与零静默写入上线官方对账单只读预览链路——**Cycle 1（解析注册表与黄金分类契约）**：落地 `StatementDraft v1`（[contracts.py](../backend/pam/accounts/statements/contracts.py)）、[registry.py](../backend/pam/accounts/statements/registry.py)、[efund_contract.py](../backend/pam/accounts/statements/parsers/efund_contract.py) 与 [classifier.py](../backend/pam/accounts/statements/classifier.py)，实现严格 `Decimal`/别名校验、1:1 转托管增广路配对及跨表分红去重；**Cycle 2（易方达 PDF 解析与前后端只读核对工作台）**：新增 [efund_pdf.py](../backend/pam/accounts/statements/parsers/efund_pdf.py)（`efund_pdf_v1` 坐标解析与姓名/账号敏感字段阻断）、[reconciler.py](../backend/pam/accounts/statements/reconciler.py) 与 `POST /api/v1/fund-statements/preview/`（[fund_statements.py](../backend/pam/api/fund_statements.py)，支持二进制 PDF、`multipart/form-data` 与原生 base64 上传，`Cache-Control: no-store`）；前端 [client.ts](../frontend/src/api/client.ts) 新增 `uploadPdf()`（兼容 Web 与 Android Capacitor），在股票与黄金页 [FundAssetWorkspace.vue](../frontend/src/features/read/FundAssetWorkspace.vue) 接入 `官方对账单` 抽屉（[StatementReconciliationDrawer.vue](../frontend/src/features/manual/statements/StatementReconciliationDrawer.vue) 与 [StatementTransactions.vue](../frontend/src/features/manual/statements/StatementTransactions.vue)），支持邮件/微信渠道切换、按销售机构分拆持仓对比、缺总成本直达持仓管理补录及货币基金/转托管流水一键折叠。 [设计规格](architecture/FUND-STATEMENT-RECONCILIATION.md)

- **`v3.9.0`（系统监控诊断精细化与运维小白友好升级 · Batch 1+2）**：零数据库迁移、零敏感泄漏实现全栈监控可读性与排障链路升级——**Batch 1（后端与运维精准诊断）**：[collection_worker.py](../backend/pam/jobs/collection_worker.py)、[collection_dispatch.py](../backend/pam/jobs/collection_dispatch.py)、[scheduler.py](../backend/pam/jobs/scheduler.py) 与 [collection_diagnostics.py](../backend/pam/jobs/collection_diagnostics.py) 细分 `WORKER_LAUNCH` / `WORKER_EXIT` / `WORKER_SIGNAL` 安全摘要及 `diagnostic_status`（`OK` / `MISSING` / `UNREADABLE` / `TRUNCATED`）并过滤符号链接/目录联接；[formal_runtime.py](../backend/pam/jobs/formal_runtime.py) 显式落盘 `SNAPSHOT_SYNC_FAILED`；[email_alerts.py](../backend/pam/core/email_alerts.py)、[fmsa_sync.py](../backend/pam/market/fmsa_sync.py) 与 [system_health.py](../backend/pam/api/system_health.py) 为核心服务补齐 `failure_stage`、`retryable`、`next_retry_at`；[monitor_trace.py](../backend/pam/api/monitor_trace.py) 透出 run/attempt 错误摘要、Span 原因/HTTP 状态与 `diagnostic_status`；[formal_runtime_observer.py](../ops/server/formal_runtime_observer.py)、[storage_guard.py](../ops/server/formal/storage_guard.py) 与 [formal_runtime_observation.py](../backend/pam/api/formal_runtime_observation.py) 细化 `storage_guard_reason`（`TIMER_INACTIVE` / `SERVICE_FAILED` / `CHECK_PENDING` / `STOP_REQUESTED` / `LOW_DISK_SPACE`）与多告警清单；[backup_daily.py](../ops/server/formal/backup_daily.py)、[backup_postgres.py](../ops/server/formal/backup_postgres.py) 与 [formal_backup_health.py](../backend/pam/api/formal_backup_health.py) 细化 `daily` / `restore` 失败环节 `failure_stage`。**Batch 2（前端小白友好化与合同修复）**：修复 `STALE` / `DISABLED` / `NEVER_RUN` 来源状态合同兼容（解决安卓/Web 报错）；[contracts.ts](../frontend/src/features/settings/contracts.ts) 解码全部 Batch 1 可选诊断字段；[format.ts](../frontend/src/features/settings/format.ts) 建立白名单安全解释、`errorSummary`、`failureStage`、`spanPhase`、`STOP_REQUESTED` 防误删警示与固定安全排查建议；[MonitorOverview.vue](../frontend/src/features/settings/MonitorOverview.vue) 与 [AdminSystemView.vue](../frontend/src/views/AdminSystemView.vue) 在首屏直接呈现按紧急度分级的优先问题卡（哪里出错 / 原因 / 影响 / 建议），[monitoring.ts](../frontend/src/features/settings/monitoring.ts)、[problem-first.ts](../frontend/src/features/settings/problem-first.ts)、[monitor-topology.ts](../frontend/src/features/settings/monitor-topology.ts) 与 [formal-task-catalog.ts](../frontend/src/features/settings/formal-task-catalog.ts) 将 `fmsa_sync` / `email_alerts`、逐条巡检告警、备份失败环节与 `WORKER_*` 纳入统一排障，[RunTracePanel.vue](../frontend/src/features/settings/RunTracePanel.vue)、[PipelineTopology.vue](../frontend/src/features/settings/PipelineTopology.vue)、[MonitorTimeline.vue](../frontend/src/features/settings/MonitorTimeline.vue)、[FormalOperations.vue](../frontend/src/features/settings/FormalOperations.vue)、[BackupStatus.vue](../frontend/src/features/settings/BackupStatus.vue)、[CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue)、[CalendarStatus.vue](../frontend/src/features/settings/CalendarStatus.vue) 与 [monitor-options.ts](../frontend/src/charts/monitor-options.ts) 全量转为小白可读中文并折叠原始技术标识、优化 `390px` 移动端适配。

- **`v3.8.1`（数据血缘与采集任务双向联动 + 来源聚合 · 方案 A+B）**：针对系统监控大规模申购来源导致血缘节点膨胀及无法从异常任务直达根因环节的问题，零数据库迁移落地前后端联合优化——后端 [system_health.py](../backend/pam/api/system_health.py) `_collection_source_ids()` 将 `eid-purchase-monitor-(catalog|document)-*` 统一归入 `'SOURCE04'`（证监会基金披露通道）；前端 [monitor-topology.ts](../frontend/src/features/settings/monitor-topology.ts) 按通道与证据级别对子来源修订去重聚合（`unmapped` 收纳入单一组）并补齐 `diagnosePath()`/`pathDiagnosis()` 4 阶段根因诊断模型与共享通道疑似隔离（`SUSPECTED`），数据集自动继承所属作业 `config_version`/`last_success_at`；[CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue) 在异常任务行内展示可点击 4 阶段微血缘与 **`定位血缘`** 直达按钮；[AdminSystemView.vue](../frontend/src/views/AdminSystemView.vue) 与 [PipelineTopology.vue](../frontend/src/features/settings/PipelineTopology.vue) 联动自动清空历史游标、切至 `完整路径`、滚动聚焦并在右侧展示 `四阶段诊断` 卡与通道明细；[monitor-options.ts](../frontend/src/charts/monitor-options.ts) 以菱形/红色边框区分故障节点与受影响边，[RunTracePanel.vue](../frontend/src/features/settings/RunTracePanel.vue) 精确锁定目标 `run_id` 并在未命中时显式提示，[monitor-series.ts](../frontend/src/features/settings/monitor-series.ts) 在历史时间点隔离实时诊断态。

- **`v3.8.0`（管理员系统监控全链路可观测性与血缘升级 · Phase 1A–2B）**：零数据库迁移连续落地 4 阶段系统监控重构——**Phase 1A** 接入 ECharts `GraphChart` SVG 渲染 4 层固定分列「系统数据血缘拓扑」（[PipelineTopology.vue](../frontend/src/features/settings/PipelineTopology.vue)、[monitor-topology.ts](../frontend/src/features/settings/monitor-topology.ts)、[monitor-options.ts](../frontend/src/charts/monitor-options.ts)），区分 `OBSERVED` 实线与 `DECLARED` 虚线、支持 1 跳/全链路高亮及 `390px` 移动端路径视图并与 [MonitorOverview.vue](../frontend/src/features/settings/MonitorOverview.vue) / [CollectionTasks.vue](../frontend/src/features/settings/CollectionTasks.vue) 双向联动；**Phase 1B** 新增 `ACCOUNT_ADMIN` 专属追踪接口（[system_monitor.py](../backend/pam/api/system_monitor.py)、[monitor_trace.py](../backend/pam/api/monitor_trace.py)）投影 `JobAttempt`、`JobBatch` 与 `collection_diagnostics` JSONL，将任务详情升级为「概览 / 执行追踪 / 输入输出 / 版本」4 页签瀑布弹窗（[RunTracePanel.vue](../frontend/src/features/settings/RunTracePanel.vue)，按需懒加载）；**Phase 2A** 新增 `GET /api/v1/system/monitor/timeline/`（[monitor_timeline.py](../backend/pam/api/monitor_timeline.py)）与 [MonitorTimeline.vue](../frontend/src/features/settings/MonitorTimeline.vue) 提供 `24h/7d` UTC 分桶、nearest-rank P50/P95 耗时、维护注解与历史观察光标；**Phase 2B** 扩展 [formal_runtime_observer.py](../ops/server/formal_runtime_observer.py) 与 [backup_daily.py](../ops/server/formal/backup_daily.py) 写入 8 天 `<=16 KiB` 脱敏小时历史分片与备份事件历史，接入 [FormalOperations.vue](../frontend/src/features/settings/FormalOperations.vue) 真实 24 小时主机微曲线；同步发布 Web 与 Android `3.8.0`（`versionCode: 37`）。

- **`v3.7.1`（侧栏与总览分析工具栏精修）**：移除 [AppShell.vue](../frontend/src/layouts/AppShell.vue) 与 [app-shell.css](../frontend/src/layouts/app-shell.css) 中侧栏头部显式收起/展开按钮（保留空白区点击与键盘 `Enter`/`Space` 折叠），并将 [OverviewView.vue](../frontend/src/views/OverviewView.vue)、[RealPerformance.vue](../frontend/src/features/overview/RealPerformance.vue)、[trend.ts](../frontend/src/features/overview/trend.ts) 与 [overview.css](../frontend/src/features/overview/overview.css) 的「资产走势 / 真实绩效」切换与对应筛选胶囊整合进同一响应式顶部控制栏，优化桌面单行排布与移动端对称网格自适应；同步构建并发布 Web 与 Android `3.7.1`（`versionCode: 36`）。

- **`v3.7.0`（v9 液态玻璃双主题体系重构 + Batch 1–3 交互精修）**：统一设计令牌（[theme.css](../frontend/src/theme.css)、[styles.css](../frontend/src/styles.css)、[app-shell.css](../frontend/src/layouts/app-shell.css)）升级全站为 **浅色「暮山紫霭」** 与 **深色「午夜雾蓝」** 液态玻璃（Liquid Glass）视觉语言并保持原有单栏纵深节奏与侧栏折叠尺寸；全面改造总览（Hero 折线卡片 + Range Track 配置卡）、股/债/金/现四类资产工作台、计算参数（毛玻璃吸顶栏、胶囊分段栏、试算网格）、历史报告（对齐 [options.ts](../frontend/src/charts/options.ts) `periodChartColors` 四类资产新配色与归因拆解条）、系统监控与登录分屏页，确保所有原生 `<dialog>`/抽屉保持高对比实底可读性；同步落地 Batch 1–3 交互增强，支持 [AppShell.vue](../frontend/src/layouts/AppShell.vue) 移动端底部 4 个常用标签页自定义排序与持久化、[ManualConfirmationDrawer.vue](../frontend/src/features/manual/ManualConfirmationDrawer.vue) 遮罩点击自动保存提示及「取消并关闭」快捷操作，以及定投/持仓/基金池细节打磨。
- **`v3.6.1`（总览与策略界面视觉精修 + 移动端交互收敛）**：[OverviewView.vue](../frontend/src/views/OverviewView.vue) 与 [overview.css](../frontend/src/features/overview/overview.css) 保持手机端合并式 Hero KPI 并收敛为单行 3 格快捷入口（余额校对 / 支出校对 / 更多）、合并目标路径进长期目标卡；将 [RiskTimeline.vue](../frontend/src/features/risk/RiskTimeline.vue)（「风险记录 ›」）与 [PortfolioHoldingsOverview.vue](../frontend/src/features/overview/PortfolioHoldingsOverview.vue)（「投资持仓 ›」）移入按需原生弹窗并新增按模块/原因聚合与 `< 800px` 摘要卡片；将 [RealPerformance.vue](../frontend/src/features/overview/RealPerformance.vue) 与「资产走势」合并进同一分段切换卡，新增 [ChartPanel.vue](../frontend/src/components/ChartPanel.vue) 紧凑模式并收纳计算口径；[StrategyView.vue](../frontend/src/views/StrategyView.vue) 新增独立 **「执行与试算（`execution`）」** Tab 挂载 [CapitalStatus.vue](../frontend/src/features/strategy/CapitalStatus.vue)、[AllocationWorkbench.vue](../frontend/src/features/strategy/AllocationWorkbench.vue) 与 [PortfolioTrial.vue](../frontend/src/features/strategy/PortfolioTrial.vue) 并统一暖纸/暗色 Bento 令牌；同步对齐 [CashSchedule.vue](../frontend/src/features/cash/CashSchedule.vue)、[PeriodReport.vue](../frontend/src/features/history/PeriodReport.vue) 与 [LedgerExport.vue](../frontend/src/features/history/LedgerExport.vue)。
- **`v3.6.0`（绩效与多银行底座修复 + 开源对标实用增强）**：修正 `GET /api/v1/performance/` 的估值截止时间与 `CashCalibration` 工资/已付支出流水口径（新增 `unattributed_cash_change`、观测日数与 `<1Y` 年化提示）、策略分项开关、跨银行同债券回款主键、工作台「一键填入试算」与 `run_id/data_generation` 绑定、历史服务端 `category` 分页、`effective_artifact` 导出口径、中文邮件告警与 `terminal_failures` 监控透出、`test_release_android.py` 修复及 `PROJECT_CONTEXT.yaml` 瘦身（19.4 KiB）；新增全局「隐私/Zen 模式」、现金页 7/30/90 天资金日程与 `.ics` 导出、TWR/回撤/基准走势 ECharts 图、期报净资产变化归因拆解条、懒加载全持仓全景表与长期目标里程碑节点。
- **`v3.5.0`（只读组合分析、导出、工作台与快捷入口）**：新增账号隔离的真实组合绩效接口与面板（`GET /api/v1/performance/`，含 `TWR`、ACT/365 年化 `MWR`、现金流中性最大回撤及恢复天数）、账号级 JSON/CSV 一键导出（`GET /api/v1/export/`，带电子表格公式注入防护）、策略页配置偏差与下一笔增配工作台、全资产纯只读 What-If 试算（`POST /api/v1/portfolio/trial/`）、站内所有者隔离风险时间线与总览移动端现金快捷入口。
- **`v3.4.7`–`v3.4.8`（Phase 0–2 深度优化与界面收口）**：修复债券试算分厘截断与 FX 表头/单位强校验；`formal_runtime` 按真实业务输入指纹去重、`CalculatedMetric` 剥离重复 `context` 清单（免迁移降膨胀）；Argon2 校验移出全局写锁、调度器拆出独立 `market` 线程池、`run_capital_services` 先投递邮件再同步 FMSA、`RetentionService` 轮次缓存；`/api/v1/system/health/` 支持弱 ETag / 304 与 `X-PAM-Collectors` 省略及前端 30s 退避轮询、PDF 坐标表格试点；公告解析器拆入 `purchase_notices/`（博时节假日迁至 `calendars.py`）、`HistoryView` 防抖与 `useHistoryCorrections` 抽离、ECharts 统一 SVG、`strategy/api.py` 游标分页、`AppUpdatePlugin` 返回恢复提示、`trial/split` 依赖矩阵与 `inspect_history_archive --dry-run` 盘点，以及 `v3.4.8` 总览页剔除重复「资本状态」卡片（仅保留在计算参数页）。
- **`v3.4.4`–`v3.4.6`（暖纸视觉与采集边界修复）**：重塑浅色暖纸主题与全站/Android 统一图标，修复 T 类份额概要 PDF 换行、上交所子路径日历、`050025` 博时节假日识别与监控去重。
- **`v3.4.0`–`v3.4.3`（Round 3.7/3.8 预设与运营闭环）**：对齐三档战略预设区间、美股 ≤ 75% 上限与 QDII 限购分配顺序，打通 `RESERVE`/`PAUSE`/`REARM` 命令与 `pam-formal-capital-services.timer`（每 15 分钟邮件投递与 FMSA 同步），隐藏总览重复 FMSA 卡片并加固 `DailyAssetSnapshot` 备份兼容链与 Android 更新校验。
- **`v3.3.0`–`v3.3.3`（Schema v4 非对称资金体系、FMSA 与邮件告警）**：上线生存底线 `B(t)`、增量配置与 Q1/95-5 切分、目标 G 回撤熔断与人工确认恢复（`accounts.0025` / `strategy.0007`–`0010`）、Tailscale CGNAT HTTP FMSA 同步及 163 邮件告警投递，对缺项可选 TR 序列降级放行；沉淀 Round 1–3.2 历史回测（`docs/research/backtests/`）。

正式日备、服务器原生恢复与 D 盘独立副本机制均已启用并按每日 06:05（北京时间）自动运行（最近 `2026-12-19` 06:05 日备与原生恢复已核验 `VERIFIED`，含 `market.0039` 在内 `151` 张表、`696` 项守卫全部通过）；`pam-formal-observer.timer` 连续采样小时分片目录 `runtime-history/2026-12-19` 持续写入运行；存储守卫持续运行（保留 10 GiB 最低余量，当前磁盘可用 `37 GiB` / 共 `59 GiB`，已用 `20 GiB` / `35%`）。 [发布与核对记录](DEVELOPMENT_STATUS.md) · [正式运行手册](../ops/server/formal/README.md)

## 现行采集与运维排期

按正式库已生效的排期整理。时间均为北京时间，采集结果根据交易及开放日历、资料是否到期和各自作业回执核对。

| 周期 | 时间 | 任务 |
| --- | --- | --- |
| 柜台债券交易日 | 09:30–17:30，每小时 `:30` | 柜台债券报价（6 家银行）与资料补齐 |
| CFETS 工作日 | 09:30，10:00 条件重试 | USD/CNY 中间价 |
| 银行间市场开市日 | 18:00，18:30 条件重试 | 收盘收益率曲线 |
| 每天 | 08:15、13:15、20:15 | 检查到期的官方交易与开放日历 |
| 周一至周五 | 黄金 18:00、22:00<br>红利 19:00、20:00、21:00<br>美股基金 19:15、20:15、21:15、22:15 | 基金净值 |
| 周一至周五 | 09:05、23:30 | 三路净值补缺，已有合格净值的份额正常跳过 |
| 周一至周五 | 纳指 18:20、20:20<br>标普 19:20、21:20<br>共用复核 22:20 | 美股基金申购状态、限额和公告。标普与纳指分别执行，22:20 滚动复核仅处理美股基金 |
| 周一至周五 | 08:38、12:08、15:08、17:08、19:40、21:40<br>22:40 按需补查 | A 股红利基金申购状态、限额和公告 |
| 周一至周五 | 11:08、20:40<br>23:08 按需补查 | 黄金基金申购状态、限额和公告 |
| 集中披露期工作日 | 美股基金 10:10，黄金 14:10，红利 16:10 | 按披露窗口检查季度与年度收益报告 |
| 周六 | 美股基金 09:00，红利 11:00，黄金 15:00 | 基础资料 |
| 周六 | 红利 14:00，黄金 16:00 | 月度费率复核 |
| 周六、周日 | 美股基金 18:00 | 月度费率复核及补缺 |
| 周日 | 美股基金 09:00，黄金 10:00，红利 11:00、14:00 | 收益报告 |
| 周日 | 15:00，16:00 | 15:00 红利与黄金费率补缺，16:00 三路报告补缺 |
| 周六、周日 | 19:00、21:00 | 三路净值按需补缺 |
| 每 30 分钟 / 持仓变更即时唤醒 | 每 `:00` / `:30` 第 20 秒 | 已持有或新增股票基金的证监会 EID（`FB030`/`FB010`）底层持仓公开披露与联接目标核验（已启用 `formal-fund-portfolio-v1`） |
| 每天 | 05:30 后 / 05:45 | 05:30 后正式行情保留清理（日备前）；05:45 正式日志留存清理（`pam-formal-log-retention.timer`） |
| 每天 | 06:05 | 正式 PostgreSQL 加密备份及服务器原生恢复验证（`pam-formal-daily-backup.timer`） |
| 每月 2 日及以后 | 随正式账号轮询 | 月度报告自动归档（7 月同步生成 H1 半年报，1 月生成 H2 半年报与年报） |
| 持续 | 每 3 秒 / 每分钟 / 每 15 分钟 | 正式账户按真实业务输入指纹变化刷新，空闲时每五分钟刷新；存储守卫每分钟运行；每 15 分钟投递到期邮件告警并同步 FMSA（`pam-formal-capital-services.timer`） |
| 持续 | 约每五分钟 | 正式巡检采样服务、HTTPS、主机余量及保护状态 |

美股基金产品概要的周末 18:00 槽仅在前 15 分钟接受认领。采集并行度、实际截止时间和重试条件沿用已生效规则。 [采集排期](../backend/pam/jobs/collection_schedule.py) · [报告排期](../backend/pam/jobs/report_collection_schedule.py) · [账户调度](../backend/pam/jobs/formal_runtime.py)

### 红利与黄金公告去重和补查

每轮最多 15 分钟、12 次请求，两组沿用证监会来源的共用限流与退避。按北京时间自然日读取已提交的检查进度。目录及相关公告已完成的母基金当日跳过。目录已查完时只续查未完成公告，解析失败优先复用归档原件。监控显示两组各自的覆盖率、失败明细和零请求跳过回执。

首次发布使用 `release_formal.ps1 -Version v1.6.0 -EnableRollingAnnouncementSplit`。14:12 核对正式监控时，红利首轮计划为 15:08，黄金首轮计划为 20:40，实际采集回执待定时轮次生成。 [正式发布核对](DEVELOPMENT_STATUS.md)

## 软件发布记录

`v1.7.3` 完成 4 处全站 UI 精修：债券页顶部核心指标重排为 4+4 对称布局（第一排：债券市值/面额、总成本、浮动盈亏、修正久期；第二排：成本年化 XIRR、市场组合 YTM、五类基准 YTM、组合 DV01），「期限结构与风险贡献」按 DV01 占比降序排列并与期限档同色联动，债券现金流面板改为磨砂玻璃底，管理持仓抽屉收紧并将「扣款现金账户」置于预览按钮上方；计算参数页（配置目标、债券控制、长期目标、收支预测假设）全部去纯白底改为通透磨砂质感；现金账户「修改」沿用居中自适应弹窗，余额校对去除顶部关闭按钮；历史报告移除重复标题栏与关闭按钮，升级为居中宽幅磨砂弹窗并集成 ECharts 资产占比环形图、期初/期末对比柱状图与多期趋势图，在途核对默认折叠。纯前端变更，零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.7.2` 优化定投确认份额精度与日期展示：定投新结算份额按公募基金 TA 标准改为小数点后 2 位 `ROUND_HALF_UP` 四舍五入（仍以百万分之一份存储，与基金公司官方回执逐笔对齐）；定投流水接口派生北京时间确认日，现金页已确认流水同时展示净值日与确认日（如 `6.00 份 · 2026-12-01 净值 · 2026-12-02 确认`），历史记录保留原有小数位。零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.7.1` 完成报错提示细致化、系统监控问题分组与公告解析器修复：后端 400/409 业务错误透传安全结构化 `details`（具体日期、出错字段、期次、工资基线原因），前端新增统一中文错误词典（`error-messages.ts`）按「具体原因 + 下一步操作」展示并严格区分 4xx/5xx；系统监控问题卡直接展示成功/待处理计数与下一计划/重试提示，详情按原因分组列出中文说明与受影响代码（前 8 项可展开全部）；公告解析器兼容广发 `T类基金份额额` 笔误、跳过仅限机构/非个人投资者公告并补齐红利常见限额与恢复解析；新建/加仓「扣款现金账户」移至表单底部与减仓/清仓对齐。零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.7.0` 上线个人资金全链路闭环与月报在途对账：股票/债券/黄金「新增持仓 / 加仓」新增「扣款现金账户」下拉框（默认不扣款，选定账户即经签名 `BUY` 原子写入持仓、`INVESTMENT_BUY` 与现金借记，与减仓/清仓对称）；工资支持绑定默认入账现金账户并在现金页确认当月实发入账（带防重保护）；固定支出与负债支持可选绑定扣款账户并原子结清/还款；四类新写入均接入保存后 2–3 秒快速刷新；历史月报直接展示冻结在途定投及现金口径差额，精确对账 30 元在途差异。包含只增不减数据库迁移 `accounts.0023_cash_account_settlements`（已登记备份兼容链并保留 691 项数据库守卫）。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.6.5` 修复 4 项前端体验与历史报告兼容问题：系统监控登记 `market-data-retention` 为「行情数据保留清理」（来源：正式数据库与归档目录，排期：每天 05:30 后，归入工作日定时采集首位）；历史报告详情改为逐条解码冻结记录，修复大型首期月度报告（如 `2026-11`）误报合同不符的问题；移除现金页「月度余额与收支趋势 / 现金月度历史」图表与重复数据表；移除全站录入/编辑表单顶部冗余标题文字（如「余额校对」），保留无障碍容器名称。纯前端变更，零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.6.4` 打通正式运行 3 条后台通路并优化前后端体验：正式账号刷新轮询由 60 秒缩短至 3 秒，现金/股票/债券/黄金与计算参数页保存后自动执行有限次快照补查（约 1.5s / 3.3s / 5s）；接入正式月报、半年报（H1/H2）与年度报告自动归档，并新增 `generate_formal_reports` 安全补算命令；接入每日北京时间 05:30 后（日备前）正式行情保留清理并落盘 `retention_maintenance.last_run`；总览在未设久期达标区间时直接显示当前修正久期与配置入口，策略页补充理想目标/达标区间/警告缓冲中文说明；系统监控「采集任务」按排期表重构为 4 组与逐行精简排期。零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.6.3` 修复 `016452`（南方纳斯达克100）等缺少专属日历的纳指/标普 QDII 基金申购日历回退（自动回退上交所 + Nasdaq/NYSE 双开市日历，恢复 T+2 预计确认日期显示与自动结算）；债券页保持现有公式不变，拆分「市场组合 YTM」与「五类债券加权基准 YTM」形成 4 列对齐并补充利差与 DV01 利率 ±1% 影响提示，融合「期限结构」与「风险贡献」为单卡；现金页「近期定投扣款流水（近 30 天）」改为默认每页展示 1 天，配日期切换器与跨日待确认快捷跳转。零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.6.2` 完成普通账户表单尺寸分级与多页窄屏体验优化：轻量表单（「＋ 添加账户」「＋ 添加支出」）改为居中自适应高度弹窗，消除大片留白；持仓、定投与余额校对侧栏桌面端加宽（560px / 620px），手机端保留 44–48px 可点击退出的外部空白区域并保持极简点击空白退出交互；手机端日期输入全宽对齐、余额校对逐账户纵向堆叠、定投绑定下拉框直接可操作；总览合并多源过期提示为可展开单条摘要，计算参数页 4 组表单增加磨砂底衬，修复债券现金流、黄金基金池与股票行情的窄屏断字和横向溢出。纯前端变更，零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.6.1` 完成管理员「系统监控」与「账号管理」8 项界面与交互优化：在监控任务目录登记 CFETS「美元/人民币中间价」并归入每日检查；调度状态核验容忍 15 秒时钟偏差以消除被动刷新误报闪跳；补充 `UNSUPPORTED_OR_AMBIGUOUS_NOTICE` 等错误码中文解释并优化任务详情抽屉（仅展示单项排期并内置可展开技术依据）；短期自动续期 TLS 证书标黄阈值调整为 48 小时，留存策略、发布信息与业务检查汇总改为可读中文文案；为数据备份和账号工具栏/空状态统一磨砂卡片底衬；650px 以下窄屏将采集任务与账号列表转为纵向卡片布局（避免状态裁切与 11 位手机号折行）。纯前端变更，零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.6.0` 将红利与黄金公告采集分别排期，按日跳过已完整检查的母基金，保留失败公告的原件和续查进度。零数据库迁移。 [发布状态](DEVELOPMENT_STATUS.md)

`v1.5.9` 接入正式日备定时器、服务器原生恢复与 D 盘回执登记。 [现场核对](DEVELOPMENT_STATUS.md)

`v1.5.8` 已于 12 月 1 日 12:36 发布。管理员监控确认 09:05 轮红利、黄金净值显示「正常跳过」，巡检显示存储守卫运行中、保护性停止未请求。定时器沿用 10 GiB 磁盘余量并已自动执行成功。 [现场核对](DEVELOPMENT_STATUS.md)

`v1.5.7` 已于 12 月 1 日发布。正式库同时启用标普与纳指公告作业，监控已显示各自窗口。用线上解析器回放两份归档原件并核对结果。核验时首轮定时采集尚未开始。首次切换因旧调度租约未到期回退，修正等待后通过。 [正式回执](evidence/formal-announcement-isolation-20261201.json)

`v1.5.6` 已发布到正式服务器。嘉实与诺安按历史单份额表核验，汇添富按 A/C 代码表与人民币财务表核验。正式库复用官方年报归档后，2025 年度 Au99.99 对比由 37/43 增至 41/43，2026 年第三季度对比为 43/43。诺安 C 类 2026 年 5 月 29 日增设，2025 年度显示未覆盖完整期间。已用发布构建和正式读模型数据核对页面渲染。零数据库迁移。 [年报修复回执](evidence/formal-gold-annual-repair-20261129.json)

`v1.5.5` 上线现金固定支出月/年长期清单、CFETS 美元中间价接入与余额校对流程升级：接入中国货币网（CFETS）`USD/CNY` 人民币汇率中间价工作日定时采集（09:30 主采集 + 10:00 条件重试，休市或异常自动沿用留存汇率）并纳入系统监控；现金固定支出升级为长期延续清单，支持「每月 / 每年」与「人民币 / 美元」多币种，年度支出按方案 A 单独分区展示、仅到期月份扣减可用现金，并按 `年金额 ÷ 12` 折算计入生活费覆盖月数；支持保费等年度支出实付弹性结清（允许高于或低于参考价，可选一键同步更新后续参考年金额）；余额校对抽屉重构为单步确认，实时计算逐账户差额、全账户净变化合计与预计可用现金，回显当期已付状态、提示当日定投扣款，新增明确关闭/取消按钮并禁用点遮罩误提交；零数据库迁移。

`v1.5.4` 完成发布安全、多账号隔离与定投容错加固：历史报告草稿按目标隔离，旧会话的提交回调作废；现金页持续列出待净值确认扣款，缺费率时提示补充，已有扣款优先使用原修订条款，缺失或不可用时按当前生效修订报价；正式发布脚本按标签提交重新构建前端，仅上传 `backend/`、`ops/`、`VERSION` 和前端产物，使用独立候选目录，先检查采集空闲，切换后核验再清理旧版（核验失败自动回退旧链接并重启服务）；扩展前端 CI 门禁覆盖现金校对、定投扣款、历史更正与账号管理回归；零数据库迁移。

`v1.5.3` 将定投扣款的预计确认日按申购开放日及 T+1/T+2 规则计算，成交仍使用申购日净值。支持大成纳指 1626195 号公告中直销与其他渠道分别适用的申购限额，修正银行间收益率曲线 18:30 条件补采的监控状态，并支持移动端横向滚动债券组合试算候选表。零数据库迁移。

`v1.5.2` 新增春夏秋冬各两张浅色、深色竖屏水墨背景，小屏竖屏按季节与主题选择对应图片。纯前端变更，零数据库迁移。

`v1.5.1` 完成前端体验与工程可维护性全面升级：优化债券管理持仓抽屉（展示债券简称与代码、日期对齐）、定投计划行收拢为单行摘要+伸缩明细、移除黄金定投冗余来源链接、现金页「定投扣款管理」默认展开并支持批量保存；完成 Vite 分包（主包从 2,112 kB 降至 82.36 kB、构建零警告）、全量 992 项前端单测零失败、`PROJECT_CONTEXT.yaml` 瘦身至 21.5 KiB，并新增跨 AI 交接手册 `docs/AI_HANDOFF.md`、一键正式发布脚本 `ops/local/release_formal.ps1` 及服务器侧索引 `/home/pamtest/SERVER_INDEX.md`；零数据库迁移。

`v1.5.0` 全面升级管理员账号管理：统一「用户名」为「账号」、新增一次性 24 小时密码重置链接与公开重置页 `/reset-password`（重置后自动踢出旧会话）、支持已停用账号重新启用及输入账号名二次确认后的彻底物理删号（完整清空账号全部业务数据且保留 691 项数据库防删守卫）、新增备注与中文备注搜索、列表半透明底衬、服务端状态计数及资产数据标识；包含只增不减数据库迁移 `managed_accounts.0002_account_admin_enhancements`。

`v1.4.0` 升级债券现金流与组合试算联动：支持盘中借用上一交易日官方收盘曲线斜率进行骑乘推演与推荐（18:00 后自动切当日收盘曲线并显式标注口径），组合试算新增「短端滚动（≤1.5 年）」与「曲线骑乘甜点」两档动态候选推荐并支持一键填入试算；现金流页新增顶部回款概览、区分到期还本与期间付息、显示债券简称并支持一键带入组合试算续作；零数据库迁移。

`v1.3.2` 完成 3 项前端排版与视觉优化：债券持仓与风险贡献改为债券简称在前、代码紧跟在后，总览页净资产字号收敛至更均衡的层级，债券页「期限结构」与「风险贡献」改为上下排布并采用宽屏双列网格；纯前端变更，无需数据库迁移。

`v1.3.1` 修复现金页「定投扣款管理」中定投扣款账户绑定表与近 30 天扣款流水的基金列展示，统一显示基金正式名称而非原始代码；纯前端变更，无需数据库迁移。

`v1.3.0` 上线定投自动扣款与净值确认闭环：支持定投计划绑定现金账户并按周期在 17:00（北京时间）后自动扣款（`DAILY` 每日自然日逐日扣减，允许负余额），17:00 后校对余额视为已扣款基线且双入口展示 17:00 截点提示；扣款期间总资产守恒（现金减记同步计入持仓在途），待真实净值采集到齐后自动确认份额并核销在途，支持一键撤销冲销及绑定账户防误删保护；现金页复用定投窗口为「定投扣款管理」并高亮负余额。包含只增不减数据库迁移 `accounts.0022_dca_deductions`。

四项日志调整包括记录错误和慢 HTTP 请求并脱敏路由，记录登录、退出、账号变更、首次手工确认及快照修正的结构化审计，为调度作业结束及失败事件记录单调时钟耗时，以及让正式巡检仅在发现异常时输出告警。

## 历史现场记录

以下内容记录 11 月 25–26 日公网切换及当时的采集窗口。现行排期见本页上方。时间均为北京时间，事件型窗口另标当地市场时区。

### 公网切换与 v1.1.0

| 项目 | 核对结果 |
| --- | --- |
| 运行状态 | 19:51 现有公网地址切换到正式账号版。正式 HTTPS、Web、PostgreSQL、账号调度均已运行。试运行公网入口已下线，原库独立保留。 |
| 服务和前端 | 11 月 26 日 21:09 发布 `69c28c92`，恢复 QQQM 原季度采集链路，第 18 代调度运行。前端沿用已发布的四季主题版本。16 个公共作业已启用，28 个监控任务已关联正式服务。标普500和纳指100盘中参考继续用新浪财经。 [QQQM 修复回执](evidence/formal-qqqm-automatic-repair-20261126.json) |
| 正式账号 | 用户已验收。公网实测管理员可登录和查看系统监控。普通账号可登录，监控入口隐藏，直达页面返回总览，监控接口返回 403。 |
| 上线备份 | 正式库上线前密文已独立保存至本机 D 盘。取回后由服务器原生恢复，核验 139 张表与 691 项数据库守卫。 |
| 待处理事项 | 公开日历已入库并回读 9 个版本及 38 份原件。13:15 日历窗口无到期来源，13:30 农行收到并入库一份响应原件，当轮无报价。净值、公告和曲线待 18:00 自然轮次，资料、费率和报告按原周末窗口核对。两路美股指数首个开市窗口为 11 月 27 日 22:30。例行加密备份、恢复及正式存储守卫待核验。 |

发布详情见[正式公共采集回执](evidence/formal-market-collection-20261126.json)、[指数来源修复回执](evidence/formal-index-source-repair-20261126.json)、[正式行情采集回执](evidence/formal-reference-collection-20261125.json)、[账号管理发布回执](evidence/formal-account-admin-release-20261125.json)、[正式公网切换回执](evidence/formal-public-cutover-20261125.json)、[正式监控发布回执](evidence/formal-operations-rollout-20261125.json)及[开发状态](DEVELOPMENT_STATUS.md)。

### 11 月 26 日正式调度记录

11 月 26 日 21:09，待 21:00 红利收益作业完成，通过采集空闲检查后发布 QQQM 自动修复。20:00 轮因 20:03:41 发布重启而中断。新版本在原报告窗口先取得 Invesco 官方季度序列，再按同期人民币汇率更新纳指比较。正式调度库确认下一次为 11 月 29 日 20:00，自动采集入库待该轮回执。 [中断与修复回执](evidence/formal-qqqm-automatic-repair-20261126.json)

11 月 26 日 20:05 补录 Invesco 的 QQQM 2026 年三季度 NAV 总回报原件。美元总回报 +0.52445%，按同期 6.8109 和 6.7351 人民币中间价折算约 −0.59431%。正式纳指基金池 5 页共 41 个份额均有收益偏差数值。20:00 定时轮中断，正式回执记录同日原件补录与展示核验。 [QQQM 正式回执](evidence/formal-qqqm-quarterly-comparison-20261126.json)

11 月 26 日 19:18，复用已核验的标普、纳指和黄金报告、基准及相关汇率原件。季度展示可比较标普 14/14、黄金 43/43，纳指仍待 QQQM 同期官方基准。2025 年度可比较标普 14/14、纳指 39/41、黄金 37/43。补录 3 个份额的官方申购费条款，58 个跟踪份额均有申购费率证据，57 个有综合费率数值，另 1 个原件注明暂无测算。19:00 标普、纳指共用资料作业和黄金资料作业均有成功回执。 [基金归档复用回执](evidence/formal-fund-archive-reuse-20261126.json)

11 月 26 日 18:46 正式库读回红利 67 只母基金资料和 149 个份额名称，每只母基金均有管理公司名称。149 个份额均有综合费率证据，其中 117 个有数值、28 个未披露、4 个暂无测算。按共同基准可比较 2026 年三季度 143 个、2025 年度 91 个份额。补录复用核验过的公开原件，最新资料、报告及费率继续按现有窗口复核。 [红利补录回执](evidence/formal-dividend-backfill-20261126.json)

11 月 26 日 17:38 启用补采。首轮写入 25 份带申购和综合费率的产品概要、43 条黄金费率、18 条红利费率。概要作业因超出领取时限结束，修复已上线。下一次符合常规条件的费率窗口为 11 月 27 日 18:00。18:15 中国货币网复核通过，归档 3 份原件，日历结论未变。基金池已导入 79 个份额的验收档案。日历继续检查 20:15、21:15，最新基础资料 19:00–20:00，收益对比 20:00–22:00。 [补采发布回执](evidence/formal-fund-supplement-20261126.json)

11 月 26 日 15:22:29 暂停正式外部采集，当日常规作业集中到原定 18:00 槽。15:48 读回 1 条主动跳过回执、0 个市场作业启动、0 次盘中请求认领，账号刷新成功。18:00 槽包括基金净值、申购公告、收盘收益率曲线、过渡期费率检查及国际黄金 CFD。农行报价和国内黄金参考届时已收窗，美股休市。11 月 27 日的新槽按原排期运行。 [正式回执](evidence/formal-single-round-20261126.json)

| 频率 | 任务 | 现场结果 |
| --- | --- | --- |
| 每分钟 | `formal-account-refresh` 按批轮转处理账号估值和展示 | 19:55:57 确认一轮成功，19:56:28 第 2 代租约心跳正常。 |
| 约每 5 分钟 | `pam-formal-observer.timer` 核查正式服务、HTTPS、证书、磁盘和内存 | 22:09、22:14 两轮定时采样已核验。 |
| 每半小时第 5 秒，按各来源交易时段 | 标普500、纳指100、国内黄金、国际黄金 CFD 参考行情 | 两路黄金已有正式入库。标普500和纳指100的新来源已在服务器实际请求并解析，首个开市定时轮待核验。 |

### 11 月 26 日现场使用的日内和每日窗口

此表保留当时的市场、估值及备份记录。正式错峰排期从 11 月 27 日 06:00 起生效。

| 时间或触发条件 | 任务 | 单轮上限与触发规则 |
| --- | --- | --- |
| 开市时每半小时 | 标普500、纳指100参考行情 | 3 分钟。各按美国交易所日历，常规当地时间 09:30 至收盘。北京时间冬令时通常为 22:30–次日 05:00，夏令时提前 1 小时，节假日和提前收盘跟随官方日历。 |
| 交易时段每半小时 | 国内黄金 Au99.99 参考行情 | 3 分钟。上海黄金交易所日盘采样点 09:00–15:30，适用夜盘 20:00–次日 02:30。 |
| 来源交易时段每半小时 | 国际黄金 CFD 参考行情 | 3 分钟。新浪来源按纽约时间周日 17:15 至周五 16:55 开窗，北京时间冬令时约周一 06:15 至周六 05:55，夏令时提前 1 小时。 |
| 农行柜台交易日 09:30–17:30，每小时 `:30` | 农行报价与债券资料补齐 | 每轮 15 分钟，09:30、10:30 至 17:30。 |
| 每小时 `:15` | 官方交易及开放日历 | 每轮 15 分钟。覆盖中国货币网、上交所、上海黄金交易所、纽交所、纳斯达克。 |
| 每天 18:00、19:00、20:00、21:00、22:00 | 标普500、纳指100、A股红利、黄金基金净值。四类基金的申购状态、限额及公告 | 每轮 15 分钟。同一整点的两个美股基金净值有共用后台作业，四类申购公告也用同一个后台作业按类别归属。净值按授权活跃份额及基金日历处理。公告按当轮目录和变更判断。 |
| 银行间债券交易日 18:00 | 收盘收益率曲线 | 18:00–18:15。与第一轮基金检查同开。 |
| 每 5 分钟，从 `00:03:25` 起 | 持仓估值和风险更新 | 2 分钟。使用已入库数据，属于内部计算。 |
| 每天 03:10 | 服务器备份维护 | 备份期间暂停调度和盘中参考行情，完成后恢复。11 月 25 日实测约 52 分钟，调度于 04:02 恢复。 |

页面展示 **28 项**，其中含持仓估值。拆分后的展示项与后台作业有共享关系。作业在窗口内按数据是否到期、是否有变更、日历和容量条件执行。 [排期实现](../backend/pam/jobs/collection_schedule.py) · [窗口长度](../backend/pam/jobs/calendar_collection_policy.py) · [行情时段](../backend/pam/market/intraday_reference_contracts.py) · [月度费率规则](../backend/pam/market/fee_monthly_policy.py)

### 11 月 26 日记录的周末和报告窗口

以下基金资料和交易费率窗口从 11 月 28 日起按周末排期。在生效前，资料仍按每周首个确认的境内基金开放日检查，费率仍按开放日首轮和后续补缺规则执行。 [周末排期与补跑](implementation/changes/IPCR-023-weekend-fund-collection.md)

| 任务 | 周六 | 周日 |
| --- | --- | --- |
| 标普500、纳指100基础资料 | 19:00 | 19:00 |
| A股红利基金基础资料 | 20:00 | 21:00 |
| 黄金基金基础资料 | 22:00 | 22:00 |
| 四类基金交易费率 | 18:00、19:00、20:00、21:00、22:00 | 18:00、19:00、21:00、22:00 |
| 标普500、纳指100和黄金的收益报告 | 按披露到期日 | 20:00 |
| A股红利收益报告 | 按披露到期日 | 18:00、19:00、21:00、22:00 |

基础资料每轮 15 分钟。费率按月核验，周末各轮继续认领未完成项，每轮处理最多 50 分钟，共用产品概要只在前 15 分钟接受认领。报告集中期为 1、4、7、10 月的 20 日至月末，以及年度报告的 3 月 25 日至 4 月 5 日。集中期内未完成的报告每日检查。正式的下一次报告检查在 **11 月 29 日周日**，红利从 18:00 开始，其余从 20:00 开始。已在正式排期回读周六三组资料和周日收益报告。原件下载、入库和展示回执待自然轮次。 [周资料排期](../backend/pam/jobs/weekly_fund_policy.py) · [报告排期](../backend/pam/jobs/report_collection_schedule.py)

### 原试运行排期复盘

| 优先核对 | 现场证据 | 排序时的取舍 |
| --- | --- | --- |
| **21:00 周资料与红利净值** | 11 月 23 日，红利资料 21:09:34 开始，21:15 超时。同轮红利净值错过截止。11 月 24 日普通 21:00 轮的基金作业均在 21:04:26 前收尾。 | 红利资料安排在周六 20:00 和周日 21:00，同截止时间优先净值和公告。 |
| **18:00 首轮** | 11 月 24 日有 8 个后台作业进入该槽，曲线 18:01:12 完成，公告 18:05:57 完成，红利费率 18:07:10 完成。 | 工作日卸下常规费率检查，周末多轮给未完成份额续跑。月底和月初仍需按回执核对实际覆盖。 |
| **20:00 披露日与周日** | 11 月 22 日，标普及纳指共用的报告作业、黄金报告、红利收益对比三项均记有来源失败。红利在 22:00 轮取得成功回执。 | 周日 20:00 优先保留标普、纳指及黄金报告，红利报告错峰并优先于同截止时间的费率。 |
| **19:00 发布窗口** | 11 月 23 日调度在 19:34:43 启动，19:34:53 把标普、纳指基础资料及同轮部分任务记为错过窗口。 | 本次在日内采集间隙切换，重启时接续尚可认领的周末窗口。 |

原试运行 PostgreSQL 采集最多两个工作进程，PDF 提取全局并发一个。排序先考虑窗口截止时间。母基金详情页在**同一整点**复用下载。若拆开净值和资料，需一并比较排队改善和新增请求。 [采集并发和优先级](../backend/pam/jobs/collection_resources.py) · [母基金与费率 PDF 复用](implementation/FUND-COLLECTION-WEEKLY-20261119.md)
