# 总览展示简化

Owner讨论后明确授权：总览完全隐藏“估值与策略口径、数据依据、目标假设与口径、技术依据”四类入口及“数据·字段状态未提供”标签。MetricValue、FindingsTable采用可选compact展示，DataStatusBadge仅抑制null状态标签；默认不变，只有总览显式启用。

总览不再渲染指定详情；指标数值、真实零值、缺失“—”、实际数据日期、中文无法评估原因及STALE/MISSING/CONFLICT均保留。目标启用时保留基于当前策略假设计算的短说明；月度图表、数据表和未指定的历史折叠内容保留。其他页面继续显示原详情及字段状态兜底，没有改写DTO或后端数据。

新增集成回归先1RED/4PASS，最终64项相关单元、类型检查、构建及5项编译包浏览器用例通过；桌面1440px和手机390px截图核对通过，自动60秒GET和其他页面默认展示保留。浏览器使用合成数据；没有读取真实个人金额、凭据或操作个人事实，没有全量重测。

新静态包已真实部署，仅CAS前移Caddy静态根并重启Caddy。web与唯一scheduler PID、lease26、13项unit及原限制、profile、原S/E保持；三个控制/验证工作组已排空。九个页面及四个文件公网TLS、大小和SHA逐项一致。原唯一pam观察任务仅更新最新UI指针并回读，名称、计划、状态、目标、quiet及原weekly driver保持，未运行driver/crypto或来源作业。[实际证据](evidence/UI-OVERVIEW-CLEANUP-20261031/actual-deployment.json)。

正式仍40/44、WU042 IN_TRIAL_ACCEPTANCE_PENDING。原来源/监测/备份整体问题与剩余验收不因页面简化关闭，原观察期和自动刷新行为保持。已打开的页面需刷新一次加载新静态版本。
