# 前端架构

ACR-008 / V9 当前补充：FE-03/Equity fund availability 区分“可申购 · 官网当前已确认”（OFFICIAL_CURRENT_POSITIVE）与“可申购 · 官网未见限购/暂停公告”（NO_CURRENT_RESTRICTION_PUBLISHED），显示 evidence 日期/检查截止/快照版本；后一类不得呈现显式当前正面确认。formal Figma 确认前 WU-031..038 HOLD，不创建业务前端代码。

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `FROZEN`（架构基线已冻结，尚未实施）

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="fe-01"></a>
## FE-01 Shell、路由与视觉

Requirement IDs: UI-001、UI-002、UI-003、UI-007、SYS-006。

选择 Vue 3 + TypeScript + Vite + Element Plus；Vue Router 管路由，共用 API client，局部表单状态与 session 状态分开，不引入复杂全局金融计算 store。ECharts 6 为图表候选。选型见 [ADR-002](adr/ADR-002-frontend.md) / [ADR-005](adr/ADR-005-charting.md)。

| 固定导航顺序 | 页面 route | 主要组件 |
| --- | --- | --- |
| 1 总览 | /overview | 总资产/日期、四资产、两状态、目标、关注、趋势 |
| 2 股票 | /equity | 六 section、三桶、基金持仓/DCA/池/执行/风险 |
| 3 债券 | /bonds | 七 section、行情两侧、期限/现金流/风险/再平衡 |
| 4 黄金 | /gold | 当前基金、估值/配置/DCA/NAV/确认 |
| 5 现金 | /cash | 三类现金、计划用途、覆盖月数、确认/历史 |
| 6 策略设置 | /strategy | 全部 typed 参数、目标、freshness、变更摘要/版本 |
| 7 风险提示 | /risk | 当前/已解除，RED/YELLOW/INFO，独立数据问题 |
| 8 历史报告 | /history | 月度/半年/年度、原始/更正、当时策略 |
| 9 系统设置 | /settings | health、源状态、确认/备份/维护时间 |

/auth/login 是 shell 外的登录页，不增加主导航。各模块的人工确认表单/抽屉和历史细节可用子路由，不建立独立“数据记录”页。长期目标在总览卡片及策略设置编辑；没有额外目标主导航。

Desktop-first，固定深蓝/深色 sidebar、浅色内容、白色 cards、留白和蓝色主要强调色。CommonCard/SectionHeader、MetricValue、DateProvenance、EmptyState、ProblemDetails、ConfirmDialog 为共用组件。不做交易终端、盘口、Buy/Sell/Trade 主按钮或自动交易入口；债市宝两侧价格是表格字段，不是动作控件。

<a id="fe-02"></a>
## FE-02 状态与图表契约

Requirement IDs: UI-002、UI-004、RISK-001、RISK-002、RISK-003、RISK-005、GOAL-004、OPS-001。

InvestmentRiskBadge 只接受 GREEN/YELLOW/RED/NOT_EVALUATED；DataStatusBadge 只接受 FRESH/STALE/MISSING/CONFLICT；GoalPathBadge 使用 AHEAD/ON_TRACK/BEHIND/NOT_EVALUATED。三者 TypeScript 类型与视觉组件分开，不能用同一个颜色字段推断多个含义。

日期/status 为 metric 的一部分，STALE 必须同时显示真实 date；NOT_EVALUATED 显示“无法可靠评估”及原因，不画绿色、不给0值。COLOR 之外用文字/图标/aria labels 表达含义。总体严格展示服务端 [RC-02](06-risk-calculation-engine.md#rc-02) 结果：可靠 RED 优先；否则有适用关键未知为 NOT_EVALUATED；否则有 YELLOW 为 YELLOW；否则 GREEN。NOT_EVALUATED 不是严重度，前端不得把可靠 RED 改画成不可评估状态。

Data Status、evaluation coverage、unknown rules、known findings 单独显示；总体 RED 且 coverage 不完整时，红色状态旁继续展示未知关键规则/原因和已知 finding。总体 NOT_EVALUATED 时保留已知 YELLOW finding；worst_known_risk 不能用来遮蔽 unknown rules，也不能把部分可评估当作全覆盖。

图表：总资产月度 line、四资产及权益桶 weight、债券期限/久期/DV01 contribution、未来合同现金流、目标假设路径。图例标口径/单位/策略/date；缺失为 gap/null，不补零、不画无根据连续线；不同日期输入标注。目标规划与真实月度资产分别标示，不标“预测保证”。历史趋势名为资产变化，不称精确收益率。

Charts 在前端只做可视映射/交互，不重新计算金融指标或风险。ECharts 可配置可访问描述和图案；同时提供文本/表格替代。[官方说明](https://echarts.apache.org/en/index.html)。

<a id="fe-03"></a>
## FE-03 模块字段与范围

Requirement IDs: EQ-001、EQ-003、EQ-004、EQ-005、BOND-001、BOND-004、BOND-005、BOND-006、GOLD-001、GOLD-002、CASH-003、GOAL-002。

各页遵循冻结 [FRONTEND_BASELINE](../FRONTEND_BASELINE.md) 的全部 sections/fields，API 字段契约见 [API-02/05](04-api-design.md#api-02)。股票显示市值、成本、盈亏/浮动回报、桶权重/目标/距离、DCA、QDII/暂停/Pending/执行影响和date；S&P/Nasdaq 显示管理人官方直销当前可申购场外份额池的 coverage、限额与暂停证据，低波红利不出现全市场池。

债券持仓组合卡完整提供YTM/duration/DV01/贡献/期限/cashflow/liquidity/date；客户端不得互换客户买入/卖出。税务不展示，合同/数据不足显示具体不可评估项。黄金只当前投资基金，包含份额、成本、市值/盈亏、权重/区间、DCA、NAV/date/status/last confirmation。现金只显示月度确认的三类及 intended asset，不能动画伪装实时余额。

总览 goal card 给 current/target/completion/remaining/path，与投资风险分栏；pending cash 与主动投资现金分项，实际 cash weight 和执行归因并列。基金池是否完整、指标是否可可靠获取必须可见，不能仅以数量大隐藏 missing coverage。

<a id="fe-04"></a>
## FE-04 表单、变更摘要和高影响确认

Requirement IDs: SYS-008、SYS-010、UI-005、UI-006、EQ-006、GOLD-003、CASH-001、OPS-003。

所有账户事实通过手工表单。先展示 last confirmation 与上月值，允许 carry-forward 草稿、只编辑变更字段；保存前调用 preview 展示 old/new，依服务端判定的 high-impact challenge 做独立第二次确认，不以一次点击Save代替二次确认。过期revision返回409时保留草稿供比较，不能自动覆盖最新数据。

策略设置集中 typed units、range/tolerance、YTM modes、freshness/rebalance/goals。先 change summary，再保存新版本；预览和commit的内容 hash/旧version必须一致。保存结果显示版本和生效日期，旧版本仅查看。Client validation 是辅助，server 才是权威校验。

无 Excel/CSV/PDF/OCR 上传入口，无金融账户连接、银行/券商/基金login/API；没有通知配置。大幅成本/现金、units归零和归档用清楚的 old/new，archive不会暗示卖出已执行。

<a id="fe-05"></a>
## FE-05 历史、错误恢复与健康

Requirement IDs: HIST-001、HIST-002、HIST-003、HIST-004、RISK-007、RISK-008、UI-007。

History 用当时策略、当时Data Status和日期展示原snapshot/report；amendment 视图可切换原件/更正并显示 corrected_at/optional reason，不隐藏原件。风险resolved查看历史，不提供主动推送。

系统设置显示 [JOB-04](08-background-jobs.md#job-04) 的健康项目，secret不返回；未知 last maintenance/backup 明确“尚无记录”。网络失败保留上次成功视图并显示响应缓存时间与原data date，不能因refresh按钮更新就变FRESH；只重试幂等查询，写操作使用相同idempotency key并查询保存结果后决定重发。

Loading、Empty、Error、Partial、NOT_EVALUATED 作为明确状态；账户保存失败不得先提示成功。登录过期提醒重新登录并保留未提交草稿于当前内存，不将账户数据保存到localStorage长期缓存或第三方埋点。
