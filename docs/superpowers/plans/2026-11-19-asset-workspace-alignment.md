# 资产工作区前后端联合实施计划

> 按 `superpowers:executing-plans` 在现有工作树内实施。每批先验证失败用例，再实现、验证并记录结果。

**目标** 将已确认的界面接到正式账户、估值、采集排期与历史报告。每个展示值都能回到相同归属、业务日期及版本的来源。

**架构与技术栈** 沿用 Django 的签名预览、确认事务、不可变修订、冻结估值和原件读接口。Vue 3 与 TypeScript 继续使用现有路由、传输层、精确金额及错误处理。定向 pytest 与 Vitest 使用合成账户。

**依据** [已确认界面及联合设计](../specs/2026-11-18-frontend-redesign-design-notes.md) · [现有能力核对](../specs/2026-11-19-existing-capabilities-audit.md)。任务开始提交为 `10abd72dc830b06bb6929f4f972836452a25a6f4`。

## 执行边界

- 使用现有工作树和单 owner 认证。所有金融写入走原签名、事务与幂等流程。历史原件绑定当时的规则与证据。
- 标普与纳指申购公告按北京时间每日 18:00 至 22:00 整点复核。证据过期时暂停该份额的新模拟。沿用现有在途结算。
- 批次依赖按资金与成本、偿债与净资产、债券组合顺序推进。采集和页面复用各自现有入口。只运行受影响的定向测试。

## 首批实施单元 · 股票和黄金的持仓成本

复用 `accounts/funds.py:normalize_candidate`、`accounts/fund_reconciliation.py`、`features/manual/state.ts` 和现有抽屉。新增与校对共用相同字段。服务端接收平台市值和带符号的盈亏，按整数分相减，返回带规范化总成本的签名候选。仅有成本的历史请求继续有效，同时提交原始值和成本时必须一致。前端本地即时预览仍用整数，签名前校对服务端结果。

- [x] 在 `backend/tests/unit/test_fund_reconciliation.py` 和 `backend/tests/database/test_fund_confirmation.py` 验证股票、黄金省略成本后可预览及确认。检查零值、亏损、负成本、溢出、无报告、旧格式、签名重放以及修订所留存的平台值。
- [x] 在 `frontend/src/features/manual/{entry-components,manual-components}.spec.ts` 验证新建及校对的预览请求仅含报告值，正式确认仍携带服务端返回的精确成本。先运行上述用例观察旧实施失败。
- [x] 在原规范化入口完成一次推算，继续使用原精度、币种及签名协议。在 `state.ts` 区分出站预览与签名候选，独立检查回传结果，保留冲突、重试和债券录入路径。
- [x] 在 backend 下运行 `python -m pytest tests/unit/test_fund_reconciliation.py tests/database/test_fund_confirmation.py -q`。在 frontend 下运行 `vitest run src/features/manual`、`vue-tsc --noEmit` 并复核正常入口。

## 首批验证与发布顺序

首批本地验证于 2026-11-19 完成。旧代码在 10 个服务端用例和 6 个界面用例中复现契约差异。改动后基金核对与持仓确认 41 项、人工录入模块 156 项、两个正式资产页到隔离 Django 数据库的浏览器用例通过。类型检查及前端构建通过。该批没有迁移或现场切换。

另行运行 `backend/tests/database/test_fund_calculation_check.py` 的 10 项测试，覆盖冻结预测、重复确认、备份恢复及篡改拒绝。原有采集排期 10 项通过，申购公告仍为每日五轮。前端涉及文件的 ESLint 检查通过。

发布时先升级支持省略成本的后端，再切换静态资源。界面单独回退时可继续使用兼容后端。若同时恢复旧后端，已打开的新版标签页仍按新格式预览，旧服务会返回 400。待保存操作先按原幂等键核对回执，再刷新标签页加载旧界面。

独立复核使用旧版本签名在新版完成校对、确认及同键重放。股票和黄金的 10 组新旧请求生成相同的规范化哈希。另以定向回归区分盈亏精度错误、推算成本越界和显式成本冲突。

## 后续实施单元及验收

| 顺序 | 复用入口与实现边界 | 验收条件 |
| --- | --- | --- |
| 2 · 校对日期和历史 | 在 `ManualConfirmationDrawer.vue`、`accounts/fund_reconciliation.py` 及 `api/fund_checks.py` 接上持仓、所选日期、模拟、实际与差额。当前基线后的核对沿用确认事务。较早日期的校对使用独立历史证据，避免倒置修订链。 | 同一基金选两天返回对应日期的基线、净值和计划。缺少证据保留未知，重复确认只生效一次，历史校对不改变较新的事实。 |
| 3 · 现金与收入假设 | 复用 `CashCalibration.vue`、`accounts/cash_calibration.py`、现金事件和 `calculation/closure_inputs.py`。为当月固定支出建立同一明细来源，现金、收入假设和到期覆盖消费同一版本的余额与剩余预留。 | 合成账户逐笔校对后可追到各自差额。确认余额减未付固定支出减剩余定投等于可用余额。已记账支出、工资、跨月定投各计一次。明细链接定位正确。 |
| 4 · 债务及净资产 | 扩展 `accounts/financial_state.py`、`calculation/liabilities.py` 与 `LiabilityFinancialState.vue` 的合同输入。保留旧固定本息及已付期数。新规则按整数分冻结逐期日期、本金、利息，合同表可覆盖试算。 | 零利率、等额本息、等额本金、先息后本、合同表、月末和尾期均与合同合计一致。覆盖按到期额，净资产按独立未偿本金。 |
| 5 · 债券与资产页 | 复用 `BondsView.vue` 对应的债券视图、报价组件、现有买入结算日和临时试算。股票与黄金沿用持仓、四种定投频率及基金池。按批准稿调整侧栏、工具栏、分类目标对照条、风险贡献、现金流时间轴和表格。 | 逐入口核对标签、筛选、选日期、金额、单位、只读与写权限、小屏键盘导航。旧批次未知结算日保持未知。 |
| 6 · 总览与历史报告 | `features/read/monthly.ts` 复用分页历史接口并限制原件并发，保留原件哈希核对。总览消费同批配置、修正久期、明确口径的收益及偿债结果。复用 `history/reports.py`、`HistoryView.vue`、`HistorySnapshot.vue` 的冻结原件和更正链。 | 超过一页及跨年均可看使用以来走势，缺月断开。月报列分类变动及有证据的资金变动，半年及全年按 6、12 月呈现期初至期末评价。缺流水不推断投资回报。 |
| 7 · 采集与监控 | 按[基金采集子计划](2026-11-18-fund-collection-scope-and-weekly-schedule.md)扩展现有净值选择器、分离周资料、复用月度费率。停止未来摩根日历请求并保留被历史版本引用的来源。监控读取实际排期和逐组回执。 | 覆盖空目标零请求、周内顺移、每日五个公告槽、过期单份额暂停、两只摩根基金开放证据到期未知、归属隔离和历史回放。 |
| 8 · 候选与交付 | 按批更新索引、金融规则与进度。独立代码评审后依实际结果修正，验证相应模块和前端构建。 | 运行 `ops/project_context.py generate`、`check`、`check --base 10abd72d`。实施、发布和合法自然窗口回执分别登记。 |

## 评审重点

1. 输入超过 JavaScript 安全整数的分值、负盈亏和精度错误时，前端、数据库和签名候选一致。
2. 历史校对、重试及并发不得重写较新的账户事实。
3. 部分已扣固定开支和跨月待确认定投的现金影响各计算一次。
4. 缺失日期或归属证据时，监控和报告能区分未知、未到期与确认零值。
5. 半年、年度比较沿用对应原件及当期策略，报表金额变化与投资回报分别解释。

## 后续批次的定向测试入口

- 日期校对复用抽屉已有的事实截至日期和净值日期；前者绑定事实，后者绑定平台市值。以 `backend/tests/database/test_fund_calculation_check.py`、`frontend/src/features/settings/fund-checks.spec.ts` 核对保存和原件重放。历史查询须按持仓与所选日期取得完整记录，不能只在全账户最近 120 项中筛选。
- 现金先用 `backend/tests/api/test_cash_calibration.py` 确认逐账户校对仍兼容，再在 `backend/tests/calculation/test_closure_inputs.py` 验证同批输入中当月剩余预留。债务用 `backend/tests/api/test_financial_state.py` 和 `backend/tests/unit/test_liabilities.py` 分别验证输入和消费。
- 债券沿用 `backend/tests/api/test_bond_trial.py` 及 `frontend/tests/manual-confirmation.spec.ts` 的真实录入。黄金持仓现有共享表已无单位净值列，改版时通过页面断言保留此行为。
- 历史复用 `backend/tests/history/test_reports.py`、`backend/tests/api/test_history_security.py`、`frontend/src/features/read/resource.spec.ts`，分别核对报告源、账户隔离和分页读取。采集与监控按子计划运行排期、日历与逐组回执测试。
- 页面验收沿用 v17 的九个入口：登录、总览、股票、债券、黄金、现金、计算参数、历史报告和系统监控。逐页检查 320–1440 px、键盘导航、缺数、读取失败和已签名待确认状态。侧栏触点复用 `AppShell.vue` 的收缩状态。收入与长期目标摘要沿用 `StrategyView.vue` 已有四个页签及保存状态。
## 11 月 19 日实施与复核

| 工作项 | 已落地的生产入口和定向验证 |
| --- | --- |
| 股票及黄金校对 | `accounts/dated_fund_checks.py` 在原签名流程保存当日依据、实际和差异。新增 0019；从 684 条保护升至 691 条，SQLite 与原生 PostgreSQL 16 均核对。真实普通、红利和黄金 NAV 记录覆盖择源。 |
| 现金与偿债 | `accounts/monthly_expenses.py` 提供共享预算；收益假设和偿债预测复用同批数据。`accounts/installments.py` 生成合同日期、本金与利息。定向测试覆盖月末休市顺延、尾期清分、大额整数分保存与读取。 |
| 资产与参数页 | 正式侧栏、基金池、持仓、债券期限风险和现金流使用现有接口。每月支出与收入假设联动；目标摘要显示年度计划对应的月均投入。 |
| 总览及历史 | 总览分别读取同批净资产、收益风险和偿债结果；历史接口可选返回冻结比较，期初或期末缺失时保留未知。月、半年、年沿用原件、更正与证据链。 |
| 采集切换 | 复用既有任务、证据与月费率；材料和日历按新版分频，申购公告沿用原每日整点排期。两个美股指数的份额逐一判断有效性。发布、故障中断和前向停用见[操作说明](../../implementation/FUND-COLLECTION-WEEKLY-20261119.md)。 |

隔离演练、服务器角色只读复核、正式切换和后续自然采集分别记账。发布包基于各角色实有文件并核对并行备份修复的现场版本。
