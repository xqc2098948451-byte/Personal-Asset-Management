# Financial Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 完成资金成本闭环、偿债/净资产目标和债券临时试算。
**Architecture:** 既有签名持仓确认增加可选结算；个人状态不可变revision纳入同批捕获；纯金融计算持久化，Vue读取/临时计算与实际写入明确分开。
**Tech Stack:** Django5.2/Python3.13/SQLite、Vue3/TypeScript；复用现有依赖。
**Spec:** docs/superpowers/specs/2026-11-08-financial-closure-implementation-design.md；继承同日liability-cashflow-coverage和bond-portfolio-trial设计。

## Global Constraints

- 无新增来源/常驻作业/交易接口/费用；不全量重测、不关机；不写真实个人数据。
- Owner/CSRF、不可变版本、短事务CAS、旧capture/备份兼容、金额Decimal/定点、全覆盖。
- 当前报价双侧含费；手工总价优先；试算不改变真实账户。
- 金融缺口不因组件定向PASS自动记为部署/现场验证PASS。

## Review Focus

- 持仓写成功但现金写失败必须整体回滚；重试不能双扣。
- 卖出移出成本、本金回收与现金收入分类不能混用；模拟定投不重复扣。
- 未录入负债不等于零；负净资产保留，历史capture不被新口径重解释。
- 同日还款早于未知到账、逾期保留、跨月预算和剩余定投不重复。
- 骑乘同资金/到期一次兑付/曲线适用性，不重扣报价含费或把缺资料当0。

### Task 1: 交易金额与原子持仓现金结算

**Files:** create `backend/pam/accounts/investment_settlement.py`, `backend/pam/accounts/financial_models.py`; modify `accounts/funds.py`, `confirmation.py`, `cashflow.py`, `cashflow_models.py`, `models.py`; create accounts0016 migration；create calculation/unit and database/API targeted tests。
**Interfaces:** `normalize_settlement(value)->dict`; `settlement_effect(old,new,kind,amount)->dict`纯函数；`validate_settlement(candidate,summary,actor)->dict`；`write_settlement(confirmation,new_revision,effect)->None`须在现有根短事务；cash snapshot携带不可变结算元数据。

- [x] 先写比例移出成本、总价优先、超卖/未设现金/重复模拟、同generation原子回滚与重放的RED测试。
- [x] 实现候选字段签名绑定、预览摘要和单事务结算，创建不可变关联证据。
- [x] 更新PERSONAL契约/历史migration兼容和局部恢复验证，不执行crypto或真实恢复。
- [x] 前端现有持仓增加“交易结算”入口，显示数量/总价/现金/成本/收益预览；普通修改不自动扣款。
- [x] 运行新测试及相关confirmation/cashflow/backup/API/前端定向回归，更新索引并提交。

### Task 2: 负债与预算、净资产目标

**Files:** create `accounts/financial_state.py`, `calculation/liabilities.py`, `api/finance.py`, `frontend/src/features/finance/`；modify migrations/backup/capture/assessment/goals/urls、Cash/Overview页面和decoder。
**Interfaces:** `normalize_financial_state(value)->dict`; `snapshot_financial_state(owner_id,valuation_date,valuation_at)->dict`; `forecast_liabilities(state,cash_balance,fixed_expense,bond_cashflows,as_of)->dict`纯计算；`net_assets(context,gross,principal)->CalculatedMetric`。

- [x] 写unknown/明确无债/负净资产/本金≠含息总额、同日顺序/逾期/跨月/预算/资产开关RED测试。
- [x] 版本化保存负债/预算；capture新policy，净资产与目标完成度纳入同批持久化，旧capture保持。
- [x] Owner API与页面录入/结果对齐，缺设置明示，不输出假工资或回写真现金。
- [x] PERSONAL新表往返和旧档兼容、定向计算/API/页面检查；更新索引并提交。

### Task 3: 整体成本收益、债券三模式试算

**Files:** create `calculation/bonds/portfolio_trial.py`, `api/bond_trial.py`, `frontend/src/features/bonds/BondPortfolioTrial.vue`；modify assessment/bonds API/urls/decoder；add corresponding tests。
**Interfaces:** `portfolio_cost_return(lots,cashflows)->dict`；`trial_portfolio(captured,request)->dict`有界纯计算；Owner临时POST不写数据库。

- [x] 写独立现金流IRR向量、缺批次/混日期、三模式/同资金/含费/到期/曲线边界RED测试。
- [x] 实现真实捕获批次/缓存/曲线读取与计算，持久化当前组合成本指标；临时请求只读。
- [x] 前端接入三模式和前后对比；真实报价日期/局部未知保留。
- [x] 定向模型/API/前端交互与typecheck/build；更新索引与实施证据后提交。

### Task 4: 集成审查与发布准备

- [x] 一次全改动独立审查，重要问题以定向RED→GREEN修复；不重复全量。
- [x] 本地代码/迁移0016–0018/前端/备份合同及发布边界已记录；服务器精确封签和现场检查保持待办，不重放历史控制器。
- [x] 更新项目状态：实现/部署/真实来源与浏览器/备份证据分别记录，WU/Gate/S/E不自动变化。

## 后续现场交付（本轮未执行）

- [ ] 依据最新实际主机生成精确受审清单，验证web限额/侧车权限，串行发布迁移、provider及静态产物。
- [ ] 真实登录浏览器与新schema日常备份/独立副本分别验收，不凭本地PASS推进WU/Gate。

本地结果见 docs/evidence/financial-closure-20261108.json；不全量测试、不关机。
