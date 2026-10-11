# ADR-005 Charting

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `ACCEPTED`（ARCHITECTURE_BASELINE_V1的选择已通过架构评审；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权）

Requirement IDs: UI-002、UI-004、BOND-004、GOAL-002、HIST-005。

## Choice

Apache ECharts6，Vue内受控wrapper按已计算DTO绘制line/weight/期限贡献/cashflow/目标图，搭配文本表格替代与ARIA描述。

## Alternatives considered

Plotly.js；Chart.js；Vega-Lite；React专用Recharts。

## Why chosen

同一库覆盖金融Dashboard需要的常见图形，无交易盘口需求；前端统一主题与数据日期，不需要Python服务生成每张交互图。

## Trade-offs

bundle与配置复杂度高于简单Chart.js，需要按需构建、resize/dispose和可访问性测试。不能让图表库补齐null/重新定义金融口径。

## Migration difficulty

低到中。内部ChartData contract将库隔离，替换图表需重写wrapper/交互/截图测试，但不触碰server计算或历史事实。

## Evidence and validation boundary

[Apache ECharts官方](https://echarts.apache.org/en/index.html)。

官方资料仅支持技术候选方向，本阶段未安装依赖、验证整套兼容性或通过运行验收；未来锁定维护版本并完成[测试与本地Gate](../10-testing-strategy.md)。产品规则、历史事实和服务器九级Gate不随技术选择改变。
