# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

WU042新增分阶段状态：最低实际准入后可IN_TRIAL_ACCEPTANCE_PENDING并开始一个日历月，仍40/44；完整G3/G4/G6/G7及其余必需项实际闭合、独立完成审查和集成后才41/44。WU041完成事实不重开。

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

# Work Units

2026-10-26 **IPCR-019 / Plan V20 治理候选（未发布）**：见 [UDR-002](../decisions/UDR-002-phased-local-backup.md) 与 [IPCR-019](changes/IPCR-019-phased-local-backup-admission.md)。WU039 Phase 1 本地一致性备份/加密能力/新目录恢复可形成受审阶段成果，但 WU039 仍非 `INTEGRATED_COMPLETE`；独立副本与从独立介质真实恢复留在 Phase 2。WU040 仅在 Phase 1 代码已受审集成且另获授权后可有限开展非生产测试准备，不取得完整 WU040/Gate PASS；WU041–044 原正式门禁保持。44 WU、100 直接边、完成 WU001–038=38/44 不变。下方 V19/历史段保留原冻结时点语义，当前发布权威仍是 Plan V19。

2026-10-26 prospective V19 candidate: [IPCR-018](changes/IPCR-018-linux-server-first-testing.md) / [ACR-021](../architecture/changes/ACR-021-linux-server-first-testing.md) / [BCR-008](../changes/BCR-008-linux-server-first-acceptance.md). WU039–WU044 下列修订尚未发布或实施；当前已发布 Plan V18、Architecture V21、Product V7 及 main 已集成 WU001–WU038 的事实不变。44 WU / 100 边不变；旧本地阶段和 STOP 证据为历史，不作为 Linux Gate PASS。

V16 storage lifecycle candidate：[IPCR-015](changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md) / [ACR-018](../architecture/changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)，CANDIDATE / NOT PUBLISHED。仅WU012/WU017以下前瞻行更新，其余42个section和DAG/primary mapping不变；79需求/44WU/100直接边/21完成不变，不否定既有WU012接受、不静默迁移已准入source。当前transport基础ADMITTED，BodyStore NOT_ADMITTED、SOURCE05 NOT_PASS、WU017 NOT_IMPLEMENTED、WU020 NOT_ELIGIBLE。旧phase文字保留历史，当前状态以DEVELOPMENT_STATUS为准。本波review后STOP，不publication/runtime/调度/清理。

V15 SOURCE-05 candidate：[IPCR-014](changes/IPCR-014-source05-normalized-quote-semantics.md) / BCR007 / ACR017，CANDIDATE/NOT PUBLISHED。仅WU017 section合同增量；其他43节原文和44WU/100edges/79需求primary不变。旧phase状态保留历史，当前DEVELOPMENT_STATUS最新段为准：21/44、WU016已集成。WU017 predecessor仍仅WU012，消费WU018数据不加DAG边；SOURCE05 PASS仍是实现gate。三类fresh review后返回Owner决定publication，本轮无runtime/网络/发布，transport/BodyStore NOT_ADMITTED、WU020 NOT_ELIGIBLE、scheduler/cleanup DISABLED。

V14 evidence-policy candidate：[IPCR-013](changes/IPCR-013-source02-owner-default-direct-sales.md) / [BCR-005](../changes/BCR-005-source02-owner-default-direct-sales.md) / [ACR-016](../architecture/changes/ACR-016-source02-owner-default-direct-sales.md)，仅精确21code的DIRECT_SALES_ELIGIBILITY允许Owner default（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19），negative>positive>default，Owner不冒充official。其他八组632/632 official，58direct EID+21Owner，690EID+21Owner=711业务格，29/48/2/0不变。三类fresh治理review/metadata publication→fresh SOURCE02 closure review PASS→本轮直接WU014候选→targeted/fresh code review/最终fresh full→STOP，不016/020/下一WU、不activation/push/merge。旧source后STOP/711全EID及自动前进016仅保留原phase，当前本记录精确覆盖。44WU/100边/79需求primary保持；候选NOT PUBLISHED。

V13 SOURCE02 source-role candidate：[IPCR-012](changes/IPCR-012-source02-eid-unified-formal-source.md) / [BCR-004](../changes/BCR-004-source02-eid-unified-formal-source.md) / [ACR-015](../architecture/changes/ACR-015-source02-eid-unified-formal-source.md)：正式生产入口CSRC_EID，manager网站不再是强制生产依赖；管理人依法披露在EID的exact-share字段须语义/时点/scope可验。先三类fresh独立治理review全PASS并metadata-only publication，再EID-only 79×9=711核验及fresh source review。旧manager历史不补覆盖。Owner本轮明确STOP于来源结论：无WU014 runtime，不开始WU016/WU020，不启scheduler/cleanup，不push/merge；覆盖旧IPCR011的本轮自动继续runtime措辞。44 WU/100边/79需求primary及79行业务29/48/2/0不变；下述旧phase记录保留原时点，当前NOT PUBLISHED。

V12 governing candidate: [IPCR-011](changes/IPCR-011-linux-unified-source-infrastructure.md) / [ACR-014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md) prospectively define Linux production, shared generic source transport, and one refresh-policy schema with equal initial defaults and independent fund/bond state. After exact governance review/publication/integration, the current user authorizes automatic continuation through eligible predecessors; older NO_RUNTIME_AUTHORIZATION_THIS_WAVE / return-and-STOP notes below retain their original phase only. SOURCE02 PASS ->014 integrated ->016; SOURCE05 PASS ->017; all013..019 integrated ->020. No source/WU/admission is earned by this plan. Scheduler/cleanup stay DISABLED, server/deployment/Gate8/9 not authorized. 79 requirements /44 WUs /100 edges unchanged; ProductV4/FrontendV3 unchanged. Windows-only failures cannot independently reject Linux admission; platform-neutral defects remain production relevant.

V11 governing candidate：[IPCR-010](changes/IPCR-010-current-use-refresh-maintenance.md)对齐ProductV4/BCR003、ArchitectureV14/ACR013，FrontendV3不改。79需求/primary（旧73+6新ID）、44WU/100直接边；维护部署前门槛纳入既有WU044，不加节点/边、不跳Gate1..9。当前SOURCE02/05 NOT_PASS，transport/BodyStoreNOT_ADMITTED、014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；013/015/018/019/030既有集成保留。三个STOP根永久封存，本波不设计新根、不实现runtime/前端、不探源、不启scheduler/cleanup、不部署、不重跑backend full。新合同只在fresh exact独立review零实质+metadata publication+普通main集成后生效；旧版本/阶段/73映射/未开始文字保留历史时点，不替代当前manifest与DEVELOPMENT_STATUS。发布后返回A–M并STOP，下一波需用户继续开发。

PlanV10候选补充：SOURCE05新的Option-A reserve/spend-before-wire实现按[IPCR-009](changes/IPCR-009-source05-option-a-reservation-ledger.md)；替代V9 registry整链/TxR方向，SQLite原子SPENT_PENDING与完整债务READY，无同SID对抗要求，但正常失败/跨进程/实际send时序不放宽。014/016/017/020前置、44节点/DAG及031..038formalFigmaHOLD均不改，未新授权scheduler/cleanup。

V9 current-authority alignment：[IPCR-008](changes/IPCR-008-source05-layered-transport-source-budget.md) / Architecture V12 / ACR011，新增运输基础不开始WU017。固定source身份非DB/file path；Windows HKU registry预算、host GET/POST共享锁/退避、strict v1独立门禁和BodyStore独立准入。旧Wave8永久STOP，新root三次同根因STOP；具体模块/接口/native tests及fresh完整后端门槛见IPCR008。其他43WU、44节点/73primary/100directedges保持；SOURCE02/05未PASS，014/016/017/020未实施。

V8 current-authority alignment：[IPCR-007](changes/IPCR-007-source05-exact-issueracct-role-risk.md) / Architecture V11 / ACR-010 / UDR-009；Product/Frontend V3、SOURCE02及其他43WU/DAG不变。下文旧authority/status是历史；仅精确issuerAcct残余角色风险前置对齐，不开始017，schema/BodyStore/transport/SOURCE分别待准入。

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Authority: `PRODUCT_BASELINE_V3` / `FRONTEND_BASELINE_V3` / `ARCHITECTURE_BASELINE_V10`

本文件属于 IMPLEMENTATION_PLAN_V2 / FROZEN / READY FOR PUBLICATION；Publication: PENDING / NOT PUBLISHED。WU-001..009 为 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED；Current authorized Work Unit: NONE。仅修改规划文档，不实现 retention/GC，不执行 WU-010，不发布 plan manifest，不修改 DEVELOPMENT_STATUS，不合并 main。完整 release/source/deployment Gates 仍 NOT RUN，服务器 NOT AUTHORIZED；已集成 WU 的既有测试/兼容证据按其历史记录保留。

## 共同执行合同

WU-001..009 的 scope/路径与接口为已批准的历史规划，不追加 ACR-001 义务；WU-010..044 字段中的路径为未来获授权时预计创建/修改，不构成创建授权。后续 retention 集成由下列受影响 WU 承担。各WU只处理自己scope；不得为完成进度顺手修改相邻模块。所有WU必须独立测试、普通commit、GPT review；失败修复返回所属WU。 V11反向责任覆盖：下列Frozen Requirement IDs已同步79映射中新6个ID的全部40项primary/supporting职责。新增合同前瞻适用于后续相关变更与验收；已集成WU的历史完成仅指当时scope，不宣称新要求已完成runtime验证，不重写其原审批/证据。

R0 = 普通代码/配置回退提交，不改已接受事实；R1 = persistence变更先备份与核验，已有数据不能随意reverse/drop，需review的forward修复或隔离restore；R2 = calculator/rule/run错误用新版本/新run/amendment，不覆盖历史；R3 = 停source/job/发布指针，保留 accepted 数据/原日期/证据，除非 ACR-001 授权的 retention service 已证明其完整资格与保护条件；Git 回退不能复活已 GC 的数据；R4 = 结束验收或未来部署，保留失败证据，重验新RC。任何回退都不得改冻结baseline或重写published history。

每WU必须返回E0：repository/ID、授权scope、pre-work HEAD、commit/parent/live main、changed files、git status、命令/exit code/测试输出、OS/runtime/lock/schema/rule/adapter/config版本、相关Requirement ID正反例、冻结blob核对、deviations与next_action。私有账户、secret、session/token和原始敏感资料不进入Git/公开报告。source/restore/用户签字证据还须保留真实来源与时点。

实施WU的步骤共同遵循：

- [ ] 核对具体WU授权、已review前置commit、被冻结Spec/接口及独立worktree。
- [ ] 编写本WU必要的失败用例并证明预期失败，或为非编码验收WU核对已有测试与证据前置。
- [ ] 最小实现本scope，完成相关自动测试、manual validation和security checks。
- [ ] 核对需求回归、Git范围、冻结blob、回退方案；按E0打包证据并独立提交。
- [ ] 返回GPT独立review，未通过不merge，不自动推进下一个WU。

## WU索引

| WU | Name | 状态 |
| --- | --- | --- |
| [WU-001](WORK_UNITS.md#wu-001) | Project Skeleton、Dependency Lock 与早期兼容性 | INTEGRATED / COMPLETED |
| [WU-002](WORK_UNITS.md#wu-002) | Authentication & Security Shell | INTEGRATED / COMPLETED |
| [WU-003](WORK_UNITS.md#wu-003) | Persistence、Revision & Audit Primitives | INTEGRATED / COMPLETED |
| [WU-004](WORK_UNITS.md#wu-004) | Strategy Versioning & Configuration | INTEGRATED / COMPLETED |
| [WU-005](WORK_UNITS.md#wu-005) | Fund Manual Facts & Shared Confirmation | INTEGRATED / COMPLETED |
| [WU-006](WORK_UNITS.md#wu-006) | Bond Manual Facts | INTEGRATED / COMPLETED |
| [WU-007](WORK_UNITS.md#wu-007) | Cash Manual Facts | INTEGRATED / COMPLETED |
| [WU-008](WORK_UNITS.md#wu-008) | Pure Valuation、Allocation & Goal Calculation | INTEGRATED / COMPLETED |
| [WU-009](WORK_UNITS.md#wu-009) | Pure Risk Rules & Ordered Aggregation | INTEGRATED / COMPLETED |
| [WU-010](WORK_UNITS.md#wu-010) | Single Bond QuantLib Adapter | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-011](WORK_UNITS.md#wu-011) | Bond Portfolio Metrics & Controls | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-012](WORK_UNITS.md#wu-012) | Public Market Data Foundation | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-013](WORK_UNITS.md#wu-013) | Current Fund NAV、Metadata & QDII Disclosure | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-014](WORK_UNITS.md#wu-014) | S&P 500 / Nasdaq 100 Manager Direct-Sales OTC Universe | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-015](WORK_UNITS.md#wu-015) | Index / Gold Reference & Conditional FX | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-016](WORK_UNITS.md#wu-016) | QDII Purchase Constraints | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-017](WORK_UNITS.md#wu-017) | ABC Bond Market Treasure Quotes | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-018](WORK_UNITS.md#wu-018) | Bond Contract Information & Conventions | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-019](WORK_UNITS.md#wu-019) | Scheduler Lease、JobRun & Health Foundation | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-020](WORK_UNITS.md#wu-020) | Public Refresh & Retention Jobs | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-021](WORK_UNITS.md#wu-021) | Valuation / Risk Publication、Rebalance & Lifecycle | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-022](WORK_UNITS.md#wu-022) | Monthly Snapshot & Cutoff | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-023](WORK_UNITS.md#wu-023) | Historical Reports & Amendments | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-024](WORK_UNITS.md#wu-024) | Current Asset Read APIs | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-025](WORK_UNITS.md#wu-025) | Risk & Goal Read APIs | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-026](WORK_UNITS.md#wu-026) | History Read / Amendment APIs | BLOCKED_PENDING_ACR020_IPCR017_PUBLICATION（candidate；未实施） |
| [WU-027](WORK_UNITS.md#wu-027) | System Health / Settings APIs | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-028](WORK_UNITS.md#wu-028) | Frontend Shell、Login & Common Components | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-029](WORK_UNITS.md#wu-029) | Frontend Strategy Settings | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-030](WORK_UNITS.md#wu-030) | Frontend Shared Manual Confirmation Forms | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-031](WORK_UNITS.md#wu-031) | Frontend Overview | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-032](WORK_UNITS.md#wu-032) | Frontend Equity | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-033](WORK_UNITS.md#wu-033) | Frontend Bonds | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-034](WORK_UNITS.md#wu-034) | Frontend Gold | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-035](WORK_UNITS.md#wu-035) | Frontend Cash | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-036](WORK_UNITS.md#wu-036) | Frontend Risk | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-037](WORK_UNITS.md#wu-037) | Frontend History | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-038](WORK_UNITS.md#wu-038) | Frontend System Settings & Health | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-039](WORK_UNITS.md#wu-039) | Backup / Restore & Encrypted Independent Copy | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-040](WORK_UNITS.md#wu-040) | Isolated Linux Test Native Runtime | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-041](WORK_UNITS.md#wu-041) | Full Release Automated Test Suite | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-042](WORK_UNITS.md#wu-042) | Isolated Linux Real Environment Acceptance | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-043](WORK_UNITS.md#wu-043) | User Acceptance | PLANNED / NOT AUTHORIZED / NOT STARTED |
| [WU-044](WORK_UNITS.md#wu-044) | Server Deployment — Conditional / NOT AUTHORIZED | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-001"></a>
## WU-001 — Project Skeleton、Dependency Lock 与早期兼容性

| Field | Definition |
| --- | --- |
| WU ID | WU-001 |
| Name | Project Skeleton、Dependency Lock 与早期兼容性 |
| Objective | 建立无业务功能的可运行骨架，提前检验原生 Windows 技术线。 |
| Frozen Requirement IDs | SYS-001、SYS-002、SYS-003、SYS-004、SYS-005、OPS-007、OPS-DEPLOY-001、SYS-011；另受README全局约束 |
| Architecture sections | [AS-02](../architecture/01-system-architecture.md#as-02)；[DEPLOY-01](../architecture/12-deployment-design.md#deploy-01)；[ADR-001](../architecture/adr/ADR-001-backend.md#choice)；[ADR-002](../architecture/adr/ADR-002-frontend.md#choice)；[ADR-003](../architecture/adr/ADR-003-database.md#choice)；[ADR-005](../architecture/adr/ADR-005-charting.md#choice)；[ADR-006](../architecture/adr/ADR-006-native-runtime.md#choice)；[ADR-008](../architecture/adr/ADR-008-calculation.md#choice) |
| Dependencies / predecessor WUs | 无技术前置；未来必须先取得本WU执行授权 |
| In scope | Python3.13/Django5.2 LTS/受维护且兼容的DRF3.x/Waitress3；Vue3/TypeScript/Vite/Element Plus2/ECharts6；pytest、Vitest、Playwright基础；配置分层、开发入口、精确版本/hash锁；COMPAT-01至07。 |
| Explicit out of scope | 业务模型、业务接口、九页业务功能、真实采集、证书信任、系统服务。 |
| Files/directories expected | backend/pyproject.toml；backend/requirements.lock；backend/pam/config/{settings,urls,wsgi}.py；frontend/{package.json,package-lock.json,vite.config.ts}；frontend/src/main.ts；ops/local/dev.ps1；backend/tests/test_runtime_smoke.py；frontend/src/runtime.spec.ts；frontend/tests/smoke.spec.ts |
| Database changes | 只在临时目录执行SQLite烟雾；不创建业务schema/migration。 |
| API changes | 仅进程alive开发烟雾入口，响应不含资产或健康细节。 |
| Frontend changes | 仅无业务Vue挂载、工具链和测试runner基础 |
| Tests required | Python/Argon2/DRF/QuantLib import；Django启动；Waitress loopback HTTP；Node24 build；SQLite DELETE、外键、Online Backup、两连接锁等待；前端mount与浏览器启动；记录Win/Linux平台artifact差异。 |
| Manual validation | 原生Windows路径含空格时启动/停止；确认只有无业务空白骨架，Node只用于构建。 |
| Security checks | 逐依赖官方维护/安全/支持矩阵核对；secret不入Git；仅loopback；无金融或付费依赖。 |
| Acceptance criteria | 全部COMPAT检查有命令、OS/architecture/runtime/lock/hash及结果；不可用binary或不兼容即STOP并报GPT，不偷偷换技术线。 |
| Rollback strategy | R0：回退代码/配置候选；删除仅属于本WU的临时试验目录须核对路径，不接触后续数据。 |
| Evidence to return to GPT | E0 + COMPAT矩阵、官方支持/安全核查引用、锁文件哈希、Windows启动记录。 |
| Whether user decision is required | 本地HTTPS/证书信任留待UDR-001；本WU用loopback HTTP，不作Gate2声明。 |
| Interfaces / consumes / produces | 产生配置加载协议、开发入口、受锁依赖环境；后续WU不得重新私自选择主要技术线。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-002"></a>
## WU-002 — Authentication & Security Shell

| Field | Definition |
| --- | --- |
| WU ID | WU-002 |
| Name | Authentication & Security Shell |
| Objective | 形成单owner认证、会话与服务端权限边界。 |
| Frozen Requirement IDs | SYS-006、SYS-007、UI-007、OPS-007；另受README全局约束 |
| Architecture sections | [SEC-01](../architecture/09-security.md#sec-01)；[SEC-02](../architecture/09-security.md#sec-02)；[API-01](../architecture/04-api-design.md#api-01)；[ADR-007](../architecture/adr/ADR-007-authentication.md#choice) |
| Dependencies / predecessor WUs | [WU-001](WORK_UNITS.md#wu-001) |
| In scope | Django Auth/Argon2id/DB session；匿名login CSRF、POST logout、session查询、owner本机交互创建/恢复；限速、权限和基础安全headers。 |
| Explicit out of scope | 公开注册、邮件找回、第三方登录、资产业务；HTTPS Gate留待WU-040。 |
| Files/directories expected | backend/pam/authentication/{views,permissions,owner,models}.py；backend/tests/api/test_authentication.py；backend/tests/security/test_session.py |
| Database changes | Django内置auth/session migration；LoginAttempt及有界cooldown记录，不重复创建另一套用户身份。 |
| API changes | /auth/login、/auth/logout、/auth/session及CSRF引导；保护API空壳。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 匿名login无CSRF被拒；全部写请求CSRF；session轮换、idle/absolute expiry、logout/密码更改失效；匿名详细API403；双维限速恢复。 |
| Manual validation | 本机创建owner后登录/退出；权限失败可分辨机器code，未登录不能读健康细节。 |
| Security checks | 无明文密码CLI参数/日志；HttpOnly/SameSite；HTTPS环境Secure；无长期browser bearer；详细响应no-store。 |
| Acceptance criteria | 单owner成功，注册路由不存在；服务端权限与失败路径通过，不能仅依赖前端guard。 |
| Rollback strategy | R1：保留owner/审计数据；认证故障停服务，不通过开放权限或关闭CSRF回退。 |
| Evidence to return to GPT | E0 + 权限/CSRF矩阵、session与限速结果；密码及token不作为证据回传。 |
| Whether user decision is required | 本地密码选择已确认，无需再问。 |
| Interfaces / consumes / produces | 产生OwnerIdentity与SessionContext；后续命令从服务端会话取得owner，不能信任客户端owner字段。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-003"></a>
## WU-003 — Persistence、Revision & Audit Primitives

| Field | Definition |
| --- | --- |
| WU ID | WU-003 |
| Name | Persistence、Revision & Audit Primitives |
| Objective | 建立最小持久化、数值与审计基础，不一次创建全系统schema。 |
| Frozen Requirement IDs | SYS-002、SYS-010、RISK-007、HIST-003、HIST-004、OPS-007；另受README全局约束 |
| Architecture sections | [DB-01](../architecture/03-database-design.md#db-01)；[DB-02](../architecture/03-database-design.md#db-02)；[DB-03](../architecture/03-database-design.md#db-03)；[DB-04](../architecture/03-database-design.md#db-04)；[DM-01](../architecture/02-domain-model.md#dm-01) |
| Dependencies / predecessor WUs | [WU-002](WORK_UNITS.md#wu-002) |
| In scope | System metadata/data_generation、UUID/UTC/业务日期、scaled整数/十进制字符串、revision/audit/confirmation与amendment公共协议；source/evidence身份基础；短事务/CAS/外键保护。 |
| Explicit out of scope | 策略全文、所有持仓表、全部观测/历史表一次落库；REAL金融运算、WAL、网络磁盘。 |
| Files/directories expected | backend/pam/core/{values,revision,transactions,models}.py；backend/pam/core/migrations/；backend/tests/database/test_core_persistence.py |
| Database changes | 基础metadata/generation/audit表及typed source/evidence引用协议；MarketSource/RawMarketEvidence实际表由WU-012建立，业务专属schema由后续所属WU新增。StrategyVersion/AccountConfirmation/amendment共有字段协议先固定。 |
| API changes | 无新业务endpoint；只提供域事务基础。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 实际磁盘SQLite DELETE/foreign_keys；5秒初始busy_timeout与有界重试；scaled往返、非有限/溢出拒绝；old/new审计同事务；CAS冲突；受保护引用；网络/计算不占写事务。 |
| Manual validation | 保存基础记录后关闭进程重开；路径、权限、锁等待及失败不产生半份审计。 |
| Security checks | 数据根在web外；日志不写账户值；任意文件路径不可由API提供。 |
| Acceptance criteria | 精度、原子性及CAS证据成立；不使用SQLite不支持的行级锁假设；后续schema有明确所属WU。 |
| Rollback strategy | R1：仅空的隔离测试库可逆migration；已有事实时备份并明确review后forward修复/隔离restore，禁止随意drop表。 |
| Evidence to return to GPT | E0 + schema版本、磁盘DB测试、数值往返/锁冲突/原子审计结果。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产生DecimalValue/BusinessDate、RevisionRef、DataGeneration、AuditChange、SourceRef/EvidenceRef及受控短事务协议。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-004"></a>
## WU-004 — Strategy Versioning & Configuration

| Field | Definition |
| --- | --- |
| WU ID | WU-004 |
| Name | Strategy Versioning & Configuration |
| Objective | 完整实现策略参数、目标定义与不可变激活事件。 |
| Frozen Requirement IDs | SYS-003、SYS-005、UI-005、UI-006、PORT-002、PORT-003、PORT-005、EQ-002、EQ-008、EQ-009、BOND-007、BOND-008、CASH-004、GOAL-001、GOAL-003、HIST-003、OPS-004、OPS-005、OPS-006、OPS-007；另受README全局约束 |
| Architecture sections | [DM-05](../architecture/02-domain-model.md#dm-05)；[DB-02](../architecture/03-database-design.md#db-02)；[DB-03](../architecture/03-database-design.md#db-03)；[API-04](../architecture/04-api-design.md#api-04)；[RC-02](../architecture/06-risk-calculation-engine.md#rc-02) |
| Dependencies / predecessor WUs | [WU-003](WORK_UNITS.md#wu-003) |
| In scope | 顶层/权益区间、两侧容忍、duration/YTM三模式、gold/cash、freshness/calendar/disclosure、rebalance、goal；preview摘要/hash/base-version；version/activation。 |
| Explicit out of scope | 交易、隐含容忍阈值、旧版本PUT/PATCH/DELETE、用新策略改历史。 |
| Files/directories expected | backend/pam/strategy/{models,schema,service,api}.py；backend/pam/strategy/migrations/；backend/tests/{unit/test_strategy_schema.py,database/test_strategy_immutable.py,api/test_strategy_versions.py} |
| Database changes | StrategyVersion/Parameter/Activation/GoalDefinition，不可变与同事务发布约束。 |
| API changes | GET strategies/current/id；POST strategies/preview与新版本activation；目标修改同属策略版本。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 冻结默认区间为可修改seed；sum lower≤1≤sum upper；fraction/百分点/年单位；缺容忍不能造默认；preview重放/旧version409；激活追加与历史引用不改。 |
| Manual validation | 修改配置先看old/new摘要，保存后旧版本仍可读；初始化不复制历史40岁/200万元。 |
| Security checks | owner权限、CSRF、内容hash绑定、schema长度/单位边界，无任意secret配置。 |
| Acceptance criteria | 全部冻结参数有typed schema；默认来源可追踪，缺必要参数对应规则不可评估；新版本不覆盖旧版。 |
| Rollback strategy | R1：用追加激活事件恢复旧配置；不删除版本/激活历史，不回写历史assessment。 |
| Evidence to return to GPT | E0 + 参数清单对照、版本hash、preview/激活/不可变正反例。 |
| Whether user decision is required | 普通策略参数由用户在未来UI配置；现在不索取阈值或目标。 |
| Interfaces / consumes / produces | 产生StrategyVersionRef、完整StrategyParameters/GoalDefinition及激活选择；所有计算显式传版本。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-005"></a>
## WU-005 — Fund Manual Facts & Shared Confirmation

| Field | Definition |
| --- | --- |
| WU ID | WU-005 |
| Name | Fund Manual Facts & Shared Confirmation |
| Objective | 实现共用基金确认流程及股票/黄金人工持仓与当前DCA。 |
| Frozen Requirement IDs | SYS-006、SYS-008、SYS-010、EQ-002、EQ-003、EQ-004、EQ-005、EQ-006、EQ-008、GOLD-001、GOLD-002、GOLD-003、OPS-003、OPS-005；另受README全局约束 |
| Architecture sections | [DM-02](../architecture/02-domain-model.md#dm-02)；[DM-04](../architecture/02-domain-model.md#dm-04)；[API-03](../architecture/04-api-design.md#api-03)；[DB-02](../architecture/03-database-design.md#db-02) |
| Dependencies / predecessor WUs | [WU-004](WORK_UNITS.md#wu-004) |
| In scope | 基金身份/份额/总成本/在途、模块独立确认、carry-forward草稿、preview/高影响challenge、归档与revision；股票三桶、仅当前DCA。 |
| Explicit out of scope | 金融账户连接、Excel/CSV/PDF/OCR、逐笔定投成交、将人工输入充当官方NAV。 |
| Files/directories expected | backend/pam/accounts/{funds,confirmation,challenge,models,api}.py；backend/pam/accounts/migrations/；backend/tests/{database/test_fund_confirmation.py,api/test_confirmation_challenge.py} |
| Database changes | Fund holding/revision、DCA/revision、AccountConfirmation、同事务old/new audit；instrument的公共元数据由市场WU完善。 |
| API changes | manual-confirmations/context/preview/commit；holdings archive preview/commit，模块为equity/gold。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 沿用未commit不刷新日期；单位归零/归档/大成本二次确认；token绑定owner/session/hash/revision/expiry且一次；同key同内容幂等、异内容409；在途归属冲突；保存失败无半审计。 |
| Manual validation | 分别确认股票和黄金；另一模块日期不变；过期编辑重新预览；归档后旧事实仍可追踪。 |
| Security checks | 不能以confirmed=true绕过challenge；无账户凭证/上传/交易入口；日志脱敏。 |
| Acceptance criteria | 共享协议供WU-006/007复用，股票/黄金实际字段完整，DCA与Strategy永远分离。 |
| Rollback strategy | R1：保留全部revision/audit/归档历史；错误事实经新人工确认更正，不能删除记录。 |
| Evidence to return to GPT | E0 + 两模块确认/归档/幂等与challenge矩阵、审计原子性结果。 |
| Whether user decision is required | 需相关WU执行时由用户手填实际基金/份额；当前不索取。 |
| Interfaces / consumes / produces | 消费OwnerIdentity/RevisionRef；产生AccountFactManifest与ConfirmationPreview/Challenge，供债券/现金复用。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-006"></a>
## WU-006 — Bond Manual Facts

| Field | Definition |
| --- | --- |
| WU ID | WU-006 |
| Name | Bond Manual Facts |
| Objective | 将统一确认流程扩展到债券面额与人工成本。 |
| Frozen Requirement IDs | SYS-006、SYS-008、SYS-010、BOND-002、BOND-005、BOND-006、OPS-003、OPS-005；另受README全局约束 |
| Architecture sections | [DM-02](../architecture/02-domain-model.md#dm-02)；[DM-04](../architecture/02-domain-model.md#dm-04)；[API-03](../architecture/04-api-design.md#api-03)；[RC-03](../architecture/06-risk-calculation-engine.md#rc-03) |
| Dependencies / predecessor WUs | [WU-005](WORK_UNITS.md#wu-005) |
| In scope | 债券code、面额/原始份数及每份单位引用、成本、确认日期；月度与重要买卖后的即时人工更新；归档/审计。 |
| Explicit out of scope | 债市宝采集、推测coupon/惯例、交易执行、信用债扩展。 |
| Files/directories expected | backend/pam/accounts/bonds.py；backend/pam/accounts/migrations/；backend/tests/{unit/test_bond_quantity.py,api/test_bond_confirmation.py} |
| Database changes | Bond holding/revision及受保护instrument ref，公共条款revision留给WU-018。 |
| API changes | 同manual-confirmation合同增加bond模块，不创建交易endpoint。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 面额与份数换算必须有单位来源；成本/面额非法拒绝；高影响challenge、幂等、归档后旧记录可读；缺公约不能伪造价格指标。 |
| Manual validation | 记录一次即时人工更新，保存买卖后余额事实但不制造成交账本。 |
| Security checks | 复用owner/CSRF/challenge，金融账户API与凭证字段不存在。 |
| Acceptance criteria | 人工面额口径一致，与公共BondQuote/合同事实分离。 |
| Rollback strategy | R1：追加revision更正；不可删除已引用持仓。 |
| Evidence to return to GPT | E0 + 面额/份数向量、确认与审计结果。 |
| Whether user decision is required | 实际债券code/单位/成本在执行本WU时人工确认。 |
| Interfaces / consumes / produces | 输出BondAccountFacts；与Fund/Cash事实共享AccountFactManifest。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-007"></a>
## WU-007 — Cash Manual Facts

| Field | Definition |
| --- | --- |
| WU ID | WU-007 |
| Name | Cash Manual Facts |
| Objective | 实现三类月度人工现金事实与计划用途。 |
| Frozen Requirement IDs | SYS-006、SYS-008、SYS-010、PORT-001、CASH-001、CASH-002、CASH-003、CASH-004、OPS-003、OPS-005；另受README全局约束 |
| Architecture sections | [DM-03](../architecture/02-domain-model.md#dm-03)；[DM-04](../architecture/02-domain-model.md#dm-04)；[API-03](../architecture/04-api-design.md#api-03)；[RC-06](../architecture/06-risk-calculation-engine.md#rc-06) |
| Dependencies / predecessor WUs | [WU-005](WORK_UNITS.md#wu-005) |
| In scope | Emergency/Investment/Pending互斥；amount/currency/intended_asset；carry-forward、二次确认、old/new审计；不实时余额。 |
| Explicit out of scope | 银行读取、将pending虚拟投资、自动配置/扣款、主动刷新确认日期。 |
| Files/directories expected | backend/pam/accounts/cash.py；backend/pam/accounts/migrations/；backend/tests/{unit/test_cash_classification.py,api/test_cash_confirmation.py} |
| Database changes | CashPosition/Revision与confirmation/intended asset引用，分类互斥。 |
| API changes | manual-confirmations模块cash；无银行balance API。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 分类互斥；同资金不重复；pending用途可空但不是持仓；大额修改需challenge；沿用未确认日期不变；缺生活费覆盖月数不可评估。 |
| Manual validation | 只确认现金模块，其他模块不刷新；查看真实上次确认时间。 |
| Security checks | CSRF/owner/challenge，不能保存金融Cookie或Token。 |
| Acceptance criteria | 三类事实完整，pending物理上仍为现金；覆盖月数交WU-008计算。 |
| Rollback strategy | R1：追加确认修正，不物理删历史现金。 |
| Evidence to return to GPT | E0 + 分类/日期/审计/高影响矩阵。 |
| Whether user decision is required | 金额与用途留待实际手填；无需新的架构选择。 |
| Interfaces / consumes / produces | 输出CashAccountFacts，明确Ce/Ci/Cp及intended_asset，无自动分配副作用。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-008"></a>
## WU-008 — Pure Valuation、Allocation & Goal Calculation

| Field | Definition |
| --- | --- |
| WU ID | WU-008 |
| Name | Pure Valuation、Allocation & Goal Calculation |
| Objective | 建立不联网的确定性基金估值、现金口径与长期目标计算。 |
| Frozen Requirement IDs | SYS-009、UI-004、PORT-001、EQ-002、EQ-005、EQ-007、BOND-004、GOLD-002、CASH-002、CASH-003、CASH-004、RISK-003、GOAL-001、GOAL-002、GOAL-003、GOAL-004、HIST-005；另受README全局约束 |
| Architecture sections | [DM-03](../architecture/02-domain-model.md#dm-03)；[RC-01](../architecture/06-risk-calculation-engine.md#rc-01)；[RC-06](../architecture/06-risk-calculation-engine.md#rc-06)；[TEST-02](../architecture/10-testing-strategy.md#test-02)；[ADR-008](../architecture/adr/ADR-008-calculation.md#choice) |
| Dependencies / predecessor WUs | [WU-004](WORK_UNITS.md#wu-004) |
| In scope | CalculationContext、Decimal、基金市值/浮动盈亏/浮动回报、personal_total与strategic_base、pending/in-transit、条件FX、目标路径/覆盖月数、字段provenance与最大回撤的可靠输入判定。 |
| Explicit out of scope | 隐式最新策略、网络/DB查询、XIRR、组合精确年化、把资产趋势当收益。 |
| Files/directories expected | backend/pam/calculation/{context,valuation,allocation,goals,drawdown}.py；backend/tests/calculation/{test_valuation,test_allocation,test_goals,test_drawdown}.py |
| Database changes | 本WU无DB变更，只用typed输入向量。 |
| API changes | 本WU无HTTP接口，输出供WU-021/024/025使用。 |
| Frontend changes | 无前端代码变更 |
| Tests required | Ce计personal不计strategic；Cp仅一次且不入intended持仓；在途冲突NE；成本0分母null；FX单位/date缺失不能1；r=0为A+C×T、r>−1、到期边界、关闭/缺假设NE；无完整调整NAV历史不提供回撤。 |
| Manual validation | 人工用独立表格/手算核对金额、分母和r=0；分别显示日期向量与估算口径。 |
| Security checks | 纯函数无网络/secret/账户副作用，参数大小与非有限数拒绝。 |
| Acceptance criteria | 同Context输入结果可重现，null/reason/unit一致；goal状态不改变投资风险或建议加风险。 |
| Rollback strategy | R2：回退算法代码，仅新增calculator版本/run；不得用新算法覆盖已有历史。 |
| Evidence to return to GPT | E0 + 独立手算向量、参数hash、计算精度/币种/日期结果。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费CalculationContext(StrategyVersionRef、account/market refs、conventions、valuation_date、calculator_version)；产生CalculatedMetric与GoalAssessment。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-009"></a>
## WU-009 — Pure Risk Rules & Ordered Aggregation

| Field | Definition |
| --- | --- |
| WU ID | WU-009 |
| Name | Pure Risk Rules & Ordered Aggregation |
| Objective | 先以纯单元测试证明冻结的双状态与有序风险规则。 |
| Frozen Requirement IDs | SYS-006、UI-002、UI-004、PORT-002、PORT-003、PORT-004、EQ-009、BOND-007、BOND-008、CASH-002、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006、RISK-007、RISK-008、GOAL-004、OPS-003；另受README全局约束 |
| Architecture sections | [RC-02](../architecture/06-risk-calculation-engine.md#rc-02)；[RC-05](../architecture/06-risk-calculation-engine.md#rc-05)；[TEST-02](../architecture/10-testing-strategy.md#test-02) |
| Dependencies / predecessor WUs | [WU-008](WORK_UNITS.md#wu-008) |
| In scope | 区间/tolerance含边界、适用规则/critical unknown、Data Status、coverage/unknown_rules/known_findings/worst_known_risk；执行/流动性规则typed输入。 |
| Explicit out of scope | 联网/持久化、生命周期落库、未知推GREEN、通知或交易。 |
| Files/directories expected | backend/pam/risk/{rules,aggregate,coverage}.py；backend/tests/unit/{test_risk_boundaries,test_risk_aggregation}.py |
| Database changes | 无DB变更；assessment/resolved持久化归WU-021。 |
| API changes | 无HTTP接口；供后端/前端同契约消费。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 可靠RED+critical unknown→RED且coverage不全；YELLOW+unknown→NOT_EVALUATED；YELLOW+完整→YELLOW；all可评GREEN→GREEN；unknown绝不造GREEN；resolved不聚合；not applicable不伪装unknown；GREEN+可靠STALE分离。 |
| Manual validation | 对照RC-02七类输入矩阵，核对每条rule IDs/原因/证据与单位。 |
| Security checks | RED只提示人工检查；没有资金操作/主动通知；未知无隐藏默认阈值。 |
| Acceptance criteria | 四步决策顺序严格可靠RED→关键未知→YELLOW→GREEN，单项NE不因overall RED被伪造可评估。 |
| Rollback strategy | R2：新rule/calculator version及新assessment，不改旧评估。 |
| Evidence to return to GPT | E0 + 纯单元报告、完整聚合矩阵与每项coverage/assertion。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费StrategyParameters、CalculatedMetric和公开执行/流动性输入；输出RiskEvaluation及独立DataEvaluation。 |
| Current execution status | INTEGRATED / COMPLETED |

<a id="wu-010"></a>
## WU-010 — Single Bond QuantLib Adapter

| Field | Definition |
| --- | --- |
| WU ID | WU-010 |
| Name | Single Bond QuantLib Adapter |
| Objective | 建立受控债券adapter，并以独立向量检验单券指标。 |
| Frozen Requirement IDs | BOND-002、BOND-004、BOND-006、RISK-003；另受README全局约束 |
| Architecture sections | [RC-03](../architecture/06-risk-calculation-engine.md#rc-03)；[ADR-008](../architecture/adr/ADR-008-calculation.md#choice)；[TEST-01](../architecture/10-testing-strategy.md#test-01) |
| Dependencies / predecessor WUs | [WU-008](WORK_UNITS.md#wu-008) |
| In scope | conventions/cashflow、clean/dirty/accrued、用户sell估值、calculated YTM/Modified Duration/对称1bp DV01；全局evaluation date隔离、数值转换误差。 |
| Explicit out of scope | 在线报价、猜统一惯例、完整组合、以QuantLib自己作为唯一oracle。 |
| Files/directories expected | backend/pam/calculation/bonds/{contracts,quantlib_adapter,single}.py；backend/tests/calculation/test_single_bond_vectors.py |
| Database changes | 无DB变更；conventions revision作为显式输入。 |
| API changes | 无HTTP endpoint。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 独立零息向量：一年后100、dirty=100/1.05，YTM=0.05、Dmod=1/1.05、DV01=(100/1.0499−100/1.0501)/2；另有付息、负yield、短长首期、非交易日、结算日现金流与本金不重复；dirty不二次加息。 |
| Manual validation | 手算/独立公式核对，记录精度容差的技术依据与Win/Linux数值差异。 |
| Security checks | adapter无网络；运行串行或锁隔离QuantLib可变全局日期；输入单位/非有限/超界拒绝。 |
| Acceptance criteria | 官方YTM事实与计算YTM分离；缺schedule/净全价/单位精确降级，不能用buy补sell。 |
| Rollback strategy | R2：隔离失败adapter、保留官方原值与输入证据；旧calculator可重现。 |
| Evidence to return to GPT | E0 + hand-calculated向量、adapter版本、平台binary/hash与误差记录。 |
| Whether user decision is required | 无需新增用户决策；binding不可用报告GPT作架构评审。 |
| Interfaces / consumes / produces | 消费BondCalculationInput(面额、完整conventions、quote side/basis、date)；产出SingleBondMetrics，错误只降级相关metric。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-011"></a>
## WU-011 — Bond Portfolio Metrics & Controls

| Field | Definition |
| --- | --- |
| WU ID | WU-011 |
| Name | Bond Portfolio Metrics & Controls |
| Objective | 形成口径一致的债券组合指标、控制与降级结果。 |
| Frozen Requirement IDs | SYS-006、PORT-003、PORT-004、PORT-005、PORT-006、BOND-002、BOND-003、BOND-004、BOND-007、BOND-008、RISK-003、RISK-004、HIST-002；另受README全局约束 |
| Architecture sections | [RC-04](../architecture/06-risk-calculation-engine.md#rc-04)；[RC-05](../architecture/06-risk-calculation-engine.md#rc-05)；[TEST-02](../architecture/10-testing-strategy.md#test-02) |
| Dependencies / predecessor WUs | [WU-010](WORK_UNITS.md#wu-010)、[WU-009](WORK_UNITS.md#wu-009) |
| In scope | dirty MV加权YTM/duration、DV01总和/贡献、期限结构/合同cashflow、流动性依据；MARKET_MEDIAN/FIXED_RANGE/DISABLED与再平衡输入。 |
| Explicit out of scope | 将组合YTM称IRR/保证收益、重归一子集冒充完整组合、税务、硬编码目标。 |
| Files/directories expected | backend/pam/calculation/bonds/portfolio.py；backend/tests/calculation/test_bond_portfolio.py |
| Database changes | 无DB变更，使用显式同context typed输入。 |
| API changes | 无新endpoint；输出由WU-024公布。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 两券独立手算加权/贡献与单位；零总额/零久期分母null；任一适用券缺关键值全组合NE但可标covered subset；中位样本不足NE不换mode；缺quote流动性不自动RED。 |
| Manual validation | 核对同valuation basis与日期，解释每券覆盖及缺失原因。 |
| Security checks | 风险约束优先收益；无强制卖出建议；五类债保留持仓，不能因不可算而删范围。 |
| Acceptance criteria | 组合完整/子集明确区分；YTM mode与duration独立；绝对DV01单位人民币/1bp。 |
| Rollback strategy | R2：保留旧指标和算法引用；不重算覆盖历史。 |
| Evidence to return to GPT | E0 + 独立组合向量、三模式/部分覆盖/降级矩阵。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费SingleBondMetrics/StrategyParameters；产生BondPortfolioMetrics、LiquidityEvaluation及RebalanceInputs。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-012"></a>
## WU-012 — Public Market Data Foundation

| Field | Definition |
| --- | --- |
| WU ID | WU-012 |
| Name | Public Market Data Foundation |
| Forward storage correction (IPCR-015) | [IPCR-015](changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md) / ACR018 为V16/V19候选：shared RawBodyWriteIntent四态/完整provenance、strict gate后durable PREPARED commit再唯一BodyStore write、atomic RawBody/Evidence/direct SOURCE_VALIDATION pin/linkage/PUBLISHED。explicit recovery-to-publication、read-only root audit、integrity hold与existing retention/generations协调；future crash/SIGKILL/restart/same-hash tests及new forward migration，不改0001..0016。不是新WU或已实现能力，不重开/否定历史WU012，不迁移existing sources、不启scheduler/cleanup。 |
| Objective | 用归档fixtures先建立安全来源、证据与观测协议。 建立 ACR-001 的公开市场数据分类、保留与保护基础合同；不调度生产 cleanup。 |
| Frozen Requirement IDs | SYS-007、BOND-003、RISK-001、RISK-002、RISK-003、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、SYS-010、UI-007、EQ-003、EQ-004、EQ-007、EQ-009、BOND-005、BOND-006、GOLD-004、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-008、OPS-010；另受README全局约束 |
| Architecture sections | [MD-01](../architecture/05-market-data-architecture.md#md-01)；[MD-03](../architecture/05-market-data-architecture.md#md-03)；[MD-04](../architecture/05-market-data-architecture.md#md-04)；[SEC-04](../architecture/09-security.md#sec-04)；[DB-02](../architecture/03-database-design.md#db-02)；[ADR-009](../architecture/adr/ADR-009-public-data.md#choice) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07)；[MD-08](../architecture/05-market-data-architecture.md#md-08) ；[DB-03](../architecture/03-database-design.md#db-03)；[DB-05](../architecture/03-database-design.md#db-05) |
| Dependencies / predecessor WUs | [WU-003](WORK_UNITS.md#wu-003)、[WU-004](WORK_UNITS.md#wu-004) |
| In scope | MarketSource/registry/allowlist、RawMarketEvidence、typed observations/revision、HTTPX/parser contracts、timeout/retry/429/host预算、calendar/disclosure-aware freshness；SOURCE-00。 A 永久业务历史 / B 滚动公开观测 / C 长期低频参考资料分类；fallback/protection semantic keys；observation 存在期间 immutable 与 retention-authorized deletion 分离；RawMarketEvidence immutable metadata / body 分离、content-addressed body identity/dedup 与 PRESENT / PRUNING / PRUNED 生命周期。typed/versioned retention policy；pin 的 target/scope/class/reason/owner/reference/created_at/optional expiry/durable/temporary、row/body/依赖组、版本与释放审计；GC eligibility service 唯一删除边界，保护解析 fail closed。SOURCE_VALIDATION、current/latest fallback、required-history window 和 backup/read lease 接口；活跃 scope 来自持仓、可用基金池/显示与计算依赖，不能只看最近是否抓取。semantic key 不以每次业务日期/fetched_at 分组，日期并列沿既有 accepted revision/correction/source-selection，无法唯一选择则保留相关候选；retention cutoff 使用 policy 声明的业务日期/时区/calendar，不能以重抓 fetched_at 代 observation date。受控 body 根与安全删除路径。 |
| Explicit out of scope | 本WU真实source Gate PASS、金融登录、任意URL、换未知scraping/付费源。 生产 cleanup 调度及 MarketDataRetentionJob（WU-020）；collector 删除权限、任意市场 delete API、账户/策略/审计/历史 GC；本计划不预选复杂 schema 或新模型名称。 |
| Files/directories expected | backend/pam/market/{registry,http,evidence,observations,freshness,models}.py；backend/pam/market/migrations/；backend/tests/collector/test_source_contract.py；backend/tests/fixtures/public/ |
| Database changes | 建立既有 MarketSource/RawMarketEvidence/typed observation/revision 的最低必要持久结构，并表达 policy/version、evidence metadata/body availability/prune intent、pin/protection ownership、retention-safe references 与 generation。metadata 的 immutable 来源/hash 与独立 availability 分离，共享 body 状态以 content identity 为准。明确 provenance logical identity 与要求原件的 live FK/临时边；无效 policy 禁删。具体模型名/表划分由实施 review 决定；不创建或更新账户余额，不放宽 WU-001..009 守卫。 |
| API changes | 不接受用户URL； source summary由WU-027只读展示。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 真实归档官方fixtures附来源/date/hash；HTTP200旧NAV不刷新日期；429/parse/未来日期/币种单位/conflict/calendar未知；原始证据原子落盘后引用；partial不发布complete manifest。 基础级 A/B/E/G/H：cutoff 严格早于才 eligible、等于边界保留；未知日期/保护 owner/无效或未配置 policy 禁删；非 GC caller 拒删；latest fallback/pin 保护；body 状态转换合法性、共享有效 body reference 保护；各类 semantic key 正确；路径穿越及 link/reparse 逃逸删除拒绝。测试使用隔离 fixtures，不启动生产 cleanup。 |
| Manual validation | 沿metric输入追踪raw证据；访问/解析/新数据成功分别记录。 |
| Security checks | SSRF/重定向host、响应大小/MIME、安全路径、auth/cookie过滤，无账户写权限。 不接受任意文件路径；按 body hash/identity 解析受控根，校验实际目标/链接仍在根内，拒绝逃逸。只有经资格与保护重查的 retention service 可删除，collector/API/普通业务无删除权限。 |
| Acceptance criteria | fixture合同可重现，source状态仍NOT_VALIDATED；各source必须后续独立checkpoint。 policy/保护缺失或未知时 fail closed；提供后续 owner 注册与重查契约，具备 SOURCE_VALIDATION/fallback/window/lease primitives。UDR-004 必须在执行前解决；本 WU 不安排生产清理。 |
| Rollback strategy | R3：禁用 adapter/发布指针或 GC，保留 accepted 数据及必要证据；只有 ACR-001 授权 retention service 证明全部资格/保护条件后才可删。Git/config 回退不能复活已 GC 数据；破坏性 schema/data 回退须备份、隔离 restore 或 reviewed forward-fix。 |
| Evidence to return to GPT | E0 + fixture出处/hash、HTTP与parser失败矩阵、SOURCE-00来源登记规格。 分类/key/policy/保护协议、最小 schema 选择依据、基础 GC/路径/共享 body 负向矩阵与 UDR-004 决议绑定。 |
| Whether user decision is required | [UDR-004](USER_DECISIONS.md#udr-004) 在 WU-012 执行前必须解决；未决不得启用 destructive retention。COND-001 仍仅实际需要付费时提出。 |
| Interfaces / consumes / produces | 产生SourceRegistry、EvidenceRef、TypedObservation、SourceValidationRecord与DataEvaluation；后续source共享同发布协议。 产生分类/semantic key、typed policy/version、body lifecycle、pin/protection resolver、GC eligibility 与 backup/read lease 边界，供 WU-013..018/020 及后续 owner 集成。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-013"></a>
## WU-013 — Current Fund NAV、Metadata & QDII Disclosure

| Field | Definition |
| --- | --- |
| WU ID | WU-013 |
| Name | Current Fund NAV、Metadata & QDII Disclosure |
| Objective | 实现当前实际持有基金的官方单位净值和披露周期。 |
| Frozen Requirement IDs | SYS-007、EQ-003、EQ-004、EQ-007、GOLD-001、GOLD-002、GOLD-004、OPS-001、OPS-002、OPS-004、OPS-006、OPS-008、OPS-010、EQ-010；另受README全局约束 |
| Architecture sections | [MD-02](../architecture/05-market-data-architecture.md#md-02)；[MD-04](../architecture/05-market-data-architecture.md#md-04)；[MD-05](../architecture/05-market-data-architecture.md#md-05)；[DM-02](../architecture/02-domain-model.md#dm-02) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07) |
| Dependencies / predecessor WUs | [WU-012](WORK_UNITS.md#wu-012) |
| In scope | 股票/黄金当前份额、低波红利仅当前持仓；官方unit NAV/metadata修订、QDII各基金周期、日期/币种/来源/evidence；SOURCE-01。 instrument/share-class/currency/source semantic key；latest accepted NAV fallback 及所需证据保护；QDII nav_date/disclosure-date 语义；identity 类 metadata 与 temporal status 分类；source/evidence/body 引用允许合法 PRUNED，要求 body 的 owner 继续 pin；SOURCE_VALIDATION pins。 |
| Explicit out of scope | 全市场低波红利/黄金池、累计净值代单位净值、假定共同T+n、NAV当成交。 |
| Files/directories expected | backend/pam/market/adapters/fund_nav.py；backend/pam/market/funds.py；backend/pam/market/migrations/；backend/tests/collector/test_fund_nav.py |
| Database changes | NAVObservation及InstrumentMetadataRevision，与source/evidence/份额关联。 使用 WU-012 分类/key/retention-safe references 与 row/body 保护合同；不增加任意删除或 collector cascade 权限。 |
| API changes | 无新HTTP资源；供equity/gold查询与刷新job。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 同基金不同share class/币种拒混；单位/累计NAV区别；QDII正常滞后、周末、境外休市、公告修订；官方同日期冲突保留双方；失败保留原nav_date。 C/F：500 天最后有效 NAV 经 GC/失败 refresh 仍保留原值/source/nav_date/STALE，不能变 MISSING；份额/币种/source key 分离；conflict/revision 与 validation body 保留；metadata-only PRUNED 可追溯。 |
| Manual validation | 相关WU授权后在SOURCE-01逐只核对用户实际基金/官方页面和多个披露周期；fixture成功不代替live记录。 |
| Security checks | 管理人/托管/监管官方匿名源和许可审核；不使用基金账户API。 |
| Acceptance criteria | 适配器/证据与周期配置完整；T1不稳即报告GPT，不能静默扩大/缩小产品范围。 SOURCE checkpoint 的验证证据在 owner 声明的完整有效窗口内受 SOURCE_VALIDATION 保护，不由 body TTL 或进程退出解除。 |
| Rollback strategy | R3：禁用故障源并保留有日期旧观测，来源更换先架构变更review。 旧值/真实日期/保护继续保留；仅 reviewed retention service 证明全资格后可 GC，不因 refresh/回退变 MISSING。 |
| Evidence to return to GPT | E0 + share class/date/unit覆盖清单、fixture结果、SOURCE-01原始hash与人工官网核对记录。 |
| Whether user decision is required | 实际基金代码/份额在即将执行时由用户提供；付费仅COND-001。 |
| Interfaces / consumes / produces | 输出NAVObservation、FundMetadataRevision、披露calendar/version；不更改AccountFacts。 向 WU-012/020 resolver 登记本源 semantic scope、fallback/current/conflict/validation 依赖及 body requirement，释放保护后重查其他 owner。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-014"></a>
## WU-014 — S&P 500 / Nasdaq 100 Manager Direct-Sales OTC Universe

| Field | Definition |
| --- | --- |
| WU ID | WU-014 |
| Name | S&P 500 / Nasdaq 100 Manager Direct-Sales OTC Universe |
| Objective | 未来实现source-independent/versioned FundUniverseSnapshot，固定官方快照→official QDII exact intersection→legal SP500/Nasdaq target/ETF/feeder→complete OTC shares→current manager-direct state。 |
| Governance alignment (IPCR-013) | BCR005/ACR016只给精确21code直销字段Owner default，八组632格official required，58direct EID+21Owner，711业务=690EID+21Owner；negative>positive>default，Owner provenance不得official化。EID主源/manager非生产、原五分类/availability双basis和29/48/2/0保持；closure fresh review PASS后本轮继续WU014候选。 |
| Frozen Requirement IDs | EQ-003、OPS-001、OPS-002、OPS-008、OPS-010、EQ-010；另受README全局约束 |
| Architecture sections | [MD-02](../architecture/05-market-data-architecture.md#md-02)；[MD-05](../architecture/05-market-data-architecture.md#md-05)；[DB-02](../architecture/03-database-design.md#db-02)；[DB-03](../architecture/03-database-design.md#db-03)；[DM-02](../architecture/02-domain-model.md#dm-02)；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md)；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07) |
| Dependencies / predecessor WUs | [WU-012](WORK_UNITS.md#wu-012) |
| In scope | 评估截止时最新适用官方已发布snapshot/权威集合固定完整性；所有目标基金及所需精确份额核对identity/class/currency/benchmark或feeder/target/manager/direct eligibility。CURRENTLY_AVAILABLE分OFFICIAL_CURRENT_POSITIVE与NO_CURRENT_RESTRICTION_PUBLISHED；后者须全部七前提、历史个人管理人自身直销官方证明、成功当前官方检查且无后来限制/冲突。其余TEMPORARY_CURRENT_EXCLUSION/INELIGIBLE/UNRESOLVED分开。记录限制、证据日、最后正面证据日/检查截止/来源/两个布尔；official_source/publication_version_date/assessment_cutoff/discovery_method/manifest_version/coverage_state。未来官方变化新revision；日增量/周reconcile不启动scheduler。partial不替换accepted complete manifest，current/previous/validation/history/reference/pins/BodyStore保护继承。 |
| Explicit out of scope | 第三方代销覆盖证明、跳转代销或仅历史可购无成功当前检查充当当前可购证据、仅名称搜索或仅持仓列表冒充完整池、低波红利/黄金全市场、未经许可聚合源、金融账户登录。 |
| Files/directories expected | backend/pam/market/adapters/fund_universe.py；backend/pam/market/universe.py；backend/pam/market/migrations/；backend/tests/collector/test_fund_universe.py |
| Database changes | FundUniverseSnapshot/member refs与manifest hash，批次staging后原子发布完整性指针。 使用 WU-012 分类/key/retention-safe references 与 row/body 保护合同；不增加任意删除或 collector cascade 权限。 |
| API changes | 基金池DTO由WU-024输出coverage/source，不由列表长度推complete。 |
| Frontend changes | 无前端代码变更 |
| Tests required | Owner default专项A官方positive优先/B精确21code的EID缺渠道语义才default/C明确当前official negative压default/Ddefault official_source_claim=false且无伪URL；58official/21Owner分开、632official-required/711business、policy id/version/date/provenance存储、23parent/79share/29-48-2-0守恒、manifest hash和date向量、canonical fundId及rnd排除、incoming78拒替现79、完整原子发布/history immutable、source失败保last-valid且unknown不变available；固定官方快照内基金/份额缺口、重复/错误benchmark、同code不同class/currency/feeder、第三方/机构/境外资格失败；两 evidence_basis API/证据可区分；历史资格不足、当前访问DNS/TLS/WAF/文件失败/冲突不得推可购；明示全面暂停临时排除；未知保持未决；快照日期与截止分开、未来revision不改历史；partial不能替换旧accepted complete manifest/member及释放保护。保留retention/pins/shared body/合法PRUNED语义测试。 |
| Manual validation | 按IPCR013新632official+79direct/711business gate取得SOURCE02 closure fresh review PASS后本轮直接实施WU014候选；targeted→fresh独立code/security/maintainability review零实质→最终exact tree fresh完整backend exit0后立即STOP，不开始016/020/下一WU，不push/merge；SOURCE02 exact PASS与fresh独立零实质审查前不实施；当前用途按CURRENT_SOURCE_USE_ADMITTED_FOR_V1审核，不要求无限未来可用。完整scope代码/target/share/class/currency/manager/current facts仍必须。source capability不先启用020。 |
| Security checks | 逐来源许可/限速；禁止未知scraping替代；目录访问成功不等于complete。 |
| Acceptance criteria | 两个池各有完整性证据或明确未通过；核心覆盖未验证阻止相关Gate3。 SOURCE checkpoint 的验证证据在 owner 声明的完整有效窗口内受 SOURCE_VALIDATION 保护，不由 body TTL 或进程退出解除。 |
| Rollback strategy | R3：禁用不完整 replacement，保留 current complete snapshot/成员/coverage 与全部必要 owner 保护；其他旧版本仅在 ACR-001 全资格成立后 eligible。 |
| Evidence to return to GPT | E0 + 两个池的source/date/member/coverage manifest、比对记录、缺口清单。 |
| Whether user decision is required | 来源需要付费时仅提出COND-001，不默认购买。 |
| Interfaces / consumes / produces | 消费受审Source Adapter规范化candidate/provenance/validation/date向量；产出版本化FundUniverseSnapshot/manifest/member，完整验证后原子发布；partial/失败保留last valid、原日期/pins/history，不从列表长度推complete。 |
| Current execution status | NOT_IMPLEMENTED_AT_GOVERNANCE_AUTHORING / SOURCE02_POLICY_CLOSURE_REVIEW_PENDING / WU014_CANDIDATE_AUTHORIZED_AFTER_CLOSURE_PASS |

V11验收增量：继承BCR002双basis/五分类，失败访问不得用absence；不硬绑EID页面/API或manager selector到业务服务。date/publication/fetch/snapshot/version分开，source/adapter可替换。新增OPS008/010及EQ010适用测试，改动runtime后targeted/security→fresh独立review0→最终tree fresh full→ordinaryintegration。

V13历史来源验收（仅2026-10-18阶段，当前按V14）：EID fundId+exact share为稳定identity，canonical URL去rnd；9字段组711格必须由EID真实可自动取得且可核验的字段计算，NAV留WU013。711/711+79/79完整+当前用途条件+fresh独立source review才source PASS，否则列EID_FIELD_NOT_AVAILABLE/具体缺格停止，不从旧manager/parent/业务已知值补齐。已冻结79行29/48/2/0不重分类；仅政策与治理审查PASS不证明能力。本轮不实现snapshot/migration/runtime adapter、不开始016/020。

V14当前增量：只按BCR005精确21code的direct-sales字段允许OWNER_POLICY_DEFAULT（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19）；58EID证据和八official组632格保持，其他缺格不得default。业务711=690EID+21Owner，official negative>positive>default，policy格source_id=null/NOT_APPLICABLE/source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT/official_source_claim=false，无official URL。数据合同支持OFFICIAL_POSITIVE、OWNER_POLICY_DEFAULT_POSITIVE及必要negative/unknown，保留独立direct_sales_evidence_basis/policy provenance，不改变availability旧basis/29-48-2-0。accepted artifacts程序输入，不手填79行；closure PASS后snapshot/member/schema/migration/storage可本轮实现，先多维complete校验再原子publish current pointer，失败/partial保last-valid、历史append-only；fresh code review/最终fresh full后只返回WU014候选，不推进其他WU。

<a id="wu-015"></a>
## WU-015 — Index / Gold Reference & Conditional FX

| Field | Definition |
| --- | --- |
| WU ID | WU-015 |
| Name | Index / Gold Reference & Conditional FX |
| Objective | 提供合法可靠的参考数据及实际非CNY估值条件输入。 |
| Frozen Requirement IDs | EQ-003、EQ-007、GOLD-004、RISK-003、OPS-001、OPS-002、OPS-004、OPS-008、OPS-010；另受README全局约束 |
| Architecture sections | [MD-02](../architecture/05-market-data-architecture.md#md-02)；[RC-01](../architecture/06-risk-calculation-engine.md#rc-01)；[SEC-04](../architecture/09-security.md#sec-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07) |
| Dependencies / predecessor WUs | [WU-012](WORK_UNITS.md#wu-012) |
| In scope | S&P500/NDX正确identifier/price或total-return variant/date；当前低波红利真实benchmark及黄金参考仅可靠时；CFETS/PBOC条件FX单位/日期；SOURCE-03。 index identity/return variant 与 FX pair/reference/currency/unit/source 精确 semantic keys；提供 NAV/index required-history window 与 calendar/完整性/前置边界样本接口；FX as-of/floor 依赖保护；fallback/source/date 保持。 |
| Explicit out of scope | ETF价格冒充指数、Nasdaq Composite替NDX、参考黄金价代基金NAV、外汇交易、无许可历史再分发。 |
| Files/directories expected | backend/pam/market/adapters/references.py；backend/pam/market/migrations/；backend/tests/collector/test_reference_data.py |
| Database changes | IndexObservation/FXObservation，明示reference_type、quoted_unit及evidence。 使用 WU-012 分类/key/retention-safe references 与 row/body 保护合同；不增加任意删除或 collector cascade 权限。 |
| API changes | 参考数据并入资产DTO；缺T2依架构标不可用，不能静默删基本页面字段。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 指数identity/variant/交易calendar；FX基准报价单位、多单位换算、date不晚于valuation输入；无FX不默认为1；无可靠T2不造数。 D/N：活动 NAV/index window、前置样本和 FX floor 在激进 policy 下保留；不同 index variant/FX reference 不混；GC 不发明 rate=1，不制造更新日期或改变旧 fallback。 |
| Manual validation | SOURCE-03核对实际官方许可/日期/单位；实际持仓均CNY时FX记录not applicable及依据。 |
| Security checks | 无付费订购/金融登录/隐藏API；无URL自由输入。 |
| Acceptance criteria | T2缺失明确降级；条件T1 FX对实际非CNY敞口无可靠输入时合计NE，禁止拼不同币种。 SOURCE checkpoint 的验证证据在 owner 声明的完整有效窗口内受 SOURCE_VALIDATION 保护，不由 body TTL 或进程退出解除。 |
| Rollback strategy | R3：禁用参考源，保留旧数据/日期；相关估值按缺失降级。 旧值/真实日期/保护继续保留；仅 reviewed retention service 证明全资格后可 GC，不因 refresh/回退变 MISSING。 |
| Evidence to return to GPT | E0 + identifier/variant/许可记录、FX单位日期向量、条件适用性说明。 |
| Whether user decision is required | COND-001只在实际需要时；不要求用户现在决定。 |
| Interfaces / consumes / produces | 产生IndexObservation/FXObservation；供Context组装与UI参考，不改变NAV估值口径。 向 WU-012/020 resolver 登记本源 semantic scope、fallback/current/conflict/validation 依赖及 body requirement，释放保护后重查其他 owner。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-016"></a>
## WU-016 — QDII Purchase Constraints

| Field | Definition |
| --- | --- |
| WU ID | WU-016 |
| Name | QDII Purchase Constraints |
| Objective | 仅形成申购限额/暂停与当前DCA执行影响。 |
| Governance alignment (IPCR-005) | WU-014集成后才实施；继承其snapshot/version/eligibility/evidence_basis与checked-source证据，SOURCE-04独立核对限制scope/channel/share/date。两种可申购basis分开，current官方禁令优先，检查失败/冲突未决；执行约束绝不修改Strategy targets/DCA或自动替代/下单。 |
| Frozen Requirement IDs | SYS-006、EQ-003、EQ-008、EQ-009、RISK-004、OPS-001、OPS-002、RISK-001、RISK-002、RISK-003、OPS-008、OPS-010；另受README全局约束 |
| Architecture sections | [MD-02](../architecture/05-market-data-architecture.md#md-02)；[RC-05](../architecture/06-risk-calculation-engine.md#rc-05)；[DM-02](../architecture/02-domain-model.md#dm-02) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07) |
| Dependencies / predecessor WUs | [WU-013](WORK_UNITS.md#wu-013)、[WU-014](WORK_UNITS.md#wu-014) |
| In scope | 官方purchase status/limit、份额/渠道/生效日期、来源公告、当前计划执行影响；SOURCE-04。 按 ACR-02 为 rolling public observations 注册 constraint scope/channel/share-class/currency/source semantic key；latest accepted fallback/current-state、暂停/恢复 revision/correction lineage、unresolved conflict 与 SOURCE_VALIDATION row/body 保护。旧观测仅在不再 current/fallback/conflict/pinned/required 后重查 eligible。此为 ACR-12 映射补全，不新增架构规则，不改变 EQ-009。 |
| Explicit out of scope | 自动替代基金、改Strategy目标、生成买入订单、访问账户。 |
| Files/directories expected | backend/pam/market/adapters/purchase_constraints.py；backend/pam/market/migrations/；backend/tests/{collector/test_purchase_constraints.py,unit/test_execution_constraints.py} |
| Database changes | PurchaseConstraintObservation，保留scope/status/limit与revision。 使用 WU-012 分类/key/retention-safe references 与 row/body 保护合同；不增加任意删除或 collector cascade 权限。 |
| API changes | fund-pool/equity/risk DTO引用公开限制，不能形成交易写入口。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 同份额不同渠道限额不可互代；未知status显式unknown；公告延期/暂停/恢复；目标/当前DCA战略关系不变；不豁免actual cash/equity偏离。 C/F：旧限制仍是 fallback/current 时超期仍保留真实状态/date；渠道/份额不混，暂停/恢复更正 lineage 及验证证据保留；所有保护解除才 GC。retention 前后战略目标、DCA 与 Execution Status 业务规则不变。 |
| Manual validation | SOURCE-04对照实际管理人公告与日期/渠道，核对官方直销当前可申购份额池、当前持仓及定投的覆盖。 |
| Security checks | 仅匿名官方公告；无金融Cookie/Token；执行评估无资金动作。 |
| Acceptance criteria | Execution Status与Investment Risk/Strategy分离，受限只影响执行解释。 SOURCE checkpoint 的验证证据在 owner 声明的完整有效窗口内受 SOURCE_VALIDATION 保护，不由 body TTL 或进程退出解除。 |
| Rollback strategy | R3：保留原公告状态/日期或unknown，不能以回退改战略目标。 旧值/真实日期/保护继续保留；仅 reviewed retention service 证明全资格后可 GC，不因 refresh/回退变 MISSING。 |
| Evidence to return to GPT | E0 + 限额/渠道/date/source/coverage、执行不改目标负向证据。 |
| Whether user decision is required | COND-001仅条件提出。 |
| Interfaces / consumes / produces | 只消费已集成014的规范化snapshot/version/精确份额availability与manager-own-direct limits；更新Execution Status/feasibility，绝不重写StrategyVersion、allocation ranges或DCA strategic targets，不自动替代/申购。 |
| Current execution status | NOT_IMPLEMENTED / BLOCKED_BY_WU014 / NO_RUNTIME_AUTHORIZATION_THIS_WAVE |

V11：刷新只更新可执行状态/约束及出处，访问失败/冲突不把未知当可购；旧战略和历史snapshot不因新current来源重算。cadence在运维配置，业务策略范围不承载源调频。

<a id="wu-017"></a>
## WU-017 — ABC Bond Market Treasure Quotes

| Field | Definition |
| --- | --- |
| WU ID | WU-017 |
| Name | ABC Bond Market Treasure Quotes |
| Objective | 未来从已准入adapter消费accepted normalized BondQuoteSnapshot/等价合同，五类production scope、无六code白名单；按IPCR014/ACR017实现11项7+1+2+1 provenance，adapter外不依赖源JSON。 |
| Residual semantics alignment (IPCR-014) | [IPCR-014](changes/IPCR-014-source05-normalized-quote-semantics.md)为V15候选前瞻覆盖旧SOURCE05业务解释；安全/terms/STOP及独立transport/BodyStore准入不变，SOURCE05_BUSINESS_SEMANTICS=READY_FOR_FRESH_REVIEW≠SOURCE05 PASS。本轮三类fresh review后STOP待Owner publication。 |
| Forward storage gate (IPCR-015) | future SOURCE05 raw writer先消费WU012的durable intent/direct pin/finalizer/reconciliation，不伪造Observation、不建source-only store。BodyStore独立admission可全synthetic；其PASS不等于SOURCE05 PASS，仍须source-specific adapter/exact bounded observation/fresh SOURCE05 closure review，再WU017。predecessor仍仅WU012，业务语义/field provenance沿已发布ACR017；本候选不实施017。 |
| Source-role alignment (IPCR-003) | ChinaBond 专业市场披露为农业银行公开双边报价主候选，ABC 官网在安全可访问时作 fallback/cross-check；角色生效不等于 SOURCE-05/production adapter/POST 已批准。SOURCE-06/WU-018 独立字段组合合同/conventions，不要求 ChinaBond 一站提供。 |
| Transport/evidence alignment (IPCR-004) | [ACR-007](../architecture/changes/ACR-007-source05-minimum-production-transport.md)仅新增固定农行0002七字段单日报价POST与闭合schema原件的有条件准入；旧手工投影不是raw，六券非永久名单。完整schema/无敏感/transport需独立准入；SOURCE-05精确PASS+fresh零实质审查后才实施017。 |
| Quarantine evidence alignment (IPCR-006) | ACR-009 / UDR-008仅SOURCE-05前置评估：一次固定端点/0002/七字段/单日机会，具体工具独立安全review后完整JSON暂存仓库外private quarantine；full离线结构/敏感分析→fresh schema/security/fixtures review，禁止自动BodyStore。actual prohibited secrets停/销毁，K02不全局改，unknown future schema fail closed。不是017实现或SOURCE PASS。 |
| Exact residual-role alignment (IPCR-007) | UDR-009只接受ACR-010精确endpoint/POST/0002/七字段/同一v1结构/$.cashBondList[].issuerAcct/non-null STRING/ASCII letter+10 digits的残余角色风险，正式角色UNKNOWN。治理及Plan发布后纯验证器/合成fixtures→fresh独立security→单独schema接受；其他K02及全部敏感值继续阻断，未知变化fail closed；issuerAcct不返回/归一化/业务使用。BodyStore/transport/业务语义/SOURCE05独立，不启动017。 |
| Frozen Requirement IDs | SYS-007、BOND-002、BOND-003、BOND-005、BOND-006、BOND-008、RISK-003、OPS-001、OPS-002、OPS-004、OPS-008、OPS-010；另受README全局约束 |
| Architecture sections | [MD-02](../architecture/05-market-data-architecture.md#md-02)；[MD-03](../architecture/05-market-data-architecture.md#md-03)；[MD-05](../architecture/05-market-data-architecture.md#md-05)；[RC-03](../architecture/06-risk-calculation-engine.md#rc-03)；[RC-04](../architecture/06-risk-calculation-engine.md#rc-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07) |
| Dependencies / predecessor WUs | [WU-012](WORK_UNITS.md#wu-012) |
| In scope | BOND005原11项全部保留：7 source observed、1 WU018 maturity enriched、2 SYSTEM_CALCULATED侧向YTM、1 VALIDATED_RESULT_SET_CONTEXT日期。sellDirtyPrice=client buy full price，buyDirtyPrice=client sell full price；bondMaturityStr只original tenor。同券exact accepted完整合同+既有solver逐侧计算，mandatory缺项NE但保留quote；date五条件AND，raw行日期NULL；Owner Asia/Shanghai/+08 provenance，非official。semantic key仍instrument+source+side+basis+face unit+currency，不把date放key；各key latest accepted、conflict/correction/pins及body保护继承。 |
| Explicit out of scope | 银行账户登录、隐藏App接口、另一侧补价、成本代市价、报价即可成交保证。 |
| Files/directories expected | backend/pam/market/adapters/abc_bonds.py（ABC fallback）；backend/pam/market/adapters/chinabond_quotes.py（SOURCE-05及production transport合同实际获准后）；backend/pam/market/migrations/；backend/tests/collector/test_abc_bond_quotes.py / test_chinabond_quotes.py |
| Database changes | BondQuote含两侧独立availability/日期/原始价格事实，公共基础字段不充当完整conventions。 使用 WU-012 分类/key/retention-safe references 与 row/body 保护合同；不增加任意删除或 collector cascade 权限。 |
| API changes | 报价只读DTO由WU-024；11字段无法取得仍显式null/reason。 |
| Frontend changes | 无前端代码变更 |
| Tests required | [IPCR-014 §3完整矩阵](changes/IPCR-014-source05-normalized-quote-semantics.md)及TEST-04：方向/7observed、maturity精确富集、双侧YTM/完整provenance/逐类缺input NE、5条件date正反例/raw NULL、严格time/Owner timezone、normal/rest/calendar未知/no-new、单侧独立synthetic、明确source才suspension、fallback旧date、无0/假行/假日期/另一侧fill、C/F及GC保护。保留全部固定request/TLS/DNS/peer/匿名无proxycookie/2MiB/预算/strict schema安全测试；synthetic不允许未经批准nullable wire价格，未知变体整响应拒绝。 |
| Manual validation | V15候选以Owner bounded normal count2、calendar/rest三项PASS不再作发布后V1业务阻断；无需真实单侧新样本或无限holiday。仍须production transport、strict-v1 security/schema、必要BodyStore、terms边界独立闭合及fresh exact SOURCE05 closure review才SOURCE05 PASS。UI/XHR成功不是工程准入；本轮无新网络请求/实现。 |
| Security checks | 仅经审查ChinaBond/农行匿名合同；旧assessment-only POST不变，ACR-007仅固定quote端点有条件生产角色，generic detail POST不批准。UDR-005风险接受与terms不确定分开，明确禁止优先；安全/资源限制不弱化，schema/无敏感与真实连接须独立review。SOURCE-05精确PASS+新独立零实质审查前不实施WU-017；之后targeted→独立code review/补充修复→fresh完整backend→普通集成，不启用scheduler/cleanup。 |
| Acceptance criteria | 按IPCR014 §3完整未来矩阵验收；quote事实与缺contract导致的maturity/YTM null/reason独立，不因合同缺失删有效quote；raw日期不伪造，timestamp只按有效Owner policy，侧向/旧值独立。未知输入不得冒充T1完整PASS，SOURCE_VALIDATION证据在owner完整有效窗口内受pin保护，不由TTL/退出解除。 |
| Rollback strategy | R3：禁止故障源新发布；有旧有效 fallback 时保留原报价/date/STALE，GC 不将其变 MISSING；原本无数据仍按原规则 MISSING。 |
| Evidence to return to GPT | E0+exact transport/schema/security/必要BodyStore及SOURCE05独立准入、完整原件hash或明确prefix/不可用状态、11项provenance矩阵、5/5类别与ABC行绑定、同次query/UI/XHR/date binding、Owner timezone basis、calendar证据版本、逐侧YTM合同/输入/约定revision及NE reason、所有future targeted/code/full回执；不得用DOM投影冒充raw。 |
| Whether user decision is required | 金融登录不可作为决策选项；新技术来源走架构review，能力缩减走BCR。 |
| Interfaces / consumes / produces | 消费accepted normalized quote/source/adapter/version、validation/provenance及独立业务日期/币种/side；可选消费同券WU018 accepted revision，完整conventions才经既有solver产逐侧system YTM及ytm_value/ytm_origin/quote_source_id/quote_date/quote_side/price_basis/price_value/bond_contract_revision_id/calculation_convention_version/calculated_at。依赖仍仅WU012。发布完整版本化snapshot；无新quote/fetch failure保留各key原price/date/side/source及freshness，缺输入NE，从无accepted才MISSING，不推suspension/补另一侧。 |
| Current execution status | NOT_IMPLEMENTED / BLOCKED_BY_SOURCE05_NOT_PASS / TRANSPORT_AND_BODYSTORE_NOT_ADMITTED |

V11：OptionA、固定request/strict-v1/exactissuerAcct禁止业务使用/globalK02及ACR012所有安全预算继承。08:00–19:00/hour1/day12/quote3600/host5/RetryAfter是hard ceilings，下调运行频率是配置；不得借config放宽安全。最新59d11fa及两旧根永久STOP，未来新路线只在本freeze返回、用户继续后另做设计与准入；本合同不设计新root。

<a id="wu-018"></a>
## WU-018 — Bond Contract Information & Conventions

| Field | Definition |
| --- | --- |
| WU ID | WU-018 |
| Name | Bond Contract Information & Conventions |
| Objective | 为五类债建立可追溯的公开合同/付息惯例输入。 |
| Frozen Requirement IDs | SYS-007、BOND-002、BOND-003、BOND-004、BOND-005、BOND-008、RISK-003、OPS-001、OPS-002、OPS-008、OPS-010；另受README全局约束 |
| Architecture sections | [MD-02](../architecture/05-market-data-architecture.md#md-02)；[RC-03](../architecture/06-risk-calculation-engine.md#rc-03)；[DB-02](../architecture/03-database-design.md#db-02)；[DB-04](../architecture/03-database-design.md#db-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07) |
| Dependencies / predecessor WUs | [WU-012](WORK_UNITS.md#wu-012) |
| In scope | 发行人/财政/政策性银行官方公告、合法托管机构；币种/面额、起息、coupon schedule、本金兑付、day-count、compounding/calendar/settlement/ex-coupon及修订；SOURCE-06。 contractual terms/conventions 为 C 类长期低频 reference，不是普通高频 quote retention；coupon schedule、maturity、day count、settlement convention、contract revision 和必要公告证据不得盲套 quote TTL。活跃持仓/当前计算/历史所需新旧 revision 与 body 继续保护。 |
| Explicit out of scope | 猜通用中国债惯例、信用债扩展、用户账户PDF导入、付费估值偷偷使用。 |
| Files/directories expected | backend/pam/market/adapters/bond_contracts.py；backend/pam/market/bond_conventions.py；backend/pam/market/migrations/；backend/tests/collector/test_bond_contracts.py |
| Database changes | BondInstrumentRevision/conventions/schedule/evidence；已引用revision不可覆盖。 使用 WU-012 分类/key/retention-safe references 与 row/body 保护合同；不增加任意删除或 collector cascade 权限。 |
| API changes | 合同引用并入bonds/cashflows DTO；无上传合同账户导入endpoint。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 五类发行主体；缺条款精确NE；公开PDF限大小/不执行；短长首期/非工作日/条款修订保留旧版；静态合同不套2交易日报价阈值。 quote TTL 不能删必要 schedule/maturity/day-count/settlement/contract revisions 或公告；历史/current 所需 revision/evidence 可读取；reference 与 temporal status 分类不可按同表/同源简化。 |
| Manual validation | SOURCE-06对照同券官方发行/付息公告核对完整schedule，输出缺项清单。 |
| Security checks | 公开市场PDF与禁止账户PDF分离；来源许可审核，无浏览器任意URL。 |
| Acceptance criteria | 不完整conventions仍保留持仓/官方quote，adapter不伪造duration/DV01/cashflow。 SOURCE checkpoint 的验证证据在 owner 声明的完整有效窗口内受 SOURCE_VALIDATION 保护，不由 body TTL 或进程退出解除。 |
| Rollback strategy | R3：回退有效revision选择但保留新旧公开证据及历史引用。 |
| Evidence to return to GPT | E0 + 五类债合同coverage、逐字段来源、人工schedule核对与SOURCE-06状态。 |
| Whether user decision is required | 具体持仓code在相关WU开始时提供，不现在索取。 |
| Interfaces / consumes / produces | 输出BondConventionsRevisionRef，与BondQuote一起组成BondCalculationInput。 向 WU-012/020 resolver 登记本源 semantic scope、fallback/current/conflict/validation 依赖及 body requirement，释放保护后重查其他 owner。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-019"></a>
## WU-019 — Scheduler Lease、JobRun & Health Foundation

| Field | Definition |
| --- | --- |
| WU ID | WU-019 |
| Name | Scheduler Lease、JobRun & Health Foundation |
| Objective | 先实现独立单scheduler的持久执行、恢复与可观测性。 |
| Frozen Requirement IDs | UI-007、PORT-005、RISK-008、HIST-001、OPS-001、OPS-003、OPS-007、OPS-009；另受README全局约束 |
| Architecture sections | [JOB-01](../architecture/08-background-jobs.md#job-01)；[JOB-03](../architecture/08-background-jobs.md#job-03)；[JOB-04](../architecture/08-background-jobs.md#job-04)；[ADR-004](../architecture/adr/ADR-004-scheduler.md#choice) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[JOB-05](../architecture/08-background-jobs.md#job-05) |
| Dependencies / predecessor WUs | [WU-003](WORK_UNITS.md#wu-003) |
| In scope | APScheduler3.11独立进程；进程锁/DB CAS lease/fencing、slot幂等、heartbeat、max_instances/coalesce/misfire、restart interrupted/skip；health/log基础。 为 retention 提供 bounded checkpoint、policy/config/protection version binding、fencing、resume/retry、partial-batch actual result accounting、maintenance health 与安全 interrupted-job recovery 基础。 |
| Explicit out of scope | 在web注册第二scheduler、一次接入全部业务任务、Redis/Celery、主动通知。 retention eligibility/business logic 与 MarketDataRetentionJob（WU-012/020），不能借基础设施权限直接删除行情。 |
| Files/directories expected | backend/pam/jobs/{scheduler,lease,models,health}.py；backend/pam/jobs/migrations/；backend/tests/integration/test_scheduler_lifecycle.py |
| Database changes | JobDefinition/Run、SchedulerLease/Heartbeat、明确MaintenanceRecord/SystemSetting基础。 |
| API changes | 详细health由WU-027；公开live仍只alive。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 两进程第二拒绝；lease过期run不能发布；重复slot/重试不重复；断电RUNNING恢复；错过slot有界补做或skip，不积压全部行情；磁盘满/锁等待unhealthy。 I/J/K 基础级：checkpoint/resume 幂等、版本/fencing 失效拒绝发布、已提交/未提交批次真实计数、interrupt/retry 与维护失败状态；不误报整体 SUCCEEDED。 |
| Manual validation | 独立进程重启，观察真实heartbeat与job历史；web在线不推定scheduler健康。 |
| Security checks | 无公网监听；日志隐藏余额/secret；维护记录须人工明确事件不能猜Codex使用。 |
| Acceptance criteria | MemoryJobStore仅触发层，执行/配置/恢复证据在DB；基础dummy fixture job不能宣称真实collectors工作。 |
| Rollback strategy | R1：停止scheduler、解除过期lease经受控恢复；保留JobRun，不删历史或绕fencing。 |
| Evidence to return to GPT | E0 + 双实例/恢复/幂等/heartbeat/log脱敏结果。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产生JobContext、FencingToken、JobRunRef、HealthSummary；任务实现只能持有效fencing发布。 供 WU-020 使用版本绑定 checkpoint/partial result/recovery/maintenance primitives；不负责判定 eligibility。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-020"></a>
## WU-020 — Public Refresh & Retention Jobs

| Field | Definition |
| --- | --- |
| WU ID | WU-020 |
| Name | Public Refresh & Retention Jobs |
| Objective | 在013..019全部冻结技术前置已集成且适用source/transport/storage准入后，未来接入可配置生产自动刷新/受控retention；正常客户运行不依赖manual refresh。 |
| Frozen Requirement IDs | SYS-007、EQ-003、EQ-004、BOND-003、GOLD-004、RISK-008、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、OPS-007、SYS-010、UI-007、EQ-007、EQ-009、BOND-005、BOND-006、RISK-001、RISK-002、RISK-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-008、OPS-009、OPS-010；另受README全局约束 |
| Architecture sections | [JOB-02](../architecture/08-background-jobs.md#job-02)；[JOB-03](../architecture/08-background-jobs.md#job-03)；[MD-03](../architecture/05-market-data-architecture.md#md-03)；[MD-04](../architecture/05-market-data-architecture.md#md-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[JOB-05](../architecture/08-background-jobs.md#job-05)；[JOB-04](../architecture/08-background-jobs.md#job-04) ；[MD-06](../architecture/05-market-data-architecture.md#md-06)；[MD-07](../architecture/05-market-data-architecture.md#md-07)；[MD-08](../architecture/05-market-data-architecture.md#md-08) |
| Dependencies / predecessor WUs | [WU-013](WORK_UNITS.md#wu-013)、[WU-014](WORK_UNITS.md#wu-014)、[WU-015](WORK_UNITS.md#wu-015)、[WU-016](WORK_UNITS.md#wu-016)、[WU-017](WORK_UNITS.md#wu-017)、[WU-018](WORK_UNITS.md#wu-018)、[WU-019](WORK_UNITS.md#wu-019) |
| In scope | NAV/基金池/申购约束/ABC/合同/index/条件FX刷新；各source窗口、host预算、日增量/周全量；freshness轻量核对；generation失效。 MarketDataRetentionJob：load/validate/version policy → 固定 run_started_at/分类 cutoffs → 完整解析所有 currently-known owner/pins/window/fallback/FK/backup-read lease → 按 category/effective_date/stable_id 确定排序 → bounded 短事务删除批次 → 删前重查 policy/protection/data generation、fencing/lease/FKs → 独立 body eligibility 及 PRESENT/PRUNING/PRUNED prune intent → content-addressed shared-body reference 保护/同 hash collector 协调 → actual counts/checkpoint/integrity → maintenance health → idempotent retry/recovery。新或未知 protection owner fail closed，影响范围不能确定则整轮停删；文件 IO/网络不占长写事务，批次让出 SQLite writer，不自动 VACUUM。 |
| Explicit out of scope | 策略/账户自动确认、风险/历史算法新实现、backup任务（WU-039接入）、把fixture job叫live Gate PASS。 collector delete authority、任意 delete API、永久业务/历史 GC、run/metric 行清理、自动 VACUUM；后续 WU-021/022/023/039 的 owner 业务集成不能提前实现。WU-020 完成不表示未来 owner 已存在。 |
| Files/directories expected | backend/pam/jobs/market_refresh.py；backend/tests/integration/test_market_refresh_jobs.py backend/pam/jobs/market_retention.py 与对应隔离 integration/retention 测试（仅未来授权预计路径，本次不创建）。 |
| Database changes | 只写既有JobRun/accepted observations/generation与collector健康，无新金融账户schema。 通过 WU-012 已 review 的 retention 结构保存 policy/cutoff/protection binding、prune intent/checkpoint 与实际完成数量；whole logical observation/专属行短事务原子删除，共享 body/业务历史不 cascade。 |
| API changes | 不新建collector控制任意URL的API；查询健康经WU-027。 |
| Frontend changes | 无前端代码变更 |
| Tests required | fetch/parse事务外、短事务发布；partial universe不complete；重复旧NAV日期不变；429/timeout/parse/许可失败；web写锁有界；job失败不更新成功数据日。 [TEST-06 / A–T](../architecture/10-testing-strategy.md#test-06) 中 A–K 及 N 的适用 service/integration 场景：旧无引用删、近期/等 cutoff 保留、STALE fallback/pin/window/conflict 保留、共享 body、重复 run/checkpoint 不重计数、PRUNING 每个崩溃点、未知保护/版本变化/FK/路径拒删；同 hash collector 并发；cleanup lock/权限/IO/disk 失败只 maintenance warning，完整性损害单独停止受影响 GC/发布。 |
| Manual validation | 未来授权时按approved registry运行少量实际sources，核对attempt/success/new-data三类时间；未通过checkpoint不得标source VALIDATED。 |
| Security checks | 匿名allowlist与有限资源；无push告警、无金融账户权限。 |
| Acceptance criteria | 全部013..019与适用SOURCE02/05及adapter/transport/BodyStore准入有效；同RC/config/registry/safety versions绑定，cadence在hard ceilings内，atomic validated snapshot、failed-refresh last-valid/date/history安全；具体生产激活另经独立review，不能由本docs启用。 |
| Rollback strategy | R3/R1：停 retention/source job 并保留当前数据、JobRun、prune intent/checkpoint 和 metadata；只有 reviewed service 全资格允许删除。已 GC 数据不能凭 Git/config 恢复；需要包含目标数据的核验备份/明确 restore 或 forward-fix，旧代码先核验 PRUNED/引用兼容性。 |
| Evidence to return to GPT | E0 + 任务目录/配置版本、各失败路径、generation与真实date记录。 A–K/N 命令结果、actual candidates/deleted observations/pruned body count/bytes/protected-skipped reasons、版本/cutoff/checkpoint 与异常维护状态；列出已登记 owner 及后续集成边界。 |
| Whether user decision is required | 源未稳定时先GPT；COND-001仅实际触发时。 |
| Interfaces / consumes / produces | 消费SourceRegistry与JobContext，产生AcceptedMarketManifest/DataGeneration；由WU-021进行估值风险刷新。 |
| Current execution status | NOT_IMPLEMENTED / NOT_ELIGIBLE / SCHEDULER_AND_DESTRUCTIVE_CLEANUP_DISABLED |

V11：运维cadence非永久策略常量；记录last attempt/success/data date/fetch/closed failure/latency/changed/stale/adapter/version，禁止敏感raw/凭证/headers/原异常文本。retry/missed/coalesce不能增加source机会。source admission可在020正式激活前证明capability，不反向制造循环。OPS009 primary在本WU；OPS008/010受其前置和source合同共同约束。

<a id="wu-021"></a>
## WU-021 — Valuation / Risk Publication、Rebalance & Lifecycle

| Field | Definition |
| --- | --- |
| WU ID | WU-021 |
| Name | Valuation / Risk Publication、Rebalance & Lifecycle |
| Objective | 组装同context输入并持久发布估值、风险、执行归因和解除历史。 |
| Frozen Requirement IDs | SYS-006、UI-004、PORT-001、PORT-004、PORT-005、PORT-006、EQ-005、EQ-009、BOND-004、BOND-007、CASH-002、RISK-001、RISK-002、RISK-003、RISK-004、RISK-006、RISK-007、RISK-008、HIST-001、HIST-002、HIST-003、OPS-001、OPS-004、OPS-005、OPS-006、EQ-007、OPS-010；另受README全局约束 |
| Architecture sections | [AS-04](../architecture/01-system-architecture.md#as-04)；[DB-03](../architecture/03-database-design.md#db-03)；[RC-05](../architecture/06-risk-calculation-engine.md#rc-05)；[RC-07](../architecture/06-risk-calculation-engine.md#rc-07)；[JOB-02](../architecture/08-background-jobs.md#job-02) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[DB-06](../architecture/03-database-design.md#db-06) |
| Dependencies / predecessor WUs | [WU-005](WORK_UNITS.md#wu-005)、[WU-006](WORK_UNITS.md#wu-006)、[WU-007](WORK_UNITS.md#wu-007)、[WU-008](WORK_UNITS.md#wu-008)、[WU-009](WORK_UNITS.md#wu-009)、[WU-011](WORK_UNITS.md#wu-011)、[WU-020](WORK_UNITS.md#wu-020) |
| In scope | 短事务读账户/market/strategy refs、事务外计算、generation/fencing校验、ValuationRun/Metric/Assessment/Finding/ResolvedRiskEvent；刷新、配置变化失效；可配置再平衡评估。 CURRENT / IN-FLIGHT 的 ValuationRun/CalculatedMetric 在解析输入同一一致性边界强保护全部 market inputs；明确 REQUIRED_HISTORY_WINDOW owner/rule/calculator/scope/calendar/边界样本/生命周期。PUBLISHED durable risk/history 先固化 compact self-contained identity/canonical leaf digests/summaries/root/hash/source/date/semantic/version；SUPERSEDED NON-HISTORICAL run 经 owner/generation/fencing 重查释放仅临时 required-input 边。保留 run/metric 只需 logical provenance identity/hash，不因行存在永久 pin，也不留 dangling required FK；真实 durable owner/replay pin 仍保护。注册/释放与 generation/fencing/publication 协调并审计，不改 immutable payload/hash。 |
| Explicit out of scope | 重新开发基础公式、混不同策略run、自动倒填现金、交易/通知、新策略回写旧run。 不删除 ValuationRun/CalculatedMetric 行；其行自身 retention 为独立决策，不用关 FK/删除必要边绕过保护。 |
| Files/directories expected | backend/pam/calculation/publication.py；backend/pam/risk/lifecycle.py；backend/pam/jobs/valuation_refresh.py；backend/pam/calculation/migrations/；backend/tests/integration/test_consistent_assessment.py |
| Database changes | ValuationRun/CalculatedMetric/RiskAssessment/Finding/ResolvedRiskEvent、input manifest与rule/calculator refs。 区分 immutable provenance 与独立 temporary protection/required FK；legacy 强引用未无损转换/验证前 fail closed，不放宽个人历史守卫。 |
| API changes | 只提供查询服务给WU-024/025；不在本WU一次建立所有resource views。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 计算期间generation变更丢弃旧结果；lease过期不能发布；相同manifest可重现；resolved不聚合，策略变化与市场恢复原因分开；pending只现金但执行归因不豁免偏离；再平衡新增资金→票息/到期→最后已有资产。 D/N/O/P：current/in-flight inputs 原子登记强保护、GC/发布并发与窗口前置样本；durable publication 前不能释放；superseded 非历史 run/metric 不永久 pin otherwise eligible 行，GC 后无 dangling required FK，run/manifest hash 不改；其他 owner/pin 仍阻止删。 |
| Manual validation | 确认→新run→risk→resolved端到端，用同策略/日期证据核对；4/10月默认可配置且仅评估。 |
| Security checks | 身份/数据根隔离；JSON日志无账户值；无交易指令，无GREEN兜底。 |
| Acceptance criteria | 同run响应准备好，RED+unknown仍披露coverage；已解除/history findings排除当前聚合；重试不重复事件。 三阶段 owner 生命周期、窗口声明和 release/recheck 合同明确；risk history 在 GC 后保持原策略/日期/来源与紧凑 hash 可验证。 |
| Rollback strategy | R2：停止刷新并保留最后明确日期的有效run；修正以新run/version，不覆盖历史。 |
| Evidence to return to GPT | E0 + Context manifest、CAS/fencing竞态、resolved链、rebalance与pending归因结果。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产出CurrentAssessmentView(run_id、strategy_version_id、date vector、metrics、RiskEvaluation、DataEvaluation)，供snapshot/API共用。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-022"></a>
## WU-022 — Monthly Snapshot & Cutoff

| Field | Definition |
| --- | --- |
| WU ID | WU-022 |
| Name | Monthly Snapshot & Cutoff |
| Objective | 按真实cutoff保存不可变月度状态与输入引用。 |
| Frozen Requirement IDs | UI-004、CASH-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、OPS-003、EQ-007、OPS-010；另受README全局约束 |
| Architecture sections | [DM-06](../architecture/02-domain-model.md#dm-06)；[DB-04](../architecture/03-database-design.md#db-04)；[JOB-02](../architecture/08-background-jobs.md#job-02)；[TEST-04](../architecture/10-testing-strategy.md#test-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) |
| Dependencies / predecessor WUs | [WU-021](WORK_UNITS.md#wu-021)、[WU-019](WORK_UNITS.md#wu-019) |
| In scope | 月底as-of、1–5日窗口后capture、Asia/Shanghai业务日、确认/市场date选择、cutoff策略、错过slot处理、incomplete coverage。 snapshot capture pins/临时输入保护；发布紧凑 self-contained manifest，固化 canonical leaf digests/summaries、input root/hash、output/manifest hash、source/date/semantic/unit/strategy/calculator/rule/schema/canonicalization/hash-version bindings；必要窗口元信息/calendar/完整性/样本数。durable publication 与自足验证后，仅构建临时保护可在重查其他全部 owner 后释放。 |
| Explicit out of scope | 今天余额倒填上月、用capture后生效策略、覆盖已保存月snapshot、半年/年度报告。 默认不得为 exact replay 复制 full NAV/index series、全部 normalized rows/raw bodies；EXPLICIT_HISTORICAL_EVIDENCE 由完整显式 pin 另行承担。 |
| Files/directories expected | backend/pam/history/{snapshots,models}.py；backend/pam/history/migrations/；backend/pam/jobs/snapshot.py；backend/tests/integration/test_monthly_cutoff.py |
| Database changes | MonthlySnapshot/Item与原始payload/hash、input refs及唯一period/initial kind。 market refs 是固化 logical identity/digest，不要求 GC 后 live row；临时 construction required-input 边与 immutable manifest 分离。 |
| API changes | 历史读取适配由WU-026；无PUT原snapshot。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 市场as_of≤cutoff；账户明确as_of≤cutoff且confirmed_at≤captured_at；cutoff后activation不适用；missed slot只能已有针对历史事实；incomplete也保留；duplicate slot仅一次。 L/Q：capture/GC 并发保护；普通历史 NAV/index window snapshot 无 full-series/full-row/raw-body 复制，紧凑 manifest/root/hash/窗口样本数自足可校验；GC 后原件/hash/策略/date/source 不变；释放重查 current/window/其他 pin。 |
| Manual validation | 次月确认上月末事实，核对真实确认时间不假装月底提交；捕获后修改不改变原件。 |
| Security checks | historical refs受保护；无物理删除历史，权限边界与审计同库。 |
| Acceptance criteria | 原snapshot/hash与原策略稳定，所有晚到更正留给WU-023 amendment。 历史 integrity 无需 live join 到已 GC 的 observation/body；缺完整原输入须显式 replay unavailable，不能用当前值补原件。 |
| Rollback strategy | R1/R2：停snapshot job，保留原件；错误只能追加amendment，不revert数据。 |
| Evidence to return to GPT | E0 + cutoff向量、输入日期/activation/coverage与重复slot记录。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产生MonthlySnapshotRef与FrozenSnapshotPayload；供report/backup/history使用。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-023"></a>
## WU-023 — Historical Reports & Amendments

| Field | Definition |
| --- | --- |
| WU ID | WU-023 |
| Name | Historical Reports & Amendments |
| Objective | 实现半年/年度报告以及快照、报告的追加更正。 |
| Frozen Requirement IDs | SYS-009、SYS-010、PORT-005、PORT-006、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、OPS-010；另受README全局约束 |
| Architecture sections | [DM-06](../architecture/02-domain-model.md#dm-06)；[API-04](../architecture/04-api-design.md#api-04)；[DB-04](../architecture/03-database-design.md#db-04)；[BR-03](../architecture/11-backup-recovery.md#br-03) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) |
| Dependencies / predecessor WUs | [WU-022](WORK_UNITS.md#wu-022) |
| In scope | Semiannual/Annual引用snapshot与当时策略、缺月coverage；SnapshotAmendment/ReportAmendment chain、原历史策略correction run、original/corrected/time/reason。 紧凑 artifact integrity 固化原 strategy/calculator/rule/date/source/semantic/version/hash 绑定；普通 report/amendment 不默认 full-series 复制。exact replay 能力与历史 integrity 分离，只有覆盖全部 normalized rows/series、必要 raw body/reference/version 的 EXPLICIT_HISTORICAL_EVIDENCE pin 才能声明可精确重放。amendment 缺旧输入不得静默用新市场数据/新策略/零值替代；只在明确可验证更正证据/输入齐全时追加，否则显式无法重算。 |
| Explicit out of scope | 用当前策略重新覆盖旧报告、完整交易流水、自动假造缺月、删除原件。 |
| Files/directories expected | backend/pam/history/{reports,amendments}.py；backend/pam/history/migrations/；backend/tests/{database/test_history_immutable.py,integration/test_amendment_chain.py} |
| Database changes | HistoricalReport与snapshot/report amendments、correction run和受保护链。 |
| API changes | 提供preview/commit域服务；HTTP适配WU-026，报告更正必须单独amendment。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 新策略后旧hash不变；更正旧策略ref正确；并发previous amendment冲突；派生报告不自动覆盖；半年/年度缺月/不同策略明确保留；原件与更正均可恢复。 L/Q/R：GC 后 original/report/amendment 可读可验证且原 hash 不变；普通 artifact 无 full-series 复制；完整 replay pin 保留全依赖，单 hash/单行 pin 不能冒充 replay；缺原输入 amendment 不使用当前数据。 |
| Manual validation | 原始/更正两视图对照，记录同version再现与来源证据。 |
| Security checks | owner/challenge/CSRF预留HTTP边界，原值/新值审计；不删历史证据。 历史 artifact 与完整显式证据 pin 继续保护；普通 provenance metadata-only 引用不隐式无限期保护全行情/body。 |
| Acceptance criteria | 三类历史与更正链完整，报告明确非投资收益归因；原始immutable约束可用真实DB证明。 |
| Rollback strategy | R1/R2：回退代码，已接受更正通过新amendment纠正，禁止删链。 |
| Evidence to return to GPT | E0 + snapshot/report hashes、原策略绑定、链/并发/correction再现结果。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产生HistoricalReportRef/HistoryView/AmendmentPreview，保留original与corrected分层。 向 HistoryView 提供 compact manifest integrity 与独立 replay/evidence availability；可用性独立 metadata，不回写原 hash；要求原件时登记本 owner，释放后重查其他保护。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-024"></a>
## WU-024 — Current Asset Read APIs

| Field | Definition |
| --- | --- |
| WU ID | WU-024 |
| Name | Current Asset Read APIs |
| Objective | 仅适配统一当前run到资产只读DTO，闭合冻结字段。 |
| Frozen Requirement IDs | SYS-006、SYS-009、UI-002、UI-004、PORT-001、PORT-006、EQ-001、EQ-003、EQ-004、EQ-005、EQ-007、EQ-008、BOND-001、BOND-003、BOND-004、BOND-005、BOND-006、GOLD-001、GOLD-002、GOLD-004、CASH-002、CASH-003、CASH-004、RISK-001、RISK-002、RISK-003、HIST-005、OPS-001、OPS-002、OPS-006、EQ-010；另受README全局约束 |
| Architecture sections | [API-01](../architecture/04-api-design.md#api-01)；[API-02](../architecture/04-api-design.md#api-02)；[API-05](../architecture/04-api-design.md#api-05)；[FE-03](../architecture/07-frontend-architecture.md#fe-03) |
| Dependencies / predecessor WUs | [WU-021](WORK_UNITS.md#wu-021)、[WU-014](WORK_UNITS.md#wu-014)、[WU-017](WORK_UNITS.md#wu-017)、[WU-018](WORK_UNITS.md#wu-018) |
| In scope | overview/holdings/equity/fund-pool/bonds/quotes/cashflows/gold/cash；typed metric value/null/unit/source/date、strategy/run/coverage与稳定分页；无新业务算法。 |
| Explicit out of scope | 写命令重做、risk/goal/history/system资源、UI实现。 |
| Files/directories expected | backend/pam/api/{metrics,overview,equity,bonds,gold,cash}.py；backend/tests/api/test_asset_contracts.py |
| Database changes | 无新业务表，只查已接受同run与history趋势引用。 |
| API changes | 按API-02资产GET contracts；完整FE-03/04/05/06字段，原始quote与calculated清楚分层。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 全部冻结字段存在；null不变0；双侧不反；Emergency/pending分母；partial pool不能complete；403/400/404/503 envelope；无XIRR/税务/交易endpoint。 |
| Manual validation | 实际HTTP检查同一响应的run/strategy/date/provenance，缺个别数据仍200+明确降级。 |
| Security checks | owner permissions、no-store、稳定分页与安全error，无secret/raw敏感headers。 |
| Acceptance criteria | 资产DTO闭合且无前端金融再算需要；共享MetricDTO供其他只读API。 |
| Rollback strategy | R0/R2：回退view/serializer代码，不变数据库或历史run。 |
| Evidence to return to GPT | E0 + 字段契约对照、真实HTTP/auth与降级响应、scope diff。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费CurrentAssessmentView；产生MetricDTO/AssetDTO/OverviewDTO，schema版本供前端组件引用。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-025"></a>
## WU-025 — Risk & Goal Read APIs

| Field | Definition |
| --- | --- |
| WU ID | WU-025 |
| Name | Risk & Goal Read APIs |
| Objective | 发布当前风险与目标的独立状态、覆盖与原假设。 |
| Frozen Requirement IDs | UI-002、UI-004、EQ-009、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006、RISK-007、RISK-008、GOAL-001、GOAL-002、GOAL-003、GOAL-004、OPS-001；另受README全局约束 |
| Architecture sections | [API-01](../architecture/04-api-design.md#api-01)；[API-02](../architecture/04-api-design.md#api-02)；[RC-02](../architecture/06-risk-calculation-engine.md#rc-02)；[RC-06](../architecture/06-risk-calculation-engine.md#rc-06)；[FE-02](../architecture/07-frontend-architecture.md#fe-02) |
| Dependencies / predecessor WUs | [WU-021](WORK_UNITS.md#wu-021)、[WU-024](WORK_UNITS.md#wu-024) |
| In scope | /risk current/resolved、/goals明确strategy ref；current/target/completion/remaining/path；known/unknown/coverage与六字段finding。 |
| Explicit out of scope | 新的风险公式、独立覆盖GoalDefinition写API、以worst-known替总体。 |
| Files/directories expected | backend/pam/api/{risk,goals}.py；backend/tests/api/test_risk_goal_contracts.py |
| Database changes | 无新表；读assessments/resolved/goal版本。 |
| API changes | GET risk/goals；Goal修改仍走strategy POST。 |
| Frontend changes | 无前端代码变更 |
| Tests required | RC-02七场景逐项比对domain与DTO；可靠RED+unknown不被NE替代；YELLOW未知仍保留known finding；goal BEHIND不改risk；历史version不回写。 |
| Manual validation | HTTP查看两类状态/unknown原因/日期同时存在。 |
| Security checks | 登录保护，无新增交易/通知或secret字段。 |
| Acceptance criteria | 总体status完全沿用服务端聚合，coverage与unknown不丢，INFO不成风险等级。 |
| Rollback strategy | R0/R2：回退serializer/view，不改评估与策略。 |
| Evidence to return to GPT | E0 + domain/API一致矩阵、goal缺假设与version响应。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 复用MetricDTO；产出RiskDTO/GoalDTO，investment/data/goal三种状态分别typed。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-026"></a>
## WU-026 — History Read / Amendment APIs

| Field | Definition |
| --- | --- |
| WU ID | WU-026 |
| Name | History Read / Amendment APIs |
| Objective | 提供历史查询、原件/更正链与严格的更正命令。 |
| Frozen Requirement IDs | SYS-010、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001；另受README全局约束 |
| Architecture sections | [API-02](../architecture/04-api-design.md#api-02)；[API-04](../architecture/04-api-design.md#api-04)；[API-05](../architecture/04-api-design.md#api-05)；[FE-05](../architecture/07-frontend-architecture.md#fe-05) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md)；候选 [API-01](../architecture/04-api-design.md#api-01)、[DB-01](../architecture/03-database-design.md#db-01)、[DB-03](../architecture/03-database-design.md#db-03)、[ACR-020](../architecture/changes/ACR-020-durable-api-mutation-idempotency.md) / [IPCR-017](changes/IPCR-017-durable-api-mutation-idempotency.md)（V21/V18 CANDIDATE / NOT PUBLISHED） |
| Dependencies / predecessor WUs | [WU-023](WORK_UNITS.md#wu-023)、[WU-024](WORK_UNITS.md#wu-024) |
| In scope | history/snapshot/report GET、snapshot/report amendment preview/commit、base revision/idempotency/challenge；原策略/算法/日期。候选补充 durable shared API idempotency receipt consumption，与WU023 transaction-aware amendment primitive同root组合。 HistoryDTO / AmendmentDTO 只读 WU-022/023 自足历史 artifact，正常读取/验证不 live join 已 GC market observation/raw body；replay/evidence unavailable 诚实表达，不新增 API resource。 |
| Explicit out of scope | PUT/PATCH/DELETE原件、以新策略替历史、浏览器restore上传。 |
| Files/directories expected | future backend/pam/core/models.py、core/migrations/\<next\>_api_mutation_receipt.py、core/idempotency.py；backend/pam/history/amendments.py兼容提取；backend/pam/api/history.py、api/urls.py；backend/tests/core/test_api_idempotency.py、integration/test_history_amendment_idempotency.py、api/test_history_contracts.py、test_history_amendments.py、test_history_security.py；本候选均未实施。 |
| Database changes | 无新history schema；候选允许按ACR-020/IPCR-017使用一个shared core ApiMutationReceipt forward migration（实际编号按未来graph），receipt与existing WU023 correction run/amendment必须同root transaction，禁止nested root/on_commit/跨事务补写。本docs wave不创建migration。 |
| API changes | 完整API-02/04 history contracts，DTO保留original/corrected/corrected_at/optional reason。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 旧策略refs不改；原件hash不变；首次过期preview/异内容same owner-kind-key409；权限/CSRF；报告更正不自动覆盖；chain分页顺序稳定。候选增加IPCR-017 A–L crash/restart/concurrency/typed-result/standalone-wrapper矩阵、唯一性/不可变性/forward migration与secret/body不持久化；成功后stale-base或旧challenge过期的exact retry仍replay。 L/Q/R：eligible market GC 后 GET 内容/原 hash/原策略/date/source 不变；合法 PRUNED body 预期缺席不破坏正常 history；replay unavailable 可识别；需 unavailable 原输入的 amendment 不静默用当前/新行情。 |
| Manual validation | 从详情查看原件与更正，再提交新更正，截图/响应对照。 |
| Security checks | 高影响内容hash绑定，禁止任意路径/文件上传，不暴露备份secret；候选receipt不绕过当前owner/auth/session/CSRF，首次执行仍验证preview/domain token/base/session-bound challenge，receipt不存request/response body、raw financial values、secret或任意JSON，不借用CoreAudit/account/strategy/job表。 |
| Acceptance criteria | history与amendment只追加，与WU-023域服务一致。候选要求same owner/kind/key+same semantic request exact result replay、different request409；receipt与一个correction run+一个amendment同commit/rollback；旧WU023 public domain behavior不变。 历史读取完全依赖自足 artifact；原输入缺席不能冒充 full re-execution。 |
| Rollback strategy | R0/R1：回退API代码，错误更正用新amendment，不删除已接受链；候选shared receipt不得删除或回收key，schema/data仅后续受审forward修正，不用drop表撤销幂等证明。 |
| Evidence to return to GPT | E0 + API/DB原件不可变、幂等/冲突及原策略响应。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产出HistoryDTO/AmendmentDTO，明确原件视图，供WU-037。 |
| Current execution status | BLOCKED_PENDING_ACR020_IPCR017_PUBLICATION；本WU026行的V21/V18增量为CANDIDATE / NOT PUBLISHED，无runtime/model/migration实施授权；PROJECT_PROGRESS=28/44。 |

<a id="wu-027"></a>
## WU-027 — System Health / Settings APIs

| Field | Definition |
| --- | --- |
| WU ID | WU-027 |
| Name | System Health / Settings APIs |
| Objective | 完整发布来源/任务/确认/备份/维护的真实健康依据。 |
| Frozen Requirement IDs | SYS-007、UI-007、RISK-008、OPS-001、OPS-007、RISK-001、RISK-002、OPS-004、OPS-005、OPS-006、OPS-009；另受README全局约束 |
| Architecture sections | [JOB-04](../architecture/08-background-jobs.md#job-04)；[API-02](../architecture/04-api-design.md#api-02)；[API-04](../architecture/04-api-design.md#api-04)；[SEC-02](../architecture/09-security.md#sec-02) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) |
| Dependencies / predecessor WUs | [WU-019](WORK_UNITS.md#wu-019)、[WU-020](WORK_UNITS.md#wu-020)、[WU-022](WORK_UNITS.md#wu-022)、[WU-024](WORK_UNITS.md#wu-024) |
| In scope | DB、scheduler、collector、last market refresh、逐模块confirmation、snapshot、backup/restore、Codex maintenance；typed非秘密运维配置。 在 JOB-04 既有项目上增加 retention/storage maintenance：last run/start/end/status、policy/version/cutoff、candidates、deleted observation count、pruned body count/bytes、protected/skipped counts/reasons、oldest retained dates by category/scope、DB/body storage usage、checkpoint/failure reason。AllowedSettingsDTO 暴露 typed non-secret retention config，与 StrategyVersion/freshness 独立。 |
| Explicit out of scope | 用户URL、金融账户/导入/通知设置、远程restore、臆造last maintenance；backup实现由WU-039。 |
| Files/directories expected | backend/pam/api/system.py；backend/tests/api/test_system_contracts.py |
| Database changes | 只读health及受限SystemSetting配置事件；backup/restore在WU-039建表前用显式unknown provider，不能创建重复placeholder业务表。 |
| API changes | GET system/health/settings；仅运维允许项版本化命令；/health/live只alive。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 未备份/未维护显示尚无记录；Web alive而heartbeat超时DEGRADED；HTTP成功旧NAV不更新data date；per-module日期独立；敏感paths/secret隐藏。 UNKNOWN/未运行/计数未确认/skip/partial/failure 显式；实际 counts 不以意图代完成；路径/secret 不暴露；maintenance warning 不推导 Investment Risk/Data Status/valuation。 |
| Manual validation | 核对真实JobRun/lease与页面健康，各无记录状态可解释。 |
| Security checks | 全部详细信息owner保护，运维schema allowlist，无secret/API任意URL。 |
| Acceptance criteria | 保留 JOB-04 既有八项并增加 retention maintenance/config，不再以恰好八项为上限；maintenance 与 Investment Risk/Data Status 独立，Codex maintenance 仍来自明确人工记录。 |
| Rollback strategy | R0/R1：回退API/config当前指针并保留事件，不能放宽权限。 |
| Evidence to return to GPT | E0 + health依据对照、unknown/degraded/permission/no-secret矩阵。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产出SystemHealthDTO/AllowedSettingsDTO；WU-039接入真实backup/restore records，不改字段契约。 扩展 SystemHealthDTO / AllowedSettingsDTO retention schema；未来 WU-039 通过已定义 backup provider 接入真实 owner/lease 记录。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-028"></a>
## WU-028 — Frontend Shell、Login & Common Components

| Field | Definition |
| --- | --- |
| WU ID | WU-028 |
| Name | Frontend Shell、Login & Common Components |
| Objective | 建立九项导航、登录交互与统一状态/图表组件。 |
| Frozen Requirement IDs | SYS-006、SYS-007、UI-001、UI-002、UI-003、UI-005、UI-007、EQ-001、BOND-001、GOLD-001、RISK-001、RISK-002、RISK-003、RISK-005、GOAL-004、OPS-001、OPS-007；另受README全局约束 |
| Architecture sections | [FE-01](../architecture/07-frontend-architecture.md#fe-01)；[FE-02](../architecture/07-frontend-architecture.md#fe-02)；[FE-05](../architecture/07-frontend-architecture.md#fe-05)；[ADR-002](../architecture/adr/ADR-002-frontend.md#choice)；[ADR-005](../architecture/adr/ADR-005-charting.md#choice) |
| Dependencies / predecessor WUs | [WU-002](WORK_UNITS.md#wu-002) |
| In scope | 固定九routes/占位页、深色左nav/浅色cards/desktop-first；session/CSRF client、独立Investment/Data/Goal badges、MetricValue/date/provenance/null、ECharts wrapper/文本替代。 |
| Explicit out of scope | 九业务页完整内容、前端重算金融指标、数据记录/目标额外主导航、交易终端。 |
| Files/directories expected | frontend/src/{router/index.ts,api/client.ts,layouts/AppShell.vue}；frontend/src/components/{MetricValue,InvestmentRiskBadge,DataStatusBadge,GoalPathBadge,ChartPanel}.vue；frontend/src/views/{LoginView,OverviewView,EquityView,BondsView,GoldView,CashView,StrategyView,RiskView,HistoryView,SettingsView}.vue；frontend/src/components/status.spec.ts |
| Database changes | 无DB变更。 |
| API changes | 消费auth/session与冻结DTO定义；业务GET由对应API WU提供，placeholder不伪装真实页面。 |
| Frontend changes | 创建上述shell、登录页、九route占位和共享组件 |
| Tests required | 九项顺序/无第十数据页；三种badge不可混type；RED+unknown显示coverage；null图gap非0；resize/dispose/ARIA与表格；session过期403/CSRF和内存草稿。 |
| Manual validation | 桌面/缩小宽度/键盘查看导航、空态和登录退出；不把dev mocks称全系统通过。 |
| Security checks | 不把账户/session长期存localStorage；Vue文本转义、self资源、无第三方埋点；服务端权限仍由WU-002。 |
| Acceptance criteria | 组件/路由/视觉基线通过；所有业务页明确占位未完成，无隐含业务能力。 |
| Rollback strategy | R0：回退UI组件，保持登录保护及服务端权限，不删数据。 |
| Evidence to return to GPT | E0 + 组件/路由/可访问/登录记录与截图。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产生AppShell、API client、MetricDTO显示协议、三种独立status组件与ChartData wrapper。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-029"></a>
## WU-029 — Frontend Strategy Settings

| Field | Definition |
| --- | --- |
| WU ID | WU-029 |
| Name | Frontend Strategy Settings |
| Objective | 完成集中策略编辑、摘要和不可变版本查看。 |
| Frozen Requirement IDs | UI-005、UI-006、PORT-002、PORT-003、PORT-005、EQ-002、EQ-009、BOND-007、BOND-008、CASH-004、GOAL-001、GOAL-002、GOAL-003、GOAL-004、OPS-004、OPS-005、OPS-006；另受README全局约束 |
| Architecture sections | [FE-04](../architecture/07-frontend-architecture.md#fe-04)；[DM-05](../architecture/02-domain-model.md#dm-05)；[API-04](../architecture/04-api-design.md#api-04) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-004](WORK_UNITS.md#wu-004) |
| In scope | 全部typed区间/tolerance/YTM三模式/freshness/rebalance/goal、变更预览/hash/版本保存、生效日期、旧版本只读。 |
| Explicit out of scope | 独立goals覆盖写接口、硬编码示例目标、变更产品规则。 |
| Files/directories expected | frontend/src/views/StrategyView.vue；frontend/src/features/strategy/；frontend/src/features/strategy/strategy.spec.ts；frontend/tests/strategy.spec.ts |
| Database changes | 无DB变更。 |
| API changes | 消费strategies GET/preview/POST，409/过期hash必须重新预览。 |
| Frontend changes | 完整策略设置页与版本查看 |
| Tests required | 配置清单全部字段；fraction/百分点显示；sum-bound错误；缺容忍明确；摘要后保存新version；旧版本不变；DCA不是策略目标。 |
| Manual validation | 改一个顶层区间与goal/披露参数，核对old/new、version和旧记录。 |
| Security checks | CSRF/idempotency/content hash，不保存secret；client校验不能代替服务端。 |
| Acceptance criteria | UI-005/006与默认参考值全部可配置；保存失败不提示成功。 |
| Rollback strategy | R0：回退页面，新策略只能追加激活回退，不修改版本。 |
| Evidence to return to GPT | E0 + 字段清单、组件/E2E摘要/保存/409截图与响应。 |
| Whether user decision is required | 普通参数未来由用户手填，不现在索取。 |
| Interfaces / consumes / produces | 消费StrategyParameters/StrategyVersionRef；产出用户预览后明确确认的新版本。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-030"></a>
## WU-030 — Frontend Shared Manual Confirmation Forms

| Field | Definition |
| --- | --- |
| WU ID | WU-030 |
| Name | Frontend Shared Manual Confirmation Forms |
| Objective | 实现四模块共用人工确认抽屉和高影响第二确认。 |
| Frozen Requirement IDs | SYS-008、SYS-010、EQ-001、EQ-005、EQ-006、EQ-008、BOND-001、GOLD-001、GOLD-002、GOLD-003、CASH-001、CASH-002、CASH-003、HIST-004、OPS-003、OPS-005；另受README全局约束 |
| Architecture sections | [FE-04](../architecture/07-frontend-architecture.md#fe-04)；[DM-04](../architecture/02-domain-model.md#dm-04)；[API-03](../architecture/04-api-design.md#api-03) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-005](WORK_UNITS.md#wu-005)、[WU-006](WORK_UNITS.md#wu-006)、[WU-007](WORK_UNITS.md#wu-007) |
| In scope | last/as-of日期、上月沿用草稿、old/new preview、hash/challenge、409草稿比较、archive/inactive、DCA表单。 |
| Explicit out of scope | 独立数据记录页面、金融连接、文件上传、save一次点击假二次确认。 |
| Files/directories expected | frontend/src/features/manual/{ManualConfirmationDrawer,ChangePreview,HighImpactDialog}.vue；frontend/src/features/manual/manual.spec.ts；frontend/tests/manual-confirmation.spec.ts |
| Database changes | 无DB变更。 |
| API changes | 消费manual context/preview/commit及archive preview/commit。 |
| Frontend changes | 共享人工确认/摘要/二次确认组件 |
| Tests required | 沿用未保存不新确认；高影响两步/过期重新预览；离线/重复保存同key；409保留内存草稿；bond单位、pending用途、模块日期独立。 |
| Manual validation | 分别完成四模块代表性确认/归档；界面显示原值/新值且未提交不改事实。 |
| Security checks | 内存草稿，无localStorage账户缓存/上传/交易入口，CSRF与token绑定。 |
| Acceptance criteria | 共享组件可供资产页独立接入；confirm失败无假成功，无新增主导航。 |
| Rollback strategy | R0：回退组件并保留未提交内存草稿，服务端已接受revision保留。 |
| Evidence to return to GPT | E0 + 四模块交互/高影响/重放/离线/409记录。 |
| Whether user decision is required | 实际账户输入在使用时决定，不现在收集。 |
| Interfaces / consumes / produces | 消费ConfirmationPreview/Challenge/AccountFactManifest；提供按module参数化共享表单，不复制四套安全逻辑。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-031"></a>
## WU-031 — Frontend Overview

| Field | Definition |
| --- | --- |
| WU ID | WU-031 |
| Name | Frontend Overview |
| Objective | 完成总资产、投资配置、双状态、目标与月度趋势。 |
| Frozen Requirement IDs | SYS-009、UI-001、UI-002、UI-003、UI-004、PORT-001、PORT-002、PORT-003、PORT-004、CASH-004、RISK-001、RISK-002、RISK-003、RISK-004、RISK-006、GOAL-001、GOAL-002、GOAL-003、GOAL-004、HIST-002、HIST-005、OPS-001；另受README全局约束 |
| Architecture sections | [FE-02](../architecture/07-frontend-architecture.md#fe-02)；[FE-03](../architecture/07-frontend-architecture.md#fe-03)；[RC-06](../architecture/06-risk-calculation-engine.md#rc-06) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-025](WORK_UNITS.md#wu-025)、[WU-022](WORK_UNITS.md#wu-022) |
| In scope | current total/date、四资产weight、active/pending/emergency口径、risk/data/coverage/unknown/known、goal与待关注、资产变化line。 |
| Explicit out of scope | 交易推荐、组合年化、把资产增长叫收益、从图表重新计算风险。 |
| Files/directories expected | frontend/src/views/OverviewView.vue；frontend/src/features/overview/overview.spec.ts；frontend/tests/overview.spec.ts |
| Database changes | 无DB变更。 |
| API changes | 消费overview与goals/risk冻结DTO，不拼不同run/strategy。 |
| Frontend changes | 总览完整页 |
| Tests required | GREEN+STALE日期明确；RED+unknown红色且未知保留；YELLOW+unknown NE且已知YELLOW可见；goal缺假设/关闭；Ce/Cp口径；趋势null gap与资产变化标签。 |
| Manual validation | 对照同run后端值，观察部分缺失仍可解释，不构造虚假完整图。 |
| Security checks | no-store与内存数据；无金融账户/交易入口。 |
| Acceptance criteria | UI-004/GOAL-002全部字段、状态与趋势完整，日期/口径可见。 |
| Rollback strategy | R0：回退overview展示，原资产/历史事实不变。 |
| Evidence to return to GPT | E0 + overview字段/状态矩阵、截图、API值比对。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费OverviewDTO/RiskDTO/GoalDTO与ChartData，不进行金融再算。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-032"></a>
## WU-032 — Frontend Equity

| Field | Definition |
| --- | --- |
| WU ID | WU-032 |
| Name | Frontend Equity |
| Objective | 完成股票六sections、官方直销当前可申购场外份额池和当前计划执行体验。 |
| Frozen Requirement IDs | SYS-006、SYS-008、SYS-009、SYS-010、UI-001、UI-002、UI-003、PORT-003、PORT-004、EQ-001、EQ-002、EQ-003、EQ-004、EQ-005、EQ-006、EQ-007、EQ-008、EQ-009、RISK-004、RISK-006、HIST-005、OPS-001、OPS-003、OPS-006、EQ-010；另受README全局约束 |
| Architecture sections | [FE-03](../architecture/07-frontend-architecture.md#fe-03)；[FE-04](../architecture/07-frontend-architecture.md#fe-04)；[RC-05](../architecture/06-risk-calculation-engine.md#rc-05) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| In scope | 三桶、持仓/DCA/池/执行约束/风险；全部EQ-005字段；S&P/Nasdaq coverage及indices、QDII/pending解释、手工确认。 |
| Explicit out of scope | 低波红利全市场池、自动替代/买入、逐笔成交/XIRR。 |
| Files/directories expected | frontend/src/views/EquityView.vue；frontend/src/features/equity/equity.spec.ts；frontend/tests/equity.spec.ts |
| Database changes | 无DB变更。 |
| API changes | equity/fund-pool/holdings DTO，复用manual/DCA确认。 |
| Frontend changes | 股票完整页 |
| Tests required | 六sections/字段齐全；低波红利仅持仓；pool未覆盖显式；QDII只execution；DCA目标分离；stale/null/date；手填与二次确认。 |
| Manual validation | 在两个池/当前持仓间切换，对照source/date/coverage；限购不改目标。 |
| Security checks | 无交易按钮/通知/金融连接，归档不暗示已卖出。 |
| Acceptance criteria | EQ-001/005完整，参考数据缺失可解释，不以大列表掩盖coverage。 |
| Rollback strategy | R0：回退股票页面，不改账户/策略/池历史。 |
| Evidence to return to GPT | E0 + 字段/sections/coverage/约束与确认交互证据。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费AssetDTO/FundUniverseManifest/ExecutionInputs显示契约。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-033"></a>
## WU-033 — Frontend Bonds

| Field | Definition |
| --- | --- |
| WU ID | WU-033 |
| Name | Frontend Bonds |
| Objective | 完成债券七sections、双边行情、指标/贡献和降级说明。 |
| Frozen Requirement IDs | SYS-006、SYS-008、SYS-010、UI-001、UI-002、UI-003、PORT-003、PORT-004、PORT-005、PORT-006、BOND-001、BOND-002、BOND-003、BOND-004、BOND-005、BOND-006、BOND-007、BOND-008、RISK-003、RISK-004、RISK-006、OPS-001、OPS-002、OPS-003；另受README全局约束 |
| Architecture sections | [FE-03](../architecture/07-frontend-architecture.md#fe-03)；[RC-03](../architecture/06-risk-calculation-engine.md#rc-03)；[RC-04](../architecture/06-risk-calculation-engine.md#rc-04)；[RC-05](../architecture/06-risk-calculation-engine.md#rc-05) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| In scope | 持仓/农行11字段/期限结构/现金流/风险/再平衡；YTM、Dmod、DV01/贡献/liquidity/date；covered subset标签及单位。 |
| Explicit out of scope | 税务、买卖操作、补造净全价/缺失指标、子集伪装全组合。 |
| Files/directories expected | frontend/src/views/BondsView.vue；frontend/src/features/bonds/bonds.spec.ts；frontend/tests/bonds.spec.ts |
| Database changes | 无DB变更。 |
| API changes | bonds/quotes/cashflows DTO，bond manual复用。 |
| Frontend changes | 债券完整页 |
| Tests required | 客户buy/sell不能反转；字段缺失null/reason；dirty/accrued/面额单位；完整与子集区分；DV01人民币/1bp；现金流coupon+principal；YTM modes/现金流非已收款。 |
| Manual validation | 逐券核对官方quote与calculated指标/日期，模拟单侧缺失与部分不可计算。 |
| Security checks | 无交易/税务入口，未知不显示0/绿色。 |
| Acceptance criteria | 全部七sections/11报价字段/BOND-004指标可见或明确不可评估，不删要求。 |
| Rollback strategy | R0：回退展示，不改quotes/calculator/history。 |
| Evidence to return to GPT | E0 + 报价侧向/单位/贡献/降级截图与API对照。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费BondPortfolioMetrics/MetricDTO，仅可视化，不重新计算YTM。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-034"></a>
## WU-034 — Frontend Gold

| Field | Definition |
| --- | --- |
| WU ID | WU-034 |
| Name | Frontend Gold |
| Objective | 完成当前黄金基金的持仓、估值、DCA与确认。 |
| Frozen Requirement IDs | SYS-008、SYS-009、SYS-010、UI-001、UI-002、UI-003、PORT-003、PORT-004、GOLD-001、GOLD-002、GOLD-003、GOLD-004、HIST-005、OPS-001、OPS-003；另受README全局约束 |
| Architecture sections | [FE-03](../architecture/07-frontend-architecture.md#fe-03)；[FE-04](../architecture/07-frontend-architecture.md#fe-04)；[RC-01](../architecture/06-risk-calculation-engine.md#rc-01) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| In scope | fund/units/cost/MV/P-L/return/weight/target/DCA/latest NAV/date/status/last confirmation；共享手填/归档。 |
| Explicit out of scope | 全市场黄金池、直接金价代NAV、自动定投成交。 |
| Files/directories expected | frontend/src/views/GoldView.vue；frontend/src/features/gold/gold.spec.ts；frontend/tests/gold.spec.ts |
| Database changes | 无DB变更。 |
| API changes | gold DTO及manual gold模块。 |
| Frontend changes | 黄金完整页 |
| Tests required | 全部GOLD-002字段；NAV缺失/陈旧日期；零成本return null；个人/战略weight口径；carry-forward/high-impact。 |
| Manual validation | 确认一只当前黄金基金，查看旧NAV/无法估值与实际确认日期。 |
| Security checks | 仅人工账户事实，禁导入/金融登录/交易。 |
| Acceptance criteria | 当前持有scope正确，指标/日期/风险完整且可靠降级。 |
| Rollback strategy | R0：回退页，保留人工revision。 |
| Evidence to return to GPT | E0 + 字段与手填/陈旧/零成本截图、组件/E2E结果。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费gold AssetDTO，复用ManualConfirmationDrawer。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-035"></a>
## WU-035 — Frontend Cash

| Field | Definition |
| --- | --- |
| WU ID | WU-035 |
| Name | Frontend Cash |
| Objective | 完成三类现金、用途、生活费覆盖和月度历史。 |
| Frozen Requirement IDs | SYS-008、SYS-010、UI-001、UI-002、UI-003、PORT-001、PORT-003、PORT-004、CASH-001、CASH-002、CASH-003、CASH-004、OPS-001、OPS-003、OPS-005；另受README全局约束 |
| Architecture sections | [FE-03](../architecture/07-frontend-architecture.md#fe-03)；[DM-03](../architecture/02-domain-model.md#dm-03)；[RC-06](../architecture/06-risk-calculation-engine.md#rc-06) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| In scope | total/emergency/investment/pending、intended asset、expense coverage months、confirmation date/data status、monthly history；手填/高影响。 |
| Explicit out of scope | 实时银行余额、pending自动转资产、余额扣减。 |
| Files/directories expected | frontend/src/views/CashView.vue；frontend/src/features/cash/cash.spec.ts；frontend/tests/cash.spec.ts |
| Database changes | 无DB变更。 |
| API changes | cash DTO与manual cash模块，history来自对应已保存快照。 |
| Frontend changes | 现金完整页 |
| Tests required | Ce默认不进入战略比例；Cp仍现金不重复；用途可空；缺生活费coverage NE；超过配置日期STALE不自动RED；大幅余额二次确认。 |
| Manual validation | 月度确认前后日期/old-new核对，现金历史不被本次改写。 |
| Security checks | 无银行/导入/自动配置入口，no-store。 |
| Acceptance criteria | 所有CASH-003字段完整，余额明确月度事实，不做实时动画暗示。 |
| Rollback strategy | R0：回退页，不删除现金revision/snapshot。 |
| Evidence to return to GPT | E0 + 三类口径、日期、history与高影响流程证据。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费cash AssetDTO，显示后端已计算覆盖月数。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-036"></a>
## WU-036 — Frontend Risk

| Field | Definition |
| --- | --- |
| WU ID | WU-036 |
| Name | Frontend Risk |
| Objective | 完成当前/解除风险、双状态和解释列表。 |
| Frozen Requirement IDs | SYS-006、UI-001、UI-002、UI-003、PORT-004、EQ-009、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006、RISK-007、RISK-008、GOAL-004、OPS-001；另受README全局约束 |
| Architecture sections | [FE-02](../architecture/07-frontend-architecture.md#fe-02)；[FE-05](../architecture/07-frontend-architecture.md#fe-05)；[RC-02](../architecture/06-risk-calculation-engine.md#rc-02)；[RC-07](../architecture/06-risk-calculation-engine.md#rc-07) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-025](WORK_UNITS.md#wu-025) |
| In scope | RED/YELLOW/INFO排序、六字段finding、unknown/coverage/data issues/worst known、resolved历史与原因。 |
| Explicit out of scope | INFO当第四风险、未知遮蔽RED、active push/交易建议。 |
| Files/directories expected | frontend/src/views/RiskView.vue；frontend/src/features/risk/risk.spec.ts；frontend/tests/risk.spec.ts |
| Database changes | 无DB变更。 |
| API changes | risk current/resolved DTO。 |
| Frontend changes | 风险完整页 |
| Tests required | RC-02七矩阵跨domain/API/UI一致；NE仍显示known YELLOW；RED不代表coverage全；resolved不混当前；INFO独立信息，无notification。 |
| Manual validation | 查看解除原因MARKET_RECOVERED/STRATEGY_SUPERSEDED区别，所有字段/date存在。 |
| Security checks | 没有email/SMS/App/WeChat入口或secret埋点；解释只要求人工检查。 |
| Acceptance criteria | RISK-005/006/008完整，investment/data独立，未知原因可见。 |
| Rollback strategy | R0：回退页，保留assessment/resolved记录。 |
| Evidence to return to GPT | E0 + 完整聚合/UI矩阵、六字段排序与解除截图。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费RiskDTO，严格显示服务端总体不按颜色/严重度自行重算。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-037"></a>
## WU-037 — Frontend History

| Field | Definition |
| --- | --- |
| WU ID | WU-037 |
| Name | Frontend History |
| Objective | 完成三类历史、原件/更正切换与更正操作。 |
| Frozen Requirement IDs | SYS-009、SYS-010、UI-001、UI-002、UI-003、PORT-005、PORT-006、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、OPS-001；另受README全局约束 |
| Architecture sections | [FE-05](../architecture/07-frontend-architecture.md#fe-05)；[DM-06](../architecture/02-domain-model.md#dm-06)；[API-04](../architecture/04-api-design.md#api-04) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-026](WORK_UNITS.md#wu-026) |
| In scope | monthly/semiannual/annual、原策略/date/status/全字段、original/corrected/时间/原因、amendment preview/commit。 |
| Explicit out of scope | 当前策略覆盖历史、资产趋势叫收益、删除原件。 |
| Files/directories expected | frontend/src/views/HistoryView.vue；frontend/src/features/history/history.spec.ts；frontend/tests/history.spec.ts |
| Database changes | 无DB变更。 |
| API changes | history GET与amendment preview/commit，原snapshot/report不可PUT。 |
| Frontend changes | 历史完整页 |
| Tests required | 新策略后原视图hash/value不变；更正保留原件；stale为当时状态非今天freshness；409与重复key；缺月coverage；curve不造连续点。 |
| Manual validation | 比较原件/更正、明确原历史策略，完成快照与报告各一次更正流程。 |
| Security checks | owner/CSRF/challenge，无浏览器restore上传或导入。 |
| Acceptance criteria | HIST-001..004展示与修改规则闭合，旧数据可追踪。 |
| Rollback strategy | R0/R1：回退UI，已提交错误更正只能新amendment。 |
| Evidence to return to GPT | E0 + 历史字段/原件与更正截图、原hash证明、E2E。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 消费HistoryDTO/AmendmentDTO，旧策略仅查看不替换。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-038"></a>
## WU-038 — Frontend System Settings & Health

| Field | Definition |
| --- | --- |
| WU ID | WU-038 |
| Name | Frontend System Settings & Health |
| Objective | 完成真实健康、来源与非秘密运维配置展示。 |
| Frozen Requirement IDs | SYS-007、UI-001、UI-003、UI-007、RISK-008、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、OPS-007、RISK-001、RISK-002、OPS-009；另受README全局约束 |
| Architecture sections | [FE-05](../architecture/07-frontend-architecture.md#fe-05)；[JOB-04](../architecture/08-background-jobs.md#job-04)；[SEC-04](../architecture/09-security.md#sec-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) |
| Dependencies / predecessor WUs | [WU-028](WORK_UNITS.md#wu-028)、[WU-027](WORK_UNITS.md#wu-027) |
| In scope | DB/scheduler/collectors/market refresh/per-module confirmation/snapshot/backup/restore/maintenance；source validation、许可与unknown/degraded。 消费扩展 SystemHealthDTO / AllowedSettingsDTO，在既有系统设置页面展示 retention policy/config、run/cutoff/actual counts、protected/skipped reasons、oldest dates、DB/body storage 与 checkpoint/failure；不新增导航/通知/金融账户设置，不暴露 raw filesystem paths/secret。 |
| Explicit out of scope | 金融连接/上传/主动通知、browser restore、猜维护时间、secret配置。 |
| Files/directories expected | frontend/src/views/SettingsView.vue；frontend/src/features/settings/settings.spec.ts；frontend/tests/settings.spec.ts |
| Database changes | 无DB变更。 |
| API changes | system health/settings DTO与允许的版本化运维配置。 |
| Frontend changes | 系统设置完整页 |
| Tests required | JOB-04既有八项及新增retention字段齐全；无记录文案；web正常但scheduler故障；old-data不改date；backup≠restore；用户路径/secret隐藏；保存失败不提示成功。 扩展 JOB-04 retention 字段与 config；UNKNOWN / skipped / partial / failure 有明确文案，非估造成功；maintenance 不映射 Investment Risk/Data Status，不修改真实 market dates。 |
| Manual validation | 核对JobRun、source状态、各模块日期；backup接入后由WU-039/040联验真实记录。 |
| Security checks | 无secret/raw路径与账户连接/通知选项；非秘密allowlist设置。 |
| Acceptance criteria | 系统设置仅冻结能力；未知状态有真实原因，不能伪造VALIDATED/PASS。 maintenance/config 与 investment/data 独立，禁止从维护状态推断投资风险。 |
| Rollback strategy | R0：回退页/非秘密配置指针，事件记录保留。 |
| Evidence to return to GPT | E0 + health字段/unknown/degraded/许可/无禁用入口截图。 |
| Whether user decision is required | UDR-002是后续backup决策，不在此页默默批准。 |
| Interfaces / consumes / produces | 消费SystemHealthDTO/AllowedSettingsDTO，与真实backup provider后续接入兼容。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-039"></a>
## WU-039 — Backup / Restore & Encrypted Independent Copy

**IPCR-019 前瞻阶段验收附录（候选，未发布）：**Phase 1 只交付本地受限完整包、BackupPackageManifest、BackupRecord/RestoreTestRecord、age 能力与新空目录真实恢复，以及原有 GC/lease、历史/证据、安全负例；通过受审集成后状态为 `PHASE1_IMPLEMENTED_REVIEWED_LOCAL_ONLY`，独立副本仍 `NOT_AVAILABLE`，不计 WU039 完成或项目进度。Phase 2 保留本表全部加密独立介质副本、长期保留策略与远端取回恢复；仅全部通过才可 `INTEGRATED_COMPLETE`。同机加密文件不符合本表的 independent copy。实际介质、正式密钥、真实备份/恢复仍需单独决定/授权。旧表为 V19 冻结完整交付合同，本附录不删其任何验收项。

| Field | Definition |
| --- | --- |
| WU ID | WU-039 |
| Name | Backup / Restore & Encrypted Independent Copy |
| Objective | 同时交付一致性备份与新目录真实恢复实现。 |
| Frozen Requirement IDs | RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001、OPS-007、OPS-DEPLOY-001、SYS-010、OPS-002、OPS-005；另受README全局约束 |
| Architecture sections | [BR-01](../architecture/11-backup-recovery.md#br-01)；[BR-02](../architecture/11-backup-recovery.md#br-02)；[BR-03](../architecture/11-backup-recovery.md#br-03)；[BR-04](../architecture/11-backup-recovery.md#br-04)；[SEC-05](../architecture/09-security.md#sec-05) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) |
| Dependencies / predecessor WUs | [WU-023](WORK_UNITS.md#wu-023)、[WU-027](WORK_UNITS.md#wu-027) |
| In scope | Online Backup副本、raw/config引用manifest/hash、backup lease/证据保留、age集成/独立介质、完整restore/corruption/key/schema失败、BackupRecord/RestoreTestRecord；backup与隔离restore jobs。 保存 permanent business/history、current retained market inputs、pinned/required evidence、包要求的 PRESENT bodies、reference/source/calendar versions、retention policy、pins/protection/body lifecycle metadata。backup lease 先阻止相关 PRUNING/body删除/引用转换，再 Online Backup DB snapshot，从副本解析 PRESENT/required body 集合并保护到复制/hash验证完成；未协调 PRUNING 不发布 READY 包。包完成后不受 live GC 影响，不要求恢复备份前合法 GC 的全量原证据。 |
| Explicit out of scope | live主DB直接copy、只backup不restore、运行库覆盖切换、私钥同介质、账户上传restore。 |
| Files/directories expected | backend/pam/backup/{package,restore,encryption,models}.py；backend/pam/backup/migrations/；backend/pam/jobs/backup.py；backend/tests/integration/test_backup_restore.py；未来 ops/server/restore-isolated.*；原 ops/local/restore.ps1 仅保留开发工具历史，不是发布前置。 |
| Database changes | BackupRecord/RestoreTestRecord；只恢复到新隔离目录，当前运行库不覆盖。 |
| API changes | 无浏览器restore接口；system health读取真实backup/restore记录，保留既有DTO。 |
| Frontend changes | 仅核对现有系统设置字段接入，不新增业务页 |
| Tests required | backup期间live变化不进入包；required/pinned/PRESENT证据意外缺失、磁盘满/权限/损坏/无密钥/版本不支持拒绝；hash/FK/row counts/strategy/snapshot/amendment一致；紧凑历史可读可校验，完整原输入仍保留/显式pin时同算法精确重现；清session；恢复实例禁止collector/scheduler外网。 M/S/T：真实 post-GC encrypted package/new-directory restore；backup/GC 竞态与 PRUNING/共享 body lease 协调；合法 pre-backup GC/PRUNED 预期缺席允许，required/pinned/PRESENT 意外缺失必须 FAIL，不能重标 PRUNED；latest stale fallback/window/compact history 与 policy/pins/lifecycle/FK 恢复；exact replay 仅完整显式证据保留时验证。 |
| Manual validation | 按用户批准介质/密钥方案真实解密到新目录、重启查询/UI核对，量测RPO/RTO；不只检测file exists。 |
| Security checks | 密钥独立保管、Linux 非 root 最小权限与受限 umask/ACL、日志不泄私钥/secret、数据在 webroot 外；独立恢复根/密钥/进程/网络，不挂生产数据；restore 不自动升级 schema。 |
| Acceptance criteria | backup 与 restore 独立状态/记录；包内 permanent business/history、retained/current/window/fallback、required/pinned/PRESENT evidence、config/policy/pins/lifecycle 完整可恢复；合法 pre-backup GC/PRUNED 缺席允许，unexpected required/PRESENT 缺失拒绝。默认不要求全部历史公开输入精确 replay；完整显式 retained evidence 才验证 replay。Gate5 留待 WU-042 同 RC 真实复核。 |
| Rollback strategy | R1：不碰运行库；包失败保持FAILED，旧可恢复包保留；真实切换恢复另需明确授权。 |
| Evidence to return to GPT | E0 + package/文件hash、row counts、原件/amendment/risk重现、加密recipient指纹、耗时和失败矩阵。 M/S/T 与 GC/lease 并发、expected-vs-unexpected absence、fallback/window/紧凑 artifact 恢复证据；replay 可用范围。 |
| Whether user decision is required | UDR-002在WU即将执行前决定介质、密钥保管、保留策略与RPO/RTO；不现在问。 |
| Interfaces / consumes / produces | 产出BackupPackageManifest、BackupRecord/RestoreTestRecord并接入SystemHealthDTO。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

V19 Linux compatibility addendum for WU039: 原备份、加密独立副本、GC/lease、expected-vs-unexpected absence、可恢复历史与真实新目录恢复能力全部保留。未来实施必须额外证明 Linux 文件权限、属主、umask、systemd 写入协调与隔离 restore 目标；WU039 隔离自动测试不等于 WU042 Gate5，真实 backup/restore 各需单独操作授权。

<a id="wu-040"></a>
## WU-040 — Isolated Linux Test Native Runtime

**IPCR-019 前瞻受限准入（候选）：**WU039 Phase 1 代码已受审集成且有 WU040 有界实施授权时，可为两个月非生产观察准备 Linux 测试 runtime；真实主机动作还需独立测试部署与每类操作授权。此状态记 `LIMITED_PHASE1_TEST_PREPARATION`，不等于本 WU 正式集成完成，不向 WU041 自动传递完成条件。WU039 完整完成仍是本表直接依赖的正式要求，DAG 边不变。

| Field | Definition |
| --- | --- |
| WU ID | WU-040 |
| Name | Isolated Linux Test Native Runtime |
| Objective | 组装脱离 Codex Desktop 的完整隔离 Linux 测试运行入口，供同 RC Gate2–7 和用户验收；Windows 仅为开发工具环境。 |
| Frozen Requirement IDs | SYS-007、UI-001、UI-007、OPS-001、OPS-007、OPS-DEPLOY-001、OPS-009、OPS-DEPLOY-002；另受README全局约束 |
| Architecture sections | [DEPLOY-01](../architecture/12-deployment-design.md#deploy-01)；[DEPLOY-02](../architecture/12-deployment-design.md#deploy-02)；[SEC-03](../architecture/09-security.md#sec-03)；[ADR-006](../architecture/adr/ADR-006-native-runtime.md#choice) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) |
| Dependencies / predecessor WUs | [WU-024](WORK_UNITS.md#wu-024)、[WU-025](WORK_UNITS.md#wu-025)、[WU-026](WORK_UNITS.md#wu-026)、[WU-027](WORK_UNITS.md#wu-027)、[WU-029](WORK_UNITS.md#wu-029)、[WU-030](WORK_UNITS.md#wu-030)、[WU-031](WORK_UNITS.md#wu-031)、[WU-032](WORK_UNITS.md#wu-032)、[WU-033](WORK_UNITS.md#wu-033)、[WU-034](WORK_UNITS.md#wu-034)、[WU-035](WORK_UNITS.md#wu-035)、[WU-036](WORK_UNITS.md#wu-036)、[WU-037](WORK_UNITS.md#wu-037)、[WU-038](WORK_UNITS.md#wu-038)、[WU-039](WORK_UNITS.md#wu-039) |
| In scope | 锁定 Python/Django/DRF/Waitress 与前端静态生产 build；Caddy2 受控 HTTPS 同源入口、loopback 后端；独立 Linux SQLite DELETE/FK/锁；systemd web 与独立 scheduler unit（默认禁用）；start/stop/status、最小权限身份、独立 DB/evidence-body/config/secret/backup/log 持久目录、日志轮转、健康检查及 release/config/topology manifest。保留 retention policy/config、pins/protection/lifecycle、raw body、checkpoint/prune intent 和 PRUNING 恢复；升级不擦数据，关闭/重启不丢状态。 |
| Explicit out of scope | 未授权主机访问、资源购买、未经测试部署授权的真实服务创建、生产部署、自动 migration/VACUUM、自动来源请求、scheduler 激活、未经 retention eligibility 和独立操作授权的破坏性清理；Docker/WSL/Redis 不成为强制前置，Windows 本地生产式验收取消。 |
| Files/directories expected | 未来 ops/server/{start,stop,status}、Caddyfile、systemd web/scheduler 模板与受限 config 示例；backend/pam/config/production.py；docs/implementation/runtime-procedure.md；backend/tests/integration/test_linux_runtime.py。本轮不创建 runtime 文件。 |
| Database changes | 不新增业务 schema；测试 DB 与生产 DB/密钥严格分离，启动验证 schema 版本，不自动迁移；真实 Linux 磁盘数据根独立于 release。 |
| API changes | 同源静态/API、loopback后端，scheduler无监听端口。 |
| Frontend changes | 现有生产静态产物，不开发新业务页面 |
| Tests required | 生产 build/HTTPS/HTTP/session/CSRF/CSP/Secure cookie；systemd 启停失败清理、最小权限/目录隔离、SQLite FK/锁、单 scheduler 实例且默认禁用、健康/日志；retention/pin/lifecycle/body/checkpoint 跨 shutdown/restart/upgrade 保留；PRUNING 安全恢复；启动/升级无自动 migration/VACUUM/来源请求/破坏性清理。 |
| Manual validation | 仅在明确测试部署授权后，受控入口实测 Codex 关闭后的重新登录、组件 status/date/健康和源验证状态；Gate2 的 scheduler 实际安全运行另需操作授权。 |
| Security checks | UDR-001 的 HTTPS 信任方案先满足；公网默认关闭，受控入口、ALLOWED_HOSTS/proxy/CSRF、最小权限、独立 DB/密钥/非生产数据/费用上限，DB/raw/backup 不在 webroot。测试部署授权不能推导来源、scheduler、备份恢复或故障演练权限。 |
| Acceptance criteria | 未来完整隔离 Linux RC 可运行并记录组件/version/config/topology；本 WU 构建或启动成功不等于 Gate1 或 Gate2 PASS。 |
| Rollback strategy | R0/R1：停进程回退release/config，保留数据；schema不一致STOP，禁止自动降级库。 |
| Evidence to return to GPT | E0 + build/dist/hash、systemd 启停/重启、Codex 关闭独立运行、TLS/入口/隔离/权限/目录/日志/健康、授权和费用边界记录。 |
| Whether user decision is required | UDR-001 HTTPS 方案及独立测试部署授权须在任何真实主机/资源/服务动作前明确；具体 scheduler/source 等操作另行授权。 |
| Interfaces / consumes / produces | 产生 ReleaseCandidateManifest 与 LinuxTestRuntimeStatus，供 Gate1 自动化和后续 Linux Gate2–7。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

V11维护职责：未来组装真实runtime时生成/reconcile Machine Maintenance Architecture人读/机器两件，实际module/publicinterface/source/adapter/job/config/storage/backup/health/path与拓扑分implemented/planned；登记exact integrated main/trees，不把当前TBD变成部署事实。为OPS-DEPLOY002提供输入，不宣称未来部署gate已通过。

<a id="wu-041"></a>
## WU-041 — Full Release Automated Test Suite

| Field | Definition |
| --- | --- |
| WU ID | WU-041 |
| Name | Full Release Automated Test Suite |
| Objective | 只整合完整RC的自动测试与冻结需求回归，不把测试留到最后才写。 |
| Frozen Requirement IDs | SYS-001、SYS-002、SYS-003、SYS-004、SYS-005、SYS-006、SYS-007、SYS-008、SYS-009、SYS-010、UI-001、UI-002、UI-003、UI-004、UI-005、UI-006、UI-007、PORT-001、PORT-002、PORT-003、PORT-004、PORT-005、PORT-006、EQ-001、EQ-002、EQ-003、EQ-004、EQ-005、EQ-006、EQ-007、EQ-008、EQ-009、BOND-001、BOND-002、BOND-003、BOND-004、BOND-005、BOND-006、BOND-007、BOND-008、GOLD-001、GOLD-002、GOLD-003、GOLD-004、CASH-001、CASH-002、CASH-003、CASH-004、RISK-001、RISK-002、RISK-003、RISK-004、RISK-005、RISK-006、RISK-007、RISK-008、GOAL-001、GOAL-002、GOAL-003、GOAL-004、HIST-001、HIST-002、HIST-003、HIST-004、HIST-005、OPS-001、OPS-002、OPS-003、OPS-004、OPS-005、OPS-006、OPS-007、OPS-008、OPS-DEPLOY-001、SYS-011、OPS-009、OPS-010、EQ-010、OPS-DEPLOY-002；另受README全局约束 |
| Architecture sections | [TEST-01](../architecture/10-testing-strategy.md#test-01)；[TEST-02](../architecture/10-testing-strategy.md#test-02)；[TEST-03](../architecture/10-testing-strategy.md#test-03)；[TEST-04](../architecture/10-testing-strategy.md#test-04)；[TEST-05](../architecture/10-testing-strategy.md#test-05) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[TEST-06](../architecture/10-testing-strategy.md#test-06) |
| Dependencies / predecessor WUs | [WU-040](WORK_UNITS.md#wu-040) |
| In scope | 汇总每WU已有unit/calculation/database/API/collector contract/integration/frontend/E2E；统一RC/lock/schema/rule/adapter/config版本；缺项拒绝Gate1。 Gate1 完整整合 TEST-06 A–T 和补充并发/恢复回归，逐 owner 已在所属 WU 编写测试，不能全部推迟到本 WU。 |
| Explicit out of scope | 替代真实sources/backup/Gate2–9、替用户签验收、一次补写全部模块测试。 |
| Files/directories expected | backend/tests/release/test_frozen_requirements.py；frontend/tests/release.spec.ts；未来 ops/server/test-release.* 或平台中立入口；docs/implementation/evidence/WU-041/ |
| Database changes | 隔离测试磁盘库，不修改实际运行账户数据。 |
| API changes | 使用完整实际HTTP contracts，无新业务endpoint。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 现行79条需求的正反例都有所属测试；RC-02跨domain/API/component/E2E七矩阵；禁用能力negative checks；empty/partial/conflict/null、幂等、历史/backup、lock/恢复、可访问性。 A–T：protected deletion、current/in-flight O、superseded non-pin/no dangling FK P、compact history Q、complete replay pin R、GC/backup concurrency M、body prune crash J、restore expected S/unexpected T、maintenance/status independence K、policy-vs-window N；unknown owner/cutoff/new generation/path/shared-body/FX floor/current universe。Linux 启动不能替代自动套件 PASS。 |
| Manual validation | 核对测试与release/依赖lock完全一致，审阅skip/xfail与未覆盖ID，不接受只打印总数。 |
| Security checks | 测试证据无账户值/secret；依赖安全与权限回归；private数据不得入Git。 |
| Acceptance criteria | 完整RC统一自动报告可形成Gate1 AUTOMATED_TESTS_PASS证据；普通WU小范围PASS从不等于Gate1。 A–T 核心 retention 全部有有效 RC 绑定与预期断言，不得 skip/删除断言求绿；自动通过不代替 Gate2–9。 |
| Rollback strategy | R0：失败回到所属WU修复，在新RC全量重跑；不删断言/skip核心需求求绿。 |
| Evidence to return to GPT | E0 + 全金字塔报告、79条测试映射、commands/exit codes/skips、release bindings与scope/frozen blobs。 |
| Whether user decision is required | 无需新增用户决策 |
| Interfaces / consumes / produces | 产生Gate1Evidence候选及ReviewPackage，不授予部署。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

V11增量：最终完整RC覆盖79需求（旧73+6新增）的正反例/owner测试；核验机器YAML schema、路径/AST symbols、source-adapter registry、scheduler/config、部署拓扑及md一致性。历史73测试清单不代表新要求可漏；exact-main mismatch/materially stale/关键TBD应拒maintenance gate。运行完整backend义务用于未来runtime RC，本次docs无fresh full。

<a id="wu-042"></a>
## WU-042 — Isolated Linux Real Environment Acceptance

**IPCR-019 前瞻 Gate5 解释（候选）：**Phase 1 的本地新目录恢复仅记 `LOCAL_RESTORE_CHECK`。缺独立加密副本及从独立介质取回验证时，Gate5=`BLOCKED_INDEPENDENT_COPY`；同 RC Gate2–7 顺序不变，Gate5 未 PASS 时 Gate6/7 不可正式 PASS，试运行诊断不得代替 Gate 证据。

| Field | Definition |
| --- | --- |
| WU ID | WU-042 |
| Name | Isolated Linux Real Environment Acceptance |
| Objective | 针对同一 RC 在隔离 Linux 测试环境依序取得 Gate2–7 真实证据。 |
| Frozen Requirement IDs | SYS-001、SYS-004、SYS-007、SYS-008、UI-004、UI-005、UI-006、EQ-003、EQ-006、EQ-007、EQ-009、BOND-002、BOND-003、BOND-004、BOND-005、BOND-008、GOLD-003、GOLD-004、CASH-001、RISK-001、RISK-002、RISK-003、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001、OPS-002、OPS-003、OPS-004、OPS-005、OPS-006、OPS-007、OPS-DEPLOY-001、OPS-008、OPS-DEPLOY-002；另受README全局约束 |
| Architecture sections | [TEST-03](../architecture/10-testing-strategy.md#test-03)；[TEST-04](../architecture/10-testing-strategy.md#test-04)；[DEPLOY-04](../architecture/12-deployment-design.md#deploy-04)；[MD-05](../architecture/05-market-data-architecture.md#md-05)；[BR-04](../architecture/11-backup-recovery.md#br-04) ；[ACR-001](../architecture/changes/ACR-001-market-data-rolling-retention.md) ；[TEST-06](../architecture/10-testing-strategy.md#test-06) |
| Dependencies / predecessor WUs | [WU-041](WORK_UNITS.md#wu-041) |
| In scope | 完整独立启动、真实匿名T1多个披露周期、真磁盘保存/重启、真实新目录backup restore、九页UI流程、真实故障/降级矩阵。 Gate2 retention-capable single scheduler 实际安全运行；Gate3 SOURCE_VALIDATION evidence 在有效窗口受保护；Gate4 真 SQLite/FK/protection/current-inflight/superseded run lifecycle，GC 后无 dangling references；Gate5 post-GC encrypted backup/restore，legal PRUNED allowed、required/PRESENT missing rejected；Gate6 系统设置准确显示 retention health/config；Gate7 lock/contention、interrupted PRUNING、unknown owner fail closed、aggressive policy vs active window、cleanup IO/disk failure。 |
| Explicit out of scope | 新业务实现、fixture 代 live、跳 Gate、未经授权访问测试或生产服务器；测试失败修复须回所属 WU 并新 RC。 |
| Files/directories expected | docs/implementation/evidence/WU-042/；未来受限 Linux 测试 evidence/data/restore 目录（不将私有账户/raw secret 提交 Git） |
| Database changes | 独立 Linux 测试 DB 验证并隔离故障演练，不通过重建库掩盖持久化失败；禁止生产 DB/密钥挂载。 |
| API changes | 完整真实HTTP运行，不创建endpoint。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 运行已review相关自动回归；Gate2–7均另有实际证据；network/429/parse/partial/conflict/stale/DB lock/disk/job/restart/snapshot/restore损坏，不造date/覆盖历史。 普通 cleanup 失败只维护警告，不直接改 Investment Risk/Data Status/valuation；真实 integrity 损害单独报告并停止受影响 publication/cleanup。Gate2–7 仍按顺序且同 RC，不改 Gate8/9 用户权威。 |
| Manual validation | 严格按 Linux 验收计划：Gate2→3→4→5→6→7，人工官网/持久化/UI/restore 核对且绑定同 RC。Gate2 scheduler、Gate3 real source、Gate4 GC/retention cleanup（先核准范围及恢复点）、Gate5 backup/restore、Gate7 破坏性故障各需独立操作授权；测试部署许可不推导这些权限。 |
| Security checks | 测试与生产 DB/密钥/数据/网络及故障恢复试验隔离；非生产数据、受控 HTTPS、默认关闭公网、最小权限、来源匿名许可/预算、文件权限/CSRF/日志检查。 |
| Acceptance criteria | 每Gate逐项PASS证据有效，任一失败STOP受影响序列；T1覆盖不全不能靠可降级页面绕过Gate3。 |
| Rollback strategy | R4：停止测试服务与入口，在获批隔离目录恢复测试状态，保留失败证据；生产不受影响，修复后更新 RC 并重验受影响 Gate。 |
| Evidence to return to GPT | E0 + Gate2–7实际记录、source/date/hash/coverage、多周期观察、restart/restore/UI/失败证据。 |
| Whether user decision is required | UDR-001/002/004 必须已满足；测试环境部署与每类高影响真实操作另行精确授权；用户只在获准非生产测试场景人工输入资料，本轮不索取。 |
| Interfaces / consumes / produces | 产出 LinuxTestAcceptanceEvidence，状态与每 Gate 真实性不由脚本代签。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-043"></a>
## WU-043 — User Acceptance

**IPCR-019 前瞻风险披露（候选）：**非生产受限观察可向 Owner 明示 `LOCAL_ONLY / NO_INDEPENDENT_FAILURE_DOMAIN`；知悉风险不是 Gate8 用户验收。只有 Gate1–7 全部有效且同 RC 后，Owner 本人实际使用并明确签署，方可 Gate8 PASS。

| Field | Definition |
| --- | --- |
| WU ID | WU-043 |
| Name | User Acceptance |
| Objective | 准备材料并等待用户本人实际使用后明确验收。 |
| Frozen Requirement IDs | SYS-001、OPS-007、OPS-DEPLOY-001、OPS-DEPLOY-002；另受README全局约束 |
| Architecture sections | [TEST-03](../architecture/10-testing-strategy.md#test-03)；[DEPLOY-04](../architecture/12-deployment-design.md#deploy-04) |
| Dependencies / predecessor WUs | [WU-042](WORK_UNITS.md#wu-042) |
| In scope | 同一 RC、受控 Linux HTTPS 测试入口与使用说明、九页/确认/策略/历史/故障验收 checklist 与已完成 Gate1–7 evidence。 |
| Explicit out of scope | Codex/GPT/自动测试代签USER_ACCEPTANCE_PASS、由未回复推定通过、部署。 |
| Files/directories expected | docs/implementation/evidence/WU-043/；docs/implementation/user-acceptance-checklist.md |
| Database changes | 无schema变更；用户实际保存行为沿已reviewAPI进行。 |
| API changes | 无新API。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 核验同一RC的Gate1–7证据有效；用户checklist不能用E2E替代。 |
| Manual validation | 用户本人实际操作隔离 Linux 测试环境的完整系统，并针对同一 RC 明确给出 PASS 或问题。 |
| Security checks | 只提供受控 HTTPS 私有入口与非生产数据；不把账户资料上传公共证据。 |
| Acceptance criteria | 仅用户明确结论才有Gate8 USER_ACCEPTANCE_PASS；有问题回所属WU，新RC失效受影响旧证据。 |
| Rollback strategy | R4：保留用户结论/问题记录；修复/回退不删除失败记录。 |
| Evidence to return to GPT | E0 + 用户实际使用与明确原话/日期/RC引用，记录内容最小化，不抄私人聊天。 |
| Whether user decision is required | Gate8必须由用户本人作出；当前不请求。 |
| Interfaces / consumes / produces | 产出UserAcceptanceDecision，不能推导Gate9。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED |

<a id="wu-044"></a>
## WU-044 — Server Deployment — Conditional / NOT AUTHORIZED

**IPCR-019 前瞻生产阻断（候选）：**Phase 1 本地包及两个月观察不解除本 WU；独立故障域副本、完整 WU039、Gate5、Gate1–8、MMA-PREDEPLOY 和独立 Gate9 仍为正式生产必要条件。缺任一项为 BLOCKED，不得把受限测试部署转成生产发布。

| Field | Definition |
| --- | --- |
| WU ID | WU-044 |
| Name | Server Deployment — Conditional / NOT AUTHORIZED |
| Objective | 仅为未来服务器发布保留门槛完整的执行位置。 |
| Frozen Requirement IDs | SYS-001、SYS-002、SYS-003、SYS-004、OPS-007、OPS-DEPLOY-001、SYS-011、OPS-DEPLOY-002；另受README全局约束 |
| Architecture sections | [DEPLOY-03](../architecture/12-deployment-design.md#deploy-03)；[DEPLOY-04](../architecture/12-deployment-design.md#deploy-04)；[SEC-03](../architecture/09-security.md#sec-03)；[BR-04](../architecture/11-backup-recovery.md#br-04) |
| Dependencies / predecessor WUs | [WU-043](WORK_UNITS.md#wu-043) |
| In scope | 仅 Gate1–8 对同 RC 有效、独立明确的正式生产 Gate9 与下述 MMA-PREDEPLOY 全部通过后，才可签发本 WU 执行授权；随后在批准 scope 内准备正式 Linux 服务/TLS/持久目录/备份/发布回退。隔离 Linux 测试部署不是本 WU 的正式上线。 |
| Explicit out of scope | 当前任何server access、服务文件创建、资源购买、DNS变更、部署或自动CI/CD。 |
| Files/directories expected | 未来授权后ops/server/与release/deployment证据目录；本轮只在planning文档记录，不创建这些目录或文件。 |
| Database changes | 未来仅明确维护授权的schema操作，先backup/restore计划；服务启动不得自动migration。 |
| API changes | 未来只发布已review相同API，后端/DB/scheduler不直接公网开放。 |
| Frontend changes | 无前端代码变更 |
| Tests required | 执行前核验Gate1..9绑定及MMA-PREDEPLOY：exact integrated main/实际拓扑reconcile、code/path/publicinterface/source-adapter registry/scheduler/config/storage/backup/health核对，fresh独立architecture/security/maintainability review零实质及freeze/publication。runtime变更后对应回归及fresh full，授权后才Linux真实安全/恢复验证。 |
| Manual validation | 未来授权范围内维护窗口、pre-release backup、stage、批准迁移、切换、健康/安全/来源日期/关键UI、maintenance记录。 |
| Security checks | 专用非root服务身份、secret与local分离、受授权入口/费用/network；无金融账户/交易/通知。 |
| Acceptance criteria | 本计划中的状态固定 PLANNED / NOT AUTHORIZED；正式生产 Gate9 必须明确 release/生产 host/entry/cost/scope，不能由测试部署许可、测试发布记录、main push、架构 review 或用户 Gate8 推导。 |
| Rollback strategy | R4/R1：未来经批准代码/config回退；schema变动按明确forward/restore方案，禁止破坏性降级。 |
| Evidence to return to GPT | E0 + 当前仅授权前置清单；未来回传Gate9原始授权绑定与真实部署/维护/回退记录。 |
| Whether user decision is required | UDR-003与独立Gate9都必须在未来执行前明确；本轮不询问、不创建授权对象。 |
| Interfaces / consumes / produces | 消费 Gate1–8 evidence + 独立 ExplicitProductionDeploymentAuthorization + 有效 MMA-PREDEPLOY exact-main 核对/review/freeze证据；缺任一项不创建正式执行授权。 |
| Current execution status | PLANNED / NOT AUTHORIZED / NOT STARTED / MMA_PREDEPLOY_NOT_PASSED |

<a id="mma-predeploy"></a>
### MMA-PREDEPLOY — 既有WU044新增强制前置合同

OPS-DEPLOY002 primary owner为WU044，WU040提供实际图/拓扑材料，WU041提供确定性检查。部署前必须用最终integrated main重做Machine Maintenance Architecture reconciliation、fresh独立architecture/security/maintainability零实质review、FROZEN/PUBLISHED；当前图允许明确TBD，但关键部署TBD/materially stale必须fail。只有后续metadata-only publication/纯合并且runtime/config/topology/map正文无差异时，才用ancestor/tree/blob等价seal补final-main绑定，不能用旧map覆盖真实代码变化。不能以本轮freeze称已满足未来门槛。保留原043依赖和Gate1→9次序，无新WU/直接依赖边；新门槛不授server授权。
