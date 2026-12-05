> **[现行架构同步说明 · v3.0.0（2026-12-05）]**：本目录保留早期 `Architecture V1..V22` 冻结演进记录供追溯；当前 **`v3.0.0`** 生产架构已全面演进为：**Django 5.2 + DRF 3.18.3 强类型端点 + PostgreSQL 16（691 项防删/防篡改守卫）+ 声明式 `CollectorEngine` / `JobRegistry` / `BundleDAG` + 强制复式记账（`holding_funding.py`）+ Vue 3 / Element Plus / ECharts / `@tanstack/vue-query 5.95.0`**。现行版本与模块索引见 [CURRENT_VERSION.md](../CURRENT_VERSION.md) 与 [PROJECT_CONTEXT.yaml](../../PROJECT_CONTEXT.yaml)。

# 架构索引

2026-10-26 prospective Architecture V22 / [ACR-021](changes/ACR-021-linux-server-first-testing.md) / [BCR-008](../changes/BCR-008-linux-server-first-acceptance.md): 隔离 Linux 测试环境承接真实 Gate2–7、用户在受控 HTTPS 入口完成 Gate8；Windows 仅开发可选，Gate9 仍为正式生产部署独立授权。已发布 V21 及下列早期 local 设计说明保留历史意义，候选未发布也未形成 Linux PASS。

V19 BodyStore lifecycle candidate：`ARCHITECTURE_BASELINE_V19 / CANDIDATE / NOT PUBLISHED`，[ACR-018](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md) / [IPCR-015 / Plan V16](../implementation/changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md)。WU012 shared foundation 前瞻新增 durable PREPARED write intent、direct body pin、atomic publication 与 explicit recovery-to-publication；integrity unknown fail-closed hold，唯一 BodyStore/retention 复用，无 TTL/PID/delete scheduler。Product V7 / Frontend V4、ACR017/IPCR014 历史原文不改，79需求/44WU/100边/21完成不变。当前 generic transport ADMITTED、production ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1；BodyStore NOT_ADMITTED、SOURCE05 NOT_PASS、WU017 NOT_IMPLEMENTED、WU020 NOT_ELIGIBLE。以下旧 candidate/status 仅保留原时点，以已发布 manifests / DEVELOPMENT_STATUS 为准。本轮三类 exact review 后 STOP 待 Owner publication，不实现 runtime、不发布/合并/push main。

V18 SOURCE-05 semantics candidate：`ARCHITECTURE_BASELINE_V18 / CANDIDATE / NOT PUBLISHED`，[ACR-017](changes/ACR-017-source05-normalized-quote-semantics.md)，配套ProductV7/BCR007、PlanV15/IPCR014。仅覆盖MD-05/MD-10的SOURCE-05剩余语义、RC-03派生YTM及TEST-04合同；FrontendV4继承。旧YTM必须source-provided、必须row-date scalar、TIME_ONLY_UNZONED、真实单侧/无限holiday和10项/正常cycles0等解释被精确前瞻替代，transport/BodyStore/terms/安全门槛不变。SOURCE05不是PASS；只形成reviewed candidate，publication另由Owner决定。其下旧版本/phase状态保留历史；当前WU016已集成、21/44，以DEVELOPMENT_STATUS最新段为准。

V17 direct-sales evidence candidate：[ACR-016](changes/ACR-016-source02-owner-default-direct-sales.md) / ProductV6 / PlanV14，仅BCR005精确21code的DIRECT_SALES_ELIGIBILITY允许Owner default，policy OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19，当前official negative > positive > default；Owner provenance无official声明/URL。八组632格强制official，690EID+21Owner=711业务格，58direct EID保留，29/48/2/0不变。EID主源/manager非生产、安全/NAV/其他WU不变；fresh source closure PASS后本轮继续WU014候选后STOP，不016/020/activation/push/merge。新合同须三类fresh review及publication，当前NOT PUBLISHED；下述旧phase全EID/STOP仅原时点，按本记录精确覆盖。

V16 SOURCE02 source-role candidate：[ACR-015](changes/ACR-015-source02-eid-unified-formal-source.md) / ProductV5 / PlanV13：PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID，MANAGER_PRODUCTION_DEPENDENCY=NO。EID 中管理人依法披露且 exact scope/字段语义/时点可验证的文件、公告、状态/限制可作正式源；只替代旧 SOURCE02 的 manager 网站强制生产路径，旧change records保留。方向不代表 EID 字段已覆盖/已准入；manager历史不填EID-only覆盖。Linux运输/安全/HTTP production授权边界不改，现有WU013 dated NAV合同独立。本轮无runtime；新合同须三类fresh独立review全PASS及metadata-only publication，当前NOT PUBLISHED。

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

V14 current candidate：[ACR-013](changes/ACR-013-current-use-adapters-machine-maintenance.md)与[BCR-003](../changes/BCR-003-current-use-refresh-maintenance.md)固定当前用途准入、官方QDII-first、可替换adapter/规范化/原子版本快照、正常自动刷新及安全上限内运维cadence，新增[机器维护架构](MACHINE-MAINTENANCE-ARCHITECTURE.md) / [机器YAML](MACHINE-MAINTENANCE-ARCHITECTURE.yaml)和部署前exact-main核对门槛。目标ProductV4/FrontendV3/ArchitectureV14/PlanV11；只在fresh独立review零实质、manifest publication及普通main集成后生效。本轮仅docs，不设计新transport根、不探源、不做runtime。三个STOP根均永久封存；SOURCE02/05 NOT_PASS，transport/BodyStore NOT_ADMITTED，014/016/017/020未实施；scheduler/cleanupDISABLED，Gate8/9UNCLAIMED、serverNOT_AUTHORIZED。下文各旧candidate/计数/未开始文字仅为历史时点；除本ACR明确覆盖外的安全、retention与业务规则继承。

V13 candidate：[ACR-012](changes/ACR-012-source05-option-a-reservation-ledger.md)按用户2026-10-15明确 Option A 决定，仅撤除故意当前 OS 用户篡改预算的对抗要求。固定 per-user Windows Known Folder SQLite operational ledger，以原子事务先消费机会、TLS 后即时重新授权、原子 completion/Retry-After 替代 V12 注册表及 free/flush/poison 流程；普通错误、并发、重启、crash、损坏、时钟与持久化失败仍在范围，其他用户边界与本地私密不豁免。两旧 transport 根永久 STOP，证据/计数原样，新根计数0。仅本记录明确覆盖的预算机制以 V13 为准，以下 V12/旧记录保留历史意义；须 fresh exact 独立安全 review、metadata-only publication/main 与 Plan V10 独立对齐后才实施。transport/BodyStore 均 NOT_ADMITTED、SOURCE05 NOT_PASS、10业务阻断不变；Product/Frontend V3、SOURCE02、DAG及所有系统门禁不变。

V12 candidate：[ACR-011](changes/ACR-011-source05-layered-transport-source-budget.md)落实用户2026-10-15批准的新分层transport。旧Wave8同F5三次失败分支永久STOP；新root以固定source/host/role和TokenUser SID注册表预算取代DB/file path身份，独立network、budget、validator、BodyStore、quarantine。host跨GET/POST共享退避、整条registry链/锁ACL与crash fail closed；须fresh安全review、publication/main及单独Plan对齐后实施，准入仍需独立code/security review与fresh完整backend。Product/Frontend V3、SOURCE02规则/DAG不改；BodyStore独立NOT_ADMITTED、SOURCE05 NOT_PASS，031..038formal Figma HOLD。

V11 candidate：[ACR-010](changes/ACR-010-source05-exact-issueracct-role-risk.md) / [UDR-009](../decisions/UDR-009-source05-exact-issueracct-role-risk.md)只接受exact issuerAcct字段的用户残余角色风险，正式角色仍UNKNOWN。仅固定endpoint/POST/0002/七字段/同一v1结构/path/ASCII形状，其他K02/敏感值/unknown拒绝，排除所有业务使用。fresh安全review→publication/main及对应Plan对齐后才实施；schema、BodyStore、production transport、SOURCE05和017仍各自独立准入。Product/Frontend V3和SOURCE02规则不改。

V10 candidate：[ACR-009](changes/ACR-009-source05-one-time-private-quarantine.md) / [UDR-008](../decisions/UDR-008-source05-one-time-private-quarantine.md) 仅新增一次私有本地quarantine完整JSON保全及离线结构/安全分析例外，解除未知schema证据死锁。须fresh exact security review、publication/main集成及具体capture工具精确文件独立审查后才执行。未知raw暂存不等于production/BodyStore准入，不改K02，不启动017。

V9 candidate：[ACR-008](changes/ACR-008-official-snapshot-availability-evidence.md) 对齐已发布 Product/Frontend V3 / BCR-002。仅官方快照完整性、资格与申购证据依据及 API/manifest/frontend/test 合同；须 fresh exact independent review、metadata-only publication 和普通 main 集成后生效。以下 V8/V7 等文字保留历史意义，当前 SOURCE-02 规则以 ACR-008 为准，SOURCE-02 未因此 PASS。

V8 transport/evidence work candidate：[ACR-007](changes/ACR-007-source05-minimum-production-transport.md)依据[UDR-007明确批准](../decisions/UDR-007-source05-minimum-production-transport.md)，只新增固定农行0002报价read-query POST及完整原件闭合schema的有条件准入边界。旧手工assessment例外保持原scope；六券非永久名单。Work须fresh精确独立review与单独manifest publication/main集成；仅manifest决定生效版本。SOURCE-05语义、具体schema/transport实现及WU-017仍各有独立前置，不启用scheduler/cleanup或声明Release/Deployment/Gate8/Gate9。Product/Frontend V2及其他来源、保留、DAG规则不变。

V7 source-role work candidate：[ACR-006 ChinaBond 农行报价主候选](changes/ACR-006-chinabond-abc-source-role.md)将 ChinaBond 专业市场披露列为农行公开双边报价的优先候选，农行官网在安全可访问时作 fallback/cross-check。独立精确 SHA review、manifest publication 与 main 集成后才生效；不等于 SOURCE-05 PASS 或生产 adapter/POST/schedule 获准。V6 的直销基金治理链和其余来源、安全、保留合同继承不变。现行有效版本仍以 manifest 为准。

V6 变更：[ACR-005 官方直销基金池](changes/ACR-005-direct-sales-fund-universe.md)对齐已发布 Product V2 / Frontend V2 的 EQ-003；独立审查与发布状态以 [架构 manifest](ARCHITECTURE_MANIFEST.md) 为准。下列 V5/V4/V2 文字保留其历史 work 时点语义，不覆盖当前 manifest。

V5 work candidate：[ACR-004 六券选择器纠正与报价时间安全投影](changes/ACR-004-chinabond-corrected-selector-time.md)仅替换评估中的 `2604106` 为 `2604103`，并严格投影既有 `curTimeStr`。旧 V4 冻结状态与历史证据保持有效；本候选须精确 SHA 独立复核、单独 publication 与 main 集成后生效。V5 预计 27 正文：本 README、MD-03 变更，ACR-004 新增，其余 24 个 V4 blob 继承。以下 V4 candidate 措辞是其 work 时点记录；V4 发布状态以现有 manifest 为准。

当前固定正文候选：`ARCHITECTURE_BASELINE_V4`，见 [ACR-003 安全投影](changes/ACR-003-chinabond-assessment-safe-projection.md)。仅替换 [ACR-002 assessment POST](changes/ACR-002-chinabond-assessment-post.md) 的隔离响应原文留存条款为hash-only和闭合类型六券投影；需精确SHA独立review、单独manifest publication及main集成后生效，不批准SOURCE-05替换或production adapter。V4共26正文：本README、05-market-data变更，新ACR-003新增，其余23个V3 blob不变继承。Product/Frontend V1、Implementation Plan V2与原73条主映射均不变；cleanup DISABLED，各SOURCE/release/Gate8/Gate9不升级。

以下为V2冻结过程的保留记录；其当时阶段/权限/Next action不覆盖当前用户持续授权和DEVELOPMENT_STATUS。V2及其manifest由原immutable Git提交保留。

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="arch-scope"></a>
## ARCH-SCOPE 阶段与输入

Requirement IDs: SYS-001、SYS-002、SYS-003、SYS-004、SYS-005、OPS-DEPLOY-001。

已发布ARCHITECTURE_BASELINE_V1保留原manifest和immutable Git引用。当前工作副本为 ARCHITECTURE_BASELINE_V2 冻结正文，Status=FROZEN / READY FOR PUBLICATION；[ACR-001](changes/ACR-001-market-data-rolling-retention.md)已通过最终独立评审并被纳入V2，尚未发布manifest，不表示retention/GC已实现。WU-009已集成，WU-010～WU-044未授权；不修改旧产品冻结阶段记录。

输入：[PROJECT_GOVERNANCE](../PROJECT_GOVERNANCE.md)、[BUSINESS_BASELINE](../BUSINESS_BASELINE.md)、[PRODUCT_BOUNDARIES](../PRODUCT_BOUNDARIES.md)、[FRONTEND_BASELINE](../FRONTEND_BASELINE.md)、[73条需求](../REQUIREMENTS_TRACEABILITY.md)、[产品manifest](../BASELINE_MANIFEST.md)、[DEVELOPMENT_STATUS](../DEVELOPMENT_STATUS.md)。private repository ID1403500640；本轮starting main=234d0888aad8786b2e1f024b87d15e8736566f2c。

本轮只转换docs/architecture/**内13份已评审文档的冻结/发布状态措辞，固定ACR记录。Frozen Product文件、两类manifest、DEVELOPMENT_STATUS、docs/implementation/**、根README、.gpt-codex、investment-framework、code/tests/locks原样保留；Framework暂停门禁，不修改STATE或制造授权对象。普通实现不得改冻结规则，冲突STOP，变更走独立BCR。

<a id="arch-stack"></a>
## ARCH-STACK 已评审技术选择与核心取舍

Requirement IDs: UI-001、UI-005、SYS-007、SYS-008、OPS-007。

| 层 | Choice |
| --- | --- |
| Web Frontend | Vue3 + TypeScript + Vite + Element Plus2，九项固定导航 |
| Backend/API | Python3.13 + Django5.2 LTS + current maintained DRF 3.x compatible with Django 5.2 / Python 3.13 + Waitress3 |
| Domain/Calculation | Decimal数值协议、QuantLib受控债券适配、纯规则输入 |
| Database | SQLite / Django ORM，v1 rollback journal DELETE，短事务 |
| Public Data | HTTPX同步client、逐官方source adapter、immutable raw evidence |
| Background | APScheduler3.11独立单实例，DB job records/lease/恢复 |
| Risk/History | 独立两状态、区间+tolerance、不可变strategy/snapshot/amendment |
| Authentication | 本地密码、Django Argon2id、DB session、同源CSRF |
| Runtime | 原生Python venv / Node24 LTS build / Caddy2，未来Linux systemd |
| Backup | SQLite Online Backup API、证据/配置manifest、age加密独立副本 |
| Tests | pytest/pytest-django、Vitest/Vue Test Utils、Playwright、真实local人工验收 |

DRF 版本策略（详见 [ADR-001](adr/ADR-001-backend.md)）：

```text
Django 5.2 LTS
+
current maintained DRF 3.x compatible with Django 5.2 / Python 3.13

Review-time reference: DRF 3.18.x

Exact dependency versions / hashes are locked at implementation start
after compatibility/security verification.
```

这些是已通过架构评审的选型线，不是安装清单已经执行或依赖lock已经生成。选择稳定受支持版本，实施开始时核对支持窗口/漏洞/Win-Linux兼容并锁定精确版本与hash；现在不声称某个未安装runtime已满足兼容测试。DRF 3.18.x 仅为本次评审参考，不是唯一架构版本；维护中的兼容 DRF 3.x 更新按此策略核验和锁定，不改变 Django5.2 LTS / Python3.13。改变主要技术线或架构边界须架构review，特别是Django5.2支持窗口和QuantLib binding需要维护复核，不改产品规则。

单用户模块化单体避免额外DB/queue/容器平台的安装维护；前端/API与scheduler职责分开，财务事实有来源。具体Alternatives/Why/Trade-offs/Migration difficulty见各ADR。

<a id="arch-docs"></a>
## ARCH-DOCS 文档清单

| 文档 | 核心内容 |
| --- | --- |
| [01-system-architecture](01-system-architecture.md) | 授权、十二层、拓扑、模块、数据一致性 |
| [02-domain-model](02-domain-model.md) | 三类事实、人工确认、紧凑历史manifest、run/metric引用生命周期（V2冻结正文） |
| [03-database-design](03-database-design.md) | 逻辑实体/精度/事务、retention权限/FK、compact manifest、current/旧run边界（V2冻结正文） |
| [04-api-design](04-api-design.md) | 同源contract、查询、确认/摘要、高影响、更正 |
| [05-market-data-architecture](05-market-data-architecture.md) | Tier矩阵、source/cadence/freshness/failure/许可、真实验证 |
| [06-risk-calculation-engine](06-risk-calculation-engine.md) | 估值、区间、双状态、债券/目标、执行与生命周期 |
| [07-frontend-architecture](07-frontend-architecture.md) | 九路由、shell/cards/status/charts/forms/history |
| [08-background-jobs](08-background-jobs.md) | 单实例、幂等、cadence、snapshot cutoffs、全部health |
| [09-security](09-security.md) | 密码/session/CSRF/HTTPS、secret；SEC-04/05私有证据safe-path/唯一GC、PRUNED与必要缺席restore（V2冻结正文） |
| [10-testing-strategy](10-testing-strategy.md) | 完整金字塔、隔离 Linux 真实 Gate2–7、九 Gate 次序及 retention A～T 回归；旧 V2 本地表述为历史 |
| [11-backup-recovery](11-backup-recovery.md) | consistent package、密钥/副本、真实restore流程 |
| [12-deployment-design](12-deployment-design.md) | 隔离 Linux 测试与未来正式生产拓扑、双重部署授权、配置差异及手动发布九 Gate |
| [13-requirements-mapping](13-requirements-mapping.md) | 73/73稳定需求到component/具体section，Implementation=TBD |
| [ACR-001 Rolling retention](changes/ACR-001-market-data-rolling-retention.md) | ACCEPTED / INCORPORATED；FROZEN / READY FOR PUBLICATION；资格/pins/fallback/window、历史独立、body GC、backup/test/plan影响 |

ARCHITECTURE_BASELINE_V2 冻结正文集共24个文件：README、13份编号架构文档、9份ADR及ACR-001。本轮13份V2变更正文冻结；04-api-design、07-frontend-architecture和9份ACCEPTED ADR按原V1 Git blob不变继承。未来publication manifest须明确区分V2变更正文与V1继承正文及其blob来源；manifest是发布元数据，不计入自身冻结正文，本轮不修改。

<a id="arch-adr"></a>
## ARCH-ADR 重大决策

九份ADR状态均为ACCEPTED，表示ARCHITECTURE_BASELINE_V1的选择已经通过架构评审，并以原Git blob不变继承到V2；不表示implementation已完成、dependency已安装、runtime已验证或server deployment已授权。用户明确选项另有confirmed记录：

- [ADR-001 Backend/API/WSGI](adr/ADR-001-backend.md)
- [ADR-002 Frontend](adr/ADR-002-frontend.md)
- [ADR-003 Database](adr/ADR-003-database.md)
- [ADR-004 Scheduler](adr/ADR-004-scheduler.md)
- [ADR-005 Charting](adr/ADR-005-charting.md)
- [ADR-006 Native runtime / packaging](adr/ADR-006-native-runtime.md)
- [ADR-007 Authentication](adr/ADR-007-authentication.md)
- [ADR-008 Calculation](adr/ADR-008-calculation.md)
- [ADR-009 Public-data adapters](adr/ADR-009-public-data.md)

<a id="arch-user-decisions"></a>
## ARCH-USER-DECISIONS 仅重大用户选择

| ID / 状态 | 用户影响 / 候选 | 何时需要决定 |
| --- | --- | --- |
| PREF-001 CONFIRMED | 用户已选择本机Python/Node、未来Linux服务；不要求Docker/WSL | 已在本轮明确答复，无需重复确认 |
| PREF-002 CONFIRMED | 用户已选择本地密码，无第三方账户依赖 | 已在本轮明确答复 |
| UDR-001 USER_DECISION_REQUIRED | 隔离 Linux 测试受控 HTTPS 入口须有可信 TLS 方案；不自动导入全局 CA | 实际测试部署/TLS 验收前；无决定不得称 Gate2 PASS |
| UDR-002 USER_DECISION_REQUIRED | 备份独立介质/密钥保管、候选daily7/weekly4/monthly12、RPO24h/RTO4h；可能需要已有外置盘/存储容量 | backup/restore实施与承诺恢复目标前 |
| UDR-003 USER_DECISION_REQUIRED | 未来Linux主机/public-private入口/域名/网络及潜在运行费用；未选provider或购买资源 | 未来部署前，且独立第9级明确授权不可替代 |
| COND-001 CONDITIONAL | 仅当关键public source确需第三方付费数据：费用、许可、外部依赖须独立用户决策；当前没有选付费源 | source验证遇此条件时；不得默默订购 |

未决项不是请求本轮安装/部署批准；不阻止发布冻结基线，但相应未来操作/Gate不可宣称已获批准或PASS。普通framework/library/database细节由技术判断承担。

<a id="arch-review"></a>
## ARCH-REVIEW 未验证事项与停止点

Requirement IDs: OPS-002、OPS-DEPLOY-001、SYS-004。

已知待真实验证：农行匿名双边及全部11字段的稳定性/日期/净全价；官方S&P/Nasdaq直销当前可申购场外份额池的完整性；各实际基金/Share Class/QDII披露周期；指数数据使用许可；Win/Linux金融binding与运行一致性；SQLite写锁/实际规模；真实restore耗时和副本可用性。

这些是实施/真实验收的具体准入条件，不表示已通过，也不能删掉冻结需求来规避。任何确认的需求冲突必须STOP并走BCR。架构文档自检验证覆盖/链接/单位/门槛/Git范围，不能代替系统测试。

本轮新增工作为DOCS ONLY：无应用/model/migration/collector/scheduler/cleanup job实现、无依赖变更或部署。在已评审语义HEAD f159bc7f3bf18c4aaaf4751677ba68821a90b2dd之上新增一笔普通freeze work commit并push feature branch；不合并main、不发布manifest，不改Implementation Plan。

初稿commit 5e97dac0590ed8b099d11ce6644493d48017680e与修正commit f159bc7f3bf18c4aaaf4751677ba68821a90b2dd保持原历史；新增一笔普通freeze work commit后feature history共三笔工作提交，不amend/rebase/force push。09-security已纳入V2冻结正文；affected IDs仍29个，原73/73主映射不变；WU-026/038/040后续评估只记录于ACR。

Next action: Return Architecture V2 freeze work to GPT. Do not merge main. Do not publish manifest. Do not begin WU-010.
