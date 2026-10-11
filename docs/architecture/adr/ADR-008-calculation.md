# ADR-008 Calculation library boundary

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: EQ-007、BOND-004、BOND-007、BOND-008、GOAL-003、RISK-003。

## Choice

Python Decimal用于金额/比例/简单规划；QuantLib Python bindings受控adapter用于债券现金流/收益率/久期，DV01遵守架构1bp扰动定义，显式conventions、版本与input manifest。

## Alternatives considered

全部手写bond公式；NumPy/SciPy作为bond全套；第三方在线估值API。

## Why chosen

利用成熟cashflow/date/convention实现方向，避免自造复杂金融日期库；简单计算保持Decimal和纯函数。原始official quote与calculated指标分开，不因library名推定正确。

## Trade-offs

Python/C++ binding与平台binary需测试，浮点边界/全局evaluation date有受控串行要求；完整coupon schedule和惯例仍是必要数据，库不能补造。

## Migration difficulty

中。adapter协议稳定可换实现，须重做数值/日期/历史reproduction与版本留存；不能用当前算法覆盖旧snapshot。未验证binding兼容在未来local Gate处理。

## Evidence and validation boundary

[QuantLib官方wrappers](https://github.com/lballabio/QuantLib-SWIG)、[官方bond示例](https://github.com/lballabio/QuantLib/blob/master/Examples/FittedBondCurve/FittedBondCurve.cpp)、[cashflow API](https://github.com/lballabio/QuantLib/blob/master/ql/cashflows/cashflows.hpp)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
