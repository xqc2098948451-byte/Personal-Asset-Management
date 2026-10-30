# 债券已采集资料展示修复

现场只读核对：SOURCE06七只债券的已接受披露资料已入库，但原债券页只展示持仓和SOURCE05报价，且内容依赖当前估值。SOURCE05在北京时间2026-10-30 19:00采集失败，目前已接受报价0只；20:00的SKIPPED_CALENDAR不能覆盖此前真实失败。SOURCE06最近收据因每日预算跳过，不能据此清空17:00成功入库的七条资料。

新增Owner专用GET `/api/v1/bonds/market-data/`，只读既有公共市场表与固定数据根下受验证的来源收据，独立于账户和估值；沿用原认证、会话和禁止缓存规则。页面新增“已采集债券资料”，列出代码、名称、发行人、类型、披露票面利率、兑付日、披露日期、实际抓取时间、官方原文和可折叠披露字段。分开显示最近采集结果与最新调度状态。没有估值、报价失败或资料收据不可验证时，仍可展示已接受的独立披露；报告缺失标UNKNOWN，同日冲突不任选字段。报价数量仅表示已接受指针数量，不断言当前时效或本次采集成功。

披露资料不证明当前合同效力，不补算旧估值的YTM、久期、DV01或交易成本。报价故障仍开放，尚无证据确定浏览器/网络/发布的具体失败环节；不额外发起来源采集、不绕过08:00–19:00窗口或重试预算。

部署采用显式独立web扩展，封存原a22/RC9ff目录保持。新manifest绑定四个Python文件和静态包；web的ExecStart固定manifest SHA，启动先验证扩展文件与原RC实际文件，使用同一Waitress解释器、原环回监听和代理参数，保持原production设置模块与ROOT_URLCONF原值，仅对精确新路径使用逐请求URLConf加入这一个Owner GET。原端点继续使用旧handler；新代码不冒充旧RC的一部分。仅web启动入口、静态root和相应观察器精确pins前移，原环境文件、WorkingDirectory、预算、TLS/ACL、OnFailure、scheduler及租约、数据库schema、来源/备份周期和原S/E保持。监测timer只在计划切换期间暂停并在成功后恢复；已有监测自然排空，不强杀。不自动撤销任何保护STOP，不重复加密恢复或全量测试。

定向验证：5项新API用例通过，33项既有债券合同用例通过，8项债券UI用例、类型检查、生产构建和编译包桌面/390px合成浏览器通过。7行资料在无估值的场景可读，失败提示可见，浏览器0次非GET。真实部署、校验和切换均已通过，详见下方回执。

正式40/44、WU042 IN_TRIAL_ACCEPTANCE_PENDING，原来源/监测开放问题、Gate5/8/9和WU039/043/044不因本修复结案。原S2026-10-29T16:08:51.590327Z、E2026-11-29T16:08:51.590327Z不变。私有定向证据位于 `D:/Asset Manage/pam-bonds-display-20261030/`。

首次现场部署在停止网页前的校验阶段失败；三个既有服务与STOP状态保持。一次有界只读诊断确认原settings.py只接受production模块，已撤除额外settings模块，改为保留原production设置/全部middleware的逐请求路由扩展。失败原回执保留，后续采用新代码与独立R2控制目录，不重放旧attempt。新增3项启动/路由验证与5项API验证通过，R2现场通过的独立回执见下文。

实际完成于 2026-10-30T13:16:20.178963+00:00：独立扩展与静态包已部署，[manifest](evidence/UI-BOND-PUBLIC-DATA-20261030/manifest.json)、[运行地图差异](evidence/UI-BOND-PUBLIC-DATA-20261030/runtime-map-amendment.json)及[真实部署证据](evidence/UI-BOND-PUBLIC-DATA-20261030/actual-deployment.json)绑定代码 `b69d89ceaec2f3ebc4380cb4b9c344c8576c19cd`。现场只读接口确实返回7只披露资料/0只已接受报价；SOURCE05 FAILED保留。三个静态文件公网TLS/SHA、新Owner API匿名403均通过。新web/Caddy生效、原scheduler913713/lease22保持，监测timer已恢复；三个临时进程组均排空，STOP未被创建或撤销。未来观察器仅web单元pin前移，pam自动化仅更新prompt，原周一09:00/ACTIVE/target/quiet保持，本次未运行weekly或crypto。
