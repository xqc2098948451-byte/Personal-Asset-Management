# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

44节点/100直接边及原Mermaid保持。仅WU042内部把最低准入与月内完整验收分开；不删除WU039独立副本、WU043用户验收、WU044生产授权的节点或正式依赖。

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

# Dependency DAG

2026-10-26 **IPCR-019 阶段准入候选（未发布）**：44 节点/100 直接边不变，WU039→WU040→WU041→WU042→WU043→WU044 正式完成依赖仍按完整交付判定。仅在 WU039 Phase 1 代码受审集成及独立授权后，WU040 可在 `LIMITED_PHASE1_TEST_PREPARATION` 下开展非生产观察所需准备；不得将其视为 WU039/WU040 完成或向 WU041 正式放行。Gate5 继续要求 Phase 2 独立副本与真实取回，见 [IPCR-019](changes/IPCR-019-phased-local-backup-admission.md)。下方原 DAG 和旧时点说明保留。

V11 governing candidate：[IPCR-010](changes/IPCR-010-current-use-refresh-maintenance.md)对齐ProductV4/BCR003、ArchitectureV14/ACR013，FrontendV3不改。79需求/primary（旧73+6新ID）、44WU/100直接边；维护部署前门槛纳入既有WU044，不加节点/边、不跳Gate1..9。当前SOURCE02/05 NOT_PASS，transport/BodyStoreNOT_ADMITTED、014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；013/015/018/019/030既有集成保留。三个STOP根永久封存，本波不设计新根、不实现runtime/前端、不探源、不启scheduler/cleanup、不部署、不重跑backend full。新合同只在fresh exact独立review零实质+metadata publication+普通main集成后生效；旧版本/阶段/73映射/未开始文字保留历史时点，不替代当前manifest与DEVELOPMENT_STATUS。发布后返回A–M并STOP，下一波需用户继续开发。

Plan: `IMPLEMENTATION_PLAN_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` / `ARCHITECTURE_BASELINE_V6`

本文件属于 IMPLEMENTATION_PLAN_V2 / FROZEN / READY FOR PUBLICATION；Publication: PENDING / NOT PUBLISHED。WU-001..009 为 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED；Current authorized Work Unit: NONE。仅修改规划文档，不实现 retention/GC，不执行 WU-010，不发布 plan manifest，不修改 DEVELOPMENT_STATUS，不合并 main。完整 release/source/deployment Gates 仍 NOT RUN，服务器 NOT AUTHORIZED；已集成 WU 的既有测试/兼容证据按其历史记录保留。

## 依赖语义

表中Dependencies是直接技术前置；传递前置仍有效。前置必须已测试、GPT review并进入稳定main，而不仅有文件或branch。编号是稳定ID，不表示只能数值顺序串行。source checkpoints、用户决策、Gate evidence和独立WU授权是另外的准入条件，不能由DAG边代替。

不存在循环；44节点全部可从WU-001到达。所有前置在同一reviewed接口版本下消费，跨branch需要共享核心文件/migration命名时先串行集成，不在同一working tree堆积多个WU。

| WU | Name | Direct dependencies |
| --- | --- | --- |
| [WU-001](WORK_UNITS.md#wu-001) | Project Skeleton、Dependency Lock 与早期兼容性 | — |
| [WU-002](WORK_UNITS.md#wu-002) | Authentication & Security Shell | [WU-001](WORK_UNITS.md#wu-001) |
| [WU-003](WORK_UNITS.md#wu-003) | Persistence、Revision & Audit Primitives | [WU-002](WORK_UNITS.md#wu-002) |
| [WU-004](WORK_UNITS.md#wu-004) | Strategy Versioning & Configuration | [WU-003](WORK_UNITS.md#wu-003) |
| [WU-005](WORK_UNITS.md#wu-005) | Fund Manual Facts & Shared Confirmation | [WU-004](WORK_UNITS.md#wu-004) |
| [WU-006](WORK_UNITS.md#wu-006) | Bond Manual Facts | [WU-005](WORK_UNITS.md#wu-005) |
| [WU-007](WORK_UNITS.md#wu-007) | Cash Manual Facts | [WU-005](WORK_UNITS.md#wu-005) |
| [WU-008](WORK_UNITS.md#wu-008) | Pure Valuation、Allocation & Goal Calculation | [WU-004](WORK_UNITS.md#wu-004) |
| [WU-009](WORK_UNITS.md#wu-009) | Pure Risk Rules & Ordered Aggregation | [WU-008](WORK_UNITS.md#wu-008) |
| [WU-010](WORK_UNITS.md#wu-010) | Single Bond QuantLib Adapter | [WU-008](WORK_UNITS.md#wu-008) |
| [WU-011](WORK_UNITS.md#wu-011) | Bond Portfolio Metrics & Controls | [WU-010](WORK_UNITS.md#wu-010)、[WU-009](WORK_UNITS.md#wu-009) |
| [WU-012](WORK_UNITS.md#wu-012) | Public Market Data Foundation | [WU-003](WORK_UNITS.md#wu-003)、[WU-004](WORK_UNITS.md#wu-004) |
| [WU-013](WORK_UNITS.md#wu-013) | Current Fund NAV、Metadata & QDII Disclosure | [WU-012](WORK_UNITS.md#wu-012) |
| [WU-014](WORK_UNITS.md#wu-014) | S&P 500 / Nasdaq 100 Manager Direct-Sales OTC Universe | [WU-012](WORK_UNITS.md#wu-012) |
| [WU-015](WORK_UNITS.md#wu-015) | Index / Gold Reference & Conditional FX | [WU-012](WORK_UNITS.md#wu-012) |
| [WU-016](WORK_UNITS.md#wu-016) | QDII Purchase Constraints | [WU-013](WORK_UNITS.md#wu-013)、[WU-014](WORK_UNITS.md#wu-014) |
| [WU-017](WORK_UNITS.md#wu-017) | ABC Bond Market Treasure Quotes | [WU-012](WORK_UNITS.md#wu-012) |
| [WU-018](WORK_UNITS.md#wu-018) | Bond Contract Information & Conventions | [WU-012](WORK_UNITS.md#wu-012) |
| [WU-019](WORK_UNITS.md#wu-019) | Scheduler Lease、JobRun & Health Foundation | [WU-003](WORK_UNITS.md#wu-003) |
| [WU-020](WORK_UNITS.md#wu-020) | Public Refresh & Retention Jobs | [WU-013](WORK_UNITS.md#wu-013)、[WU-014](WORK_UNITS.md#wu-014)、[WU-015](WORK_UNITS.md#wu-015)、[WU-016](WORK_UNITS.md#wu-016)、[WU-017](WORK_UNITS.md#wu-017)、[WU-018](WORK_UNITS.md#wu-018)、[WU-019](WORK_UNITS.md#wu-019) |
| [WU-021](WORK_UNITS.md#wu-021) | Valuation / Risk Publication、Rebalance & Lifecycle | [WU-005](WORK_UNITS.md#wu-005)、[WU-006](WORK_UNITS.md#wu-006)、[WU-007](WORK_UNITS.md#wu-007)、[WU-008](WORK_UNITS.md#wu-008)、[WU-009](WORK_UNITS.md#wu-009)、[WU-011](WORK_UNITS.md#wu-011)、[WU-020](WORK_UNITS.md#wu-020) |
| [WU-022](WORK_UNITS.md#wu-022) | Monthly Snapshot & Cutoff | [WU-021](WORK_UNITS.md#wu-021)、[WU-019](WORK_UNITS.md#wu-019) |
| [WU-023](WORK_UNITS.md#wu-023) | Historical Reports & Amendments | [WU-022](WORK_UNITS.md#wu-022) |
| [WU-024](WORK_UNITS.md#wu-024) | Current Asset Read APIs | [WU-021](WORK_UNITS.md#wu-021)、[WU-014](WORK_UNITS.md#wu-014)、[WU-017](WORK_UNITS.md#wu-017)、[WU-018](WORK_UNITS.md#wu-018) |
| [WU-025](WORK_UNITS.md#wu-025) | Risk & Goal Read APIs | [WU-021](WORK_UNITS.md#wu-021)、[WU-024](WORK_UNITS.md#wu-024) |
| [WU-026](WORK_UNITS.md#wu-026) | History Read / Amendment APIs | [WU-023](WORK_UNITS.md#wu-023)、[WU-024](WORK_UNITS.md#wu-024) |
| [WU-027](WORK_UNITS.md#wu-027) | System Health / Settings APIs | [WU-019](WORK_UNITS.md#wu-019)、[WU-020](WORK_UNITS.md#wu-020)、[WU-022](WORK_UNITS.md#wu-022)、[WU-024](WORK_UNITS.md#wu-024) |
| [WU-028](WORK_UNITS.md#wu-028) | Frontend Shell、Login & Common Components | [WU-002](WORK_UNITS.md#wu-002) |
| [WU-029](WORK_UNITS.md#wu-029) | Frontend Strategy Settings | [WU-028](WORK_UNITS.md#wu-028)、[WU-004](WORK_UNITS.md#wu-004) |
| [WU-030](WORK_UNITS.md#wu-030) | Frontend Shared Manual Confirmation Forms | [WU-028](WORK_UNITS.md#wu-028)、[WU-005](WORK_UNITS.md#wu-005)、[WU-006](WORK_UNITS.md#wu-006)、[WU-007](WORK_UNITS.md#wu-007) |
| [WU-031](WORK_UNITS.md#wu-031) | Frontend Overview | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-025](WORK_UNITS.md#wu-025)、[WU-022](WORK_UNITS.md#wu-022) |
| [WU-032](WORK_UNITS.md#wu-032) | Frontend Equity | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| [WU-033](WORK_UNITS.md#wu-033) | Frontend Bonds | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| [WU-034](WORK_UNITS.md#wu-034) | Frontend Gold | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| [WU-035](WORK_UNITS.md#wu-035) | Frontend Cash | [WU-028](WORK_UNITS.md#wu-028)、[WU-024](WORK_UNITS.md#wu-024)、[WU-030](WORK_UNITS.md#wu-030) |
| [WU-036](WORK_UNITS.md#wu-036) | Frontend Risk | [WU-028](WORK_UNITS.md#wu-028)、[WU-025](WORK_UNITS.md#wu-025) |
| [WU-037](WORK_UNITS.md#wu-037) | Frontend History | [WU-028](WORK_UNITS.md#wu-028)、[WU-026](WORK_UNITS.md#wu-026) |
| [WU-038](WORK_UNITS.md#wu-038) | Frontend System Settings & Health | [WU-028](WORK_UNITS.md#wu-028)、[WU-027](WORK_UNITS.md#wu-027) |
| [WU-039](WORK_UNITS.md#wu-039) | Backup / Restore & Encrypted Independent Copy | [WU-023](WORK_UNITS.md#wu-023)、[WU-027](WORK_UNITS.md#wu-027) |
| [WU-040](WORK_UNITS.md#wu-040) | Isolated Linux Test Native Runtime | [WU-024](WORK_UNITS.md#wu-024)、[WU-025](WORK_UNITS.md#wu-025)、[WU-026](WORK_UNITS.md#wu-026)、[WU-027](WORK_UNITS.md#wu-027)、[WU-029](WORK_UNITS.md#wu-029)、[WU-030](WORK_UNITS.md#wu-030)、[WU-031](WORK_UNITS.md#wu-031)、[WU-032](WORK_UNITS.md#wu-032)、[WU-033](WORK_UNITS.md#wu-033)、[WU-034](WORK_UNITS.md#wu-034)、[WU-035](WORK_UNITS.md#wu-035)、[WU-036](WORK_UNITS.md#wu-036)、[WU-037](WORK_UNITS.md#wu-037)、[WU-038](WORK_UNITS.md#wu-038)、[WU-039](WORK_UNITS.md#wu-039) |
| [WU-041](WORK_UNITS.md#wu-041) | Full Release Automated Test Suite | [WU-040](WORK_UNITS.md#wu-040) |
| [WU-042](WORK_UNITS.md#wu-042) | Isolated Linux Real Environment Acceptance | [WU-041](WORK_UNITS.md#wu-041) |
| [WU-043](WORK_UNITS.md#wu-043) | User Acceptance | [WU-042](WORK_UNITS.md#wu-042) |
| [WU-044](WORK_UNITS.md#wu-044) | Server Deployment — Conditional / NOT AUTHORIZED | [WU-043](WORK_UNITS.md#wu-043) |

## 完整DAG

```mermaid
flowchart TD
    W001["WU-001"]
    W002["WU-002"]
    W003["WU-003"]
    W004["WU-004"]
    W005["WU-005"]
    W006["WU-006"]
    W007["WU-007"]
    W008["WU-008"]
    W009["WU-009"]
    W010["WU-010"]
    W011["WU-011"]
    W012["WU-012"]
    W013["WU-013"]
    W014["WU-014"]
    W015["WU-015"]
    W016["WU-016"]
    W017["WU-017"]
    W018["WU-018"]
    W019["WU-019"]
    W020["WU-020"]
    W021["WU-021"]
    W022["WU-022"]
    W023["WU-023"]
    W024["WU-024"]
    W025["WU-025"]
    W026["WU-026"]
    W027["WU-027"]
    W028["WU-028"]
    W029["WU-029"]
    W030["WU-030"]
    W031["WU-031"]
    W032["WU-032"]
    W033["WU-033"]
    W034["WU-034"]
    W035["WU-035"]
    W036["WU-036"]
    W037["WU-037"]
    W038["WU-038"]
    W039["WU-039"]
    W040["WU-040"]
    W041["WU-041"]
    W042["WU-042"]
    W043["WU-043"]
    W044["WU-044"]
    W001 --> W002
    W002 --> W003
    W003 --> W004
    W004 --> W005
    W005 --> W006
    W005 --> W007
    W004 --> W008
    W008 --> W009
    W008 --> W010
    W010 --> W011
    W009 --> W011
    W003 --> W012
    W004 --> W012
    W012 --> W013
    W012 --> W014
    W012 --> W015
    W013 --> W016
    W014 --> W016
    W012 --> W017
    W012 --> W018
    W003 --> W019
    W013 --> W020
    W014 --> W020
    W015 --> W020
    W016 --> W020
    W017 --> W020
    W018 --> W020
    W019 --> W020
    W005 --> W021
    W006 --> W021
    W007 --> W021
    W008 --> W021
    W009 --> W021
    W011 --> W021
    W020 --> W021
    W021 --> W022
    W019 --> W022
    W022 --> W023
    W021 --> W024
    W014 --> W024
    W017 --> W024
    W018 --> W024
    W021 --> W025
    W024 --> W025
    W023 --> W026
    W024 --> W026
    W019 --> W027
    W020 --> W027
    W022 --> W027
    W024 --> W027
    W002 --> W028
    W028 --> W029
    W004 --> W029
    W028 --> W030
    W005 --> W030
    W006 --> W030
    W007 --> W030
    W028 --> W031
    W024 --> W031
    W025 --> W031
    W022 --> W031
    W028 --> W032
    W024 --> W032
    W030 --> W032
    W028 --> W033
    W024 --> W033
    W030 --> W033
    W028 --> W034
    W024 --> W034
    W030 --> W034
    W028 --> W035
    W024 --> W035
    W030 --> W035
    W028 --> W036
    W025 --> W036
    W028 --> W037
    W026 --> W037
    W028 --> W038
    W027 --> W038
    W023 --> W039
    W027 --> W039
    W024 --> W040
    W025 --> W040
    W026 --> W040
    W027 --> W040
    W029 --> W040
    W030 --> W040
    W031 --> W040
    W032 --> W040
    W033 --> W040
    W034 --> W040
    W035 --> W040
    W036 --> W040
    W037 --> W040
    W038 --> W040
    W039 --> W040
    W040 --> W041
    W041 --> W042
    W042 --> W043
    W043 --> W044
```

## 可并行窗口

| 条件满足后 | 可并行WU | 集成约束 |
| --- | --- | --- |
| WU-002已review | WU-003与028 | 认证/CSRF contract固定；前端只做shell/占位 |
| WU-003/004已review | WU-005、008、012、019；WU-029在028/004后 | 数据协议与配置schema一致；005负责共享确认foundation |
| WU-005完成 | WU-006与007 | 仅扩展不同模块，不能各自重写challenge协议 |
| WU-008完成 | WU-009与010 | 两者纯typed输入，无外网；011等二者 |
| WU-012完成 | WU-013、014、015、017、018 | 不同source/观测模型各自scope；共享schema/migrations冲突则串行review；016等013/014 |
| WU-021/022/024完成 | WU-025与027；023可同时开发；026等023/024 | serializer共享字段不得各复制一套，分resource ownership |
| 所属API及028/030完成 | WU-031至038中前置已满足的页面 | 每页独立文件，固定router由028一次定义，无导航重排 |
| WU-023/027完成 | WU-039与已就绪前端页 | 备份只读引用/隔离restore，禁止与原库故障演练同时写 |

WU-020等待全部source adapters及019；WU-021等待人工facts、计算/风险/债券与市场刷新；WU-040汇合全部页面/API/备份。WU-041→042→043→044必须串行。WU-042内部Gate2→3→4→5→6→7不能并行签PASS，Gate8和Gate9分别由用户给出。

IPCR-018 候选 Linux-first 映射：WU039 保留独立备份/恢复并增 Linux 兼容性；WU040 是隔离 Linux 测试 runtime；WU041 独立完整 RC 自动化；WU042 在隔离 Linux 顺序执行 Gate2–7；WU043 由用户经受控 HTTPS 入口实际使用并签 Gate8；WU044 仅正式生产 Gate9 后部署。原 44 节点、100 直接边及上述 WU040→041→042→043→044 串行关系不变；测试部署许可与真实来源、scheduler、备份恢复、破坏性演练分别是授权门槛，不添加伪依赖节点或反向边。

## 用户建议22阶段到最终WU

| 原建议阶段 | 最终WU |
| --- | --- |
| 001 Project Skeleton & Dependency Lock | [WU-001](WORK_UNITS.md#wu-001) |
| 002 Authentication & Security Shell | [WU-002](WORK_UNITS.md#wu-002) |
| 003 Core Database & Audit Foundation | [WU-003](WORK_UNITS.md#wu-003) |
| 004 Strategy Versioning & Configuration | [WU-004](WORK_UNITS.md#wu-004) |
| 005 Manual Account Facts | [WU-005](WORK_UNITS.md#wu-005)、[WU-006](WORK_UNITS.md#wu-006)、[WU-007](WORK_UNITS.md#wu-007) |
| 006 Calculation & Valuation Foundation | [WU-008](WORK_UNITS.md#wu-008) |
| 007 Risk Engine | [WU-009](WORK_UNITS.md#wu-009)、[WU-021](WORK_UNITS.md#wu-021) |
| 008 Bond Calculation Engine | [WU-010](WORK_UNITS.md#wu-010)、[WU-011](WORK_UNITS.md#wu-011) |
| 009 Public Market Data Foundation | [WU-012](WORK_UNITS.md#wu-012) |
| 010 Fund / NAV Public Data | [WU-013](WORK_UNITS.md#wu-013)、[WU-014](WORK_UNITS.md#wu-014)、[WU-015](WORK_UNITS.md#wu-015)、[WU-016](WORK_UNITS.md#wu-016) |
| 011 Bond Public Data | [WU-017](WORK_UNITS.md#wu-017)、[WU-018](WORK_UNITS.md#wu-018) |
| 012 Background Scheduler & Health | [WU-019](WORK_UNITS.md#wu-019)、[WU-020](WORK_UNITS.md#wu-020)、[WU-021](WORK_UNITS.md#wu-021) |
| 013 Snapshot / History / Reports | [WU-022](WORK_UNITS.md#wu-022)、[WU-023](WORK_UNITS.md#wu-023) |
| 014 Backend API Completion | [WU-024](WORK_UNITS.md#wu-024)、[WU-025](WORK_UNITS.md#wu-025)、[WU-026](WORK_UNITS.md#wu-026)、[WU-027](WORK_UNITS.md#wu-027) |
| 015 Frontend Shell | [WU-028](WORK_UNITS.md#wu-028) |
| 016 Frontend Business Pages | [WU-029](WORK_UNITS.md#wu-029)、[WU-030](WORK_UNITS.md#wu-030)、[WU-031](WORK_UNITS.md#wu-031)、[WU-032](WORK_UNITS.md#wu-032)、[WU-033](WORK_UNITS.md#wu-033)、[WU-034](WORK_UNITS.md#wu-034)、[WU-035](WORK_UNITS.md#wu-035)、[WU-036](WORK_UNITS.md#wu-036)、[WU-037](WORK_UNITS.md#wu-037)、[WU-038](WORK_UNITS.md#wu-038) |
| 017 Backup / Restore | [WU-039](WORK_UNITS.md#wu-039) |
| 018 Isolated Linux Test Runtime | [WU-040](WORK_UNITS.md#wu-040) |
| 019 Automated Release Test Suite | [WU-041](WORK_UNITS.md#wu-041) |
| 020 Isolated Linux Real Environment Acceptance | [WU-042](WORK_UNITS.md#wu-042) |
| 021 User Acceptance | [WU-043](WORK_UNITS.md#wu-043) |
| 022 Server Deployment | [WU-044](WORK_UNITS.md#wu-044) |

拆分保持全部建议阶段与冻结能力。API完成按resource边界分四WU；前端共用shell/forms后逐页独立review；公开源、债券单券/组合、scheduler基础/业务接入、原snapshot/报告更正各自可测。原编号不继续当执行ID，执行授权必须使用本计划WU-001至044。

## IPCR-001 dependency/DAG decision

决定：NO NEW WU / NO RENUMBERING / NO NEW DEPENDENCY REQUIRED；44 nodes 与全部直接边、Mermaid edges 原样保留。未发现具体 cycle，不拆分/合并 WU。授权与 UDR-004 是准入条件，不伪装成新 DAG 节点。

- WU-012 定义 eligibility/pin/body/lease 基础合同；WU-019 定义 scheduler checkpoint/fencing/version/resume primitives。WU-020 已依赖 WU-013..018 和 WU-019，因此传递依赖 WU-012，具备实现 MarketDataRetentionJob 的全部基础。
- WU-021 依赖 WU-020，WU-022 依赖 WU-021/019，WU-023 依赖 WU-022；它们后续登记 run/window/capture/report protection owner。WU-020 resolver 提前提供注册/完整解析/unknown-owner fail-closed 边界；上线新 owner 时对应 WU 验证与 GC 原子登记/释放，不能反向要求 WU-020 等待这些尚未存在的 owner。
- WU-027 已依赖 WU-020；WU-038 依赖 WU-027；WU-039 已依赖 WU-023 和 WU-027，并接入 backup/read lease owner。WU-020 无需反向依赖 WU-039，避免人为 cycle。
- WU-040 已依赖 WU-038/039，汇合 runtime；WU-041 → WU-042 串行最终自动/真实环境验收，Gate1→9 顺序不变。

WU-001..009 历史集成不追加 ACR 义务。WU-010/011 依赖与金融合同不变；任何未来 WU 都仍需明确独立授权。

## IPCR-010 dependency decision

当前仍44nodes，直接表与Mermaid各100edges，依赖集合不改、无环；source/admission/用户授权/maintenance gate均为准入条件，不虚构新技术边。

WU020必须等待013/014/015/016/017/018/019全部集成，目前014/016/017未实现，仍NOT_ELIGIBLE。SOURCE02 PASS→014→016；SOURCE05经新设计/transport/BodyStore/十业务→SOURCE05 PASS→017，只记录下一波方向，本轮不得执行。

新MMA-PREDEPLOY放在[既有WU044](WORK_UNITS.md#mma-predeploy)执行授权前：040维护图与实际拓扑、041确定性验证、044对最终main freshreview/freeze有效性重查。既有040→041→042→043→044及Gate1..9不跳、不加045、不添加反向循环。此波冻结完成需STOP，未来用户继续才下一开发波。
