# Official calendars Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** 官方日历自动抓取、校验、入库和生效，支持跨年/临时休市，红利按日历采集并实际部署。
**Architecture:** 官方年度与临时通知归一化为不可变版本；进程读取最新版本，scheduler只重算未开始的未来排期。复用原文、隔离通道、fence和备份框架。
**Tech Stack:** Django/SQLite/Python/Vue3/TypeScript。
**Spec:** docs/superpowers/specs/2026-11-07-calendar-auto-design.md

## Global Constraints

不重跑全量；不修改个人事实/持仓公式、原S/E、guard180或费用；不新增crypto/恢复资格/清理/关机。官方未发布或解析失败保持UNKNOWN/最后合格版本，不能猜下一年。

## Review Focus

- 临时通知不具备全年完整性，不能独立建立年度覆盖。
- 新calendar版本激活后scheduler旧内存due必须刷新，重开市不能永远遗漏。
- 周日报告检查与交易日过滤组合须顺延，不能被全部过滤。
- 只读API/探针不能产生日历抓取或数据库写入。
- 新日历表与所有引用原文纳入备份，不能破坏旧schema前缀。

### Task1 官方原文及归一化
**Files:** market/calendar_sources.py, calendar_parsers.py；tests/market/test_calendar_parsers.py。
**Interface:** source_specs()/discover_documents()/parse_annual()/parse_notice()返回明确市场、年度覆盖及精确变更日期/时间，来源仅允许固定官方端点。
- [ ] 真实有界官方原文留存，RED覆盖跨年、临时公告、半日、截断/歧义。
- [ ] 实现固定请求/解析器，定向GREEN；逐来源实际返回与未证实部分分开记录。

### Task2 不可变存储及版本读取
**Files:** market/calendar_models.py, calendar_store.py, migrations/0035*；models.py注册；tests/market/test_calendar_store.py。
**Interface:** spec约定archive_document/publish_revision/latest_revision/read_status，payload归一化/引用/完整性严格校验。
- [ ] RED覆盖去重、原文引用、冲突/失败不激活、旧版本与截止fence。
- [ ] 实现三表及触发器、原子发布、当前/下一年选择及30秒缓存，定向GREEN。

### Task3 受限自动通道、市场读取和红利调度
**Files:** market/calendar_collection.py, calendar_scope.py, calendar_runtime.py, trading_calendars.py；jobs/calendars.py, collection_schedule.py, collection_worker.py, collection_scope.py, collection_entry.py, trial_runtime.py；intraday_reference_contracts.py。
**Interface:** calendar-refresh每小时:15/15分钟/32请求/2MiB/host5秒；读store版本；epoch驱动未来排期更新。
- [ ] RED覆盖重复槽、失败留痕/原文复用、临时关闭/重开后自然scheduler tick和跨年。
- [ ] 实现独立scope/handler/健康、红利18–22交易日及报告顺延、提前收市，定向GREEN。

### Task4 备份与前后端状态
**Files:** backup/calendar_data.py, schema_compat.py, split_market.py, split_all_sources_contract.py；api/calendars.py, collection_lane_health.py；frontend日历数据解码与状态展示。
- [ ] RED覆盖真实原文重放、篡改/缺引用拒绝、旧库前缀、前端版本/覆盖/失败原因。
- [ ] 补投影/恢复导入和API/UI，相关有限回归、typecheck/build。

### Task5 实际发布与进度
- [ ] 独立集中代码审查并修复重要问题，147/19旧证据仅复用未变部分，不全量重复。
- [ ] 新候选、真实Linux只读RAM图、备份语义/角色预检、精确一次部署及有界初采独审。
- [ ] 实际抓取/入库/激活/未来排期/HTTPS和Owner只读回查，保留失败；更新仓库及真实协调游标，发布后清空本次controller占用。
