# Asset Pages Presentation Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans inline in the existing isolated workspace.

**Goal / Spec:** Owner明确要求股票、债券、黄金和现金按已发布总览方式简化，隐藏技术详情与“字段状态未提供”，保留数值、实际数据日期和异常提示。

**Architecture:** 四页复用既有MetricValue/FindingsTable compact与DataStatusBadge hideUnavailable选项，去掉RunContext；持仓表向MetricCell传递可选compact，隐藏单元格技术依据及持仓兜底标签。现金和债券表格内硬编码的同类兜底移除；现金不保留空状态列。

**Tech Stack:** 既有Vue3/TypeScript/Vitest/Playwright，无新依赖。

## Constraints / review focus

- 仅四页及其显式compact子组件；风险/系统设置默认技术详情保留。
- 保留所有数值/真实零/缺失—、业务日期、STALE/MISSING/CONFLICT与中文原因，保存/预览/归档/筛选/分页/自动刷新逻辑不变。
- 基金池份额、申购状态/限额与证据日期、债券公开价格/双侧可用性、业务披露字段、现金流及月度历史均保留；业务详情不当作技术详情删去。
- 后端/DTO/DB/来源/作业/备份/预算/原月窗不变，正式40/44与WU042未决验收保持。无全量重测。

## Task 1 — Presentation and verification

- [x] 新增四页集成回归，先确认缺失功能失败；覆盖汇总与持仓技术入口/null标签、日期/数值/真实异常、未选页面默认行为。
- [x] 修改四views、HoldingsTable/MetricCell，更新总览浏览器隔离用例的未选页面目标为风险页。
- [x] 相关定向单元、类型、构建、四页桌面/手机浏览器与已有筛选/自动刷新/人工确认用例验证；独审并提交。

## Task 2 — Static release

- [x] 沿用受审静态部署流程：精确新包/当前Caddy及13unit/PID/lease/month/budget绑定，映射入库后Root单次stage→核对→deploy。
- [x] 实际公网TLS/SHA、工作组排空、服务与身份保持核对；原观察任务仅更新UI指针，实际记录和项目状态独审后入库，收尾Root标志。
