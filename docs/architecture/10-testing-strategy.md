# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

测试：已受测feeccbd/cf0ecafd完整结果是基底证据；Owner明确不重复全量。新RC仅对实际差异及受影响边界执行必要定向/安全/恢复/集成验证，记录兼容矩阵，不把基底full称为新RC完整重测。最低准入与完整WU042验收分别签署。

本段不证明已发布或已部署；下方旧正文完整保留其原时点。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](../decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](../changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](../implementation/changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

# 测试与 Linux 验收设计

2026-10-26 **ACR-022 / IPCR-019 Gate 候选（未发布）**：Phase 1 的本地包与新目录恢复可单独验证并记录 `LOCAL_RESTORE_CHECK`，但未有独立介质密文副本及实际取回时，Gate5=`BLOCKED_INDEPENDENT_COPY`，TEST-06 M/S/T 的完整真实验收不能删减。Gate1 完整自动化、同 RC Linux Gate2–7 顺序、Owner Gate8 与独立 Gate9 保留；受限观察不授正式 Gate PASS。见 [UDR-002](../decisions/UDR-002-phased-local-backup.md) 与 [ACR-022](changes/ACR-022-phased-local-backup-recovery.md)。下方 V22/旧阶段证据保留。

2026-10-26 prospective V22 candidate: [ACR-021](changes/ACR-021-linux-server-first-testing.md) / [BCR-008](../changes/BCR-008-linux-server-first-acceptance.md) 将真实 Gate2–7 从 Windows 本地迁至隔离 Linux 测试环境，Gate8 用户本人在该环境实际使用；Gate1 自动化、全部业务/安全验收及独立生产 Gate9 保留。下方旧本地措辞仅在候选发布后按此解释，当前没有新的 Linux PASS。

V19 future storage matrix：[ACR-018](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md) / [IPCR-015 §3](../implementation/changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md#3-future-test-first-matrix)，CANDIDATE / NOT PUBLISHED。未来test-first覆盖intent commit前失败零filesystem、commit后/open前、during write、fsync后/replace前、replace后/finalization前、finalization每个DB效果回滚、commit后/return前、SIGKILL equivalent/restart recovery；PREPARED无file安全关闭/valid或shared body各自publication/corrupt或unsafe path integrity hold；untracked STOP和temp独立处理；同hash N intents→1 body→N evidence/pins、一方crash另一方publish、writer/reconciler/GC竞态/generation、direct pin/三值owner/explicit release。全部可synthetic，无真实ChinaBond请求要求；不得TTL/PID/scan delete。本轮仅docs validation和三类exact review，无runtime测试/migration/full backend或BodyStore/SOURCE PASS声明。

V18 SOURCE-05测试候选：[ACR-017](changes/ACR-017-source05-normalized-quote-semantics.md)及[IPCR-014 §3](../implementation/changes/IPCR-014-source05-normalized-quote-semantics.md)为TEST-04相关精确合同，CANDIDATE/NOT PUBLISHED；其它source/安全测试不变。未来WU017必须覆盖价格方向/7observed、WU018 maturity、双侧system YTM与逐类缺input NE、五条件date/raw NULL、Owner timezone、normal/rest/空集、独立单侧、explicit suspension、原date fallback、不造零价及不补另一侧。单侧normalized synthetic fixtures不扩大当前wire STRING-only schema，实际null新变体仍拒绝。Owner bounded normal count2及calendar/rest三项PASS发布后不再要求真实新单侧或无限holiday；旧TEST-04相关cycle/time-only解释仅在此范围被覆盖。当前仅docs验证，无runtime测试或SOURCE PASS。

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

ACR-009 / V10 quarantine工具在live前fresh exact安全review；离线测试固定request/一次机会耗尽、DNS所有结果公网及numeric socket/peer/TLS、无redirect/proxy/cookie/重试、timeout/5秒/2MiB、非2xx/MIME/截断拒绝raw、ACL/路径link拒绝/排除备份、raw无正常store/log/chat输出、结构遍历不早退、actual sensitive停止与精确路径销毁。生产schema/K02准入另审真实结构/角色/无敏感结论/正反例；不能用合成误报证明实际误报。本docs-only不跑full backend。

ACR-008 / V9 当前补充：SOURCE-02/Gate3 对固定最新适用官方发布快照验收，不要求开放世界无未来新增；测试两 evidence_basis 的 DTO/UI 区分、历史个人直销但无成功当前检查拒绝、DNS/TLS/WAF/不可读/身份缺证/冲突保持未决、已知全面暂停与机构专属/场内/非直销/错误标的分类、快照全目标/份额缺口拒绝及 partial refresh 保留 accepted complete manifest。来源 terms/recurring-use 与完整性分开审查。本 docs-only Work 无 backend full regression。

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="test-01"></a>
## TEST-01 证据状态与测试金字塔

Requirement IDs: SYS-004、SYS-006、SYS-007、SYS-008、SYS-009、SYS-010、OPS-DEPLOY-001。

本文件是未来测试设计，本轮未创建/运行系统测试，也未宣称任何部署Gate PASS。未来测试按release commit/依赖lock、数据schema/规则version、OS/runtime、来源日期和原始证据记录结果。只允许文档一致性验证支持本架构提交，不能替代系统验收。

| 层 | 核心用例与证据 | 边界 |
| --- | --- | --- |
| Unit | 事实分类、日期/单位、区间端点、容忍带、纯域函数、输入校验 | 无网络/DB，可靠数值expected不是复制实现 |
| Calculation | 已知cashflows/手算benchmark、YTM反推、duration/DV01/贡献、r=0目标、缺失/负收益率/零成本 | QuantLib不能自己当唯一oracle；跨精度/平台一致 |
| Integration | 确认→revision/audit→run→risk→snapshot；源发布→generation→失效 | 不绕过实际事务/策略绑定 |
| API | session/匿名login CSRF、permissions、typed DTO、quote side、409/幂等/高影响challenge | 客户端mock不是后端permission证据 |
| Database | immutable版本/snapshot、外键保护、同事务审计、短写冲突/磁盘失败、restart persistence | 使用真实SQLite模式，不只内存DB |
| Data Collector Contract | 已归档原始官方fixture、schema/date/unit/share class、HTTP/parse/conflict/holiday/QDII | fixture PASS不等于live source可用 |
| Frontend Component | 状态独立、date、null、NOT_EVALUATED、fields/sections、摘要/二次确认、route顺序 | 不用颜色或0代未知 |
| E2E | Playwright真browser、真实后端/DB的九页、确认/策略/历史/amendment/归档/登录 | 自动E2E不等于USER_ACCEPTANCE_PASS |
| Production-like Local Acceptance | 完整原生运行、真实公开数据、磁盘DB、jobs、backup/restore和用户实际操作 | 记录人工结论，不能凭自动脚本代签 |

Python选择pytest+pytest-django，前端Vitest/Vue Test Utils，API测试DRF客户端+真实HTTP，E2E Playwright；它们为后续实施依赖候选，不在本轮安装或生成test files。替代Django unittest、Jest/Cypress都可满足要求；所选工具统一纯函数与真实集成测试，代价为双工具链，迁移难度低到中（fixture/selector/runner改造，验收标准不改变）。

<a id="test-02"></a>
## TEST-02 冻结需求回归矩阵

Requirement IDs: PORT-001、PORT-002、PORT-003、PORT-004、EQ-009、BOND-004、BOND-006、RISK-001、RISK-002、RISK-003、GOAL-003、GOAL-004、HIST-003、HIST-004。

必须用不同类别正反例证明：
Emergency含personal_total而默认排除战略分母；pending只物理计一次，intended不增加实际target holding，执行归因不豁免实际偏离；
目标初始值来自配置、修改生成版本，L/U容忍端点和无参数不可评估；
QDII受限不改目标/DCA战略分离/无自动替代或订单；
农行用户buy/sell侧不反转，净全价和应计息不重复、quantity面额/份数单位明确；跨币种金额不能直接相加，FX rate/每单位及日期缺失不能假设1；
部分债券数据缺失不重归一伪装完整组合；
GREEN+STALE仅在适用关键规则可可靠评估时成立；总体按 [RC-02](06-risk-calculation-engine.md#rc-02) 有序决策，可靠RED不被关键未知遮蔽、已知严重度不平均；
INFO及goal路径不能成投资风险；
目标缺假设/r=0/日期边界，BEHIND不产生增加风险建议；
新策略不能重算覆盖snapshot，amendment不覆写原件，resolved历史区分策略变更；
UI全部固定字段、九导航且无数据记录/导入/金融账户/交易/通知入口。

RISK-001 / RISK-002 / RISK-003 的总体状态回归至少覆盖以下矩阵，并在域聚合、API、前端组件和 E2E 层验证同一结果；以下是后续测试设计，本轮没有创建或运行业务测试：

| 输入 | 预期 overall Investment Risk | 必须同时检查 |
| --- | --- | --- |
| RED + critical unknown | RED | Data Status 独立；coverage 不完整；unknown_rules 与可靠 RED known_findings 均保留 |
| YELLOW + critical unknown（无可靠 RED） | NOT_EVALUATED | YELLOW known_findings 仍可见；未知不是严重度 |
| YELLOW + no critical unknown（无可靠 RED） | YELLOW | 所有适用关键规则可可靠评估；不平均为 GREEN |
| all GREEN/evaluable | GREEN | 适用关键规则全部可靠，unknown_rules 无关键未知 |
| unknown data must never fabricate GREEN | NOT_EVALUATED（适用关键未知且无可靠 RED） | 不把 null/MISSING/CONFLICT 当0或成功，不用空结果推断 GREEN |
| RED + YELLOW + no critical unknown | RED | 当前有效可靠 RED 为最严重已知风险；resolved/历史 RED 不参与当前聚合 |
| GREEN + STALE（输入仍可靠） | GREEN | Data Status=STALE，日期真实；若关键输入不再可靠且无 RED，则 NOT_EVALUATED |

每个用例还核对 evaluation_coverage、unknown_rules、known_findings 的计数/ID/原因/证据；不可评估的单项规则不因总体 RED 被伪造为可评估，optional missing 或明确 not applicable 不冒充 critical unknown。

跨系统“禁用能力”通过无路由/无依赖/权限、contract review及negative tests验证，不为被禁止能力写实现。

<a id="test-03"></a>
## TEST-03 九级部署门槛与证据

Requirement IDs: OPS-DEPLOY-001、OPS-007、OPS-001、OPS-002。

Gate顺序不可跳过，任何失败停在该Gate，改变release/关键配置后使受影响证据失效重新验证：

| Gate | 最小实际证据 |
| --- | --- |
| 1 AUTOMATED_TESTS_PASS | 全金字塔适用自动测试报告，明确release/dependency/schema/rule versions |
| 2 LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS | 隔离 Linux：静态 Frontend/Caddy HTTPS/Waitress-Django/独立 SQLite/systemd web 与单 scheduler；受控入口、非生产数据/独立密钥、持久目录/日志/健康、重启与 Codex 关闭独立运行；scheduler 实际安全运行另需操作授权。旧 LOCAL 名称保留。 |
| 3 REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS | T1实际公开来源、多个披露周期、两个管理人官方直销当前可申购场外份额池、NAV/QDII/ABC/合同，官网人工核对/来源使用许可与真实失败数据 |
| 4 LOCAL_DATABASE_PERSISTENCE_PASS | 隔离 Linux 专用 SQLite 保存后重启，账户/策略/审计/历史保持，外键与 immutable 约束有效；旧 LOCAL 名称保留。 |
| 5 BACKUP_RESTORE_PASS | GC 后 retained/pinned/current 状态的新目录真实 restore；历史 hash/策略/amendment 可校验，必要证据与配置；合法过期缺席允许，required/PRESENT 缺失拒绝；损坏/缺密钥失败测试 |
| 6 FULL_UI_WORKFLOW_ACCEPTANCE_PASS | 冻结九页及共享确认、策略摘要、归档、高影响、历史更正、健康全流程记录 |
| 7 FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS | 离线/429/parse/partial/conflict/stale/DB/job故障，日期不伪造；单项关键缺失不可评估，总体遵循 RC-02，可靠 RED 优先且未知/coverage 继续披露 |
| 8 USER_ACCEPTANCE_PASS | 用户本人经受控 HTTPS 入口实际使用同一 Linux 测试 RC 后明确确认，记录 release 和用户结论 |
| 9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION | 用户针对正式生产 release、生产主机/入口/费用/部署范围独立明确授权；测试部署记录不得复用 |

Automated tests alone must never authorize server deployment.

测试部署须先有独立 Owner 授权，限定 host/provider、入口、资源费用、期限、数据和回退。真实来源请求、scheduler 激活、Gate4 前的 GC/retention cleanup 演练（范围/保护/恢复点）、backup/restore、破坏性故障演练分别需要额外操作授权；仅部署或启动服务器不能使 Gate1、Gate2 或这些操作通过。每项 Gate 按真实 RC 证据签署，不从旧本地 PASS 推导 Linux PASS。

FULL_UI_WORKFLOW_ACCEPTANCE_PASS 可以由技术验收与自动E2E辅助，但不能替代第8项用户实际使用。Codex/GPT/自动测试不能签USER_ACCEPTANCE_PASS，也不能把架构review当作部署授权。

<a id="test-04"></a>
## TEST-04 故障、源稳定性与恢复验收

Requirement IDs: OPS-001、OPS-002、RISK-003、HIST-003、OPS-DEPLOY-001。

contract fixtures覆盖旧NAV重复抓取、源改版、份额币种误匹配、日期未来/缺失、报价单侧、净/全价未知、calendar不可用与官方源冲突。真实public validation独立于fixtures，并保存source dates/body hash/adapter version；农行匿名字段不全或基金池覆盖不全必须报告未通过。

ACR-006 来源角色验证另需证明 ChinaBond 每条 accepted 报价精确绑定农业银行，provider/institution 分开、投资者买卖方向、全价语义、价格分母/面值单位与币种、业务日期/时间、正常周期及休市。time-only 不补日期/时区，查询日期绑定须官方语义证据与独立复核，缺项不造 lag/FRESH；ABC fallback 仅安全访问且同语义，冲突与字段来源保留。UDR-005 风险接受与 terms evidence 各自绑定；SOURCE-06 不因 quote 来源改变而被视为完整。source-role、fixtures 或请求成功均不能代替 SOURCE/Gate PASS。

ACR-007的具体运输/schema实现准入另需精确候选独立review及正反证据：固定单endpoint/0002/七字段和单日拒绝caller target/header/selector/extra keys/range；实际DNS/SSRF/默认TLS/无redirect/auth/cookie/proxy、预检后DNS变化与实际公网连接；2MiB边界/timeout/5秒共享host预算/一次尝试与429无风暴。完整JSON MIME/语法/duplicate key/非有限数/每层schema字段类型长度、无敏感内容检查；未知字段/结构/error schema/敏感字段不得落body或任意文本日志。截断prefix hash不冒充完整hash，projection不冒充raw，合格原件的WU-012原子引用及validation/current/conflict/history保护可验证。六券仅验证，新code通用路径、非五类安全排除与未知类别缺证均需覆盖。此处只是测试设计，没有新的runtime/schema或SOURCE PASS；SOURCE-05仍须多个真实正常cycle/holiday/no-quote等必需证据，之后WU-017 targeted→独立review→fresh完整backend→普通集成。

job restart、lease丢失、双scheduler、重复slot/请求、写锁、disk full、进程中断、snapshot错过cutoff与backup部分包验证“不伪造新日期、不覆盖历史、不重复提交”。local真实DB中保存并重启，不用tests内in-memory DB冒充persistence Gate。

restore使用真实用户形状的脱敏/私有数据包、隔离运行，核对strategy hashes、snapshot originals/amendment链、冻结风险值/证据契约、必要输入/pins、body lifecycle 与 schema版本。完整旧计算 replay 只在必要输入仍存在/显式 pin 时验证，不能因合法 GC 缺席而否定历史 integrity；PRESENT/required 缺失仍失败。按保管设计真实演练，不只检查备份文件存在。

<a id="test-05"></a>
## TEST-05 性能与发布范围

Requirement IDs: OPS-007、OPS-DEPLOY-001。

性能目标在隔离 Linux 测试环境按实际用户规模测量：页面时延、基金池增量/全量、SQLite lock wait、原始证据/备份增长、scheduler 资源和 restore 耗时，并核对批准的资源与费用上限；不在设计阶段宣称容量达标。安全/功能/可靠性先于展示数量。

本轮架构freeze work只做文档链接、Requirement IDs、覆盖、来源/公式/单位、Git scope和冻结blob检查。真实test scripts、collector fixtures、运行配置、service definitions和实施计划均等待后续独立review及明确授权。

<a id="test-06"></a>
## TEST-06 Rolling retention / safe GC 未来测试矩阵

Requirement IDs: SYS-010、UI-006、UI-007、EQ-003、EQ-004、EQ-007、EQ-009、BOND-003、BOND-005、BOND-006、GOLD-004、RISK-001、RISK-002、RISK-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、OPS-007、OPS-DEPLOY-001。

以下是后续实现必须具备的测试设计，本次未写或运行 GC 测试，未宣称 Gate PASS。使用真实 SQLite DELETE mode、受控 body 文件和实际事务/服务，跨 unit/database/integration/backup 层验证；预期依据 [ACR](changes/ACR-001-market-data-rolling-retention.md)，不能只测试 cutoff 查询。

| ID | 输入/故障 | 必须验证的结果 |
| --- | --- | --- |
| A | 旧无引用公开 observation，所有保护均不适用 | eligible；retention 能删，非 GC 调用被拒绝；业务历史不变 |
| B | 日期未早于 cutoff 的 observation | retained，含恰等于 cutoff 的边界 |
| C | 500 天 latest accepted NAV，无新有效值 | retained，source/semantic key/date 不变，STALE 不变 MISSING |
| D | 活动 drawdown/NAV/index window 及前置边界样本 | retained，序列/完整性不被 GC 改变 |
| E | 显式 pin，含 durable 和临时 owner 仍活跃 | retained；到期不能绕过引用，释放后重查其他 pin |
| F | unresolved conflict/correction 双方及 lineage/body | retained，不因年龄或单侧 accepted 误删 |
| G | 独立 body 期限已过且无任何有效 body 引用/pin | pruned；必要 metadata/hash 留存，availability=PRUNED |
| H | 两个记录共享 content-addressed body，一个到期 | 任一 retained body reference 存在时不能物理删；显式 metadata-only 后按全部资格重查 |
| I | 相同 cleanup rerun/checkpoint | 幂等；不重复删除/计数或伪造 source freshness |
| J | 批次中断、PRUNING 各文件/DB 步骤崩溃 | 未提交回滚、已安全提交不破坏当前状态，retry/协调后无 FK/body 悬空或 false PRESENT |
| K | 删除权限/锁/磁盘/IO 失败 | 数据留存，maintenance warning only；不直接触发 RED/MISSING/CONFLICT/NOT_EVALUATED |
| L | GC 后读取 snapshot/report/risk originals 与 amendment | 展示/原策略/版本/date/source/payload/root/hash 不变且可校验；缺旧输入 replay 明确 unavailable |
| M | GC 后 backup + 新目录 restore | retained/pinned/current/fallback/window/config/metadata 恢复；合法过期不要求；required/PRESENT 缺席必须 FAIL |
| N | policy 比活动 window 激进 | 拒绝删 protected rows、显示配置问题；不缩短 window/停用规则 |
| O | current/in-flight ValuationRun及CalculatedMetric的market输入 | 全部强逻辑保护，GC不能删；输入解析/登记保护并发安全，durable history发布前不得释放 |
| P | superseded非历史run/metric只保留逻辑provenance | run存在不永久pin otherwise eligible market row；GC可完成且无dangling required FK，run/manifest hash不被改写；显式owner/pin另行保护 |
| Q | 普通snapshot/report使用历史NAV/index窗口 | 自足紧凑manifest保存digests/summaries/root/output/hash和窗口元信息；不为exact replay复制完整normalized rows/full series/raw bodies，GC后仍可读校验 |
| R | EXPLICIT_HISTORICAL_EVIDENCE精确replay pin | 完整所需normalized rows/series/raw bodies及版本保持，普通retention不能剪除；单hash/单行pin不足以冒充完整replay范围 |
| S | backup前旧body合法GC且标PRUNED，artifact/current/pinned要求完整 | 在隔离restore核对manifest/hash/FK/policy/pins/lifecycle后PASS；不要求复活该body，明确预期缺席 |
| T | backup包要求required/pinned或标PRESENT的body意外缺失 | restore/integrity FAIL；不得重标PRUNED或忽略hash/保护不一致求PASS |

补充：未知 policy/日期/保护解析 fail closed；新持仓/新 pin/窗口/来源 revision 在选候选后变化使 generation 校验失败并重查；FX as-of floor、quote side/price basis/currency、最新 universe 完整依赖；backup lease 与 GC/同 hash collector 同时运行；PRESENT 意外缺失与正常 PRUNED 区分；原 manifest 缺自足字段时保留 legacy 引用；误删必要输入必须报 integrity failure；较短 body TTL 不能消除 SOURCE_VALIDATION 或精确 replay pin；可选压缩必须独立维护，不在 GC 测试中隐式执行。

Gate3 验证证据按独立有效窗口保护，Gate4 验证权限/FK/persistence及O/P生命周期，Gate5 覆盖M/S/T，Gate7 覆盖J/K/N；历史/HistoryDTO与amendment回归L/Q/R，并发发布/释放覆盖O/P。自动测试不能替代实际 source/restore/user acceptance 或部署授权。

<a id="test-07"></a>
## TEST-07 当前用途、机器地图与部署前确定性验证

Requirement IDs: SYS-011、OPS-008、OPS-009、OPS-010、EQ-010、OPS-DEPLOY-002。

docs-only freeze运行schema、内部link/anchor、79稳定需求/primary唯一、44nodes/100directedges table与Mermaid一致无环、manifest/blob及runtime未变检查；无runtime变化不重跑backend full，不把历史1946称fresh。机器YAML采用JSON语法/YAML1.2子集，stdlib json严格加载，schema_version/topkeys/enums/uniqueIDs/actualpaths/publicsymbols/source/adapter/config/job绑定均需确定性检查，不能只检测文件存在。

未来adapter/快照变更必须正反例验证：当前用途与明示禁止、精确身份/日期/币种/target/coverage、schema/敏感值、atomic publish、失败/partial保留last valid且不刷新日期、adapter替换后业务模型/StrategyVersion及历史hash不变、自动cadence在hard ceilings内且retry不增机会。运输/native/security既有门槛继承；future runtime变更在targeted/security及fresh独立review零实质后，完整backend在最终受审tree执行，相关frontend行为变更执行对应frontend测试；不将这种未来义务当本轮已运行。

部署前机器地图必须绑定最终integrated main及实际部署拓扑，核对module/path/symbol/source-adapter registry/scheduler/config/storage/backup/health/deploy。materially stale、关键TBD或声明implemented但路径不在main、unknownadmission伪装PASS均使maintenance gate FAIL。fresh独立architecture/security/maintainability review零实质后重新freeze/publish，仍不替代Gate1..9与用户server授权。
