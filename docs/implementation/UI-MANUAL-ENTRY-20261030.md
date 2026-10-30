# 新增基金与债券的简化录入

Owner要求新增基金只确认代码、份额、权益桶、基金总价与持仓收益，由系统推算成本；债券填写代码、成交份额、单价与总价，允许乘积与总价有差额，成本以交易总价为准。Owner另行明确每份面值100元、单价按每百元面额报价。

本次采用现有确认协议上的前端录入助手。股票基金使用五项输入，黄金基金沿用固定黄金模块（原wire为module=gold/bucket=null）。总价明确标为当前持仓市值，收益可为负；成本=市值−收益，负成本、精度和溢出有具体提示。债券自动面额=份额×100，交易单价仅显示参考金额与差额，cost始终取人工交易总价，不强制乘积一致。运算全程BigInt，参考金额舍入仅供展示，不影响成本或面额的精确换算。

辅助市值/收益/参考单价仅保存在当前标签页草稿，UI明确告知用途及最终保存字段；原签名预览和保存确认仍绑定既有code/bucket/units/face/total_cost等账户事实，不新增交易流水或历史报价字段。草稿关闭重开可在本标签页恢复，刷新不承诺持久保留；不写localStorage/sessionStorage。原REVISE、在途、定投、高影响确认、幂等与未知结果原body/key恢复保持。Owner100元授权仅用于新的CREATE录入，不推改旧历史单位。后端、DB、迁移及备份schema保持。

新增组件用例先11项RED，最终112项相关验证、类型检查和生产构建通过。编译包合成DTO桌面/390px验证股票/黄金/债券三模块，3次preview/0次commit；验证参考10012.34与实际10012.35有差额时，cost仍为10012.35。截图已检查，手机截图等待drawer宽度过渡完成后采样；无真实凭据或个人金额读取，没有重跑全量或加密恢复。

代码main `999d73b7895b43f14bb6b8b0d70f07ee8af841c1`，独立[manifest](evidence/UI-MANUAL-ENTRY-20261030/manifest.json)和[运行地图差异](evidence/UI-MANUAL-ENTRY-20261030/runtime-map-amendment.json)绑定新包。仅新增静态目录并精确替换Caddyroot/短暂重启既有Caddy，保留原a22/RC9ff与此前UI目录；web/scheduler、原ACL/TLS/证书/代理、预算、停止保护和S/E保持，不自动撤STOP。

**已实际部署到测试网站，三个入口的公网HTTPS文件回读通过。** 2026-10-30T11:49:18.879139+00:00 完成精确切换，四个发布文件SHA与受审包吻合，匿名API仍拒绝访问（403）。stage/配置校验/部署控制器均exit0，真实内核预算和三进程组排空已核对；仅Caddy更换PID，web913664、scheduler913713与generation22租约保持。[实际部署证据](evidence/UI-MANUAL-ENTRY-20261030/actual-deployment.json)。 后继metadata main以真实回执和相同runtime树/受审blob绑定，不预报未来SHA；正式40/44、WU042待验收，来源与监测开放问题不因本UI调整结案。

本地定向报告、合成截图、独立审查和实际回执在 `D:/Asset Manage/pam-manual-entry-20261030/`。
