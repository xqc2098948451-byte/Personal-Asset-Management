# 策略校验的具体字段提示

Owner反馈策略预览失败只显示笼统提示。已确认后端`schema._validate_controls`拒绝同时填写修正久期目标与区间，`service._candidate`统一转为INVALID_STRATEGY_SCHEMA，原页面将其泛化而未指出字段。

本次仅改前端：复用既有逐字段类型/单位/范围检查，按现有后端规则提示上下界与合计可行性、久期二选一、YTM模式、数据新鲜度、再平衡周期和年龄基准配对。错误显示于字段旁，顶部清单可以定位；点击预览后自动展开出错区域并聚焦首项，修改后重新核对。保留输入，不自动清空、纠正配置或保存策略。可空中位数参考、交易日日历和目标附加项仍允许留空；合计使用精确整数，月份排序使用副本。未知服务端拒绝明确说明未返回具体字段，并提供受限请求编号。

后端预览、完整摘要、确认、签名和幂等保存保持原样；页面检查不替代服务端校验。新增用例先20项RED，最终82项相关验证、类型检查及生产构建通过；生产包合成DTO浏览器验证桌面/390px、错误展开与聚焦、修正后预览通过，无真实凭据/个人资产读取或策略保存。既有列表排序用例补全合法MARKET_MEDIAN模式与完整摘要，没有削弱响应校验。未重跑全量或加密恢复。

代码main `03df3dde15518dcbe4b93304354ad6f1f0cba719`，独立[前端manifest](evidence/UI-STRATEGY-VALIDATION-20261030/manifest.json)和[运行地图差异](evidence/UI-STRATEGY-VALIDATION-20261030/runtime-map-amendment.json)绑定新包。仅新增静态目录，保留原a22/RC9ff及前一UI目录；精确替换Caddy静态root、配置校验后短暂重启既有Caddy，web/scheduler不重启，全部原预算、ACL/TLS/证书/代理与保护停止保持，不自动撤STOP。

**已实际部署到测试网站，公网HTTPS文件回读通过。** 2026-10-30T11:16:40.221101+00:00 完成精确切换，四个发布文件SHA与受审包吻合，匿名API仍拒绝访问（403）。stage/配置校验/部署控制器均exit0，真实内核预算和三进程组排空已核对；仅Caddy更换PID，web913664、scheduler913713与generation22租约保持。[实际部署证据](evidence/UI-STRATEGY-VALIDATION-20261030/actual-deployment.json)。 后继metadata main以真实发布回执绑定并证明frontend/backend/ops树等价，不预报未来SHA。40/44、WU042待验收，原S/E、来源与监测开放问题保持，不据此通过剩余Gate。

本地定向报告、合成截图、独立审查和实际部署回执位于 `D:/Asset Manage/pam-strategy-validation-20261030/`。
