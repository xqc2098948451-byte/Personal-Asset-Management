# 定投渠道与申购费实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans task-by-task. Steps use checkbox syntax.

**Goal:** 将用户录入的渠道、官方收费标准和折扣用于定投份额预测及月度核验。

**Architecture:** DCAPlanRevision 增加可空 purchase_terms JSON；不修改旧记录。纯函数处理收费，正式确认保留口径，历史申请按各自计划版本计算。

**Tech Stack:** Django / SQLite / Decimal；Vue 3 / TypeScript / BigInt；pytest / Vitest / Playwright。

**Spec:** docs/superpowers/specs/2026-11-06-dca-channel-fee-design.md

## Global Constraints

- 官方直销默认零费；旧记录未知不自动改为零费。
- 其他渠道标准只从证监会 EID 最新、对应代码/份额/币种的资料概要取得；销售平台旧参考不用于计算。
- 不重复扣除净值内运作费用，不操作服务器。

## Review Focus

- 1 折不能误算成 1% 或 100%；申购金额包含申购费。
- 固定费不得超过计划金额，未填/负数/超精度须拒绝。
- 费用修订不得回写此前申请或核验。
- 可空新增列不能破坏旧不可变记录、备份前缀或历史清单。
- 股票/黄金、已持仓/未持仓定投和预览合同保持一致。

### Task 0: EID 官方文件与标准费率

- [x] 从 EID 完整有界列表选择最新、精确份额的资料概要；保留原件和日期/哈希/页码。
- [x] 验证人民币 A/C 类及普通/特定客户，不把错误类别或净值内费用用于申购费。
- [x] 为当前58个人民币基金份额抓取可复核资料；不明确字段保留未知，不以普通或其他类别资料推断。
- [x] 独立每日采集作业、不可变原件及记录、正式只读API和系统监控接入；新EID启用时停止旧销售平台新采集（代码完成，生产未启用）。
- [x] 普通前端费用参考仅展示综合年费，详细数据保留后台；同步备份准入及恢复语义验证。

### Task 1: 后端收费合同、持久化与确认

Files: accounts/dca_purchase.py、models.py、funds.py、confirmation.py、migrations/0014_dca_purchase_terms.py；tests/unit/test_dca_purchase.py、tests/database/test_dca_purchase.py。

- [x] 写并运行失败测试：1000元、1.2%标准、1折 => 实际费率0.12%、费用1.20元、净金额998.80元；固定1000元打1折=>100元；官方直销=>0元。
- [x] 实现 normalize_terms(value)、purchase_quote(amount, terms)；JSON可空列与正式签名保存/回读/旧客户端沿用。
- [x] 测试非法折扣、超额固定费、不可变、迁移前后触发器与旧记录。

### Task 2: 月度核验与备份

Files: accounts/fund_reconciliation.py、api/holdings.py、api/fund_checks.py、backup/split_contract.py、split_restore.py、schema_compat.py；对应回归。

- [x] 每笔申请冻结当时 purchase_terms 与实际 fee descriptor，单位净值内费用不重复扣；旧未知费用仍无法核验。
- [x] 新列纳入 PERSONAL，旧列集合仅在相应历史迁移前缀准入；新旧恢复与捕获回归通过。

### Task 3: 前端输入与展示

Files: manual/purchase.ts、DcaPurchaseFields.vue、types.ts、state.ts、admission.ts、ManualConfirmationDrawer.vue、ChangePreview.vue；read/assets.ts、DcaTable.vue。

- [x] BigInt 精确报价和收费组件测试先失败后通过。
- [x] 新计划默认官方直销；旧计划未知可保留，选择其他渠道时自动读取适用标准并填写折扣，显示实际费用/净金额。
- [x] 保存、重开草稿、修改、基金切换及签名预览保持同一口径，列表展示渠道与收费说明。

### Task 4: 验证与交付

- [x] 相关 pytest / Vitest / Playwright、lint、typecheck、build、迁移遗漏和 diff 检查；完整前端3项既有失败单独保留证据。
- [ ] 独立代码审查并修复实质问题，提交并推送功能分支；明确未部署服务器及官方文件覆盖边界。
