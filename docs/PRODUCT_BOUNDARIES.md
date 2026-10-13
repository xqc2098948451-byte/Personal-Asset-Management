# 产品硬边界

项目：Personal-Asset-Management

以下边界适用于后续架构设计、开发和维护。

1. 系统不是自动交易系统。
2. 禁止执行买入、卖出、申购、赎回。
3. 禁止登录银行、基金、券商账户。
4. 禁止保存金融账户凭证，包括密码、验证码、Cookie、Token。
5. 账户事实只能由用户人工确认。
6. 公开市场数据可以自动采集，但必须标记来源和数据日期。
7. 旧数据不能伪装成最新数据。
8. 获取困难、来源不稳定、业务价值低的数据可以不展示。
9. 数据可靠性优先于页面指标数量。
10. 所有投资策略参数必须可配置，不允许硬编码。
11. 生产系统必须能够在 Codex Desktop 不运行时独立工作。
12. Codex Desktop 只用于开发、测试、维护和部署。
13. 不建立主动通知系统。

## SERVER DEPLOYMENT HARD GATE

本边界由 `PRODUCT_BASELINE_V1` 继承至 `PRODUCT_BASELINE_V2`，硬门槛内容不变。任何服务器部署之前必须依次完成以下全部门槛：

1. AUTOMATED_TESTS_PASS
2. LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS
3. REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS
4. LOCAL_DATABASE_PERSISTENCE_PASS
5. BACKUP_RESTORE_PASS
6. FULL_UI_WORKFLOW_ACCEPTANCE_PASS
7. FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS
8. USER_ACCEPTANCE_PASS
9. EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION

Automated tests alone must never authorize server deployment.

本地真实环境测试是服务器部署硬门槛，包括生产相近运行环境、真实公开数据采集、数据库持久化、备份恢复、完整 UI 流程及失败 / 降级数据行为验收。每个 PASS 必须有实际验证证据，不能用自动测试通过替代其余门槛。

`USER_ACCEPTANCE_PASS` 只能由用户本人实际使用本地系统后确认。Codex、GPT 和自动测试不能代替用户验收，也不能代替独立的明确服务器部署授权。

未来 Architecture / Deployment Baseline 必须固化上述顺序与全部门槛，不能降低或绕过。本次只冻结边界，未执行或宣称上述验收通过；服务器部署仍为 `NOT AUTHORIZED`。
