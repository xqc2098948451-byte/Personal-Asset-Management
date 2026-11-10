# 农行报价诊断测试版

Owner要求仅先在农行报价形成测试版；不扩展其它来源，保留原额度、排期、交易日历、失败与试运行S/E，不重跑全量或关机。

更新事实与执行结果分开：完整有效响应及同银行/查询日期绑定才可判断本次无记录；同日完整报价集也比较价格等字段。超时、访问限制、响应格式/身份校验、浏览器、网络及数据库失败分别记录，不凭超时推断官网没有信息。空结果保留旧报价，不生成虚构标题、DateBinding或报价快照。

每轮诊断仅SOURCE05，按实际JobRun/attempt/slot关联，原子进度与不可变终态各≤16KiB、≤32阶段；不保存口令、原始响应或个人金额。损坏、缺失、旧轮记录均不能冒充本轮成功。原文仍经原安全校验、不可变证据与发布事务。无新增数据库迁移、第三方日志服务、永久作业、额外请求或清理。

Owner API `/api/v1/bonds/quote-diagnostic/`只读；债券页显示简短更新判断、结果、原因及可展开阶段。系统监控不再把真实报价失败原因覆盖成“资料阶段未观察”。其它来源保持原规则。

实现阶段完成82项后端、52项前端定向及类型/build/lint；Windows平台拒绝不能证明POSIX物理归档。随后两个新入库场景已在隔离Linux验证通过，实际发布见下方；原合法自然槽现场验证单独记录。

新私有证据入口：`D:/Asset Manage/pam-abc-diagnostics-20261110/`。实现、部署、来源成功分开更新；正式40/44，WU042 IN_TRIAL_ACCEPTANCE_PENDING，原S/E不变。


## 实际发布

source `8ffe4205b32e4e5489ae4e1498e6c8bfe7f0cc2e` / manifest `b2c3e9dcb22377108096f491e0835675fd40be0c1182c25e688c326e4431e60c` 已通过 dbc992 精确操作发布。七角色与UI前移，最新当天监控改动保留；原生证明实际报价闭包中的collector/capture及方法来自新包，旧sealed检查仍执行。

82项相关后端、额外1入口绑定、52项前端、类型/build/lint/索引，以及2项隔离Linux物理存储测试通过。原9d078临时测试单元的目录读取被拒绝，未启动控制器、未切业务；该失败保留。修订隔离仍实际拒绝IPv4/IPv6 socket，未改服务器全局权限；具体旧上下文拒绝机制不冒充已确定。

实际3core/5timer/lease105、DBok/FK0/STOPfalse，16条严格HTTPS/hash/auth路径及实际诊断API的前端解码通过；独立实际集成无未解P1/P2。当前11:30旧轮没有新日志，UNKNOWN为正确表达。下一12:30原自然槽待验，不加抓、不把测试PASS当真实来源成功；其它来源与原备份UNKNOWN保持。

诊断进度与终态各≤16KiB，两份合计最多32KiB/轮；按9轮/日31日约8.8MiB，不新增自动清理。原计划“每轮16KiB”按文件上限修正，仍在既有存储预算内。

实现/部署/来源验收分别见[脱敏证据](../evidence/abc-quote-diagnostics-20261110.json)。

## 原12:30自然槽现场验证

2026-11-10原12:30槽、attempt1、generation105实际运行一次，约69秒后JobRun为FAILED/SOURCE05_UI_TIMEOUT。诊断记录从ADMISSION、BROWSER_START、DNS、CDP_SETUP、NAVIGATE、BANK_SELECT、DATE_SELECT推进至DATE_PICK，终态SOURCE05_UI_CAPTURE_TIMEOUT。报价查询request_sent=false、response_received=false、query_verified=false，因此更新状态为UNKNOWN；不声称官网未发布/没有新信息，也未确认更深层的控件故障原因。

同轮API与原始诊断、SQL JobRun的run/attempt/UTC槽和查询日已交叉核对，实际前端TypeScript解码通过。仅1个原定采集机会，无额外HTTP/重试；旧229只458侧报价保留，最新报价业务日仍2026-11-06。只读观察无业务DML。最终3服务/5timer、租约105、DBok、STOPfalse，原估值自然槽持续成功；独立monitor仍UNKNOWN，备份原失败保持。

**本次完成的是农行诊断试点的实现、发布和现场验证；新报价获取仍失败。** 下一切入点为日期选择控件/页面交互，未在本任务额外抓取或扩大修复范围。其它采集器不推广；其它WU、正式Gate和试运行月窗不变。
