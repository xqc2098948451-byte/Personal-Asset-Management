# 持久化展示快照 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让展示接口读取按公共/账号/运行划分的后台持久快照，跨登录复用并通过 GET 无感更新。

**Architecture:** Django/SQLite 持久读模型，后台生成、失效代次与短事务发布；现有鉴权后的 GET 选择快照或原只读降级路径。前端保留原 DTO 合同并理解快照状态及条件读取。

**Tech Stack:** Python / Django / SQLite / Vue / TypeScript / Vitest / Playwright。

**Spec:** docs/superpowers/specs/2026-11-10-display-snapshots-design.md

## Global Constraints

- 基线 dd3a6b25e6cfa86d1f030df3ddad26a686366e80；已处于隔离 worktree。
- 不重跑全量，不关 Windows/Linux，不改历史报告、金融公式或真实账户事实。
- 发布/主机运行启用与本地实现分开记录；无服务器切换授权不宣称上线。
- GET 不写；原权限和金融命令实时版本校验不变；仅闭合错误类别，不落原始错误文本。

## Review Focus

1. 同一浏览器切换账号，缓存响应或304不得串用。
2. 原写事务回滚，不得发布对应快照或无效失效代次。
3. 生成期间出现新版本，旧任务不得覆盖新快照。
4. 失败/停机/窗口结束没有成功采集事件时，旧正常不得冒充当前正常。
5. 基金池/行情的估值引用注释不得被误当公共内容共享。

### Task 1：持久读模型与生成器

**Files:** 新增 backend/pam/api/display_snapshots.py、display_snapshot_registry.py、display_snapshot_worker.py；修改 backend/pam/core/models.py、apps.py；新增 core migration 与管理命令；测试 backend/tests/api/test_display_snapshots.py。

**Interfaces:** typed resource registry；read_snapshot(resource, owner_id, query)；refresh_snapshots()。命令只触发受支持资源的既有只读 builder，不请求公网。

- [x] 先写并运行隔离、过期、回滚、竞争及生成失败的失败测试。
- [x] 实现模型、失效、查询标识、受界限生成、原子发布和补偿循环。
- [x] 验证定向测试及 migration check；记录任何范围裁决。

### Task 2：接入展示 API

**Files:** backend/pam/api/common.py、system.py、system_health.py、equity.py、bonds.py、display_snapshot_registry.py。

**Interfaces:** 对现有只读接口附加 display_snapshot 元数据及内容 ETag；原响应业务字段/schema 不变。公共混合接口只缓存无账号底稿，按请求重建引用绑定。

- [x] 先写权限、GET 零写、查询隔离、混合内容、跨登录命中、304 测试并验证失败。
- [x] 接入原鉴权之后的快照路径；保留未启用/缺失的原只读降级。
- [x] 复跑相关资产合同、监控、权限和一致性定向测试。

### Task 3：前端后台更新与旧监控状态

**Files:** frontend/src/api/client.ts、features/read/resource.ts、views/SettingsView.vue 及相应 specs/e2e。

- [x] 先写304同会话复用、写后失效、旧监控不报正常的失败测试。
- [x] 加入有上限的条件读取及元数据；保留旧视图和输入状态。
- [x] 验证定向单元、隔离浏览器、lint/typecheck/build。

### Task 4：审查和索引

- [x] 由新上下文审查整个变更，修复已证实问题后复验。
- [x] 更新实现/待发布记录、根索引相关 revision/summary 与证据 refs。
- [x] generate、check、check --base dd3a6b25e6cfa86d1f030df3ddad26a686366e80。
- [x] 提交本地结果，明确部署状态和剩余现场验证。
