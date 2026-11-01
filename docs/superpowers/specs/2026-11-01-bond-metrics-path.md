# 债券公开资料到计算结果的路径

Owner已批准继续打通上轮说明的现金流、规则映射、YTM/修正久期/DV01、持久化和展示路径。复用Django/SQLite、Decimal及现有债券计算模块；不重新全量测试，不改个人成本或持仓，不重抓已有147只资料。

公开报价继续保留银行、买卖方向、全价和真实报价日期。计算输入绑定不可变报价、基础资料、原文哈希、版本化计算口径与实际计算时间；新结果单独持久化，不修改已发布报价的旧YTM字段或历史估值。已存原文先解析并交叉验证付息周期（月）、票息小数单位、起息/到期/付息日期及本金；不把贴现发行金额、参考收益率当成到期本金或当前报价YTM。

仅对可证明符合已支持口径的固定利率/贴现现金流计算；日期、金额或规则有冲突时返回逐项具体原因。计算数值标明系统计算及价格日期，资料不提升为生产准入或完整法律合同认证。所有类别的字段覆盖与拒绝原因都必须用真实原文核对，不以统一false或固定缺项列表代替。

公开报价计算结果属于行情数据，按现有行情备份闭包保存；持仓估值仅引用当次捕获的结果并按持仓面额换算，保留输入保护和历史可重放性。组合YTM、久期、DV01复用既有聚合定义；不把有结果的子集冒充完整组合。先实现纯计算与资料适配，再接持久化、原调度、捕获和页面。不得在GET中采集、估值或写库。

原六作业、source范围、月窗S/E、预算和费用保持。线上前移使用最新Caddy和前端交接，串行部署、原始失败保留、精确代码及现场操作先独立审查。只做影响到的计算/持久化/备份/读取测试。新规则的依据和未证明部分必须具体记录，不能为了显示数值补造日期、频率、结算或偿还本金。
# Verified source semantics and model boundary

- Retained ChinaBond detail renderer SHA256 `51fae21a0fb3370edde1b183a10f3bdc71ae98e1a6efedfee8ec04cd31f8d1fe`: payment period is months, coupon is a fractional rate, `prcpl` is remaining principal and can be an issue value on discount bonds. Raw scheduled dates must match an explicit regular contractual grid.
- [ChinaRatings method manual](https://www.chinaratings.com.cn/upload/docs/2024-12-05/doc_8611733369236.pdf), SHA256 `5543b6717f40a467030b23ed7a687b6cc346118cf26ceae2ab0f683e4f75556d`, PDF page24 visually checked. This implementation uses periodic cashflow discounting, simple yield for short discount/annual final periods, **analytic** modified duration and **symmetric1bp** DV01. It does not assert equality with the manual's separate100bp approximate duration product.
- [ABC T+0 description](https://www.abchina.com/cn/aboutabc/nonghzx/newscenter/201807/t20180711_1521811.htm) supplies the quote-date settlement convention for this scoped estimate; contractual dates are unadjusted and actual holiday settlement is not asserted.
- Exact discount-code redemption references: [2604103](https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202609/t20260921_2677807.htm), [269955](https://ewealth.abchina.com/bond/knowinfo/FundBulletin/202609/t20260902_2667863.htm), [269968](https://www.abchina.com.cn/cn/PersonalServices/SvcBulletin/202610/t20261028_2692137.htm). Each supports face100 repayment on its specific date. These facts are not extrapolated to future discount issues.
- Missing optional-feature text is not proof of no legal option. A disclosed option/perpetual/installment/irregular schedule is rejected; every displayed result remains `REFERENCE_PLAIN_CONTRACTUAL_DATE_ESTIMATE`, legal effectivity UNKNOWN.
- The frontend's separately authorized top-up work requires persisted unrealized P/L and return: market value minus confirmed total cost, divided by positive total cost. Preserve actual transaction total as cost; never replace it with quantity×price.
