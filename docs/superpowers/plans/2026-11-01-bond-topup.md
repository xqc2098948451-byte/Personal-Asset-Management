# 债券加仓 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在债券持仓修改中录入本次加仓交易，自动累计确认面额与成本，并展示可计算的估值指标。

**Architecture:** 前端使用临时交易输入生成既有 `REVISE` 候选事实，服务端确认协议不变。估值批次从已确认面额、成本和可信报价计算指标；并行现金流工作负责补足合同驱动指标。

**Tech Stack:** Vue 3 / TypeScript / Vitest；Django / Decimal / pytest。

**Spec:** `docs/superpowers/specs/2026-11-01-bond-topup.md`

## Global Constraints

- 每份面值 100 元；份额六位小数，人民币金额两位小数，禁止浮点数参与账户计算。
- 客户卖出全价用于当前市值；交易单价只作本次成交核对。
- 保留预览、人工确认、并发基线和未知值状态。

## Review Focus

- 非整份及极大金额的精确换算和溢出。
- 负数、零份额、零交易金额和不一致单价的行为。
- 旧草稿在新事实基线下显式重算，不静默覆盖。
- 有旧持仓但缺少行情时的成本与未知估值分离。
- 切换发布时并行债券分支的合并冲突。

---

### Task 1: 债券持仓操作

**Files:** `frontend/src/views/BondsView.vue`；`frontend/src/features/read/holding-actions.spec.ts`

- [ ] 为债券行仅保留修改的行为写失败测试。
- [ ] 运行测试确认失败。
- [ ] 使用现有 `hideArchive` 参数隐藏归档。
- [ ] 运行测试确认通过。

### Task 2: 精确加仓计算和确认草稿

**Files:** `frontend/src/features/manual/entry.ts`、`state.ts`、`ManualFactFields.vue`、`ManualConfirmationDrawer.vue`；相关 spec。

- [ ] 为原值加新增交易的面额、总成本、参考差额及溢出写失败测试。
- [ ] 为集中修改表单和预览候选事实写失败测试。
- [ ] 实现前端临时输入、精确运算和基线重算。
- [ ] 运行相关测试确认通过。

### Task 3: 债券估值指标

**Files:** `backend/pam/calculation/assessment.py`；对应 integration 测试。与并行债券工作协调同文件修改。

- [ ] 为持仓/组合面额成本、收益及收益率写失败测试。
- [ ] 在已确认事实和客户卖出报价上计算并持久化；缺报价维持未知。
- [ ] 运行集成测试确认通过，并与并行现金流指标实现整合。

### Task 4: 验证与发布交接

- [ ] 运行前端相关测试、类型检查、lint 和构建；运行后端相关测试。
- [ ] 复核差异与当前 `main`，串行合并。
- [ ] 获得部署窗口后按服务器实时前像切换并验证，记录不足的合同指标。
