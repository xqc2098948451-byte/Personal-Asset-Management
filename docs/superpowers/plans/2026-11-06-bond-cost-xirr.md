# Bond Cost XIRR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 行情买入指标支持表头排序，持仓保留市场估值风险口径并展示有真实批次日期的成本 XIRR。

**Architecture:** 在既有不可变持仓修订中增加可空批次字段，正式确认保存后由估值发布计算成本指标；API 只读捕获结果。行情与成本收益率分离，旧数据不伪造日期。

**Tech Stack:** Django 5.2 / Python 3.13 / Decimal / SQLite；Vue 3 / TypeScript / Vitest / Playwright。

**Spec:** `docs/superpowers/specs/2026-11-06-bond-cost-xirr-design.md`

## Global Constraints

- `purchase_lots`: 最多128条，结算日期可空；面额与成本均为现有 CNY scale2 精确值结构。
- API GET 不现场计算；金额不转 float；历史 null 字段不改变原捕获与回放。
- 行情买入口径；持仓市场估值、风险仍按卖出侧；用户确认整体现金流 ACT/365 XIRR。
- 仅在串行发布窗口释放后同步更新所有受影响运行角色，保持 STOP 和试运行期限约束；Windows 不关机。

## Review Focus

1. 多次加仓不能将全部历史成本错误放到最新日期；补录缺失日期必须保留真实批次。
2. 新批次字段不能改变旧捕获哈希、旧备份恢复或确认幂等边界。
3. 当前报价改变不能改变成本回报；市场风险指标不能被成本回报替代。
4. XIRR 非收敛、异常日期、多个可能解等数值边界不能伪造0或任意高收益。
5. web/scheduler 不同运行覆盖必须同步，不重放旧角色或只切前端。

### Task 1: 行情表头排序与买入风险口径

Files: `frontend/src/views/BondsView.vue`, `frontend/src/features/bonds/quotes.ts` 及相关单测和 Playwright。

- [x] 先将既有测试改为表头排序、删除卖出两列、买入风险指标与独立持仓指标测试并观察失败。
- [x] 实现最小改动。当前相关38项通过，lint/typecheck/build通过。
- [x] 修正表头可访问名称的空格后两项Playwright通过，补充390px横向滚动截图通过，只读审查无P1/P2。
- [x] 独立提交，不发布半成品。

### Task 2: 后端买入批次与成本 XIRR

Files: `backend/pam/accounts/models.py`, `accounts/bonds.py`, 新增迁移 `0015_bond_purchase_lots.py`；`calculation/inputs.py`, `calculation/assessment.py`, 新增 `calculation/bonds/cost_xirr.py`；`api/holdings.py`, `backup/schema_compat.py` 及对应测试。

Interfaces: 可选修订字段与 wire `purchase_lots` 形状见 Global Constraints；新捕获指标 `bond.<revision_id>.cost_xirr`，unit `DECIMAL_RATE`，API 持仓 `cost_xirr: MetricDTO`。原 `ytm` 保持市场口径。后续前端按此接口接入。

- [x] 用失败测试证明批次校验、确认/沿用保留、未知旧数据、历史回放和迁移兼容。
- [x] 增加可空字段与精确规范化、模型/服务校验、序列化和可信迁移后缀支持。
- [x] 测试 ACT/365 单笔、多批次与不等间隔、0/负回报、缺失日期、同日合并及失败边界；实现有界 Decimal XIRR 并验证残差。
- [x] 在已捕获合同条款与批次上发布独立成本指标；API 输出，价格改变应保持成本结果不变，市场指标回归不变。
- [x] 运行相关账户/API/计算/迁移/备份恢复测试；审查后提交。

### Task 3: 前端结算日、批次补录及持仓成本列

Files: `frontend/src/features/manual/{types,decode,state,entry}.ts`, `ManualFactFields.vue` 或小型批次组件；`frontend/src/features/read/{assets,HoldingsTable}.vue/ts` 与 `BondsView.vue`、测试。

Consumes: Task2 `purchase_lots`、`cost_xirr`。Produces: 添加/加仓必须输入真实结算日；保留旧批次，加仓仅追加本次批次。修改支持补录多笔旧批次，日期未知部分保持 null，合计不符阻止预览。正式预览和确认传递完整批次。

- [x] 失败测试覆盖添加、加仓、补录与上下文重读、旧数据未知不使用确认日、预览错误。
- [x] 接入批次UI、严格日期与金额合计校验；不新增依赖或另造保存流程。
- [x] 持仓列命名“成本年化回报 XIRR”，缺失指标显示未知；组合 YTM 标明当前市场口径。
- [x] 相关 Vitest、真实组件和 Playwright、lint、typecheck、build；记录已复现的既有失败，不隐瞒。

### Task 4: 联合验证与受控发布

- [x] 整体审查；本地真实正式预览/确认、估值发布和持仓回读链路通过，成本指标不受报价改变影响；线上仅只读验证，不提交用户个人事实。
- [x] 核对 origin/main、协调窗口、角色源版本/封签、STOP与服务；准备精确差异的全部受影响角色覆盖和迁移、回退材料。
- [x] 已合并推送，accounts.0015 和全部七个角色、前端切换完成；8 个 API、公网资源摘要、自然估值作业 generation71 SUCCEEDED、服务状态验证通过。
- [x] 原有备份 FAILED / 监控 UNKNOWN、全量测试既有失败和旧持仓待补日期边界保留，不删除历史，不关闭 Windows。

发布回执及完整验证边界见 [2026-11-06-bond-cost-xirr-release.md](2026-11-06-bond-cost-xirr-release.md)。
