# Dividend live alignment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 自动采集并入库红利资料，以两种可切换的国内全收益基准对齐前后端。
**Architecture:** 保留现有 NAV 和持仓计算，新增一个原文绑定的不可变资料修订表，复用 EID 传输和证据归档。统一比较投影由已入库报告和全收益端点计算，缺失明确保留。
**Tech Stack:** Django/SQLite/Decimal、Vue 3/TypeScript/Vitest。
**Spec:** docs/superpowers/specs/2026-11-07-dividend-live-alignment.md

## Global Constraints

- 不采集红利申购状态/限额；不使用美国基金或价格指数替代红利全收益。
- 无数据库资料时不得回退过期研究快照。保留固定身份范围、原始证据和历史。
- 不重新全量测试，不变持仓公式、main 界面、guard 180 秒、试运行截止或费用。

## Review Focus

- 已下载但无法解析不能报成功；失败也须保留原文/结果。
- 名称变化不能永久封死已确认代码，新增未准入代码不能偷偷扩大范围。
- 同期非交易日端点不得跨越 14 日或使用期后数据；同一天冲突不能任意选一个。
- 缺失统一基准不能用报告混合基准或价格指数凑数。
- 备份恢复须有新表、原文闭包和重放验证，旧数据库前缀仍可恢复。

### Task 1: 持久化、动态身份与健康闭环
**Files:** market/dividend_catalog.py, dividend_data_models.py, dividend_data_store.py, dividend_live_nav.py, dividend_live_collection.py, dividend_research.py, migrations/0034*, api/collection_lane_health.py；对应 unit/integration 测试。
**Interfaces:** publish_revision(kind,key,payload,evidence,observed_at,write_guard)；latest_revision(kind,key,at)；kind=PROFILE/FEE/BENCHMARK。
- [x] RED：API 无 DB 不含静态费率/NAV；代码不变名称变化可解析；新 lane 健康读取成功；失败原文存在。
- [x] 实现仅身份配置、不可变修订/去重/来源校验、详情动态资料与 NAV 共用响应。
- [x] 定向 pytest 并提交。

### Task 2: 官方费率与报告排期
**Files:** market/dividend_fee_collection.py, dividend_fee_parser.py, jobs/dividend_fees.py, dividend_fee_scope.py, dividend_return_collection.py, dividend_return_scope.py, jobs 注册/调度；对应 parser/collector 测试。
**Interfaces:** parse_fee(code,text,catalog_row,body_sha256) -> fee payload；run_collection 固定范围/15 分钟受限窗口，复用 Task1 publish_revision。
- [x] RED：真实概要标识/综合费率/歧义；重复槽不再请求；原文失败留痕；同轮目标季度和年度。
- [x] 实现固定 EID 概要目录及 PDF 自动解析、耐久公平推进、五轮检查和同 host 退避。
- [x] 定向 pytest 并提交。

### Task 3: 官方指数与双口径
**Files:** market/dividend_benchmarks.py, dividend_benchmark_collection.py, dividend_return_store.py, api/dividend_returns.py；对应测试。
**Interfaces:** build_comparisons(period,mode,at) -> spec API；INDEX mapping 只含经官方验证的 CNY TR；共同基准 H00922。
- [x] RED：相同国内收益在两种模式分别计算，未知映射 PENDING，周末端点/错币种/价格序列/期后数据拒绝。
- [x] 实现官方历史 JSON 解析、归档入库，Decimal 期间收益与双口径投影。
- [x] 官方有界实测证据与测试分开保存，定向 pytest 并提交。

### Task 4: 分类、切换、排序与自动刷新
**Files:** frontend/src/features/equity/DividendResearch.vue, dividend-research.ts, dividend-returns.ts；对应 spec。
**Interfaces:** 消费 spec v2 API；不修改 EquityView 现行基金池。
- [x] RED：模式切换、分类/指数筛选、排序未知最后、每页10、自动刷新及无快照回退。
- [x] 实现 API decoder、双口径标签/来源/缺口、动态费率与净值展示。
- [x] vitest 目标文件、typecheck/build 并提交。

### Task 5: 备份闭包、集成和项目状态
**Files:** backup/dividend_data.py, schema_compat.py, split_all_sources_contract.py, split_market.py；docs/DEVELOPMENT_STATUS.md 与进度记录。
**Interfaces:** 原文再解析 PROFILE/FEE/BENCHMARK；0034 为可选前缀，依赖0033。
- [x] RED：真实已归档原文可重放，篡改修订/断开证据拒绝，旧前缀兼容。
- [x] 实现/验证备份新表与导入顺序，定向回归。
- [x] 独立整体审查、修复重要问题；只按实际证据更新状态。精确部署清单另行受审，不重放旧命令。
