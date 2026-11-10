# 农行日期选择修复与发布观察 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 修复已确认的农行日期控件解析缺陷，发布后以原自然调度的真实报价、入库及只读页面投影确认恢复。

**Architecture:** 保留现有沙箱浏览器、受控单POST、银行/日期/原文/发布事务和有界诊断。只兼容官方日历裸中文月份并把年月识别限制在已观察的头部两个字段；运行包显式绑定和原封签继续执行。仅前移scheduler角色，其他角色和静态UI保持。

**Tech Stack:** Python/Django、CDP管道、Node内置VM回归、离线Edge DOM验证、既有systemd用户服务。

**Spec:** `docs/superpowers/specs/2026-11-10-abc-quote-diagnostics-design.md`；Owner新增指令为“从专业人士角度解决这个问题，并监控发布之后这个问题是否解决”。

## Global Constraints

- 不重跑全量、不关机、不新增来源/永久作业/费用；原额度、排期、失败、数据库结构、设置及试运行S/E保持。
- 官网已由Owner截图确认11-10有报价；自动采集结果单独取真实证据，不能以截图补造自动入库成功。
- 新主机动作以独审精确清单串行执行；所有历史controller/诊断不得重放。
- 不输出个人金额、凭据或原始行情；页面源代码仅私有保存作技术分析。

## Review Focus

- 中文月缺“月”字、12个月及年/月头部顺序。
- 时/分/秒不能冒充月份，错误年月及多日期格必须拒绝。
- 当前quote闭包必须实际使用新包，不能只证明文件已上传。
- 发布自然drain、真实租约fencing、异常收尾和其他角色/UI不被改写。
- 页面能选日期仍不代表报价成功，必须跟踪实际响应→原文→正式发布→当前报价读取。

### Task 1: 当前UI根因证据

- [x] 新独审一次零POST受限UI观察，保留1280父子资源与生命周期安全空档；observer不连SQLite。
- [x] 20秒DATE_PICK后确认可见complete iframe，头部为“十一”“2026”，10日Wselday存在，旧helper返回null。
- [x] 核对真实浏览器查询调用链；普通匿名GET返回nginx默认页仅作为无效源码输入保留，不据此更改报价契约。

### Task 2: 最小修复与定向验证

Files: `backend/pam/market/quote_navigation.py`、`backend/tests/collector/test_quote_calendar.py`。

- [x] RED：执行生产JS，16个反例失败、18通过，复现裸月拒绝及时钟误配。
- [x] GREEN：固定裸中文1–12映射、允许可选“月”、只核对前2年月字段且各唯一匹配；保留确切日/唯一有效格。
- [x] 5个相关文件56 PASS；离线真实浏览器复现旧失败、新代码点击10日，并拒绝时钟误配，无来源HTTP。
- [x] 独立源码审查无P1/P2。

### Task 3: 精确scheduler发布

- [x] 同已核8ffe420包逐字复用未变文件，只更新导航文件与source/manifest；scope/entry/资源不改，提交索引与进度。
- [x] 新操作与新UUID独审后create-only staging，原生实际handler闭包及helper内容验证；不执行旧controller。
- [x] 暂停原维护timer、自然drain并fence当前scheduler，切换仅该unit；按实际旧租约到期启动，恢复原timer，核DB与服务。
- [x] 任一不明失败保留证据并按独审精确收尾，不擅自撤STOP或补抓。

### Task 4: 发布后当前任务内观察

- [x] 只读观察发布后的原合法ABC槽，不另建自动化、不手工补槽；核同一次run/attempt/slot。
- [x] 核报价请求/响应及完整校验、正式publication、业务日11-10推进、当前报价与Owner只读API实际解码；历史失败保留。
- [x] 再观察下一原轮次确认稳定成功/真实UNCHANGED；若仍失败按新阶段证据继续定位，不凭进程正常结案。
- [x] 推送main并更新项目进度、PROJECT_CONTEXT、私有账本和当前override；40/44/WU042/Gates/S/E不变。


### Task 5: 自然轮发现的实际存储阻断

- [x] 13:30原槽真实响应226条，日期修复已生效；RAW_ARCHIVE整轮FAILED保留。
- [x] 不重抓，调用生产只读_audit_locked确认仅2个历史UNTRACKED文件，无缺失PRESENT或权限异常。
- [x] 闭集存储/锁typed诊断RED/GREEN，60项相关定向通过，源码独审。
- [x] 新精确独审操作在既有storage_lock内验证0引用/内容SHA、同盘noreplace/fsync隔离保留两文件；不删除、publish/reconcile或DML。
- [x] 只前移scheduler安全分类；其余角色/UI保留。
- [x] 观察后续原合法槽真实正式入库、再观察一轮，校验API/前端投影，记录实际局限。


### Task 6: 准入只读锁竞争与精确保护恢复

- [x] 保留R2控制器DONE后实际scheduler读锁退出/STOP，按运行结果失败记账。
- [x] guard全只读边界真实SQLite_BUSY/LOCKED最多3次重检，68相关定向含实际临时独占锁/STOP/到期变化，独立源码审查。
- [x] R3仅初始STOP完整身份归档一次，停态native15handler/实际guard/生产bodyaudit、只scheduler包前移、3core5timer/新lease108/90秒/独审实际通过；新STOP始终保留。
- [x] 14:30真实PUBLISH失败保留；修复后15:30/16:30两个原自然轮的正式publication/业务日/当前报价通过。
- [x] 安全空档中的真实web首屏只读DTO与前端解码；不声称登录HTTPS完整E2E。


### Task 7: 原自然轮发现worker发布语义键错误

- [x] 14:30原失败保留；226条/原文真实落库，PUBLISH无正式snapshot。
- [x] 独审定位price_basis KeyError，RED2/132定向，固定单位只用于worker键且不改manifest。
- [x] 新UUID仅scheduler包发布，实际collector.quote_store.publish方法封签，90秒跨心跳及末次DB后健康复核。
- [x] 后续两个原合法槽正式publication/业务日推进、真实首屏DTO与解码，旧失败不重写。


最终验收以736修复后的15:30/16:30两个原自然槽为准，先前13:30/14:30失败保留；未移动作业槽/额度或S/E。132相关定向、两正式入库与两实际首屏解码通过，完整浏览器/自然UNCHANGED/备份和正式WU/Gate不在本次通过结论内。
