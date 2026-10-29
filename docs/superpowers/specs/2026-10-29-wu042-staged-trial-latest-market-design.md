# WU042 V2：分阶段试运行与个人/最新市场备份设计

Owner 已明确要求先修订冻结 WU042，再按新方案执行。依据 UDR012/UDR013、BCR012、ACR025、IPCR022，目标 Product12/Architecture26/Plan23，Frontend4 不变。本文是工程设计，治理精确审查及发布后方可实施。当前40/44、WU042未完成、S/E=null，不重复已完成全量测试。

## 选择和边界

已讨论的两条路径是全部 G3–G7 先完成再起月，或最低运行保障先完成、其余真实验收在月内进行。Owner 本次选择后者；未完成项继续 PENDING，不能变成豁免或假PASS。个人/市场数据混在旧整库包内不满足新要求；只改TTL=1亦不足。实现选择同一一致性快照导出独立个人和最新市场组件，组合/缺市场两条恢复；保持旧v1包恢复兼容。

仅当前试运行实际启用的SOURCE01六只基金NAV进入自动最新替代；SOURCE05/06等未启用，不增加自动来源。新低频资料保留当前有效闭包。若实际库存在未支持的高频市场类型，拒绝将其归档为已满足最新策略并报告。既有正式验证/FAIL证据独立保留，原文hash/date/source审计metadata可保留，不能把所有日常旧响应换名永久保存。

保留现主机/root/用户/IP/HTTPS/ACL/500GB，无新增费用、来源、真实资产、关机。内存/CPU总1008MiB/100%，业务992/99和唯一停止16/1，代码运行时4GiB、private2GiB、free>=10GiB。备份/恢复借用scheduler配额并互斥；最小权限和无路由恢复环境不放宽。S前旧截止2026-11-04 09:10:56有效；必要schema改变先离线副本真实演练，现场只有新精确停写/保留回退/迁移清单可执行，禁止自动迁移、覆盖恢复、关闭FK、VACUUM和任意SQL清理。

## 新准入与完成

开始前真实通过：原G1/G2的精确差异兼容、分拆加密备份与新目录组合/个人独立恢复、持续备份/容量、可信监测、HTTPS登录会话/退出/CSRF/非空读写和重启持久化、共同预算/唯一停止/真实日历月期限，以及独立部署/工程集成审查。SOURCE首轮尚未披露可明确等待，数据缺失不得虚报正常。

G3六个code的两组真实推进业务日及对应估值、完整G4/G6/G7在月内实际关闭。已有子证据可绑定复用，不提前签完整阶段。最低准入通过后记录实际S/E，WU042状态IN_TRIAL_ACCEPTANCE_PENDING，仍40/44；全部WU042证据真实通过、独审及集成才41/44。到E即使未完成仍停止/report/pause，不自动续期或完成039/043/044、formal5/8/9或生产。

## 分包和恢复合同

- 同一SQLite Online Backup快照及现有body/read/backup锁，导出 `PERSONAL` 与 `MARKET_LATEST` 两个封闭版本化归档。PERSONAL包含原账户/确认/策略/估值风险/历史更正/审计和必要系统身份/版本，精确个人hash/链保持，不包含整个原SQLite、market普通表或原文。既有冻结capture不改写，新trial不建立完整历史窗口。
- MARKET_LATEST只包含每个精确source/key最新有效业务日的accepted NAV、当前低频闭包、必要证据及明确的正式保护例外。manifest列出日期向量、类型、schema/版本、文件hash/size和个人快照关联；市场缺席不妨碍个人历史独立恢复。
- 归档只允许固定表/列及有界类型数据，禁止包内任意SQL/path/import/执行代码。恢复仅新空目录、可信迁移创建的schema，保持FK和immutable guards有效，按真实依赖/事件顺序恢复个人记录；不得关闭trigger绕过归档Holding、confirmation generation、种子或PRUNED约束。若需要受控restore-insert能力，以最小限定迁移实现并验证普通运行不可使用。
- 独立个人恢复后原个人输出/原hash完整、market_state=MISSING、所有业务作业/会话禁用；组合恢复验证关联快照/当前附件及source/schema，市场缺失或跨快照组合不得伪称原始精确重放。原source日期、旧策略、个人history原件和更正链不重写。
- 复用真实age X25519公钥加密、仅恢复阶段短时测试identity。坏包/缺key/缺required body/版本不支持/目标已存在失败；原良好包保留。不要把测试钥匙或同机包称作正式独立副本。

## 更新、清理与日常运行

普通NAV运行与正式source验证窗口分开。旧validation pins不随意释放；普通运行不再无限新增SOURCE_VALIDATION pin。新数据完整有效接受、成功新估值、生成并真实校验新市场恢复附件、旧current owner退休和generation/读/备份保护全部重核后，才能调用现有qualified Observation/BodyReference删除及raw PRUNING原语。不同key、同日重复、旧日、空/部分/冲突/未来结果和失败均不构成替代。未知保护或正式证据阻断保留并显示具体例外，不能声称全体数据只剩一天。

市场包替换是封闭的 `MARKET_LATEST` 两阶段协议：先发布并验证新current，再退休旧包；绑定旧新identity/manifest/hash/路径/restore proof，崩溃或IO失败保留上一良好代。个人恢复点不进入该自动删除入口。

每天创建一次个人恢复点，月内最多32个（起点加最长31日）；市场仅current一代，替换期间old/new两代及受保护失败staging计入峰值。个人包达到数量或总容量上限则明确失败，不能自动删个人恢复点。去重只用于完全相同个人语义hash，不能忽略新估值/风险历史。恢复检查至少起点一次真实个人/组合恢复、其后每7日一次及影响恢复的变更后一次；日常检查包hash/最近结果，故障保留证据。公钥可常驻，测试私钥不为每日加密常驻；周期恢复只使用已有获批受控单次导入，缺key报未验证不假PASS。

调度backup与scheduler互斥停止/租约自然到期/配额借用/恢复。每天自动加密无需私钥，周期恢复的key可用性和容量必须在准入清单中明确落实；未落实不得声称持续备份就绪。好包/失败staging全计容量，collector和包清理各自固定允许集。

## 可信监测和差异证据

监测旧代码在慢速system读取之前取now，随后新heartbeat可能被旧时间判为future；lease/heartbeat分次SELECT也有竞争。修复以注入clock、同快照lease pair和最终采样时间评估租约/过期/overdue，不放宽15秒门限或把UNKNOWN改绿。真实旧样本不能倒推全是误报。每300秒独立于Codex采样/脱敏日报，缺采样仍是空洞。

V2使用新的最低准入收据格式和profile，V1七关收据/旧7日期限保持原合同。新RC差异seal列出基底feeccbd full/cf0ecafd及新代码/配置/迁移/hash，必要定向、安全、恢复和集成真实退出码；不能把旧full装作新RC全量。原G2仅复用未受影响部分，backup/monitor/lifecycle变化有新真实验证。schema/handler/source/profile漂移、空receipt和caller approved=true不能通过。

## 实际S和观察

独审已集成的最低准入文件与真实主机相符后记录一次S，E按Asia/Shanghai加一个日历月、月末夹取、保留当地时刻、最多31天。失败不改S、证据不回填日期；实际月内source周期可跨日等待。期限由同一停止执行器强制，保留DB/个人备份/最后良好市场代/日志。月末提交真实稳定性、失败和观察空洞及剩余验收报告。
