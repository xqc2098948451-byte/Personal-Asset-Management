# Unified Fund Pool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 发布用户确认的三方向统一基金池，并停止官方直销资格刷新。

**Architecture:** 保留只读接口及真实来源链，提取基金池，两个境外方向共用组件，红利同时显示两个现有基准偏差；保留旧不可变资格历史，停止资格刷新，产品元数据和费率继续。

**Tech Stack:** Vue 3 / TypeScript / Vitest / Playwright；Django / pytest；现有 manifest-bound Linux runtime overlay。

**Spec:** docs/superpowers/specs/2026-11-07-unified-fund-pool.md

## Global Constraints

- 只提供最近完整季度／年度；缺失不回退旧期或填零。
- 原试运行期限、个人事实、资源及备份缺口不变；Windows 保持开机。
- 发布前只读核对并独占发布窗口；角色 overlay 不可部分切换，保留原失败证据。
- 用户已批准实施及服务器发布；使用现有隔离工作区，主工作副本的他人修改不动。

## Review Focus

- 分类、季度／年度快速切换或请求乱序，不得混入其他分类或旧期间数据。
- 两种红利偏差必须来自同一期间；一侧缺失仅该列未知，不能串基准。
- 无费率／偏差、零费率、负数、相等数值；缺失值始终最后，分页前排序。
- 停止资格刷新不影响名称、管理人、综合费率、申购约束和已存在历史引用。
- 最新管理人缺失仍显示未知；从不可变官方资料读取，不按名称猜管理人。

### Task 1: 后端期间、管理人和资格刷新边界

**Files:** backend/pam/api/fund_returns.py, backend/pam/market/dividend_research.py, profile parser/store as required, backend/pam/jobs/market_refresh.py; related backend/tests.

**Interfaces:** `kind=quarter|year` resolves through `target_periods(now)`; `manager_name: str|null` is additive to dividend research records. Exact current collector graph is audited before changing any qualification-related dispatch.

- [x] 写最新期选择、管理人未知及停止资格刷新但保留元数据的行为测试，运行确认 RED。
- [x] 以现有 API／来源字段最小实现；保留显式历史 API 向后兼容但界面不再使用。
- [x] 定向 API、collector、备份／角色相关测试 GREEN，记录及提交。

### Task 2: 统一基金池及行为回归

**Files:** frontend/src/views/EquityView.vue; new frontend/src/features/equity/FundPool.vue and UsFundPool.vue; DividendResearch.vue; dividend-research.ts; related specs and frontend/tests.

**Interfaces:** parent selects direction; US body consumes bucket and valuation context; dividend consumes the same latest-period kind and both existing benchmark modes. Shared toolbar style, numeric sort and pagination retain current safety contracts.

- [x] 写五列表头、一个筛选栏、最新期选择、双红利偏差及快速切换／缺失排序测试，运行确认 RED。
- [x] 提取共用境外基金池，红利列表嵌入同一基金池；删除重复栏目和资格展示。
- [x] 更新旧布局断言，运行受影响测试和全量前端测试、lint、typecheck、build，并做浏览器布局／交互核对。
- [x] 记录实际结果及既有失败，提交。

### Task 3: 审查、合并和部署

**Files:** task-owned D:/Asset Manage/pam-unified-fund-pool-20261107 artifacts; append implementation result in docs/implementation.

- [x] 新只读主机快照，核对源码、manifest、各角色、STOP、服务、任务和发布窗口。
- [x] 整体差异独立审查，修复有实际影响的问题并验证。
- [x] 基于最新 main 普通合并并推送；生成匹配当前角色的前向 overlay、静态包和精确切换方案，独立审查后执行。
- [x] 公网 /equity、静态资源哈希、Owner 进程内只读视图双基准／两期间、资格停止、元数据／费率排期、服务和 STOP 回读；未重验实际 HTTPS 认证浏览器链路。
- [x] 追加真实发布结果；不关机，不重试既有备份。完成记录推送后释放窗口。

结果与限制见 `docs/implementation/UNIFIED-FUND-POOL-20261107.md`；源码 `3e93f7e`，r2 一次执行成功，3 core / 5 timer / lease86 / STOP false。
