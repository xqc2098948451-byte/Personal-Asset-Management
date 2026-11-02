# 策略设置批量保存 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现已确认的策略页布局，并让多项设置通过一次显式操作保存和应用。

**Architecture:** 前端模型保留当前版本与编辑草稿，计算变更项数；页面不在字段失焦时发布，统一按钮调用现有预览和幂等提交。保留不可变版本与失败恢复语义。

**Tech Stack:** Vue 3、TypeScript、Vitest、Playwright。

**Spec:** `docs/superpowers/specs/2026-11-02-strategy-batch-save-design.md`

## Global Constraints

- 启用设置仍为两列复选框。
- 数据新鲜度不在本页编辑；后台判断不变。
- 不修改策略 API 或数据库结构。
- 发布须避开其他任务持有的维护窗口。

## Review Focus

- 多项联动字段先编辑后保存，仅产生一个新版本。
- 草稿未保存期间，定时读取不能覆盖输入。
- 校验失败、409、网络状态未知仍保留草稿，不重复提交。
- 放弃操作恢复当前版本，不生成新版本。
- 折叠分区和窄屏下所有可编辑项仍可访问。

---

### Task 1: 草稿与显式发布

**Files:** `frontend/src/features/strategy/model.ts`、`frontend/src/features/strategy/strategy.spec.ts`

- [x] 先修改测试，验证两项编辑及开关修改不产生写请求；统一保存后只提交一次，放弃恢复当前值。
- [x] 运行定向测试并确认按预期失败。
- [x] 增加变更计数、放弃草稿、统一应用方法，运行定向测试至通过。

### Task 2: 页面交互与视觉排版

**Files:** `frontend/src/views/StrategyView.vue`、`frontend/src/features/strategy/FieldControl.vue`、`frontend/src/features/strategy/strategy.spec.ts`、`frontend/tests/strategy.spec.ts`

- [x] 先更新页面行为测试：连续编辑、统一保存、失败草稿保留；确认失败。
- [x] 移除字段失焦和开关切换的自动发布，增加草稿操作栏和未保存提示。
- [x] 按已确认效果图重排全宽配置表、债券分组和小卡片；保留两列开关。
- [x] 运行定向测试、类型检查、lint、构建，并在浏览器截图核对。

### Task 3: 集成与发布

- [x] 检查差异及现有回归测试；区分基线失败。
- [ ] 提交独立分支，待维护窗口释放后安全合并并发布。
- [ ] 核查线上实际版本及策略页行为。
