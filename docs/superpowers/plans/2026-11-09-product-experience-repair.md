# Product Experience Repair Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复已授权走查中阻碍录入、保存、恢复和理解的问题并串行发布。

**Architecture:** 沿用 Vue 资源读取和正式不可变命令。自动保存与草稿、提交回执、无估值状态在前端分别处理；不修改后端 API、金融计算或捕获边界。

**Tech Stack:** Vue 3 / TypeScript / Element Plus / Django / Vitest / Playwright。

**Spec:** `docs/superpowers/specs/2026-11-09-product-experience-repair.md`

## Global Constraints

- 历史报告页面、功能、接口不改，不关机、不全量重测。
- 不在公网账号写入测试事实，不自动删除或合并个人事实，不改旧捕获。
- 未决提交保留原请求与幂等键，服务端确认之前不能显示已保存。
- 无估值不补造金融数字；后台 GET 不采集或重算。

## Review Focus

- 收入保存与同期负债更新：冲突不覆盖负债，保留草稿。
- 请求已发送但响应断开：重试同一请求，不生成第二条事实。
- 无 CurrentAssessment：可以录入，指标保持未知。
- 390/768 宽度与键盘：全页不溢出，弹窗焦点不能穿透。
- 旧账户明细与账本总额不同：明确口径，不伪造一致。

### Task 1: 收入参数自动保存
**Files:** `frontend/src/features/finance/FinancialState.vue`、对应 finance tests；必要拆分新组件。保持负债显式确认。
**Interface:** 当前参数组状态向父级发出状态事件，或在组内独立明确显示；不让全局策略保存状态冒充此组保存。
- [x] 写失败测试：收入修改离页恢复、有效输入自动保存、响应未知原请求重试、并发负债冲突不丢草稿。
- [x] 运行定向测试确认失败，最小实现，再运行同组测试；补充真实隔离后端浏览器验证。

### Task 2: 校对可访问性与错误恢复
**Files:** `frontend/src/features/cash/CashCalibration.vue`、cash calibration tests。
- [x] 写失败测试：初始焦点、Tab/Shift+Tab、Escape 与返回焦点；负数/三位小数/日期/工资状态错误关联。
- [x] 实现焦点与错误反馈，保留现有未知提交保护，定向测试及真实浏览器复验。

### Task 3: 首次录入与结果可见性、表单用词
**Files:** 四资产 View、read resource/ManualControls、manual drawer/preview/fields、对应 tests。
**Interface:** 保存回执包含 module/period/id/published_generation；在新估值包含该修订之前可见，不能假展示新指标。
- [x] 写失败测试：无估值可以打开添加；已正式保存但估值未更新显示回执；新估值后无重复。
- [x] 实现无估值仍可录入及待估值回执，统一类别与频率，过滤无关预览字段，定向测试；不把异常读取冒充新账户空状态。

### Task 4: 公网入口、响应式和监控反馈
**Files:** router、styles、strategy fields、settings problem-first/MonitorProblem、BondPortfolioTrial、对应 tests。管理人资料复核现有显式未知规则，不改 backend API。
- [x] 写失败测试：/login SPA 路由、已知 job 来源归类及处理指引；管理人未知的来源边界静态核对。
- [x] 修复并定向测试；用真实浏览器复验总览/参数 390/768 文档宽度及登录刷新。
- [x] 对现金双口径只做真实标签与差异提示，测试汇总不被旧明细替代。

### Task 5: 集成、索引、发布与复验
- [x] 独立审查 diff，287项定向 frontend 回归、5项浏览器、lint/typecheck/build；确认History/后端源码无差异。
- [x] 维护相关模块摘要/revision、金融规则与脱敏证据，generate/check/check --base 0ef05b2568a4e8c68683c062ca05534e29f12360。
- [x] 只读重查协调/线上角色，精确独审后普通推送main并仅发布01bd44c静态UI；保留混合scheduler版本及所有失败尝试，窗口已释放。
- [x] 20条公网严格TLS/静态哈希/匿名API、服务/STOP及已登录主要路径只读复验通过；匿名登录表单交互仅本地隔离已验，真实个人金融写入与来源/备份问题另待验，见实施证据。
