# 农行报价修复与发布验收（2026-11-10）

本次修复已发布，修复后的两个原定自然轮次、正式入库、真实服务器首屏投影及前端解码均通过。仅scheduler运行包为`736cd306e4877fab9d281ab1e09b5483a37b98fe` / manifest `187f3af4ed766716278cf3d2abfacf7f104f7779ce0ab39d0f5f4cf5f8ec354e`，generation109；其余六角色与UI保持8ffe420/b2c3e9dc。

| 北京时间原槽 | 实际run | 官网行数 | 正式买卖侧 | 结果/业务日 | 实际首屏/解码 |
|---|---|---:|---:|---|---|
| 15:30 | 12ed5599… | 226 | 452 | SUCCEEDED / CHANGED / PUBLISHED / 11-10 | 50/50当日，2.017秒，PASS |
| 16:30 | 204d7693… | 220 | 440 | SUCCEEDED / CHANGED / PUBLISHED / 11-10 | 50/50当日，2.068秒，PASS |

两轮均为attempt1、同一109代次，无手工加抓、补槽或发布重放。第二轮当前库存231只：220只为16:30新轮，6只保留当日15:30报价，2只保留11-06、3只保留11-02报价。旧日期未改成今日，231不代表本轮官网返回231只。

## 根因与最小修复

- 日期控件：现场头部为“十一”“2026”，旧代码只认带“月”或数字，并误把时钟字段纳入年月扫描。固定1–12裸中文/可选月，只识别两个年月头部，确切日期格及银行/POST契约保持。
- 原文存储：全局审计发现两历史UNTRACKED文件、合计17489B，均内容hash有效但0引用。独审后在原storage_lock内逐项身份/hash/引用复核、同盘NOREPLACE+fsync精确可逆隔离，内容/inode保留，删除0；不放宽审计或重放旧发布。
- 准入读锁：R2启动后真实SQLite读锁导致scheduler退出并保护停止。仅全只读guard对原生BUSY/LOCKED最多3次完整重核；atomic内、非锁/规则错误及持续锁仍立即失败/保护，不扩大业务请求重试。
- 正式发布：真worker把模型默认的price_basis/currency/face_unit误从NormalizedSide.payload读取，KeyError(price_basis)使事务中止。仅语义键使用已限定DIRTY/CNY/100，不增加manifest字段或更改金额/校验/发布规则。

最终132相关定向通过；新增两例先RED复现KeyError后GREEN，覆盖worker首发前分支和同集复用。该本地分支测试不冒充物理发布；两个真实自然槽的confirmed batch、receipt、raw、snapshot、publication及current指针提供实际commit_batch证据。独立源码、精确控制、运行恢复和最终集成审查均通过。

## 发布与验证边界

新f3a5b4f0操作于06:49:56UTC完成；实际collector.publish方法封签指向新包，15handler/完整guard/bodyaudit通过。13心跳样本跨度114.8秒，末次慢DB检查后再次核健康；3core/5timer、109租约、DBok/FK0、STOPfalse、controller inactive0/finalizer NONE_COMPLETE。

两次真实现行web serializer均在安全空档以物理RO/query_only/DEFERRED单首屏读取，事务硬限4秒、总进程25秒；输出实际前端TypeScript解码通过，额外来源HTTP和应用DML均0。维护在途的--check拒绝未执行投影。未进行全分页或已登录HTTPS端到端测试；两轮均CHANGED，未取得自然UNCHANGED现场样本。

最终HTTPS200/TLS、原UI哈希与匿名诊断403通过。独立主机monitor于08:34:04UTC报告数据库OK/完整性PASSED/租约CURRENT/TLSALIVE，新报价后08:33自然估值SUCCEEDED。

## 保留事项

原13:30 RAW_ARCHIVE失败、14:30 PUBLISH失败及R2晚STOP不改为成功；保护期间漏槽不补。原初始STOP归档、两孤立原文隔离和全部失败证据均保留。原报价端点/银行/额度/排期/定义/设置/数据库结构/资源/S/E均不变。

备份仍UNKNOWN/dailyFAILED、LOCAL_ONLY，旧weekly驱动HOLD，其它来源及完整浏览器/独立备份验收分别跟进。正式40/44、WU042 IN_TRIAL_ACCEPTANCE_PENDING；未自动完成WU039/043/044或正式Gate5/8/9，不全量、不关机、不延期或部署生产。

仓库证据：[脱敏验收](../evidence/abc-date-selection-20261110.json)。私有精确回执：`D:/Asset Manage/pam-abc-date-fix-20261110/publication-repair/`。原失败与两最终自然槽分开保存，两个前台observer均自然结束。
