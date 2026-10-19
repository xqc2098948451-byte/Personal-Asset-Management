# 计算与风险引擎

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="rc-01"></a>
## RC-01 显式输入、确定性与估值

Requirement IDs: EQ-005、EQ-007、GOLD-002、CASH-003、HIST-005、OPS-001。

CalculationContext 明确 strategy_version、account revision IDs、market observation IDs、instrument conventions、valuation date/time、calculator version。域函数不访问网络、不取隐式“最新策略”，依赖明确输入。Python Decimal 用于金额/比例，QuantLib 仅在债券适配边界接受经验证的现金流/惯例，浮点结果按精度契约转换并带数值误差说明。

本架构报告币种为CNY，每个金额保留原币种/计价单位；跨币种不能直接相加。若实际持有份额NAV非CNY，使用已验证、日期/单位明确的公开FX reference转换（Market Fact），并标为中间价估值参考而非可成交换汇价；FX缺失/单位冲突使相关合计NOT_EVALUATED/CONFLICT，不自动假设汇率1。相同币种换算为恒等运算。FX不引入新资产类别、外汇交易或账户连接。

基金 market_value=settled units×官方 unit NAV；unrealized P/L=当前市值−用户确认的对应已持有份额成本；unrealized return 在成本>0时为 P/L÷cost。成本为0/缺失不能分母除零；在途归属不明确按 [DM-03](02-domain-model.md#dm-03) 降级。权重按同一投资资产分母，equity bucket 权重分母为权益实际市值，黄金同时给个人总资产与战略权重并明确口径。

最大回撤仅在完整可靠的相应 NAV/指数历史、分红/拆分调整规则和观察窗口可确认时展示；不从资产总额时间序列推断个人回撤。不计算 XIRR、完整流水依赖指标或组合精确年化；资产增长和 P/L 标签分离。

calculator 显式声明 required-history horizon/window（rule/version、instrument/source/semantic scope、起止、calendar、完整性、前置/边界样本及调整依赖），retention 必须消费该声明并保护当前/in-flight CalculationContext 输入，不自行设金融期限。窗口与 retention 冲突时拒删保护数据并报告维护配置问题；窗口扩大但原数据已 GC 时显式检查覆盖并降级，不能伪造完整历史。见 [ACR-04](changes/ACR-001-market-data-rolling-retention.md#acr-04-latest-stale-fallback-与活动窗口)。

<a id="rc-02"></a>
## RC-02 区间、容忍带与双状态

Requirement IDs: PORT-002、PORT-003、PORT-004、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006。

每条规则绑定 rule_id、version、scope、input dependency、unit、target interval [L,U]、lower/upper tolerance [tL,tU] 与 applicable 条件。比例用 fraction，容忍带用同量纲绝对增量（界面可用百分点）；久期为年，YTM为fraction。边界包含：L≤x≤U GREEN；L−tL≤x<L 或 U<x≤U+tU YELLOW；其外 RED。缺少目标/容忍/关键输入时 NOT_EVALUATED，不引入固定业务阈值。

策略初始化使用冻结产品的可修改参考区间，容忍带由配置提供；front/backend 共享参数 schema，不复制隐藏目标。YTM DISABLED 时仅对应 YTM 规则不适用，久期/流动性/配置风险仍评价。

overall Investment Risk 使用以下有序决策，命中即停止；只考虑当前适用、可可靠评估的已知 finding，不纳入已解除或历史 finding：

1. 如果存在任何可可靠评估的 RED finding：overall Investment Risk = RED。
2. 否则，如果任何适用的关键规则无法可靠评估：overall Investment Risk = NOT_EVALUATED。
3. 否则，如果存在任何 YELLOW：overall Investment Risk = YELLOW。
4. 否则：overall Investment Risk = GREEN。

这是决策顺序，不是四级严重度排序。NOT_EVALUATED 不是风险严重度；已知严重度仅按 RED > YELLOW > GREEN，不平均。未知关键规则不能遮蔽已经确认的 RED；总体为 RED 时仍必须明确披露未评估的关键规则及不完整 coverage。没有可靠 RED 时，关键未知阻止总体被归为 YELLOW 或 GREEN；未知数据不能伪造 GREEN。

分别输出 investment_risk_status、data_status（Data Status）、evaluation_coverage、unknown_rules、known_findings、worst_known_risk、data_issues。evaluation_coverage 保留当前适用/可靠可评估/未知关键规则的计数和 rule IDs，不把总体 RED 当作覆盖完整；unknown_rules 含 rule_id/version、critical 标志、缺失或不可靠的依赖及原因；known_findings 保留可靠已知事项的等级、证据和日期。非关键增强数据缺失可使 Data Status=MISSING 而不影响可可靠评估的投资风险。

与 RISK-001 / RISK-002 / RISK-003 一致：投资风险与 Data Status 永久分离，可靠 RED 按当前有效问题最严重等级优先汇总，关键未知独立披露且绝不假装 GREEN。各依赖数据不足的规则或指标仍为 NOT_EVALUATED，即使另一条可靠 RED 已使总体为 RED。

持仓为空或规则明确DISABLED时记为not applicable并保留原因，不将无敞口强行判NOT_EVALUATED；存在适用敞口但关键输入缺失才按不可评估规则处理。所有分母为零的指标返回null/reason，不用0或除零异常伪装评估。

Data Status 不转换成风险严重度。允许 GREEN + STALE，但必须满足所有适用关键规则仍可可靠评估并显示日期；输入失去可靠性时相应规则为 NOT_EVALUATED，总体继续按上述四步决策，可靠 RED 不被未知遮蔽。INFO 是解释事项，不作为第四个投资风险等级；列表按 RED、YELLOW、INFO，NOT_EVALUATED 数据问题独立展示。

每条 finding 提供 level/module/current/target-or-threshold/reason/data_date 及输入证据。配置、债券/利率、执行约束、流动性分别评价；风险表达只要求人工检查，不发买卖指令或通知。

<a id="rc-03"></a>
## RC-03 债券现金流输入与单券指标

Requirement IDs: BOND-002、BOND-004、BOND-005、BOND-006、BOND-007、BOND-008。

需要 instrument face value/unit、币种、发行/起息日、票面利率及类型、完整付息 schedule、到期日/本金兑付、day-count、frequency/compounding、payment calendar/business-day convention、settlement/evaluation date、是否含结算日现金流、ex-coupon/不规则期/条款变化（如适用）。必须来自对应公开合同/公告证据，不对所有五类债猜同一惯例。第一版以可支持的固定利率/已知本金 schedule 建模，其他票息形式只在合同输入充分且适配验证后评价；范围仍保留五类债，不因不可计算删掉持仓。

V18 / [ACR-017 §4](changes/ACR-017-source05-normalized-quote-semantics.md)候选：SOURCE-05两侧YTM均SYSTEM_CALCULATED，不要求官方scalar；sellDirtyPrice为client buy full price，buyDirtyPrice为client sell full price，各配同券精确accepted WU-018完整BondConventionsRevision，消费既有经验证solver。mandatory包括上段完整输入，尤其maturity/coupon schedule/principal schedule/face amount/currency/day-count/compounding/settlement convention/calendar/ex-coupon/contract revision。settlement与accrued/单位转换不得猜；缺项/不可靠/求解失败返回null+NOT_EVALUATED/reason但保留合格quote，禁止current-yield简化冒充。保存ytm_value、ytm_origin、quote_source_id、quote_date、quote_side、price_basis、price_value、bond_contract_revision_id、calculation_convention_version、calculated_at。WU-018 dated facts不自动等于完整conventions；maturity由精确accepted合同富集，bondMaturityStr只original tenor。

其它来源如真实提供官方YTM，仍与calculated分开；SOURCE-05不制造官方YTM对照或official标签。估值架构仍用client sell侧（客户卖回农行），保留side/basis/as_of；若缺该侧不以client buy/均价补齐。此次不改变估值口径或计算算法，不新增WU dependency。

必须先确定 quote 是 clean 还是 dirty 及每100面额单位。dirty_per_100=clean_per_100+accrued_per_100；已是全价不得再次加息。market value=face_amount/100×dirty_per_100。若官方全价单位已确认，则可估值，即使久期现金流暂不足；若只有净价且 accrued 无法确认，净价参考可以单列，但组合可信全价/风险为 NOT_EVALUATED，不能伪装完整市值。

定义 P(y)=sum future cash flow×discount(y, schedule/day-count/compounding)。YTM 为解 P(y)=对应 dirty price 的 yield；Modified Duration=−(1/P)×dP/dy；DV01 使用相同现金流与价格口径的对称1bp扰动 (PV(y−0.0001)−PV(y+0.0001))/2，单位人民币/1bp；可展示 Dmod×MV×0.0001 的近似用于校验，不混为两种单位。付息与本金 cashflows 用本金数量缩放，最后一期 coupon+principal 不漏或重复。

QuantLib 是计算实现候选，公式定义与数据校验由此架构规定；不能把库名当作正确性证明。[QuantLib 官方示例](https://github.com/lballabio/QuantLib/blob/master/Examples/FittedBondCurve/FittedBondCurve.cpp)及[现金流接口](https://github.com/lballabio/QuantLib/blob/master/ql/cashflows/cashflows.hpp)支持所选适配方向；负收益率边界、零息、短/长首期、非交易日和报价反推必须另做验证。

<a id="rc-04"></a>
## RC-04 债券组合、YTM 控制与降级

Requirement IDs: BOND-003、BOND-004、BOND-007、BOND-008、OPS-002、RISK-003。

在同一有效 valuation context 下，w_i=dirty MV_i/sum MV_i：
portfolio_YTM=sum(w_i×YTM_i)，明确名称为市值加权 YTM，不是整个组合现金流 IRR或承诺收益；
portfolio_duration=sum(w_i×Dmod_i)；
duration contribution_i=w_i×Dmod_i，贡献百分比仅在组合久期非零时给；
portfolio_DV01=sum(DV01_i)，DV01 contribution=individual absolute DV01 / total（分母有效时）。
maturity structure 按真实 maturity date/本金分档，展示分档边界来源；coupon/principal cashflow 按合同日期聚合，保留各券来源，不等同已收到现金。

流动性状态依据已验证的公开报价可用性、双边价差和用户配置的流动性阈值/账户覆盖条件，保存依据和日期；参考报价不能证明一定可成交，缺少必要条件则该项NOT_EVALUATED，不能以无quote自动判RED。仅当来源确有官方YTM时，才与相同已知惯例calculated YTM核对；不能解释的差异标CONFLICT，保留官方原值。SOURCE-05的V18候选YTM均为系统计算，不制造官方值或将不存在的官方对照作为阻断；不擅自改报价。

所有收益率/久期必须是相同 valuation basis，不同日 observation 显式日期与状态，不假装同步。MARKET_MEDIAN 采用事先定义的同币种、同类/期限可比有效样本及最小可比数量（策略配置）；无可靠样本则该控制 NOT_EVALUATED，不自动换模式。FIXED_RANGE 使用用户版本中的区间，DISABLED 不判YTM控制。Duration target/tolerance、YTM reference/tolerance 可配置，风险约束优先于收益目标，无税务展示。

| 数据不足 | 仍可展示 | 不得推定 |
| --- | --- | --- |
| 缺官方 quote | 用户持仓/成本、合同期限/已验证cashflow，明确 MISSING/STALE | 当日市值/YTM；不能用成本当市场价 |
| 有价/官方YTM但无完整schedule | 原官方报价/YTM和日期 | calculated duration/DV01/cashflow，不用零填 |
| 缺clean/dirty/单位或应计息 | 原始价格与口径未知提示 | 可信组合市值与权重 |
| 部分券不可计算 | 单券已知指标、valid covered face/value counts及缺失明细 | 把子集加权值标为完整组合指标 |
| 合同本身可信但报价陈旧 | 未来合同cashflow；可允许明确stale估算 | 靠访问成功刷新 quote_date |
| 期限/惯例冲突 | 双方原始证据和CONFLICT | 自动挑一个凑出GREEN |

完整组合指标若任一适用持仓缺必要输入则返回 null/NOT_EVALUATED；可另给 clearly labeled covered-subset metrics，不能重新归一后伪装全组合。可信原始指标保留显示，可靠性优先于指标数量。

<a id="rc-05"></a>
## RC-05 Pending、执行约束与再平衡

Requirement IDs: CASH-002、PORT-001、PORT-005、PORT-006、EQ-008、EQ-009、BOND-007。

使用 DM-03 实际现金权重，active/pending 分开归因；Pending Allocation 的 intended_asset 不增加实际权益/债券/黄金敞口。QDII 执行受阻形成独立 execution finding，与现金/权益实际偏离可以同时展示，不修改战略目标，不豁免规则。

DCA 仅展示当前计划及约束影响；没有可自动执行订单、替代基金选择或重写计划目标的计算。Rebalance Assessment 默认半年4/10月，可配置；比较四资产、权益内部、久期/YTM、现金流与主要风险来源，按新增资金→票息/自然到期→最后已有资产的冻结检查顺序解释。输出偏离和来源，不输出强制交易。

<a id="rc-06"></a>
## RC-06 长期目标计算

Requirement IDs: GOAL-001、GOAL-002、GOAL-003、GOAL-004、CASH-004。

目标定义可修改；已知当前资产与目标资产>0时 completion=A/target，target≤0/缺失不可计算。remaining time 由用户目标日期或目标年龄/年龄基准确定，不写死40岁；生活费>0时 emergency expense coverage=Ce/monthly expense，否则不可评估。

目标关闭时不生成规划曲线，path_status=NOT_EVALUATED、reason=GOAL_DISABLED，不影响投资风险。规划是用户假设的情景，不是精确预测。架构约定年度投入按年末发生：剩余T年、年假设r、年度新增C，F=A(1+r)^T+C×((1+r)^T−1)/r；r=0 时 F=A+C×T。分数年按同一情景公式连续插值并明确“规划近似”，r>−1、T≥0、C≥0；达到/超过目标日期时比较当前资产与目标，不预测过去。按展示货币精度比较 F 与目标得到 AHEAD/ON_TRACK/BEHIND；必要收益率/投入/时间参数缺失则 NOT_EVALUATED，不能补造收益假设。

页面给 current/target/completion/remaining/path status、假设和年份路径，可叠加当时快照实际资产点但不将不同历史策略的路径拼成单条假定。目标状态永远独立于投资风险；BEHIND 不自动推荐提高风险或改资产配置。

<a id="rc-07"></a>
## RC-07 风险生命周期与重现

Requirement IDs: RISK-007、RISK-008、HIST-003、HIST-004。

每次评估追加 assessment，current finding 按 rule/scope 稳定标识并保留版本。问题解除追加 ResolvedRiskEvent（MARKET_RECOVERED、ACCOUNT_UPDATED、STRATEGY_SUPERSEDED 等明确原因），风险页可查看历史，半年/年度报告引用原记录。不建邮件/SMS/App/微信推送。

完整实际输入、manifest、strategy 和 calculator/rule version 相同且可取得时，纯计算结果必须可复现。历史产物 integrity 则由自足 payload/manifest/hash 保证，普通 GC 后不保证每条旧行情/body 仍可用于完整 replay；需要精确重放必须显式 pin 全部依赖。缺原输入时标 replay unavailable，不替换历史输入。源修正或算法修正生成新 run/amendment，不删除旧评估。计算错误只影响对应 metric/dependency，记录健康错误与 NOT_EVALUATED，不回退到隐藏GREEN。

cleanup 不能触碰 RiskAssessment/ResolvedRiskEvent 或 snapshot/report/amendment 历史。删除旧无用数据失败只改变 maintenance health，不直接改变双状态；误删必要依赖则是 integrity failure，按 [ACR-08](changes/ACR-001-market-data-rolling-retention.md#acr-08-配置后台任务与失败) 停止受影响清理/发布并处理。
