# 11 月 18 日项目审查整改计划

> **For agentic workers:** Use `superpowers:executing-plans` for the ordered tasks. Steps use checkboxes for tracking.

**目标**：修复审查确认的恢复、财务、采集、历史和界面问题，并在试运行环境按原排期核验。

**实现原则**：备份可独立重放。新计算口径按版本捕获，旧结果保持可重放。采集合法窗口与写入租约继续生效。

**技术栈**：Django、PostgreSQL、SQLite、Vue、systemd。基线 `601668ecfcc6494ee47fb3cddfebef171fd39cdf`。

**验证边界**：使用隔离数据、定向测试和当前密封运行版本的只读预检。原试运行窗口、现有数据及失败证据保留。发布串行，现场使用原定时任务，不补抓、不重跑全量、不关机。

- [x] **备份原文与独立恢复**。在 `backup/product_summaries.py` 按快照引用和正式目录验证未披露及补充费率，失败原件保留哈希校验。明确向 `fund_product_summary_store.validate_snapshot` 提供归档证据，恢复语义不得查询运行库。用 `test_product_summary_originals.py` 和隔离分包恢复复现合法缺项、失败目录、未来或缺失证据。
- [x] **备份续跑与监控**。在 `backup/trial_v2.py` 和 `backup/retirement.py` 从包身份找到已封存恢复目标，处理当前指针已切换但回执未落盘的恢复。按操作类型区分日备份和周恢复失败。通过两个中断注入、续跑与错误模式定向验证。
- [x] **偿债与实际结算**。在 `calculation/assessment.py`、`calculation/liabilities.py`、`calculation/closure_inputs.py` 使用可信现金、入账工资去重和独立预算输入；在 `accounts/investment_settlement.py` 和共享现金写入边界拒绝未来事实，校验实际债券结算后的批次。测试未确认现金、发薪后再次校对、归档修订链、新旧计算重放和日期边界。
- [x] **红利收益**。使 `dividend_benchmark_collection.py`、`dividend_return_collection.py` 分别在事务外校验完整采集权限、事务内复核截止与写租约。`jobs/calculation_closure.py` 的 PostgreSQL 事务外路径保持只读。精确保存缺项原因，允许同报告有效份额继续发布，兼容旧归档。验证真实事务守卫、有效兄弟份额及历史回放。
- [x] **历史、界面与验证规则**。在 `calculation/publication.py`、`history/provenance.py` 统一历史叶节点业务日期并兼容旧摘要，不能接受未来日期。现金表单保留结果不明的原操作编号，系统监控分别判定各快照时效。认证测试通过迁移应用状态验证数据库表边界。运行各入口定向用例和前端类型检查。
- [ ] **串行发布**。按角色使用精确提交来源封签，先验证候选装载、数据库兼容、已归档资料隔离恢复及回退入口，再逐个切换受影响角色。读回 HTTPS、进程身份、租约、定时器、展示和项目索引。
- [ ] **自然排期验收**。分别保存日备份生成、加密、独立目录恢复、当前指针及调度恢复证据，以及各相关采集的实际尝试、有效业务日和入库。到期结果作为新证据，不替换旧失败。
