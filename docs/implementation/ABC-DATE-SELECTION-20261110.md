# 农行日期选择修复

Owner要求专业修复、发布并观察真实调度，不全量、不关机。base15bfbf0；实际仅scheduler已发布128928c/f6944078，其他六角色与UI保持8ffe420/b2c3e9dc。

一次独审零POST观察在实际主机的04:54:16–04:54:44 UTC执行；安全空档248秒、距上一槽51秒，原服务/库不改。DATE_PICK20秒后iframe可见、可访问且complete，月/年头部值为“十一”“2026”，目标10日Wselday存在。旧guard只接受“十一月”/数字，实际返回null。旧代码还扫描时钟字段，数字时分秒可能误充年月，构成另一个误选风险。

修复只改年月header片段：支持固定裸中文1–12及可选“月”，只认头部两个字段，年/月各唯一匹配。确切日、可见iframe、禁other/invalid/disabled和唯一日期格原样保留；银行及受控POST不变。

新增JS回归RED16失败/18通过，修后与现有导航/诊断/入口/空查询合计56 PASS。离线真实Edge使用现场DOM布局复现旧拒绝、新代码点击正确日期，时钟误配被拒绝，0来源HTTP。独立源码审查无P1/P2；这些不是现场报价成功。

两次不同网络位置的单次普通匿名HTML GET均返回nginx默认页（735B/665B），只作为无效源码输入留存，不判为官网无报价或契约已迁移。真实浏览器代码触发链已核对原报价端点和7字段未变；不重试旧GET或旧观察操作。

计划仅前移scheduler及其受控worker包，不改其余六角色、Caddy/UI、数据库/设置/定义、日常预算或S/E。精确原生发布已完成，后续两个原自然轮次待验。实施入口：[计划](../superpowers/plans/2026-11-10-abc-date-selection-fix.md)。私有证据：`D:/Asset Manage/pam-abc-date-fix-20261110/`。

新独审代码文本观察已在另一唯一operation完成，0POST/SQLite/发布；queryByForm仍调用原`/dbiw/getCashAndNewIssueBondQuotation`、原7个字符串字段，营业网点bootstrap才用BjcxServlet。未改变接口/请求权限，不据无效普通GET扩大契约。


实际发布：operation5f7865bd-2cc1-47e0-9b01-b2da7e22964d，05:22:46UTC completed/DONE、独立收尾NONE_COMPLETE、controller inactive0、STOPfalse。原生15handler实际闭包通过（0来源HTTP/0应用DML）；仅scheduler unit变更，租约106，3core/5timer/DBok/FK0、定义/设置/结构/预算/其他角色/UI/Caddy均保持，独立实际集成审查通过。监控overall/backup UNKNOWN及旧daily FAILED原样保留。只读观察13:30/14:30两个原槽，不手工加抓；当前仍DEPLOYED_NATURAL_COLLECTION_PENDING。


13:30原自然槽（run134436ef/attempt1/gen106）选择日期用时约0.12秒、取得200响应226条并核验查询绑定，说明DATE_PICK修复生效；RAW_ARCHIVE失败，正式publication0、当前报价仍11-06，整轮FAILED不可计成功。实际生产_audit_locked只返回两项UNTRACKED_BODY_INTEGRITY_FAILURE（两历史文件合计17489B）；目标原文以PREPARED保留，没有RawMarketEvidence，未重放publish/reconcile。补充BODY_ROOT_INTEGRITY_STOP/BODY_COORDINATION_BUSY/PersistenceBusy安全分类，RED3失败、修后五相关文件60PASS、源码独审无P1/P2，本地未发布。精确两文件同盘可逆quarantine待独审执行；不删除、不放宽全局审计、不改库/原失败/来源额度。


两精确孤立文件于05:43:19UTC同盘原子隔离，全部17489B及inode/hash保留，0删除/DML/HTTP，独审实际通过、原文audit空issues。诊断包bd5670f/3f29ce62随后仅scheduler前移；controller05:47:09 DONE，但scheduler05:47:03在只读准入guard→calculation_closure_scope.require_live_setting查询SystemSetting遇真实sqlite/django database is locked退出1，OnFailure产生SYSTEMD_STOP_REQUESTED并停止3core。此结果不能视为整体验收通过。STOP SHA46314d1457970f5bbd5f652492dda9fb93d603db446fd93dbcc2bb1615e843fa保留。最小修复仅对guard完整只读边界真实SQLite_BUSY/LOCKED外层最多3次重核、重新取时间/关闭旧连接，atomic内、非锁和规则错误立即失败；RED2失败、65项相关定向通过，尚未发布或恢复。


R3恢复实际06:04:53UTC完成：只归档精确初始STOP一次（完整identity保留），新STOP绝不撤回；scheduler21811a9/c8e15e11、其他6角色/UI8ffe420不变。实际guard完整校验、生产bodyaudit、15handler/1变更模块均通过，3core/5timer、lease108、DBok/FK0、90秒跨心跳检查与末次慢检查后的健康再采样通过，独立收尾NONE_COMPLETE/controller inactive0/STOPfalse。后续独立基线06:06:56仍正常，原自然valuation06:03成功；保护期间MISSED_SLOT保留不补。HTTPS200/TLS且旧index55dcc哈希匹配、匿名API403。相关68定向含真实SQLite锁竞争通过。只读当前前台观察14:30/15:30两个原槽；原13:30FAILED与R2晚STOP保留，不把恢复完成等同报价入库成功。备份仍UNKNOWN/dailyFAILED；正式40/44、WU042与S/E保持。


14:30原槽105fdc0f/gen108取得226条，RAW_ARCHIVE真实成功，5ab6659b原文证据已落库；PUBLISH约0.86秒内失败，正式snapshot/batch均0，STOPfalse。独立静态与本地RED2例确认：真worker分支构造语义键，误从NormalizedSide.payload取模型默认price_basis/currency/face_unit，触发KeyError(price_basis)。修复仅以已规范化固定DIRTY/CNY/100构造该键，保留不可变manifest/字段/发布校验；新增真实worker_context的纯分支测试覆盖首发前边界和同集复用，132相关PASS、独审无P1/P2。此为本地分支证明，非真实commit_batch集成；尚未发布该修复。未运行新prewriter主机探针、未补抓或重放publication。


worker键修复已在新f3a5b4f0操作于06:49:56UTC完成：仅scheduler736cd30/187f3af4，实际collector.quote_store.publish方法与候选文件同一，native15handler/guard/bodyaudit通过；13样本114.8秒，末次slowDB后健康复核，lease109/3core5timer/DBok/FK0/STOPfalse及finalizer NONE_COMPLETE/controller inactive0、HTTPS200/TLS/旧UI55dcc通过，独审实际集成通过并已登记新角色、释放协调窗口。当前前台等待15:30/16:30原自然轮，真实commit_batch/publication/业务日/当前首屏解码仍PENDING；不手工抓取/重放，旧失败和备份UNKNOWN保持。


15:30原槽12ed5599/gen109/attempt1整轮SUCCEEDED，226只/452侧正式303d2f9e snapshot/e7cfd0b4 publication，87ede7bc原文，业务日11-10。当前231只含5旧fallback不假更新。真实现行web8ffe serializer在安全空档物理RO/4秒硬限单首屏2.017秒、首屏50/50当日与前端actual TS解码PASS；不声称全分页或已登录HTTPS E2E。16:30原自然槽前台等待中，不提前两轮通过，旧失败/备份UNKNOWN保持。
