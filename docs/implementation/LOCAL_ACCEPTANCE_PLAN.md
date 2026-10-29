## 2026-10-29 Plan V23 分阶段真实验收候选 — 未发布

[IPCR-022](changes/IPCR-022-wu042-staged-trial.md) / [UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) / [BCR-012](../changes/BCR-012-latest-market-staged-trial.md) / [ACR-025](../architecture/changes/ACR-025-latest-market-staged-trial.md)前瞻修订WU042非生产起点与保留/恢复合同。目标ProductV12/ArchitectureV26/PlanV23，FrontendV4、79需求/primary、44WU/100边保持；经精确独审、普通集成和manifest发布后生效，以下旧阶段文字及正式九Gate正文原字节保留。

WU041已完成，当前40/44，完整feeccbd/cf0ecafd seal为基底；按Owner要求不重复已完成全套。先建立旧seal→新RC的code/schema/policy/config/deployment/protocol差异兼容矩阵，G1/G2只复用未变子系统的实际证据；新差异做定向/安全/恢复/集成及受影响G2验证，不称新RC已完整重测。旧FAIL/STOP及真实G2原件均保留。

S前必须实际通过：新治理发布；安全逐key最新代/引用释放、个人点保留与分拆格式；真实age加密、新空隔离组合及仅个人降级恢复（hash/FK/历史/PRUNED/缺required和坏包拒绝）；日常备份调度/失败与峰值容量；UNKNOWN/lease=STALE的诊断及可信监测；真实HTTPS登录/会话/退出/CSRF读写与重启持久化烟雾；共同预算、同一停止闭包、日历月期限；exactRC/操作清单/部署/集成的独审和实际hash核对。未完成项不能放入月内待办来绕过最低准入，fixture记录/空列表也不能充当真实正例。

最低准入后才按NON_PRODUCTION_STAGED_TRIAL_V2实际运行一次记录不可改写S，WU042仍IN_TRIAL_ACCEPTANCE_PENDING、40/44。月内继续完成真实G3全部六代码两个推进披露日期周期（关联估值/风险/失败，旧日期重抓不算）、完整G4持久化/保护/逐keyGC、完整G6九页非空工作流和完整G7隔离故障矩阵/恢复；PENDING/FAIL照实保留，不预填PASS。所有剩余项真实关闭、独立完成/集成审查及普通集成后才41/44。

个人事实/策略/历史/更正/必要审计及恢复点继续保留；普通市场输入仅每精确key最新有效业务日完整代，新代接受且新包可验证、有效引用/read/backup排空后才安全替代。失败/休市/QDII滞后留last-good原日期；缺旧输入重算/趋势诚实NE，冻结输出及紧凑摘要、低频当前资料和独立不可变来源验证/失败证据保持。禁止普遍pin暗存旧行情、直接SQL删库/关FK/live覆盖恢复。

S前原2026-11-04 09:10:56（Asia/Shanghai）截止有效；E=S上海加一个日历月，无同日取月末、保留当地时刻并记UTC，≤31天。到E统一停全部业务、报告并暂停，WU042待完成也不续期。LOCAL_ONLY不满足正式Gate5；WU039/043/044、OwnerGate8、生产Gate9、MMA-PREDEPLOY不自动完成。仍限原root/pamtest uid1006无sudo、110.42.240.113可信HTTPS/ACL、已准入来源/合成资产/500GB套餐；总1008MiB/100%（992/99+唯一停止16/1）、4GiB/2GiB/free≥10GiB，无费用/来源/真实资产/关机扩展。故障/GC/restore仅受审精确清单，破坏case只在专用隔离副本。

---

# Compatibility、Source Checkpoints & Local Acceptance

2026-10-26 prospective IPCR-018: 文件名与标题保留历史兼容；正式 Gate2–7 的真实执行地点改为隔离 Linux 测试环境，Gate8 用户本人使用该 RC，Gate9 仍为独立正式生产授权。本候选未发布，未执行任何 Linux Gate。

V14 evidence-policy candidate：[IPCR-013](changes/IPCR-013-source02-owner-default-direct-sales.md) / [BCR-005](../changes/BCR-005-source02-owner-default-direct-sales.md) / [ACR-016](../architecture/changes/ACR-016-source02-owner-default-direct-sales.md)，仅精确21code的DIRECT_SALES_ELIGIBILITY允许Owner default（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19），negative>positive>default，Owner不冒充official。其他八组632/632 official，58direct EID+21Owner，690EID+21Owner=711业务格，29/48/2/0不变。三类fresh治理review/metadata publication→fresh SOURCE02 closure review PASS→本轮直接WU014候选→targeted/fresh code review/最终fresh full→STOP，不016/020/下一WU、不activation/push/merge。旧source后STOP/711全EID及自动前进016仅保留原phase，当前本记录精确覆盖。44WU/100边/79需求primary保持；候选NOT PUBLISHED。

V13 SOURCE02 source-role candidate：[IPCR-012](changes/IPCR-012-source02-eid-unified-formal-source.md) / [BCR-004](../changes/BCR-004-source02-eid-unified-formal-source.md) / [ACR-015](../architecture/changes/ACR-015-source02-eid-unified-formal-source.md)：正式生产入口CSRC_EID，manager网站不再是强制生产依赖；管理人依法披露在EID的exact-share字段须语义/时点/scope可验。先三类fresh独立治理review全PASS并metadata-only publication，再EID-only 79×9=711核验及fresh source review。旧manager历史不补覆盖。Owner本轮明确STOP于来源结论：无WU014 runtime，不开始WU016/WU020，不启scheduler/cleanup，不push/merge；覆盖旧IPCR011的本轮自动继续runtime措辞。44 WU/100边/79需求primary及79行业务29/48/2/0不变；下述旧phase记录保留原时点，当前NOT PUBLISHED。

V12 governing candidate: [IPCR-011](changes/IPCR-011-linux-unified-source-infrastructure.md) / [ACR-014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md) prospectively define Linux production, shared generic source transport, and one refresh-policy schema with equal initial defaults and independent fund/bond state. After exact governance review/publication/integration, the current user authorizes automatic continuation through eligible predecessors; older NO_RUNTIME_AUTHORIZATION_THIS_WAVE / return-and-STOP notes below retain their original phase only. SOURCE02 PASS ->014 integrated ->016; SOURCE05 PASS ->017; all013..019 integrated ->020. No source/WU/admission is earned by this plan. Scheduler/cleanup stay DISABLED, server/deployment/Gate8/9 not authorized. 79 requirements /44 WUs /100 edges unchanged; ProductV4/FrontendV3 unchanged. Windows-only failures cannot independently reject Linux admission; platform-neutral defects remain production relevant.

V11 governing candidate：[IPCR-010](changes/IPCR-010-current-use-refresh-maintenance.md)对齐ProductV4/BCR003、ArchitectureV14/ACR013，FrontendV3不改。79需求/primary（旧73+6新ID）、44WU/100直接边；维护部署前门槛纳入既有WU044，不加节点/边、不跳Gate1..9。当前SOURCE02/05 NOT_PASS，transport/BodyStoreNOT_ADMITTED、014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；013/015/018/019/030既有集成保留。三个STOP根永久封存，本波不设计新根、不实现runtime/前端、不探源、不启scheduler/cleanup、不部署、不重跑backend full。新合同只在fresh exact独立review零实质+metadata publication+普通main集成后生效；旧版本/阶段/73映射/未开始文字保留历史时点，不替代当前manifest与DEVELOPMENT_STATUS。发布后返回A–M并STOP，下一波需用户继续开发。

PlanV10候选验证补充：[IPCR-009](changes/IPCR-009-source05-option-a-reservation-ledger.md)要求真实SQLite/Windows多进程、crash/normalpersistencefailure/commit-after-publish/rollbackfailure、postpersist及postTLS实际首次write的整点/19/date/clock、HTTP-date RetryAfter锚及5/3600完整债务。targeted/security→fresh独立code review零实质→fresh完整backend→ordinarymain后才transport准入；BodyStore/业务独立。故意同SID改删本机状态/symlink抗篡改不作准入条件，其他普通用户私密边界与网络/schema安全保留。

IPCR-008 / Plan V9：[新分层运输计划](changes/IPCR-008-source05-layered-transport-source-budget.md)要求真实Windows的来源预算持久/ACL/父链/links/multiprocess/restart/clock/crash及path-alias/DB独立性验证，所有A–L必须有输出且不得skip；synthetic只本地行为，不是来源语义。旧Wave8停止/旧失败保留；新transport须targeted→fresh独立安全review零实质→fresh COMPLETE backend→integration才ADMITTED，BodyStore/十业务项/SOURCE05/017另审。scheduler/cleanup保持DISABLED，Release/DeploymentNOT_PASSED，Gate8/9UNCLAIMED，serverNOT_AUTHORIZED。

V8 current-authority alignment：[IPCR-007](changes/IPCR-007-source05-exact-issueracct-role-risk.md) / Architecture V11 / ACR-010 / UDR-009；SOURCE05新增精确字段残余风险路径，非正式角色证明。纯validator正例仅证明字段角色门禁；生产同一v1 schema须单独受审接受，BodyStore/transport/SOURCE另审；global K02及未知/敏感值fail closed，issuerAcct排除业务。Product/Frontend V3与SOURCE02、旧source合同继承；TIME_ONLY_UNZONED保留，未补日期/时区。下文旧记录按历史保留。

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Authority: `PRODUCT_BASELINE_V3` / `FRONTEND_BASELINE_V3` / `ARCHITECTURE_BASELINE_V10`

本文件属于 IMPLEMENTATION_PLAN_V2 / FROZEN / READY FOR PUBLICATION；Publication: PENDING / NOT PUBLISHED。WU-001..009 为 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED；Current authorized Work Unit: NONE。仅修改规划文档，不实现 retention/GC，不执行 WU-010，不发布 plan manifest，不修改 DEVELOPMENT_STATUS，不合并 main。完整 release/source/deployment Gates 仍 NOT RUN，服务器 NOT AUTHORIZED；已集成 WU 的既有测试/兼容证据按其历史记录保留。

## 早期compatibility spikes（WU-001历史范围，本轮不重跑）

| ID | 内容与通过证据 | 失败分支 |
| --- | --- | --- |
| COMPAT-01 | 原生Windows Python3.13/architecture、Django5.2 import/start、维护中兼容DRF3.x/Argon2/HTTPX/APScheduler import；官方支持/security notes与精确锁/hash | 不降主要技术线，报GPT；必要架构变更先ACR |
| COMPAT-02 | QuantLib目标Python/Windows可用binary、import及显式evaluation date smoke，记录平台artifact/hash；WU-010再独立金融向量 | 找不到binary或兼容不成立STOP，不偷偷换库或算假指标 |
| COMPAT-03 | Node24 LTS、Vue/TS/Vite/Element Plus/ECharts build smoke，Vitest/Playwright基础可启动 | build不兼容在001解决，不延到最后 |
| COMPAT-04 | Python bundled SQLite真实版本/DELETE/foreign_keys、scaled读写、两连接短写锁等待、有界timeout、Online Backup scratch副本 | 不改WAL/换DB绕过；有架构冲突报告GPT |
| COMPAT-05 | Waitress3原生loopback启动、Django/DRF真实HTTP/停止；路径含空格 | 不用devserver当production-like证明 |
| COMPAT-06 | 测试runner可运行：pytest/pytest-django、Vitest/Vue Test Utils、Playwright；空骨架与零业务路由检查 | 不生成业务schema/全系统测试来扩大001 |
| COMPAT-07 | Caddy2/age目标Windowsbinary版本/hash与最小validate/version smoke；原生路径/权限；Linuxartifact可获得性列出，真实Linux运行只在未来授权阶段 | 不安装CA/系统服务、不访问server；未跑平台不声称PASS |

此时的SQLite/binary/import均为隔离烟雾，不是业务schema、债券正确性或部署Gate。WU-001 已 INTEGRATED / COMPLETED，其 approved compatibility/locks/runtime smoke 证据按该 WU 历史保留，不将已完成基础工作标 NOT RUN，不 retroactively 增加 ACR 义务。本次不重跑兼容 spikes、不改 locks、不创建依赖环境；完整 RC 本地 Gates 仍 NOT RUN。

## Source Validation Checkpoints

| ID | 所属WU / 适用性 | 必须核对 | 完成条件 / 不满足处理 |
| --- | --- | --- | --- |
| SOURCE-00 | WU-012，全源协议 | 官方匿名host/条款/许可/rate limit/大小；identity/date/unit/evidence/adapter/fallback/critical scope，fixtures出处；审查retention class/semantic key/policy/body PRESENT-PRUNING-PRUNED/pin owner/required references与SOURCE_VALIDATION保护/有效窗口 | registry与检查规格可review；fixture PASS仍NOT_VALIDATED |
| SOURCE-01 | WU-013，当前基金官方NAV与QDII | 实际code/share class/currency、unit NAV不是cumulative、官方nav_date、各基金境内外calendar/disclosure cycle、原始hash/同日期修订；低波红利/黄金只当前持有；NAV share-class/currency/source key、QDII日期、latest fallback；验证所需row/metadata/body在有效窗口pin | 授权后真实多个披露周期官网对照，失败保留旧date并报GPT，不补造NAV；SOURCE_VALIDATION pin在声明有效窗口内持续保护，结束须owner明确释放并重查其他保护 |
| SOURCE-02 | WU-014，官方快照内两指数管理人个人直销池 | latest applicable official published snapshot/source/version/date/cutoff/discovery/manifest固定；全部目标基金及exact-share vectors/关系解决；五eligibility分类/双evidence_basis。无后来限制须全部七前提、历史精确个人管理人直销证明+成功当前官方检查+无后来限制或冲突；访问失败未决。记录last-positive日/检查截止/checked-sources/current-positive/absence-rule-used；terms/recurring-use独立 | 全部scope目标/向量/当前分类与使用边界齐全+fresh exact独立零实质审查才PASS；不保留开放世界无未来新增义务，未来变化新revision；partial不能替换accepted complete manifest，既有SOURCE_VALIDATION/current/history/BodyStore保护不变 |
| SOURCE-03 | WU-015，T2指数/benchmark/黄金参考及条件T1 FX | index identity/price或total-return variant/原指数日期/许可；低波红利实际benchmark；FX参考单位/币种/date，不能假定rate1；index variant/FX pair-reference key、as-of floor与required-history窗口/边界样本保护 | T2无可靠源按架构明确不可用；实际非CNY缺可靠FX相关总额NE并阻止相应条件T1验收；不改变资产类别；SOURCE_VALIDATION pin在声明有效窗口内持续保护，结束须owner明确释放并重查其他保护 |
| SOURCE-04 | WU-016，QDII执行状态/限额 | 继承已集成WU-014的snapshot/version/eligibility/evidence_basis，按精确share/channel/currency/limit scope/effective date及当前官方公告核对；current/fallback/暂停恢复revision/conflict lineage与body保护 | 两basis显式区分，失败/冲突未知不造可申购；只影响Execution Status，不改Strategy targets/当前DCA、不替代/下单；已有SOURCE_VALIDATION pin完整窗口保护不变 |
| SOURCE-05 | WU-017，农行债市宝；ChinaBond主候选/ABC安全fallback | 全11字段：code/name/type/coupon/maturity/remaining maturity/buy price/buy YTM/sell price/sell YTM/quote date；provider与逐行农业银行机构绑定、投资者侧向、full-price/价格分母/face unit/币种、业务date/time、匿名访问稳定性、单侧availability、多个正常报价周期和休市；字段级provenance及instrument/source/buy-sell/basis/face unit/currency key、独立quote date、stale-old fallback与unresolved side/conflict/correction保护；UDR-005用户风险接受不改写terms evidence | 缺/不稳显示degraded；curTimeStr TIME_ONLY_UNZONED不造date/zone/FRESH/lag，查询日期须官方语义与独立review绑定后可用；无口径不可信估值，不交换侧/换未知源；T1不完整不Gate3 PASS；既有POST仍手工assessment-only；[ACR-007](../architecture/changes/ACR-007-source05-minimum-production-transport.md)仅新增固定农行quote POST/闭合schema原件的有条件边界，具体schema/no-sensitive/transport需独立准入，不以此代SOURCE-05 PASS或WU-017实现；生产未知字段fail closed，prefix/projection不冒充raw；ACR-009/UDR-008仅一次未知完整JSON私有quarantine例外，live工具先fresh exact安全review，禁止DB/BodyStore/Git/log/fixture/cloud/backup/chat。离线全结构/全敏感/K02角色分析与新schema/fixtures独立review后才考虑生产准入，无自动复制；actual prohibited material停/按受审procedure销毁，仅留安全metadata。schema不是SOURCE PASS。SOURCE_VALIDATION pin在声明有效窗口内持续保护，结束须owner明确释放并重查其他保护 |
| SOURCE-06 | WU-018，五类债基础资料 | 官方发行/付息公告、face/coupon/起息/到期/schedule/day-count/compounding/calendar/settlement/ex-coupon及修订、原始evidence与手工现金流核对；C类长期contract/conventions/schedule及必要公告，不套quote TTL；validation/history/current所需revision保护 | 缺conventions对应YTM/duration/DV01/cashflow NE，保留原quote/持仓；不得猜统一惯例；SOURCE_VALIDATION pin在声明有效窗口内持续保护，结束须owner明确释放并重查其他保护 |
| SOURCE-07 | WU-020集成，再由WU-042针对完整RC正式复核 | 全T1/实际适用条件T1的跨周期实际采集、周末/休市/QDII滞后、冲突、断网、重复旧数据，accepted date/coverage不因HTTP200改变；所有source-validation owner在完整RC有效窗口保护row/metadata/required body，过期/短body TTL不自动释放；与retention并发核对 | 早期逐源通过仍不是Gate3；RC/version/registry/config绑定后取得真实Gate3 evidence；SOURCE_VALIDATION pin在声明有效窗口内持续保护，结束须owner明确释放并重查其他保护 |

所有checkpoint目前NOT RUN / NOT VALIDATED。逐source WU未来在实际source checkpoint失败时停止受影响提交/依赖，不以fixtures绿宣称真实能力完成；不受影响的已授权WU可独立进行。保存请求信息/公开响应hash/date、parser/adapter版本、访问许可与人工官网核对。某Tier1不稳定先报告GPT；不得静默换未知scraping/金融账户/付费源。改变产品能力走BCR；同等合法可靠technical source替换也须Architecture Change review/ACR，现有冻结输入不顺手修改。

## 隔离 Linux 真实验收顺序（保留历史文件名）

前置：WU-040 完整隔离 Linux 原生 RC、WU-041 统一 Gate1 自动化证据有效；UDR-001/002/004 已作相关决定，retention policy/version 绑定有效；来源检查点可审阅。测试部署须有独立 Owner 授权，限定 host/入口/资源费用/期限/非生产数据/回退；默认关闭公网，受控 HTTPS、独立 DB/密钥、最小权限。用户通过已实现 UI 人工输入获准非生产或脱敏数据，故障/restore 在另一隔离目录。Gate2 scheduler 运行、Gate3 真实来源请求、Gate4 GC/retention cleanup 演练、Gate5 backup/restore、Gate7 破坏性故障各需单独操作授权，不能从测试部署许可推导；Gate4 前须核准删除范围、保护集合和恢复点。每条 Gate 证据绑定同 RC、锁、schema/rule/adapter/config、retention policy/protection 版本与 source/date/hash；SOURCE_VALIDATION owner 明确验证窗口并 pin 所需证据，expiry 不自动解除仍活跃 owner。

| 顺序 | 操作 | 要保存的实际证据 / PASS条件 |
| --- | --- | --- |
| Gate2 | approved HTTPS静态build、Caddy+Waitress/Django、真SQLite、独立scheduler/collectors；原生监督start/stop/status；关闭Codex后继续运行及重启；retention-capable单scheduler实际安全运行、bounded checkpoint/fencing与restart恢复；无自动VACUUM/migration/破坏性cleanup | 进程/版本/config/端口、production settings/TLS/session/CSRF、安全目录、浏览器真实访问；不用Vite+mocks；真实policy/pin/body/checkpoint持久与PRUNING recovery，确认只有单scheduler |
| Gate3 | 逐T1/条件T1执行SOURCE-01至07并观察多个正常披露周期；与retention并发，验证SOURCE_VALIDATION row/metadata/required body在整个有效窗口受pin保护 | 实际官方evidence、人工核对、两个官方直销份额池完整性/11报价字段/NAV/QDII/合同/许可；源不可得则失败，不买付费绕过；source key/class/body state/validation owner与窗口证据；collector无delete权 |
| Gate4 | UI保存四模块确认/策略/audit/history后关闭并重启实际服务；真实SQLite/FKs/protection/current-inflight/superseded run lifecycle与safe GC后重启读取 | 相同金额/revisions/确认日期/version/原snapshot/amendment与hash仍在；foreign_keys/immutable约束，非in-memory重建；O/P强保护/释放：旧非历史run不永久pin且无dangling required FK，compact artifact/hash不改 |
| Gate5 | 实际一致性备份+已批准独立介质加密副本，在全新隔离目录解密restore；真实post-GC encrypted backup/restore；backup lease协调PRUNING/body删除，包集合由DB snapshot决定 | package/file hash、integrity/FK/counts、策略/原件/更正链/风险同version重现、retained/required/pinned证据/配置、重启/UI、耗时；损坏/required或PRESENT意外缺证据/无key/版本不支持明确拒绝；M/S/T：合法pre-backup GC/PRUNED缺席允许；required/pinned/PRESENT意外缺失拒绝，不能重标；fallback/window/policy/pins/lifecycle及紧凑历史恢复，完整显式evidence才exact replay |
| Gate6 | 九页完整操作：登录、人工确认/carry-forward、摘要/高影响、归档、策略版本、风险/goal、历史原件/更正、系统健康；既有System Settings查看retention health/config/storage | 每个冻结sections/fields和状态/日期/权限存在，人工完整记录，自动E2E仅辅助；UNKNOWN/skipped/partial/failure、actual deleted/pruned/protected counts、cutoff/policy/checkpoint准确；无secret路径/新导航/通知/金融设置，不由maintenance推Investment Risk |
| Gate7 | 隔离制造断网/429/parse/partial/conflict/stale/calendar缺失/DB lock/disk/job/lease/backup错误；retention lock/contention、interrupted PRUNING每个DB/file步骤、unknown protection fail closed、aggressive policy vs active history window、cleanup IO/disk failure | 真实旧date不改、新确认不自动；null/单项NE；可靠RED+unknown仍RED并披露coverage；无RED未知总体NE；原历史不变，无推送；普通cleanup失败不直接改变Investment Risk/Data Status/valuation；数据仍在且仅maintenance warning；真实integrity损害独立显示并停止受影响publication/cleanup，保留失败与恢复证据 |

任何失败停在该Gate并回报实际缺口，修复回所属WU后发布新RC，按TEST_GATES重验受影响证据。源窗口可能跨多个交易/披露日，不能以一次请求或自行假定观察时间结束。不能用备用非可靠来源/缩范围/绕用户决策求PASS。

Gate2–7 通过后仅进入 WU-043 材料与用户本人在受控 Linux HTTPS 入口实际验收；Gate8 后正式生产仍 NOT AUTHORIZED。WU-044 只在同 RC Gate1–8 有效、MMA-PREDEPLOY 有效且独立正式生产 Gate9 明确授权后可签发执行授权。历史 Windows 本地 Gate2–7 证据不冒充 Linux PASS。

## V11 source checkpoint governing clarification

本节前置覆盖旧表terms/recurring-use/许可的未限定未来含义；旧“所有checkpoint NOT RUN”只代表原规划阶段。当前SOURCE01/03/06、各已集成WU保持已有独立状态，SOURCE02/05仍NOT_PASS，不改历史证据。

SOURCE00/所有external source按MD09 CURRENT_SOURCE_USE_ADMITTED_FOR_V1：source身份/当前有界用途、实际安全可用路径、当前已知条件没有明示禁止、所需数据可校验/provenance、可替换adapter/自动配置能力与失败snapshot保留；审查时点/scope/限制/未知明确记录，非explicit licence，不要求永久URL/格式/未来自动化保证。后来权威明示禁止停受影响use/adapter、保留lastvalid与原日期、stale/unavailable，受控替换或另获授权。

SOURCE02固定CSRC20260630及issue20260719/web20260822T19:47:19分别保留，23parents/79exact shares/29可购48暂排2不合0未决不重分类。CSRC_EID主源/manager非生产保持；八组632/632仍official required，仅BCR005精确21code的DIRECT_SALES_ELIGIBILITY允许Owner default（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19），58EID直销保留，业务711/711=690EID+21Owner，不称official711。Owner格保留policy provenance、official_source_claim=false、source_id=null/NOT_APPLICABLE，不造URL/document locator；current official negative>positive>default，direct_sales_evidence_basis独立于原availability basis。79/79 exact mapping、632official-required、79direct/711business、business freeze、当前用途条件及fresh SOURCE02 closure review零实质后才PASS；治理本身不授PASS。closure PASS后本轮直接WU014候选，targeted/fresh code review/最终fresh full后STOP；不WU016/020/下一WU、不scheduler/cleanup、不push/merge。NAV/WU013/SOURCE01不改，不再搜manager/第三方，其他字段缺格不许default。

SOURCE05保留当前admitted production transport、strictv1/schema/security、必要BodyStore与十业务阻断，OptionA/ACR012所有预算/时间/故障边界不变；用户有界非商业风险接受不是explicitsource licence。三STOP不复活，本波不设计新root/发quote。admitted transport/schema/必要storage与独立具体机会后才可必要观察，不把businessPASS先置成死循环。现在10required、cycles0、TIME_ONLY_UNZONED、NOTPASS均保持。

替换source/adapter需评估当前用途/条款/身份、规范化输出兼容与安全；不需重写businessdomain。受保护allowlist/源政策/安全范围变化仍须相应change control，新source不继承旧PASS，所有retention/validation pins及独立BodyStore合同保留。

部署前除Gate1..9另核MMA-PREDEPLOY；本轮冻结不代表其未来最终main/host证据。
