# Overview Presentation Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement inline. Reuse the existing isolated workspace.

**Goal:** 按Owner已确认的方案，仅在总览隐藏四类详情入口及“字段状态未提供”标签。

**Architecture:** MetricValue和FindingsTable增加可选compact展示开关，DataStatusBadge增加仅隐藏null状态标签的开关；默认行为保持。总览明确传入这些选项，去掉RunContext及目标假设详情，启用目标时保留一句假设说明。

**Tech Stack:** 现有Vue3/TypeScript、Vitest、Playwright；无新依赖。

**Spec:** 本对话：完全隐藏“估值与策略口径、数据依据、目标假设与口径、技术依据”，同时隐藏总览“数据·字段状态未提供”；保留数值/—、实际日期、风险及明确异常原因。Owner已明确“现在进行修改”。

## Constraints and review focus

- 仅总览采用简化显示；其他页面的证据入口及兜底状态保留。
- null状态标签隐藏后，原日期仍可见；实际STALE/MISSING/CONFLICT及缺失数值中文原因保留。
- DTO、估值/风险计算、GET与自动刷新、草稿、后端、采集/备份、预算和原月窗不变。
- 不隐藏月度图表/数据表等未指定内容，不用CSS掩盖已渲染的四类技术详情。
- 无全量重测；静态发布沿用既有受审流程，精确清单前移并审查后单次执行。

## Task 1 — Present the approved overview

- [ ] 新增总览集成回归并确认初始失败；覆盖四类入口/空状态隐藏、日期/未知数值/实际异常保留及其他页默认详情。
- [ ] 在frontend/src/components/MetricValue.vue、DataStatusBadge.vue及features/read/FindingsTable.vue增加可选展示参数；OverviewView.vue明确使用，移除两块详情。
- [ ] 运行上述定向测试及现有读取/显示/自动刷新相关验证，类型检查、构建和总览浏览器检查；审查并提交。

## Task 2 — Publish and record

- [ ] 基于当前abf8c16及实际UI root/Caddy/pins准备限定新静态包；独审、映射入库后单次stage/deploy，只改Caddy静态根并重启Caddy。
- [ ] 公网TLS/文件SHA、web与scheduler PID、原unit/profile/month及资源检查；实际审查、项目状态入库、结束Root标志。未完成项如实保留，不自动关闭WU042/Gate。
