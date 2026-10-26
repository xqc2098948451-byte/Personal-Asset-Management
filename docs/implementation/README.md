# IMPLEMENTATION_PLAN_V16 — Implementation Plan (candidate)

2026-10-26 prospective Plan V19 / [IPCR-018](changes/IPCR-018-linux-server-first-testing.md) / [ACR-021](../architecture/changes/ACR-021-linux-server-first-testing.md): WU040/042 改为隔离 Linux 测试 runtime 与 Gate2–7 真实验收，WU041 自动化、WU043 用户本人签署、WU044 独立正式生产 Gate9 保留。已发布 V18 与下方旧 local 索引仍属历史时点；候选未发布、未启动 WU039–WU044。

## IMPLEMENTATION_PLAN_V16 BodyStore lifecycle candidate

[IPCR-015](changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md) / [ACR-018 / Architecture V19](../architecture/changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)，CANDIDATE / NOT PUBLISHED；已发布predecessor仍Plan V15 / Architecture V18，Product V7 / Frontend V4继承不改。仅WU012 shared storage前瞻correction与WU017 storage gate：strict验证→durable intent→唯一BodyStore→atomic Evidence/direct pin/publication，explicit recover-to-publication，integrity unknown hold，future crash/restart/concurrency矩阵及new forward migration。44WU/100edges/79需求/21完成不变，无新WU/edge。当前generic transport ADMITTED、production ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1，BodyStore NOT_ADMITTED、SOURCE05 NOT_PASS、WU017 NOT_IMPLEMENTED、WU020 NOT_ELIGIBLE；下方旧phase状态仅历史。本轮只docs/三类fresh exact review后STOP待Owner publication，不runtime/migration/真实请求/scheduler/cleanup/manifest/status/main merge/push。

## IMPLEMENTATION_PLAN_V15 SOURCE-05 semantics candidate

[IPCR-014](changes/IPCR-014-source05-normalized-quote-semantics.md) / ProductV7/BCR007 / ArchitectureV18/ACR017，CANDIDATE / NOT PUBLISHED；FrontendV4继承不改。仅WU017合同及未来测试按新provenance/date/timezone/calendar/availability规则修订，直接predecessor仍仅WU012，不新增WU018边。44WU/100edges/79需求primary不变。下方旧版本/phase/WU016未实施等文字保留历史；当前21/44、WU014/WU016已集成、SOURCE02/04当前状态不变。SOURCE05不是PASS，transport/BodyStore NOT_ADMITTED；本轮三类fresh review后返回Owner，不publication、不runtime、不改manifests/status、不main merge/push；WU017 NOT_IMPLEMENTED、WU020 NOT_ELIGIBLE、scheduler/cleanup DISABLED。

V14 evidence-policy candidate：[IPCR-013](changes/IPCR-013-source02-owner-default-direct-sales.md) / [BCR-005](../changes/BCR-005-source02-owner-default-direct-sales.md) / [ACR-016](../architecture/changes/ACR-016-source02-owner-default-direct-sales.md)，仅精确21code的DIRECT_SALES_ELIGIBILITY允许Owner default（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19），negative>positive>default，Owner不冒充official。其他八组632/632 official，58direct EID+21Owner，690EID+21Owner=711业务格，29/48/2/0不变。三类fresh治理review/metadata publication→fresh SOURCE02 closure review PASS→本轮直接WU014候选→targeted/fresh code review/最终fresh full→STOP，不016/020/下一WU、不activation/push/merge。旧source后STOP/711全EID及自动前进016仅保留原phase，当前本记录精确覆盖。44WU/100边/79需求primary保持；候选NOT PUBLISHED。

V13 SOURCE02 source-role candidate：[IPCR-012](changes/IPCR-012-source02-eid-unified-formal-source.md) / [BCR-004](../changes/BCR-004-source02-eid-unified-formal-source.md) / [ACR-015](../architecture/changes/ACR-015-source02-eid-unified-formal-source.md)：正式生产入口CSRC_EID，manager网站不再是强制生产依赖；管理人依法披露在EID的exact-share字段须语义/时点/scope可验。先三类fresh独立治理review全PASS并metadata-only publication，再EID-only 79×9=711核验及fresh source review。旧manager历史不补覆盖。Owner本轮明确STOP于来源结论：无WU014 runtime，不开始WU016/WU020，不启scheduler/cleanup，不push/merge；覆盖旧IPCR011的本轮自动继续runtime措辞。44 WU/100边/79需求primary及79行业务29/48/2/0不变；下述旧phase记录保留原时点，当前NOT PUBLISHED。

V12 governing candidate: [IPCR-011](changes/IPCR-011-linux-unified-source-infrastructure.md) / [ACR-014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md) prospectively define Linux production, shared generic source transport, and one refresh-policy schema with equal initial defaults and independent fund/bond state. After exact governance review/publication/integration, the current user authorizes automatic continuation through eligible predecessors; older NO_RUNTIME_AUTHORIZATION_THIS_WAVE / return-and-STOP notes below retain their original phase only. SOURCE02 PASS ->014 integrated ->016; SOURCE05 PASS ->017; all013..019 integrated ->020. No source/WU/admission is earned by this plan. Scheduler/cleanup stay DISABLED, server/deployment/Gate8/9 not authorized. 79 requirements /44 WUs /100 edges unchanged; ProductV4/FrontendV3 unchanged. Windows-only failures cannot independently reject Linux admission; platform-neutral defects remain production relevant.

V11 governing candidate：[IPCR-010](changes/IPCR-010-current-use-refresh-maintenance.md)对齐ProductV4/BCR003、ArchitectureV14/ACR013，FrontendV3不改。79需求/primary（旧73+6新ID）、44WU/100直接边；维护部署前门槛纳入既有WU044，不加节点/边、不跳Gate1..9。当前SOURCE02/05 NOT_PASS，transport/BodyStoreNOT_ADMITTED、014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；013/015/018/019/030既有集成保留。三个STOP根永久封存，本波不设计新根、不实现runtime/前端、不探源、不启scheduler/cleanup、不部署、不重跑backend full。新合同只在fresh exact独立review零实质+metadata publication+普通main集成后生效；旧版本/阶段/73映射/未开始文字保留历史时点，不替代当前manifest与DEVELOPMENT_STATUS。发布后返回A–M并STOP，下一波需用户继续开发。

V10候选：[IPCR-009](changes/IPCR-009-source05-option-a-reservation-ledger.md)对齐ArchitectureV13/ACR012 Option-A固定SQLite先消费机会与最后发包授时。两旧STOP不复用；normalfailure/crash/clock/concurrency仍严格，malicioussameOSuser防篡改不作准入。须ACR/IPCR exact独立review、publication/main后才新runtime；transport/BodyStore/来源准入各自独立，旧段落只保留历史时点。

V9 candidate：[IPCR-008](changes/IPCR-008-source05-layered-transport-source-budget.md)对齐已发布Architecture V12 / ACR011。新registry source/host budget、纯固定network、独立ResponseValidator/AcceptedResponse及GET/POST共享退避分任务test-first；旧Wave8永久STOP，不导入旧实现。fresh治理review→publication/main后才实施；targeted/native/security→fresh独立code review→fresh COMPLETE backend→普通integration后才transport ADMITTED。BodyStore独立NOT_ADMITTED，SOURCE05十业务项/017及SOURCE02→014→016前置不变，无scheduler/cleanup启动。

V8 candidate：[IPCR-007](changes/IPCR-007-source05-exact-issueracct-role-risk.md)按已发布Architecture V11 / ACR-010 / UDR-009对齐issuerAcct单字段残余角色风险接受；只授权治理发布后实施纯schema/security validator与合成fixtures，不开始WU-017。正式角色UNKNOWN，global K02不改，schema接受、BodyStore、生产transport、SOURCE05分别审查。当前Authority为Product/Frontend V3、Architecture V11；SOURCE02规则继承不变，下文旧版本记录保留。

Plan: `IMPLEMENTATION_PLAN_V15` (candidate; published predecessor V14)

Status: 以 [IMPLEMENTATION_MANIFEST](IMPLEMENTATION_MANIFEST.md) 为准。

V7 candidate：[IPCR-006](changes/IPCR-006-source05-one-time-private-quarantine.md)仅对齐Architecture V10 / ACR-009 / UDR-008的一次私有隔离capture与离线安全/schema审查，保持生产准入及SOURCE-05语义/017前置。具体工具fresh exact安全review后才live一次；publication不赋予SOURCE或WU PASS。

V6 candidate：[IPCR-005](changes/IPCR-005-official-snapshot-availability-evidence.md) 对齐已发布 BCR-002 / ACR-008 的官方快照完整性及 eligibility/evidence_basis；只影响 WU-014/016 和 SOURCE-02/04。fresh exact review、publication/main 集成后生效，既有 44WU/73primary/100edges 不变。以下旧版本段落是历史记录，当前相关规则以 IPCR-005 为准。

V5 work candidate: [IPCR-004](changes/IPCR-004-source05-minimum-production-transport.md)仅对齐已发布Architecture V8 / ACR-007的固定农行quote POST与闭合原件有条件准入；UDR-007已明确授权。须fresh精确独立review、publication和main集成；SOURCE-05仍NOT_PASS，具体schema/transport准入、SOURCE语义与WU-017实现各有前置。无scheduler/cleanup/Gate晋升，44WU/73primary/100edges不变。

V4 work candidate: [IPCR-003 ChinaBond 农行报价来源角色](changes/IPCR-003-chinabond-abc-source-role.md)，只对齐 Architecture V7 的 WU-017/SOURCE-05；须独立精确 SHA review、publication 和 main 集成后生效。V3 [IPCR-002 官方直销基金池](changes/IPCR-002-direct-sales-fund-universe.md)及其已完成治理链继承不变。

Authority: `PRODUCT_BASELINE_V3` / `FRONTEND_BASELINE_V3` / `ARCHITECTURE_BASELINE_V10`

以下保留 Plan V2 的历史 work 时点记录；当时的 WU 状态、发布限制和后续动作不覆盖当前 [DEVELOPMENT_STATUS](../DEVELOPMENT_STATUS.md) 与 Plan V3 manifest。V3 只按 IPCR-002 收窄两个基金池范围，不更改 WU 编号、依赖、主映射或 Gate 顺序；SOURCE-02 和部署 Gate 不因文档对齐而 PASS。

**Goal:** 把冻结的个人资产状态、风险、配置偏离、再平衡与历史系统拆成44个可单独测试、提交和review的WU。

**Architecture:** 保留Python模块化单体、同源Vue SPA、SQLite、独立scheduler和公开source adapter。计算显式输入、三类事实分离、不可变版本/历史以及九级部署Gate全部沿用冻结架构。

**Tech Stack:** Python3.13、Django5.2 LTS、受维护且兼容的DRF3.x、Waitress3、SQLite DELETE、Vue3/TypeScript/Vite/Element Plus2/ECharts6、APScheduler3.11、HTTPX、QuantLib受控adapter、pytest/Vitest/Playwright、Caddy2、age。WU-001 已集成的精确版本/hash/兼容证据按其 approved commit 保留；后续 WU 消费已 review locks，不在本次调整版本。

**Historical V2 spec:** V2 当时依据 PRODUCT_BASELINE_V1 / FRONTEND_BASELINE_V1 / ARCHITECTURE_BASELINE_V2；ACR-001 已 ACCEPTED / INCORPORATED。原产品5份正文与架构24份正文及 manifests 曾只读核对。Plan V2 的已审查语义候选 `40a65aedbf0175cb2cfb47a55e5b82a3feff18cd` 获得 `IMPLEMENTATION_PLAN_V2 FINAL INDEPENDENT REVIEW PASS`，其后发布与集成事实由 V2 历史 manifest 保存。

**Historical V2 execution constraint:** 规划review通过也不直接执行；后续 standing authorization 与每个 WU 的实际状态以 DEVELOPMENT_STATUS 为准，不越过冻结前置、独立复审或 Gate。执行者必须读取该 WU 和当前冻结 Spec。

Repository: `xqc2098948451-byte/Personal-Asset-Management`，Repository ID: `1403500640`，Governance: `MANUAL_GIT_GOVERNANCE`。

Historical V2 starting main: `d5017e0fe9b6244af30391efe2261dc95308c04c`

Framework integration: `SUSPENDED_DUE_TO_BOOTSTRAP_DEADLOCK`；.gpt-codex仅历史evidence，不作执行门禁、不修改、不同步、不制造授权对象。

## 冻结继承与当前进度

IMPLEMENTATION_PLAN_V1 的原正文及冻结意义保留在 immutable Git freeze work `41f1e1aa12b7055e05381bda63bd262f1ff9644f`；[IMPLEMENTATION_MANIFEST](IMPLEMENTATION_MANIFEST.md) 仍只记录 V1 历史权威。本冻结 Plan V2 继承 V1 未变规则，纳入 [IPCR-001](changes/IPCR-001-market-data-rolling-retention.md)，合计仍44 WU，无新增/重编号/拆并。

WU-001..009：INTEGRATED / COMPLETED；业务/backend/database基础已有上述集成，不能称全部 NOT STARTED。Current authorized Work Unit: NONE；WU-010..044 均 NOT AUTHORIZED，WU-010/011 scope/dependencies/金融合同不变。V2 最终独立 review 已通过；freeze work 尚待核验，publication/integration 尚待后续授权完成，之后 WU-010 才再次成为下一项明确授权候选。

Retention/GC 尚未实现。ACR-001 架构纳入不增加产品能力、不弱化账户/策略/审计/历史 immutable 语义；历史 artifact 以紧凑自足证据保证完整性，默认不复制全量市场序列。UDR-004 在 WU-012 执行前决定保留默认值，本计划不发明天数。

## 文档索引

| 文档 | 用途 |
| --- | --- |
| [WORK_UNITS](WORK_UNITS.md) | 44个WU的完整scope、接口、测试、验收、回退、证据和决策点 |
| [DEPENDENCY_GRAPH](DEPENDENCY_GRAPH.md) | 精确前置表、完整DAG、可并行条件和原22阶段映射 |
| [REQUIREMENT_MAPPING](REQUIREMENT_MAPPING.md) | 73/73计划映射、唯一primary和supporting WUs |
| [TEST_GATES](TEST_GATES.md) | 每WU测试门槛与完整RC九级Gate的区别 |
| [GIT_WORKFLOW](GIT_WORKFLOW.md) | 每WU独立branch/worktree、测试、GPT review、merge |
| [LOCAL_ACCEPTANCE_PLAN](LOCAL_ACCEPTANCE_PLAN.md) | 保留历史文件名；早期兼容、逐 source checkpoint、隔离 Linux Gate2–7 真实顺序 |
| [USER_DECISIONS](USER_DECISIONS.md) | UDR-001..004 与条件决策的时机；用户验收和部署授权隔离 |
| [IPCR-001](changes/IPCR-001-market-data-rolling-retention.md) | ACR-001 责任分配、未变 WU、DAG/测试/验收/回退与冻结工作/后续发布边界 |

## Global Constraints

- 本轮仅转换此处索引的9份规划正文（含 IPCR-001）的冻结状态与发布阶段措辞；IMPLEMENTATION_MANIFEST 与 DEVELOPMENT_STATUS 原样保留，代码/测试/锁/环境/服务不变。
- 普通implementation WU不得改五份产品冻结文件、产品manifest、24份架构V2冻结正文或架构manifest；冻结记录里的旧阶段文字按历史保留，新权限来自当前用户指令。
- 产品业务规则变化STOP并独立Baseline Change Request；架构变化STOP并独立Architecture Change Request/review，不能夹在实现提交中。
- SYS-001..SYS-009、OPS-007、OPS-DEPLOY-001是全局约束，所有WU均受约束；mapping中的primary/supporting表示落实与验证责任，不豁免其他WU。
- V11新增SYS-011的exact-scope权限/历史规则同样约束所有WU；OPS-008/009/010、EQ-010、OPS-DEPLOY-002按各自适用scope执行。79需求映射的新40项primary/supporting责任已逐项进入WORK_UNITS反向字段；旧WU集成不自动闭合新增要求，后续相关变更/supporting与最终RC仍须验证。
- 禁交易/自动调仓、金融账户登录/API/凭证、账户文件导入、主动通知、完整交易流水、XIRR和组合精确年化；账户事实必须用户人工确认。
- 所有投资目标/容忍/freshness/再平衡/goal参数可配置且版本化；冻结参考值仅可修改seed，缺必要容忍或假设不能补造业务默认。
- 风险聚合按可靠RED→适用关键未知NOT_EVALUATED→YELLOW→GREEN；Data Status、Goal Path及INFO独立；null不能转0。
- Pending仍为现金且只计一次；Emergency默认排除战略分母；在途归属冲突不可推定；历史绑定原策略/算法/输入，修正只能追加。
- Windows原生本地运行从WU-001开始验证；Node只构建，完整运行脱离Codex Desktop；不引入Docker、Redis、WAL或新主要技术线。
- 公开源逐项验证许可/匿名访问/date/unit/coverage；fixture PASS不是live source PASS。公开source checkpoints和完整RC部署Gate当前NOT RUN，server deployment NOT AUTHORIZED。

## Review Focus

| 失败条件 / 应有行为 | 测试所属WU |
| --- | --- |
| Pending、在途重复或缺FX：不能虚拟分配、双计或假定汇率1；相关总额/比例NE | WU-008、015、021、024、031、035 |
| 部分风险覆盖：可靠RED优先且未知继续披露，无RED时关键未知阻止YELLOW/GREEN | WU-009、025、028、031、036、041 |
| 债券buy/sell、面额、净全价、现金流缺项：逐指标降级，不用子集冒充完整组合 | WU-010、011、017、018、033 |
| 晚到确认/新策略/新算法：cutoff与原策略不可回写，更正链保留原件 | WU-022、023、026、037、039 |
| 官方来源可访问但不完整或过旧：HTTP成功不代表date/官方直销份额池完整性/T1可靠，不能跳Gate3 | WU-012至020、032、038、042 |

## 冻结输入读取清单

| Frozen input | 使用方式 |
| --- | --- |
| [docs/PROJECT_GOVERNANCE.md](../PROJECT_GOVERNANCE.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/BASELINE_MANIFEST.md](../BASELINE_MANIFEST.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/BUSINESS_BASELINE.md](../BUSINESS_BASELINE.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/PRODUCT_BOUNDARIES.md](../PRODUCT_BOUNDARIES.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/FRONTEND_BASELINE.md](../FRONTEND_BASELINE.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/REQUIREMENTS_TRACEABILITY.md](../REQUIREMENTS_TRACEABILITY.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/01-system-architecture.md](../architecture/01-system-architecture.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/02-domain-model.md](../architecture/02-domain-model.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/03-database-design.md](../architecture/03-database-design.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/04-api-design.md](../architecture/04-api-design.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/05-market-data-architecture.md](../architecture/05-market-data-architecture.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/06-risk-calculation-engine.md](../architecture/06-risk-calculation-engine.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/07-frontend-architecture.md](../architecture/07-frontend-architecture.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/08-background-jobs.md](../architecture/08-background-jobs.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/09-security.md](../architecture/09-security.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/10-testing-strategy.md](../architecture/10-testing-strategy.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/11-backup-recovery.md](../architecture/11-backup-recovery.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/12-deployment-design.md](../architecture/12-deployment-design.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/13-requirements-mapping.md](../architecture/13-requirements-mapping.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-001-backend.md](../architecture/adr/ADR-001-backend.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-002-frontend.md](../architecture/adr/ADR-002-frontend.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-003-database.md](../architecture/adr/ADR-003-database.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-004-scheduler.md](../architecture/adr/ADR-004-scheduler.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-005-charting.md](../architecture/adr/ADR-005-charting.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-006-native-runtime.md](../architecture/adr/ADR-006-native-runtime.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-007-authentication.md](../architecture/adr/ADR-007-authentication.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-008-calculation.md](../architecture/adr/ADR-008-calculation.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/adr/ADR-009-public-data.md](../architecture/adr/ADR-009-public-data.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](../architecture/changes/ACR-001-market-data-rolling-retention.md) | 只读；已 ACCEPTED / INCORPORATED 的 V2 架构变更 |
| [docs/architecture/ARCHITECTURE_MANIFEST.md](../architecture/ARCHITECTURE_MANIFEST.md) | 只读；以冻结manifest/当前HEAD核对 |
| [docs/architecture/README.md](../architecture/README.md) | 只读；以冻结manifest/当前HEAD核对 |

核对目标为五份产品blob与产品manifest5/5一致、架构V2 manifest24/24 blob一致；冻结工作一致性证据由提交前独立文档验证产生。公开源可得性、用户具体基金、平台binary、TLS trust、介质/密钥和真实RPO/RTO仍是未来验证/决策，规划不声称已通过。

Next action: Return Plan V2 freeze work to GPT for verification. Do not merge main. Do not publish plan manifest. Do not begin WU-010.
