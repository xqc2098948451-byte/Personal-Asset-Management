# 前端基线

项目：Personal-Asset-Management
Baseline: `FRONTEND_BASELINE_V4`
Status: `CANDIDATE / NOT PUBLISHED`
Product Baseline: `PRODUCT_BASELINE_V6`

本文件冻结已经确认的页面范围、展示字段和交互规则，补充 [BUSINESS_BASELINE.md](BUSINESS_BASELINE.md) 的既有业务含义。它不选择前端框架、不设计组件或技术架构、不创建前端代码。改变冻结规则必须遵循 [Baseline Change Process](PROJECT_GOVERNANCE.md#gov-03-baseline-change-process)。

## FRONTEND_BASELINE_V4 候选增量 — 2026-10-19 正式界面定稿

用户已明确确认 MagicPath「方案 C · 编辑式极简」为当前正式前端设计方向。本候选只固化前端展示与交互约束，不实施 WU-031..038、不修改后端/API、不启用 scheduler/cleanup，也不改变既有 DAG 技术前置。

上游状态对齐已发布的 metadata seal main `8decd251a431db2eb5e15d7a940a9a7624473c55`（WU-014 sanitized runtime publication anchor 为 `10039d10b0dc11f1b176f1d8b457ae9fe50d7acd`）：WU-014 为 `INTEGRATED / COMPLETED / REMOTE_PUBLISHED`；SOURCE02 在批准的 Owner-policy V1 scope 内完成 closure，CSRC EID 继续作为统一正式基金数据主源。8 个 source-required 字段保持 `632/632` 官方覆盖，业务字段 `711/711`；DIRECT_SALES_ELIGIBILITY 为 `58 official + 21 OWNER_POLICY_DEFAULT`。该前端 V4 仍为 `CANDIDATE / NOT PUBLISHED`，WU-016 仍为 `NOT_IMPLEMENTED`；精确 sanitized candidate 与业务冻结状态见 [BCR-006 §4A](changes/BCR-006-frontend-design-finalization.md#4a-current-upstream-status)。

- 视觉骨架采用 desktop-first 的“编辑式极简”浅色工作台：左侧固定浅色导航、近白暖灰主画布、白色卡片、蓝色主强调、细边框、小圆角、极轻阴影；不转为交易终端或高密度行情界面。该正式设计前瞻替代 V3 旧有“深色 / 深蓝导航区域”视觉描述。
- 当前 V1 产品范围不需要搜索能力：所有主页面、数据日期区域、表格/卡片区域不设置搜索框、搜索输入或放大镜搜索按钮。
- 用户可见文案采用简体中文，不做无必要中英并列；仅保留 NAV、YTM、DV01、VaR、DCA、UTC 等必要专业缩写。内部英文枚举可保留于数据/API 层，不直接作为客户界面文案。
- 投资风险、数据状态、目标路径、执行状态四套语义永久分离；未知/缺失/冲突不得填 0、不得自动显示正常或 GREEN。
- 总览首层为总资产、投资资产、总现金、长期目标完成度；战略配置只含股票、债券、黄金、投资现金，应急现金计入总资产但默认不进入战略投资资产比例分母；历史趋势称“总资产月度变化”，不得冒充精确投资收益。
- 股票页按“持仓明细 / 权益配置 / 基金池 / 执行约束 / 风险”组织；直销资格、当前申购约束、最终执行状态分层展示。若上游 provenance 为 OWNER_POLICY_DEFAULT，客户文案为“V1规则默认”，并明确其不是监管机构、EID 或基金管理人官网当前官方确认；任何 official negative 优先于默认规则。此展示规则消费已集成并远端发布的 WU-014 V1 provenance，不将直销资格当作 WU-016 申购约束已实现。
- 债券页必须区分客户买入与客户卖出方向；空间不足可展开行详情，不得删除方向语义，不将报价做成交易按钮。
- 黄金页只跟踪当前投资黄金基金，不扩成全市场基金池。
- 现金页顶层业务分类固定显示“应急现金 / 投资现金 / 待分配现金”；活期存款、货币基金、结算资金等只作为“账户 / 存放明细”。待分配现金显示“计划用途”，不以英文 intended asset 作为客户文案。
- 策略页以目标区间而非单点目标呈现，主要操作文案为“编辑策略参数”；保存继续执行“编辑 → 变更摘要 → 明确确认 → 新不可变版本”，技术 hash/source/完整 UTC 信息下沉到版本/技术详情。
- 风险页不使用 0–100 单一风险评分或半圆评分仪表盘；首层展示投资风险、数据状态、当前红色事项数、当前黄色事项数。Sharpe/VaR/最大回撤/波动率等如存在，下沉为分析指标。
- 历史页使用“总资产变化”，保留原始/已更正、策略版本、数据状态、投资风险及更正链，不将资产变化称为精确投资收益。
- 设置页按“系统健康 / 数据源状态 / 人工确认状态 / 维护与备份”组织；“部分可用”不得与“正常”使用完全相同的正常态视觉。

此前“formal Figma 前 WU-031..038 HOLD”中的设计前置，由本次用户明确确认的正式 MagicPath 设计满足。该条件满足只解除设计层 HOLD，不代表 WU-031..038 已具备技术执行条件；各 WU 仍必须等待冻结 DAG 的后端/API 前置、独立 review、测试及单独执行授权。


### FE-V4-VISUAL — “编辑式极简”正式视觉规范

本规范描述最终确认界面的视觉实现方向。它约束风格与层级，不把当前截图中的示例数值、占位数据或像素值冻结成业务事实。

**整体气质**
- 风格定位：编辑式极简、克制、清晰、偏专业金融工作台；像高质量研究/编辑工具，不像券商交易终端、消费型理财 App 或炫技数据大屏。
- 视觉优先级：业务状态与数字可读性 > 信息层级 > 装饰。减少视觉噪音，不用大面积装饰性图形抢占金融信息。
- 页面保持浅色体系；主画布使用近白的暖灰/中性背景，卡片与表格主体用白色或更高明度层级建立分区。

**导航与框架**
- 左侧为固定浅色导航栏，不再使用深色/深蓝整块背景；Logo/产品名置顶，主导航垂直排列，底部可保留克制的辅助说明。
- 当前导航项使用浅蓝底、蓝色边线/图标/文字形成选中态；非当前项保持中性灰黑，不用高饱和色填满整栏。
- 顶部工具栏保持低高度、低视觉权重，主要承载系统状态、数据日期或用户入口；不设置搜索框。
- 主内容宽度以 1440px 桌面设计为参考，允许实现时响应式缩放；不要把截图像素尺寸写成业务常量。

**排版**
- 使用现代无衬线中文字体栈；中文为主，数字采用等宽感/表格数字特性以便纵向比较。
- 页面标题大而克制，副标题和解释文字使用明显更弱的灰阶；不使用超粗、超大、全大写装饰标题。
- 金融数值是卡片主视觉：金额/百分比/核心比率字重高于标签，单位和日期退居第二层。
- 文本层级最多保持少量稳定级别，避免每张卡片重新发明字号体系。

**卡片、表格与分区**
- 卡片使用白底、1px 左右的中性细边框、小圆角、极轻或无阴影；不使用玻璃拟态、拟物、厚重悬浮阴影。
- KPI 卡可使用细窄的顶部/侧边强调线或小图标建立层级，但颜色只作辅助，不承担唯一语义。
- 表格保持紧凑但可读：轻灰表头、细分隔线、充足行高、数字右对齐或按列一致对齐；避免重色表头和网格化粗边框。
- 空白是结构的一部分；宁可留白，也不要用无功能控件填满区域。

**颜色与状态**
- 主强调色为中低饱和蓝；绿色、黄色/琥珀、红色只用于已定义状态和必要反馈，紫色等辅助色仅作有限区分，不建立新的业务语义。
- 禁止大面积渐变、霓虹、发光、玻璃拟态、高饱和背景。图表允许极低透明度的面积渐变/填充，但不得影响刻度、数据点和状态辨识。
- 状态必须“颜色 + 中文文字”共同表达；不同状态体系不能仅靠相同颜色复用推断。

**图标与图表**
- 图标采用小尺寸、线性/简化风格，作为定位辅助，不做装饰性大图标；同一层级保持统一笔画和视觉重量。
- 图表采用扁平二维表达，不用 3D、仪表盘评分、发光或过度动画；坐标、时间范围、单位、数据日期和缺失段必须清楚。
- 不用甜甜圈/仪表盘替代需要精确比较的数据；资产配置等确有比例关系时可使用简洁图形，同时保留文本/数值。

**交互与动效**
- hover/focus/selected 反馈短促、低幅度；不得用弹跳、长距离位移、连续脉冲等娱乐化动效。
- Focus 必须可见；状态和关键操作不依赖 hover 才能被发现。
- 主操作按钮数量受控；页面默认以“查看、解释、编辑/确认”为核心，不形成交易 CTA 视觉。

**禁止视觉方向**
- 不做 Bloomberg/券商盘口式高密度黑底终端。
- 不做消费金融 App 的大渐变、大插画、大圆角“糖果卡片”。
- 不做玻璃拟态、霓虹赛博、3D 仪表盘或强烈动效。
- 不用纯装饰搜索框、伪实时闪烁、无业务含义的彩色分数。


## FE-01 视觉与导航

- Desktop-first；左侧固定浅色导航，近白暖灰/中性主画布，白色内容卡片。
- 编辑式极简金融工作台、卡片式布局、较充分留白，蓝色为主要强调色；细边框、小圆角、极轻阴影。
- `GREEN / YELLOW / RED` 状态语义统一，重点突出状态、风险、目标、偏离和数据日期。
- 不做交易终端，不构建高密度盘口界面，不突出 Buy / Sell / Trade，不出现自动交易入口。

主导航及顺序固定为：

1. 总览
2. 股票
3. 债券
4. 黄金
5. 现金
6. 策略
7. 风险
8. 历史
9. 设置

没有独立“数据记录”页面。系统设置不隐含金融账户连接、导入、主动通知或其他未冻结能力。

## FE-02 总览与长期目标

总览展示当前总资产、数据日期、四大投资资产配置、Investment Risk Status、Data Status、长期目标、待关注事项及总资产月度趋势。

四大投资资产为股票、债券、黄金、投资现金。Emergency Cash 计入个人总资产，但默认不进入战略投资资产比例分母。

Investment Risk 为 `GREEN / YELLOW / RED / NOT_EVALUATED`；Data Status 为 `FRESH / STALE / MISSING / CONFLICT`。两者永久分离；`NOT_EVALUATED` 表示无法可靠评估，不是风险等级。综合投资风险按当前有效问题中最严重等级汇总，不做简单平均；数据陈旧不自动等于投资风险高。

长期目标展示 current assets、target assets、completion %、remaining time、path status。目标年龄、资产、生活费、长期收益率规划假设、年度新增投入假设及是否启用均可配置。40 岁 / 200 万元和其他历史用户背景只是示例，不成为固定值。

规划路径状态为 `AHEAD / ON_TRACK / BEHIND / NOT_EVALUATED`；关键假设缺失时不可评估，不伪造精确预测。路径状态与投资风险分离，目标落后不得自动导致提高投资风险的建议。

## FE-03 股票

Sections：总览、持仓基金、定投状态、基金池、执行约束、风险分析。

| 权益战略桶 | 当前默认范围 | 比例口径 |
| --- | --- | --- |
| S&P 500 | 35%–45% | 权益资产 |
| Nasdaq 100 | 45%–50% | 权益资产 |
| 中国低波红利 | 10%–20% | 权益资产 |

以上全部可配置、版本化，不硬编码。股票主要通过场外指数基金与定投投资。

S&P 500、Nasdaq 100 分别展示指数数据、中国大陆个人投资者可通过基金管理人官方直销渠道当前申购的场外基金份额池、当前持仓、当前定投计划以及 QDII 限额 / 申购状态。基金池逐份额展示直销资格、申购限额、暂停状态及数据日期；限额仍允许申购时不得自动排除，完全暂停新增申购时标明临时排除。中国低波红利只跟踪当前投资基金，不建立全市场基金池。

按 [BCR-002](changes/BCR-002-official-snapshot-availability-evidence.md) 披露本 manifest 官方快照版本/发布日和评估截止，完整性只针对该快照。可申购必须区分 evidence_basis：OFFICIAL_CURRENT_POSITIVE 显示“可申购 · 官网当前已确认”；NO_CURRENT_RESTRICTION_PUBLISHED 显示“可申购 · 官网未见限购/暂停公告”，并可查看最后官方正面证据日期与当前检查截止。后一类不表示当前正面确认；检查失败/证据缺失/冲突显示未决。API/evidence保留同一区分，客户 UI 不显示内部 SOURCE ID。范围目标、容忍带、投资现金/应急现金分开、待分配仍为现金、Investment Risk/Data Status/Goal Path 分开、策略预览后新不可变版本均继承。此前 formal Figma 前的 WU-031..038 设计 HOLD 条件由 2026-10-19 用户确认的 MagicPath 正式设计满足；这只解除设计前置，不改变各 WU 技术依赖、review/integration 纪律或执行授权。

展示 current market value、total cost、unrealized P/L、unrealized return、bucket weight、target range、distance from target、DCA plan、QDII execution status、purchase suspension、Pending Allocation、execution constraint impact、data date。

月度人工确认基金代码、份额、总成本、在途金额或份额（若存在）及确认日期。只保存当前定投计划，不保存逐笔定投成交；定投计划与战略资产目标永久分离。QDII 限购只能影响 Execution Status，不能改变战略目标，不自动替换基金，不产生买入指令。

不展示 XIRR，不要求完整交易流水，不展示依赖完整流水的组合年化收益率。允许当前成本、市值、浮动盈亏、浮动收益率，以及可可靠计算的最大回撤等指标；总资产增长不能直接称为投资收益。

## FE-04 债券

Sections：总览、持仓债券、农行债市宝行情、期限结构、现金流、风险分析、再平衡检查。

第一版范围：国债、地方政府债、国家开发银行债、中国农业发展银行债、中国进出口银行债；暂不重点支持信用债。

核心展示 market value、portfolio YTM、Modified Duration、DV01、maturity structure、duration contribution、DV01 contribution、coupon/principal cashflow、liquidity status、data date。

农行债市宝行情展示 code、name、type、coupon、maturity、remaining maturity、client buy price、client buy YTM、client sell price、client sell YTM、quote date：

- client buy = 用户向农行买债。
- client sell = 用户把债卖给农行。
- 这些是公开报价字段，不是系统交易执行入口。

债市宝公开行情与必要债券基础资料为核心数据；稳定可靠的公开市场参考数据可作辅助。其他字段只有稳定可靠获取时才展示。

Duration target、Duration tolerance、YTM mode、YTM target/reference、YTM tolerance、rebalance schedule 全部可配置。YTM modes 为 `MARKET_MEDIAN / FIXED_RANGE / DISABLED`；不硬编码历史讨论数值。风险约束优先于收益目标。第一版不展示税务。

## FE-05 黄金

只跟踪当前投资黄金基金，不建立全市场黄金基金池。

展示 fund、units、total cost、market value、unrealized P/L、unrealized return、current weight、target range、DCA、latest NAV、NAV date、data status、last confirmation。

用户月度确认基金代码、份额、总成本和在途资金（若存在）。自动获取当前投资基金官方净值，以及必要且稳定可获取的黄金参考行情。

## FE-06 现金

只做月度人工确认，不实时更新。客户界面的顶层业务分类为应急现金、投资现金、待分配现金；待分配现金可记录计划用途。活期存款、货币基金、结算资金等仅作为账户 / 存放明细，不替代上述业务分类。

展示现金总额、应急现金、生活费覆盖月数、投资现金、待分配现金、计划用途、确认日期、数据状态、月度历史。记录计划用途不构成自动配置或交易授权。

## FE-07 策略设置与再平衡

所有策略参数集中可配置，包括 top-level allocation ranges、equity internal ranges、bond duration target/tolerance、YTM mode/target/tolerance、gold range、investment cash range、risk tolerance、freshness thresholds、rebalance schedule、long-term goal。

顶层当前默认区间沿用 BUSINESS_BASELINE §7：股票 55%–65%、债券 15%–25%、黄金 10%–20%、投资现金 0%–10%。这些是可配置、版本化参考值，不是固定业务常量。

所有策略采用“目标区间 + 风险容忍带”：目标区间内通常 GREEN，超区间但在容忍带内通常 YELLOW，超容忍带通常 RED；具体阈值由生效策略决定。RED 只表示人工检查，不要求执行交易。

策略修改先显示 change summary，保存后创建新版本，不覆盖历史版本。

再平衡默认半年一次，4 月 / 10 月检查，周期和月份可配置。检查优先考虑新增资金，其次票息和自然到期资金，最后出售已有资产；系统只做 Rebalance Assessment，不自动调仓。

## FE-08 风险提示

排序固定为 RED、YELLOW、INFO。INFO 是信息提示，不是投资风险等级。客户界面不使用 0–100 单一风险评分或半圆评分仪表盘；首层展示投资风险、数据状态、当前 RED 事项数量与当前 YELLOW 事项数量。Sharpe、VaR、最大回撤、波动率等如展示，仅作为次级分析指标。

每项展示 level、module、current value、target/threshold、reason、data date；覆盖配置、债券 / 利率、执行约束和流动性风险，数据问题通过独立 Data Status 展示。

解除事项可标记 resolved 或移出当前风险，并保留历史供半年 / 年度报告使用。风险仅在用户打开系统时显示，解释现状和来源，不直接发出买卖指令。

没有主动通知，禁止 email、SMS、app push、WeChat push。

## FE-09 历史报告

保存 Monthly Snapshot、Semiannual Rebalance Report、Annual Report，不保存完整交易流水。

历史内容包含 total assets、four-asset weights、equity bucket weights、bond YTM、duration、DV01、gold、cash、investment risk、data status、long-term goal、strategy version。

历史报告使用当时策略版本；未来策略不得回写历史判断。历史快照不允许直接覆盖，使用 correction / amendment，记录 original、corrected、corrected_at 和 optional reason。

## FE-10 数据输入、确认与新鲜度

全部账户事实通过 Web UI 手工填写。第一版禁止 Excel import、CSV import、PDF import、OCR import、bank login/API、broker login/API、fund account login/API。

月度确认默认 1–5 日，支持沿用上月数据，只修改变化项目；重要债券买卖后允许立即人工更新。逾期确认显示数据状态问题，不直接把投资风险判为 RED。

| 数据类别 | 默认参考 | 配置规则 |
| --- | --- | --- |
| 股票 / 黄金市场数据 | 约 3 个有效交易日 | 可配置 |
| 农行债市宝报价 | 约 2 个交易日 | 可配置 |
| 人工持仓确认 | 约 40 天 | 可配置 |
| 现金确认 | 约 40 天 | 可配置 |
| QDII 净值 | 按正常 NAV 披露周期判断 | 判断参数可配置，不机械要求当天数据 |

公开数据注明来源和数据日期；数据陈旧显示 STALE 和日期，不伪装实时。旧数据可在业务允许范围内用于估算；关键数据不足以可靠判断时显示 NOT_EVALUATED，不能假装 GREEN。数据可靠性优先于指标数量，获取困难、来源不稳定或业务价值低的数据可以不展示。

## FE-11 修改与历史更正

普通账户事实修改保存 old、new、timestamp。策略修改使用 change summary 和新版本。

高影响操作要求二次确认，例如 units -> 0、大幅修改成本、大幅修改现金、archive holding。资产优先归档 / 停用，普通操作不物理删除历史资产。

历史快照更正遵循 FE-09，不直接覆盖，不被新策略回写。
