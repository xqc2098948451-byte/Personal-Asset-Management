# 农行日期选择修复

Owner要求专业修复、发布并观察真实调度，不全量、不关机。base15bfbf0；实际仅scheduler已发布128928c/f6944078，其他六角色与UI保持8ffe420/b2c3e9dc。

一次独审零POST观察在实际主机的04:54:16–04:54:44 UTC执行；安全空档248秒、距上一槽51秒，原服务/库不改。DATE_PICK20秒后iframe可见、可访问且complete，月/年头部值为“十一”“2026”，目标10日Wselday存在。旧guard只接受“十一月”/数字，实际返回null。旧代码还扫描时钟字段，数字时分秒可能误充年月，构成另一个误选风险。

修复只改年月header片段：支持固定裸中文1–12及可选“月”，只认头部两个字段，年/月各唯一匹配。确切日、可见iframe、禁other/invalid/disabled和唯一日期格原样保留；银行及受控POST不变。

新增JS回归RED16失败/18通过，修后与现有导航/诊断/入口/空查询合计56 PASS。离线真实Edge使用现场DOM布局复现旧拒绝、新代码点击正确日期，时钟误配被拒绝，0来源HTTP。独立源码审查无P1/P2；这些不是现场报价成功。

两次不同网络位置的单次普通匿名HTML GET均返回nginx默认页（735B/665B），只作为无效源码输入留存，不判为官网无报价或契约已迁移。真实浏览器代码触发链已核对原报价端点和7字段未变；不重试旧GET或旧观察操作。

计划仅前移scheduler及其受控worker包，不改其余六角色、Caddy/UI、数据库/设置/定义、日常预算或S/E。精确原生发布已完成，后续两个原自然轮次待验。实施入口：[计划](../superpowers/plans/2026-11-10-abc-date-selection-fix.md)。私有证据：`D:/Asset Manage/pam-abc-date-fix-20261110/`。

新独审代码文本观察已在另一唯一operation完成，0POST/SQLite/发布；queryByForm仍调用原`/dbiw/getCashAndNewIssueBondQuotation`、原7个字符串字段，营业网点bootstrap才用BjcxServlet。未改变接口/请求权限，不据无效普通GET扩大契约。


实际发布：operation5f7865bd-2cc1-47e0-9b01-b2da7e22964d，05:22:46UTC completed/DONE、独立收尾NONE_COMPLETE、controller inactive0、STOPfalse。原生15handler实际闭包通过（0来源HTTP/0应用DML）；仅scheduler unit变更，租约106，3core/5timer/DBok/FK0、定义/设置/结构/预算/其他角色/UI/Caddy均保持，独立实际集成审查通过。监控overall/backup UNKNOWN及旧daily FAILED原样保留。只读观察13:30/14:30两个原槽，不手工加抓；当前仍DEPLOYED_NATURAL_COLLECTION_PENDING。
