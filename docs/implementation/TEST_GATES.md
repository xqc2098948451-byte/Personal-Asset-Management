# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

最低准入：精确基底/差异资格与G2兼容、分拆备份真实加密及组合/个人独立恢复、持续备份/容量、可信监测、核心HTTPS读写重启烟雾、实际预算/唯一停止/日历月和独立集成。G3两真实披露周期、完整G4/G6/G7月内执行，不写虚假PASS，未闭合仍PENDING。

本段不证明已发布或已部署；下方旧正文完整保留其原时点。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](../decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](../changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](../architecture/changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

## 2026-10-28 WU040 Phase1完成准入候选 — 未发布

[UDR-010](../decisions/UDR-010-wu040-phase1-completion.md) / [BCR-010](../changes/BCR-010-wu040-phase1-completion.md) / [ACR-023](../architecture/changes/ACR-023-wu040-phase1-completion.md) / [IPCR-020](changes/IPCR-020-wu040-phase1-completion.md)仅前瞻修订WU039→WU040边：WU039 Phase1代码已受审并集成main，可以满足WU040前置；WU040自身完整验收、审查和普通集成仍必须完成。治理发布不计完成，正式完成后集合只能为WU001–038加WU040，39/44；WU039整体仍未完成。

WU041完整RC/完整冻结功能与前置、79需求/A–T及原Gate条件不变，不自动开始或通过WU041。Gate5仍阻断、独立副本和真实取回未交付，Gate8/9及生产/MMA-PREDEPLOY原门槛不变；无来源、scheduler、业务清理、真实备份恢复、额外费用或期限扩展授权。79需求、primary归属、44WU、100直接边保持。以下旧正文均保留原出版时点，只有新manifest发布后本候选生效。

# Test Gate Policy

2026-10-26 **IPCR-019 / Plan V20 Gate 候选（未发布）**：本地备份与隔离恢复可作为 WU039 Phase 1 受审证据，状态 `LOCAL_RESTORE_CHECK`；缺独立加密副本/远端取回时 WU039 不完整、Gate5=`BLOCKED_INDEPENDENT_COPY`，Gate6–9 不因两个月观察期而跳过。WU040 的受限非生产测试准备不传递 WU 完成或 Gate1 PASS。TEST-06 M/S/T、全部 79 需求、九 Gate 顺序与测试部署/操作授权分离保持。见 [UDR-002](../decisions/UDR-002-phased-local-backup.md) 与 [IPCR-019](changes/IPCR-019-phased-local-backup-admission.md)。下方已发布 V19 与历史记录保留。

V16 planned storage gate：[IPCR-015 §3–4](changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md) / ACR018，CANDIDATE / NOT PUBLISHED。未来BodyStore runtime须test-first验证durable intent在filesystem前、四态恢复、同事务Evidence/direct pin/publication、SIGKILL/restart/rollback/same-hash/writer-reconciler-GC竞态及integrity hold/只读audit；targeted/security→fresh exact独立code/security/maintainability review→最终runtime tree fresh full backend→独立BodyStore admission，不要求真实ChinaBond call。BodyStore PASS不替代fresh SOURCE05 closure PASS，不开始WU017/020。本治理本轮仅diff/count/范围/JSON map及三类exact governance review，无full backend/runtime/migration；44WU/100边/79需求/21完成保持，全部PASS后仍STOP待Owner publication，scheduler/cleanup DISABLED。下方旧phase授权仅历史，不覆盖本轮STOP。

V12 governing candidate: [IPCR-011](changes/IPCR-011-linux-unified-source-infrastructure.md) / [ACR-014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md) prospectively define Linux production, shared generic source transport, and one refresh-policy schema with equal initial defaults and independent fund/bond state. After exact governance review/publication/integration, the current user authorizes automatic continuation through eligible predecessors; older NO_RUNTIME_AUTHORIZATION_THIS_WAVE / return-and-STOP notes below retain their original phase only. SOURCE02 PASS ->014 integrated ->016; SOURCE05 PASS ->017; all013..019 integrated ->020. No source/WU/admission is earned by this plan. Scheduler/cleanup stay DISABLED, server/deployment/Gate8/9 not authorized. 79 requirements /44 WUs /100 edges unchanged; ProductV4/FrontendV3 unchanged. Windows-only failures cannot independently reject Linux admission; platform-neutral defects remain production relevant.

V11 governing candidate：[IPCR-010](changes/IPCR-010-current-use-refresh-maintenance.md)对齐ProductV4/BCR003、ArchitectureV14/ACR013，FrontendV3不改。79需求/primary（旧73+6新ID）、44WU/100直接边；维护部署前门槛纳入既有WU044，不加节点/边、不跳Gate1..9。当前SOURCE02/05 NOT_PASS，transport/BodyStoreNOT_ADMITTED、014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；013/015/018/019/030既有集成保留。三个STOP根永久封存，本波不设计新根、不实现runtime/前端、不探源、不启scheduler/cleanup、不部署、不重跑backend full。新合同只在fresh exact独立review零实质+metadata publication+普通main集成后生效；旧版本/阶段/73映射/未开始文字保留历史时点，不替代当前manifest与DEVELOPMENT_STATUS。发布后返回A–M并STOP，下一波需用户继续开发。

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` / `ARCHITECTURE_BASELINE_V6`

本文件属于 IMPLEMENTATION_PLAN_V2 / FROZEN / READY FOR PUBLICATION；Publication: PENDING / NOT PUBLISHED。WU-001..009 为 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED；Current authorized Work Unit: NONE。仅修改规划文档，不实现 retention/GC，不执行 WU-010，不发布 plan manifest，不修改 DEVELOPMENT_STATUS，不合并 main。完整 release/source/deployment Gates 仍 NOT RUN，服务器 NOT AUTHORIZED；已集成 WU 的既有测试/兼容证据按其历史记录保留。

## 每个WU的合并门槛

| Gate | 必须提供的证据 | 失败处理 |
| --- | --- | --- |
| WU-A Relevant automated tests PASS | 本WU tests字段的正反例、确定性expected、实际commands/exit codes/report，及受影响已有回归；数据库用真实SQLite磁盘模式 | 返回本WU最小修复，不能删断言求绿 |
| WU-B Frozen requirement regression PASS | 每个primary/supporting ID对应断言/检查；全局禁止能力、scope和历史/状态/单位约束；未受影响的已有测试报告仍须绑定版本 | 有产品/架构冲突STOP并Change Request |
| WU-C Git diff scope PASS | base/commit/parent/changed files、预计路径及必要收益；无无关模块、依赖漂移或生成物 | 拆回所属WU，不一次堆积实现 |
| WU-D Frozen baseline unchanged | 产品5文件及产品/架构/实施三个manifest、架构V2 24正文、DEVELOPMENT_STATUS、.gpt-codex和研究目录与明确前置commit逐blob/tree一致 | 普通WU不得修改；STOP |
| WU-E Review & rollback readiness | E0、manual/security检查、独立commit、可审阅测试与回退；GPT独立review PASS | 未通过不merge、不推进依赖WU |

每个编码WU先证明预期失败用例，再最小实现和相关PASS；不使用库自身结果当唯一计算oracle。非编码WU-042/043提供对既有自动报告、Gate bindings和范围的独立校验，真实人工验收/用户结论仍不可自动替代。WU-044仅未来明确授权后应用同样门槛。本轮只运行文档一致性核验，不创建或执行业务测试。

未来命令约定在WU-001固定runner：backend目录用Python3.13受锁环境的python -m pytest指定本WU测试文件；frontend目录用npm run test -- --run指定Vitest文件、npm run build及npx playwright test指定E2E文件。执行时回传精确命令、环境与输出，不能只写“测试通过”。fixtures必须有原始公开出处/date/hash，不复制算法输出作为expected。

## 核心回归责任

| 行为 | 必须验证层 / WU |
| --- | --- |
| Ce/Cp分母、在途冲突、跨币种FX、零成本/零总额、目标r=0/缺假设 | Unit/Calculation WU-008；API024/025；UI031/034/035；E2E041 |
| L/U与两侧tolerance端点、无参数NE、QDII受限不改战略、不平均 | Unit009；Integration021；API025；UI029/032/036；E2E041 |
| 可靠RED+critical unknown→RED且unknown/partial coverage保留 | Domain009→API025→Component028/031/036→E2E041，同一结果 |
| 无可靠RED且YELLOW+critical unknown→NE，已知YELLOW仍可见 | 同上，逐rule IDs、原因、date、known/unknown断言 |
| 全GREEN/evaluable、YELLOW完整、RED+YELLOW、unknown不得GREEN、可靠GREEN+STALE | 同上；resolved/历史不参与；optional missing/not applicable区别于critical unknown |
| 农行侧向、净全价/应计息、quantity单位、负yield/零息/不规则期、子集降级 | Collector017/018；Calculation010/011；API024；Component033；E2E041 |
| 官方NAV/share class/QDII周期、基金池覆盖、source conflict/旧数据 | Contract012–018；Integration020；API024/027；UI032/038；真实Gate3 WU-042 |
| hash/challenge/revision/幂等、确认草稿、归档/audit、模块日期独立 | Database/API005–007；Component030；资产E2E032–035；真实Gate6 WU-042 |
| cutoff/activation/late confirmation、immutable历史、旧策略amendment/resolved | Database/Integration021–023；API026；UI037；Backup039；E2E041 |
| 匿名login CSRF、session、owner权限、source SSRF、secret/no-store | API/Security002/012/024–027；Component028；Runtime040；真实Gate2/7 |
| double scheduler/lease/slot、restart/disk/DB锁、package损坏/缺key | Integration019–023/039；完整真实Gate4/5/7 WU-042 |


## TEST-06 A–T retention / safe-GC ownership

权威为 [TEST-06](../architecture/10-testing-strategy.md#test-06) 与 [ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md)。以下测试在所属 WU 首次实现并验证，不全部推迟到 WU-041；WU-041 将全部 A–T 与补充用例统一到同 RC Gate1，WU-042 在真实环境按 Gate2–7 顺序复验。当前只是测试规划，没有实现/运行 retention 测试或授予 Gate PASS。

| ID | 必须验证的结果 | 首次实现 / 接入责任 WUs |
| --- | --- | --- |
| A | 旧无引用 B 类在全资格下可删；非 GC caller 拒绝；业务历史不变 | WU-012 / WU-020 |
| B | 近期及恰等 cutoff 保留，只有 strictly earlier eligible | WU-012 / WU-020 |
| C | 500 天 latest accepted NAV/旧 constraint/双侧 quote fallback 保留原值/date/source/semantic；STALE 不变 MISSING | WU-013 / WU-016 / WU-017 / WU-020；WU-012 primitive |
| D | active NAV/index/drawdown window、边界/前置样本、FX floor 保留 | WU-015 / WU-021 / WU-020 |
| E | durable/temporary active-owner pin 保留；expiry 不绕过引用，释放重查其他 owner | WU-012 / WU-020 |
| F | unresolved conflict/correction 双方、side 问题、lineage/body 保留 | WU-013 / WU-016 / WU-017 / WU-020 |
| G | 独立 body 全资格后 PRUNED；必要 immutable metadata/hash 留存 | WU-012 / WU-020 |
| H | shared content body 任一有效 retained body reference/pin 存在不得剪；metadata-only 明确 | WU-012 / WU-020 |
| I | rerun/checkpoint 幂等，不重复删除/计数或伪造 freshness | WU-019 primitives / WU-020 job |
| J | 批次中断及 PRUNING 每个 DB/file 崩溃点安全 retry/协调；无 false PRESENT/FK悬空 | WU-019 primitives / WU-020 job |
| K | 删除权限/锁/IO/disk 失败数据留存，仅 maintenance warning，不直接改变 Investment Risk/Data Status/valuation | WU-019 / WU-020；WU-027 / WU-038 status contract |
| L | GC 后 snapshot/report/risk original/amendment 内容/原策略/date/source/root/hash 可读可校验；replay unavailable 诚实表达 | WU-021 risk artifact / WU-022 / WU-023 / WU-026 |
| M | post-GC backup/restore 保留 current/fallback/window/required/pinned/config/metadata；包集合一致 | WU-039 |
| N | policy 比 active window 激进时拒删保护输入、显示配置问题，不缩 window/停规则 | WU-012 policy / WU-015 / WU-021 / WU-020 |
| O | current/in-flight run/metric 全 market inputs 同一致性边界登记强保护，durable publication 前不释放 | WU-021 |
| P | superseded non-historical run/metric 的存在不永久 pin eligible 行；无 dangling required FK，immutable manifest/hash 不改 | WU-021 |
| Q | 普通历史自足紧凑 digests/summaries/root/hash/窗口样本数，不复制 full rows/series/raw bodies | WU-022 / WU-023 / WU-026 |
| R | EXPLICIT_HISTORICAL_EVIDENCE 覆盖全 normalized inputs/series/必要 raw body/reference/version 才 exact replay；单hash/单行不够 | WU-022 / WU-023 / WU-026；WU-039 package |
| S | backup 前合法 GC/PRUNED 预期缺席允许，restore 验 manifest/hash/FK/policy/pins/lifecycle 后可 PASS | WU-039 |
| T | required/pinned/PRESENT 意外缺失 restore/integrity FAIL，不重标 PRUNED 或忽略不一致 | WU-039 |

补充 owner-specific cases：WU-014 current complete universe/member 保护、不完整 replacement 不释放；WU-018 长期 C 类合同/conventions/必要公告不套 quote TTL；WU-012 semantic key/path traversal/link escape、invalid/unconfigured policy/unknown protection fail closed；WU-020 新 pin/持仓/window/revision/同 hash collector 使 generation 失效并重查；WU-039 backup lease 先保护再从 DB snapshot 确定包 body 集合、PRUNING 未协调不 READY；WU-040 checkpoint/pin/policy/body 跨 restart/upgrade 持久。legacy required FK/artifact 未验证自足前继续保护，误删必要输入是独立 integrity failure，停受影响 cleanup/publication；不以维护 warning 掩盖。禁止自动 VACUUM。

WU-041 必须覆盖全部 A–T 核心用例，不删断言/skip 求绿；真实 Gate3 source validation pins、Gate4 O/P/FK、Gate5 M/S/T、Gate7 J/K/N 与未知保护必须由 WU-042 另取实际证据。

## 完整 release candidate 九级 Gate

2026-10-26 IPCR-018 候选：Gate1 仍为完整自动化测试；Gate2–7 的真实执行地点改为隔离 Linux 测试环境，Gate8 用户亲自使用同一 Linux RC，Gate9 仅为正式生产部署授权。LOCAL 机器名保留兼容旧证据，不代表 Windows 本地发布前置；没有任何新 Linux Gate PASS。

完整RC由source commit、application/platform dependency锁/hash、frontend dist hash、schema/calculator/rule/adapter、config与source registry版本明确绑定。普通WU-A至E PASS绝不等于部署Gate1。Gate1仅在所有冻结功能和测试已闭合的完整RC，由WU-041统一执行；不能用某个模块pytest结果代替。

| Gate | Frozen name | 责任WU / 证据 | 当前状态 |
| --- | --- | --- | --- |
| 1 | AUTOMATED_TESTS_PASS | WU-041：完整适用金字塔、79需求与TEST-06 A–T/并发恢复回归、核心retention不得skip、版本绑定；服务器启动不能替代 | NOT RUN |
| 2 | LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS | WU-042：隔离 Linux 静态 production build+Caddy/HTTPS+Waitress/Django+专用SQLite+systemd web/独立scheduler；retention-capable单scheduler经单独授权实际安全运行；关闭Codex仍独立运行 | NOT RUN |
| 3 | REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS | WU-042：实际T1/条件T1、多个正常披露周期、两个官方直销当前可申购场外份额池、官网核对与许可、来源/evidence/date/unit/coverage与有效窗口内SOURCE_VALIDATION保护 | NOT RUN |
| 4 | LOCAL_DATABASE_PERSISTENCE_PASS | WU-042：隔离 Linux 专用 SQLite 中实际账户/策略/audit/history保存、进程重启仍保留、外键/immutable/protection/run lifecycle约束，safe GC后无dangling FK | NOT RUN |
| 5 | BACKUP_RESTORE_PASS | WU-042：真实加密副本→新隔离目录恢复、hash/FK/counts/历史/策略/retained-required证据/policy/pins/lifecycle/配置与业务/UI重现；合法PRUNED允许、required/PRESENT意外缺失拒绝 | NOT RUN |
| 6 | FULL_UI_WORKFLOW_ACCEPTANCE_PASS | WU-042：九页、共享确认/摘要/二次确认/归档/历史更正/健康完整流程，retention health/config准确；技术人工记录加E2E辅助 | NOT RUN |
| 7 | FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS | WU-042：断网/429/parse/partial/conflict/stale/DB/job/backup故障，retention contention/PRUNING/unknown owner/aggressive window/IO故障；普通cleanup失败只维护警告，integrity损害单独停受影响GC/发布；日期真实/单项NE/有序总体风险/coverage可见 | NOT RUN |
| 8 | USER_ACCEPTANCE_PASS | WU-043：用户本人经受控 HTTPS 入口实际使用同一 Linux 测试 RC 后明确确认；Codex/GPT/自动测试不能代签 | NOT RUN / USER ONLY |
| 9 | EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION | WU-044执行授权前，用户针对正式生产 release/host/入口/费用/范围独立明确批准；测试发布记录不等于 Gate9 | NOT AUTHORIZED |

顺序必须Gate1→2→3→4→5→6→7→8→9，任一失败停在该Gate。单source早期checkpoint通过不是Gate3；backup单模块测试通过不是Gate5；自动E2E不是Gate6人工结论或Gate8用户结论。

隔离 Linux 测试部署须有独立 Owner host/entry/资源费用/期限/非生产数据授权；真实来源请求、scheduler 激活、Gate4 前的 GC/retention cleanup 演练（限定删除范围、保护集合、恢复点）、backup/restore、破坏性故障演练分别另需精确操作授权。公网默认关闭，HTTPS/最小权限/独立 DB 与密钥必须可验证。测试部署许可不替代上述操作许可，也不代替 Gate9。

Automated tests alone must never authorize server deployment.

任何release、关键依赖/配置/schema/算法/source变化都要评估证据失效：更新绑定，先重跑适用Gate1，随后按顺序重验受影响Gate；改变用户体验或验收范围须重新用户Gate8，部署授权不得复用于另一release/host。禁止把旧PASS复制给新候选。

## IPCR010 / V11当前用途与机器维护附加门槛

新79需求正反例遵[TEST07](../architecture/10-testing-strategy.md#test-07)；当前docs-only只测schema/path/symbol/link/anchor/traceability/79primary/44nodes100edges/manifest/runtime diff。无runtime变更不跑backend full，不复制历史1946为fresh。

未来Source02/05 tests保持当前完整facts/strict安全与业务阻断；仅排除无限未来可用证明。验证自动刷新capability不先激活020，运维cadence≠sourcefreshness≠StrategyVersion。source failure/partial/禁止/adapterchange保持lastvalid/原date/history，未知≠0。

MMA-PREDEPLOY是[WU044强制前置](WORK_UNITS.md#mma-predeploy)，不等于Gate8/9或自动部署授权。未来finalmain的模块/路径/publicsymbols、source/adapter registry、scheduler/config/safety、storage/backup/health/topology必须核对，fresh独立architecture/security/maintainability review0并freeze/publish。materialstale/关键TBD/fakeimplemented状态FAIL；metadata-only publication与runtime-equivalent纯合并仅可用明确等价seal补finalmain绑定。原九Gate次序/RC绑定/独立用户结论不变。
