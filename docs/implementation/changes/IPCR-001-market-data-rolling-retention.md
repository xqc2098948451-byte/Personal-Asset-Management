# IPCR-001 — Public Market Data Rolling Retention

Type: `IMPLEMENTATION PLAN CHANGE REQUEST / DOCS ONLY`

Decision: `ACCEPTED / INCORPORATED`

Status: `FROZEN / READY FOR PUBLICATION`

Publication: `PENDING / NOT PUBLISHED`

Plan: `IMPLEMENTATION_PLAN_V2`

Repository: `xqc2098948451-byte/Personal-Asset-Management` / Repository ID `1403500640`

Authoritative starting main: `d5017e0fe9b6244af30391efe2261dc95308c04c`

Reviewed semantic HEAD: `40a65aedbf0175cb2cfb47a55e5b82a3feff18cd`

Review decision: `IMPLEMENTATION_PLAN_V2 FINAL INDEPENDENT REVIEW PASS`

Branch: `plan-002-market-data-retention`

Worktree: `D:\Asset Manage\Personal-Asset-Management-plan-retention`

Governance: `MANUAL_GIT_GOVERNANCE`；Framework integration 仍 `SUSPENDED_DUE_TO_BOOTSTRAP_DEADLOCK`，`.gpt-codex` 仅历史 evidence，不更新 STATE 或创建授权对象。

## IPCR-01 原因与权威

当前产品/前端权威为 PRODUCT_BASELINE_V1 / FRONTEND_BASELINE_V1，架构权威为 [ARCHITECTURE_BASELINE_V2](../../architecture/ARCHITECTURE_MANIFEST.md)。[ACR-001](../../architecture/changes/ACR-001-market-data-rolling-retention.md) 为 ACCEPTED / INCORPORATED，规定公开市场滚动保留与 safe GC。原 IMPLEMENTATION_PLAN_V1 尚未将该架构落实到未来 WU，需要独立修改规划，不能夹在应用实现中。

V1 的 immutable 意义及8份冻结正文保留在 Git freeze work `41f1e1aa12b7055e05381bda63bd262f1ff9644f`，原 [IMPLEMENTATION_MANIFEST](../IMPLEMENTATION_MANIFEST.md) 不修改。本冻结 Plan V2 继承所有未改变的 V1 scope、primary requirements、DAG、金融合同、per-WU review 与 Gate1→9 纪律，只纳入本 IPCR 的架构实现映射及事实状态更正，不把 V1 历史改称 V2。

WU-001..009 已 INTEGRATED / COMPLETED；WU-010..044 为 PLANNED / NOT AUTHORIZED / NOT STARTED。Current authorized Work Unit: NONE。已批准完成 WU 的 scope/实现语义不追加 ACR 义务，后续集成归未来受影响 WU。本计划不增加产品能力、不修改产品或架构，不实现 retention/GC，不开始 WU-010。

## IPCR-02 旧行为与新行为

| 领域 | V1 规划表达/缺口 | V2 的责任 |
| --- | --- | --- |
| accepted observation / evidence | 回退语句容易等同全部永久保留，没有唯一 GC 服务合同 | 存在时 immutable；B 类仅 reviewed retention service 证明全部资格/保护后可删；A 类个人业务历史不属市场 GC，C 类合同/身份不套高频 TTL |
| stale fallback / 活动窗口 | source/date 失败保留，但未分配完整 retention 保护 | 精确 semantic key 的 latest accepted fallback、current/in-flight、声明窗口及边界/FX floor、current complete universe 必须保护；旧 STALE 不因 GC 变 MISSING |
| raw evidence | metadata/body 生命周期与共享内容寻址未落实 | immutable metadata/hash 与 PRESENT / PRUNING / PRUNED availability 分离；shared body 全有效 references/pins/leases 解析后才能剪除，可恢复 prune intent |
| scheduler / cleanup | 仅 public refresh，无实际 retention job owner | WU-012 合同、WU-019 scheduler primitives、WU-020 MarketDataRetentionJob；bounded/retry-safe/短事务/actual counts，未知保护 fail closed，无自动 VACUUM |
| run references | 保留 ValuationRun/Metric 容易永久阻止行情 GC | CURRENT/IN-FLIGHT 强保护；durable publication 自足后重查释放临时边；SUPERSEDED NON-HISTORICAL logical identity/hash 不永久 pin，无 dangling required FK，不清理 run 行 |
| 历史证据 | 可能依赖 live market rows 或完整历史输入 | compact self-contained manifest/digests/summaries/root/hash/版本绑定；不默认复制全部 normalized rows/NAV-index series/raw body；历史 integrity 与 exact replay 分离 |
| replay / amendment | 缺原输入后行为未明确 | 仅完整 EXPLICIT_HISTORICAL_EVIDENCE pin 才保证精确重放；缺旧输入诚实 unavailable，不以新行情/策略/零值替旧输入或覆盖原件 |
| health / restore | 八项健康、恢复全部原证据的隐含要求 | retention maintenance/config/storage 独立于 Investment Risk/Data Status；包保存 retained/current/required/pinned 与 policy/pins/lifecycle；合法 PRUNED 允许，required/PRESENT 意外缺失失败 |

资格不能只用年龄：必须同时满足类别、严格早于固定 run cutoff、无 current/in-flight/window/fallback/conflict/validation/pin/durable required reference/backup-read lease，全部保护确定且删前事务内重查 generation/fencing/FKs。collector/普通业务/UI/API 无任意删除权，不关外键或删除必要边绕过保护。保护未能限定影响范围时整轮停止删除。

## IPCR-03 精确受影响 WU

19个 WU 的 retention scope 被补充；其完整字段见 [WORK_UNITS](../WORK_UNITS.md)。

| WU | 新增/澄清责任 | 首要验证/限制 |
| --- | --- | --- |
| [WU-012](../WORK_UNITS.md#wu-012) | A/B/C class/lifecycle、semantic keys、immutable vs authorized deletion、metadata/body、content-addressed dedup、typed/versioned policy、pin ownership、eligibility、fail-closed、SOURCE_VALIDATION/fallback/window/lease、安全路径；最低持久结构表达 policy/version、body state、protection、safe references | A/B/E/G/H 基础、exact cutoff、invalid/unconfigured policy、unknown owner、non-GC reject、fallback/pin/shared body、state transition、key、path/link escape；UDR-004 前置；不安排生产 cleanup，不预选复杂 schema/模型名 |
| [WU-013](../WORK_UNITS.md#wu-013) | fund/share-class/currency/source key、latest NAV fallback、QDII disclosure date、identity vs temporal metadata、PRUNED-compatible evidence refs、validation pins | C/F；500天最后有效 NAV 保留真实 date/STALE，失败刷新不变 MISSING |
| [WU-014](../WORK_UNITS.md#wu-014) | current complete manifest/member 保护；旧 universe versions 无 current pointer/validation pin/history-reference owner/其他保护后 eligible；body lifecycle | partial replacement 不释放 current complete protection |
| [WU-015](../WORK_UNITS.md#wu-015) | index variant/FX pair-reference key、NAV/index required-history 接口、FX as-of floor、fallback/date | D/N；GC 不发明 rate=1/更新日期，不截 window |
| [WU-016](../WORK_UNITS.md#wu-016) | scope/channel/share-class key、constraint current/fallback、暂停/恢复 revision-correction lineage、conflict/validation evidence；不再 current/fallback/conflict/pinned/required 才 eligible | C/F；EQ-009、strategy target 与 DCA 规则不变。ACR-02 明确 B 类 constraints，补原 ACR-12 未单列的映射，不新增架构规则 |
| [WU-017](../WORK_UNITS.md#wu-017) | instrument/source/buy-sell/basis/face unit/currency key及独立quote date（date不进入key）；每 key latest fallback；unresolved side/conflict/correction evidence | C/F stale-old quote regression，所有保护解除后才 GC，保留旧 date/侧向 |
| [WU-018](../WORK_UNITS.md#wu-018) | C 类长期低频 contract/conventions，保护 coupon schedule/maturity/day count/settlement/revisions 与必要公开公告 | 不盲套 quote TTL，current/history required revisions 不删 |
| [WU-019](../WORK_UNITS.md#wu-019) | bounded checkpoint、fencing/version/config binding、resume/retry、partial-batch actual accounting、maintenance health、safe interrupted recovery | I/J/K primitives；不实现 eligibility/完整 retention business logic |
| [WU-020](../WORK_UNITS.md#wu-020) | Public Refresh & Retention Jobs；实际 MarketDataRetentionJob：load/version policy、fixed time/cutoff、all currently-known owner、deterministic ordering、bounded batch、generation/fencing/FK recheck、PRUNING/PRUNED、shared-body、actual counts/checkpoint、health、idempotent retry | A–K/N 适用 service scenarios；unknown/new owner fail closed；collector no-delete；无自动 VACUUM；不提前实现后续 owner |
| [WU-021](../WORK_UNITS.md#wu-021) | run/metric current-inflight 强保护；published risk/history compact identity/digest/root/hash；superseded nonhistorical 不永久 pin，logical provenance vs required FK；required-history owner 与 generation/fencing/publication coordinated register/release | O/P、D/N；无 dangling FK，不改 immutable manifest/hash，不清理 run/metric 行 |
| [WU-022](../WORK_UNITS.md#wu-022) | capture pins、temporary protection、compact self-contained manifest、canonical leaf digests/summaries/root/hash、source/date/semantic/version/window/sample count；durable publication 后重查其他 owners 才释放 construction protection | L/Q；不默认 full NAV/index series 或 full-row/body 复制 |
| [WU-023](../WORK_UNITS.md#wu-023) | report/amendment compact integrity、original strategy/calculator/rule/date/source/hash；replay 能力独立，完整 explicit evidence pin；缺原输入不能用新市场输入替换 | L/Q/R；不默认 full-series duplication，不能声明单 hash/行足以 replay |
| [WU-026](../WORK_UNITS.md#wu-026) | HistoryDTO/AmendmentDTO 从 WU-022/023 self-contained artifact 读取，不依赖 live joins 到已 GC observation/body；无新 API resource | L/Q/R；GET/hash/原策略 GC 后不变，PRUNED absence 正常，replay unavailable，amendment 不偷用新行情 |
| [WU-027](../WORK_UNITS.md#wu-027) | 扩展 JOB-04 既有八项，retention run/start/end/status/policy/version/cutoff、candidates/deleted/pruned count-bytes/protected-skipped-reasons、oldest dates、DB/body usage、checkpoint/failure；non-secret AllowedSettingsDTO | UNKNOWN/skip/partial/failure 明确，无 raw paths/secrets；maintenance 与 Investment Risk/Data Status 分离 |
| [WU-038](../WORK_UNITS.md#wu-038) | 系统设置消费扩展 health/settings DTO 展示 retention/storage/config | 无新导航/通知/金融设置/secret path，不从 maintenance 推风险；状态显式 |
| [WU-039](../WORK_UNITS.md#wu-039) | backup 保 permanent business/history、retained-current inputs、pinned-required/PRESENT evidence、policy/pins/protection/lifecycle；lease 先阻止 prune，再 DB snapshot 决定包集合、复制/hash 后释放 | M/S/T 与 GC/backup concurrency；合法 pre-backup GC/PRUNED 允许，required/PRESENT 意外缺失失败；fallback/compact history 可恢复，完整显式证据才 exact replay |
| [WU-040](../WORK_UNITS.md#wu-040) | policy/config、pin/lifecycle、body area、checkpoint/PRUNING recovery 持久；retention-capable single scheduler start/stop/status；upgrade 不擦数据根 | restart/shutdown 安全恢复；无 automatic VACUUM/migration/destructive cleanup |
| [WU-041](../WORK_UNITS.md#wu-041) | 完整 RC Gate1 全 TEST-06 A–T/补充并发恢复矩阵，整合各 WU 已写 tests | 不 skip core retention 求绿；不以自动测试代真实 Gate2–9 |
| [WU-042](../WORK_UNITS.md#wu-042) | 实际 Gate2–7 retention scheduler/source pins/FK-run lifecycle/post-GC restore/UI health 与故障 | 真实 lock/contention、interrupted PRUNING、unknown owner、aggressive window、IO/disk failure；普通 cleanup 不直接改 risk/data/valuation，integrity damage 单独停止 affected publication/cleanup |

## IPCR-04 未变 WU 与历史状态

25个 WU 无 retention scope 改动：WU-001..011、WU-024..025、WU-028..037、WU-043..044；不新增 WU-045，不重编号，不拆并。

WU-001..009 仅在 index/current status 改为 INTEGRATED / COMPLETED，其各字段的 approved 历史 scope、依赖、接口和测试金融语义不变。WU-010 Single Bond QuantLib Adapter / WU-011 Bond Portfolio Metrics & Controls 的完整定义（包括 dependencies、scope、金融 contracts、测试及 status）相对 starting main 不变，仍 PLANNED / NOT AUTHORIZED / NOT STARTED；ACR 不影响其纯 typed calculation responsibility。

完整 Requirement 尚有 supporting/UI/API/RC 工作，因此 primary WU 已 integrated 的 mapping 只标 PRIMARY WU INTEGRATED / SUPPORTING WORK PENDING，不冒称该冻结需求全系统已完成。未变未来 WU 仍未授权。Plan V2 后续发布/集成后 WU-010 只是下一项明确授权候选，此 IPCR 不授权它。

## IPCR-05 Dependency / DAG decision

决定：NO NEW WU / NO RENUMBERING / NO NEW DEPENDENCY REQUIRED；44个节点及直接边全部继承 V1。完整证明见 [DEPENDENCY_GRAPH](../DEPENDENCY_GRAPH.md#ipcr-001-dependencydag-decision)。

WU-012 定义 retention foundation；WU-019 提供 scheduler primitives；WU-020 已依赖 WU-013..018/019，传递依赖 WU-012。WU-021→022→023 后续登记 run/window/capture/report owner；WU-039 后续登记 backup/read lease。WU-020 提供 owner registry/完整解析和 unknown-owner fail closed，不反向依赖尚未存在的 owner，避免人为 cycle。新增 owner 的原子保护与 GC 集成由所属后续 WU 负责验证；WU-020 completion 不等于 future owners 已存在。

WU-027 已依赖 WU-020、WU-038 依赖027、WU-039依赖023/027、WU-040依赖038/039，WU-041→042 串行最终验证。UDR-004/独立授权是执行准入条件，不是新增 DAG edge。

## IPCR-06 Requirement 与 testing changes

[REQUIREMENT_MAPPING](../REQUIREMENT_MAPPING.md) 保持73/73、每 frozen ID 恰好一个 primary，原摘要/primary 不变，无新 Requirement。明确 review SYS-003/004/008/010、UI-006/007、EQ-003/004/007/009、BOND-003/005/006、GOLD-004、RISK-001/002/003/007、HIST-001..004、OPS-001/002/004/005/006/007、OPS-DEPLOY-001。仅新增所需 supporting ownership，并同步未来 WU 的反向 requirement 集合。WU-016 在 EQ-003、OPS-001/002 既有 supporting 保留，补入 RISK-001/002/003 supporting；EQ-009 primary 仍016，不能把它重复当 supporting。

[TEST_GATES](../TEST_GATES.md#test-06-at-retention--safe-gc-ownership) 逐项分配 A–T：A/B/E/G/H 给012/020；C/F 给013/016/017/020；D/N 给015/021/020及012 policy；I/J/K 给019/020；L/Q/R给022/023/026（021还负责risk artifact，039负责pin包）；M/S/T给039；O/P给021。014/018/027/038/040分别验证完整universe、长期reference、health/config、runtime。041 全系统整合，042真实环境验证，测试不全部留到041。

补充 unknown protection/policy/date、exact cutoff、semantic key、path/link escape、新 pin/holding/window/revision generation变化、FX floor、shared body与同hash collector、backup lease、PRUNING每个崩溃点、legacy required refs 未转换先保留。普通删除失败仅维护 warning；误删或 hash/FK/必要输入损害为独立 integrity failure，停受影响 GC/publication。核心 retention 不能 skip 求绿，不改 Gate1→9 顺序。

## IPCR-07 Local acceptance changes

[LOCAL_ACCEPTANCE_PLAN](../LOCAL_ACCEPTANCE_PLAN.md) SOURCE-00 增 class/semantic key/policy/body state/pins/validation protection；SOURCE-01..07 逐源登记并在所需验证有效窗口保护 row/metadata/required body，owner 明确结束后重查释放。body TTL/到期/进程退出不解除仍有效保护，fixture PASS 不等于 live source PASS。

Gate2 验实际 retention-capable 单scheduler/runtime；Gate3 验 SOURCE_VALIDATION；Gate4真SQLite/FK/protection/run O/P生命周期；Gate5真实 post-GC 加密新目录 restore 的 S/T预期/意外缺席；Gate6 真实 health/config/storage状态；Gate7 contention/PRUNING/unknown protection/aggressive window/IO-disk failures。Gate8 USER_ACCEPTANCE_PASS 与 Gate9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION 的用户独立权威完全不变，无自动代签。

## IPCR-08 User-decision changes / unresolved choices

[UDR-004](../USER_DECISIONS.md#udr-004)：USER_DECISION_REQUIRED / UNRESOLVED，WU-012 执行前必须解决。用户决定 ordinary market-observation horizon、raw body独立 horizon、旧universe version policy、需要 long-term exact replay pins 的类别，materially relevant 时决定高层 cadence。本计划不填任意 day counts；未决不授权 destructive retention，未配置/非法 policy deletion disabled。

精确 batch size、SQLite lock/time budget、compaction threshold 由实施测量选择；若改变用户保留承诺才回用户。保留期限是 operational config/version，独立于 freshness 与 StrategyVersion，保护可使实际留存超过名义期限，不承诺固定存储上限。

未决实施选择：最低 schema 的 model/table 名称与 typed policy representation、pin/protection resolver registration与generation/lease一致性方法、safe logical provenance vs required FK表达、content-addressed body layout及同hash collector/PRUNING协调细节、checkpoint/batch/lock budget、compact canonicalization/hash版本与兼容封套、真实 retention cadence。选择必须满足冻结 ACR，不能以简化方案删保护/复制全部历史series/引入另一scheduler/改变 SQLite 技术线。run/metric 行自身留存与备份包保留仍是独立决策，不在本 IPCR 中清理。

UDR-001/002/003 与条件 COND-001 原时机保持，source许可/真实可得性、本地trust、独立介质/密钥、真实RPO/RTO及未来部署授权仍未替用户决定。

## IPCR-09 Rollback implications

冻结工作文档可用普通 revert/forward-fix 撤回；不得 amend/rebase/force push 或改写 V1历史。账户/策略/audit/风险与 snapshot/report/amendment 保持强不可变历史；accepted公开数据仅 retention service 全资格证明后可删。source失败/回退不改原日期，不解除仍有效fallback/window/pins。

未来可先禁用 GC 并保留 retained 数据、新policy/protection/prune metadata，再核验旧代码对 PRUNED/compact history/引用的兼容性。Git/config回退不能复活已GC市场行/body，只能按明确授权从确实含所需数据的核验备份隔离恢复或 reviewed forward-fix；另行验证重新采集不保证还原当时响应。destructive schema/data rollback 须显式备份/restore/forward-fix方案，禁止无条件schema downgrade或删pin/关FK求回退。

## IPCR-10 Publication boundary / review package

Plan V2 冻结规划正文及本次冻结工作变更路径严格为9；IMPLEMENTATION_MANIFEST 属于 publication metadata，不计入冻结正文：

1. `docs/implementation/README.md`
2. `docs/implementation/WORK_UNITS.md`
3. `docs/implementation/DEPENDENCY_GRAPH.md`
4. `docs/implementation/REQUIREMENT_MAPPING.md`
5. `docs/implementation/TEST_GATES.md`
6. `docs/implementation/GIT_WORKFLOW.md`
7. `docs/implementation/LOCAL_ACCEPTANCE_PLAN.md`
8. `docs/implementation/USER_DECISIONS.md`
9. `docs/implementation/changes/IPCR-001-market-data-rolling-retention.md`

Product 5 frozen bodies/BASELINE_MANIFEST、Architecture V2 24 frozen bodies/ARCHITECTURE_MANIFEST、IMPLEMENTATION_MANIFEST、DEVELOPMENT_STATUS、backend/frontend/ops/tests/locks、.gpt-codex、investment-framework 全部保持 starting main 的 blob/tree。V1 manifest 的历史阶段/NOT STARTED文字原样保留，当前事实由冻结正文说明，不借本次修改发布索引。

冻结工作验证包须给 reviewed semantic HEAD、starting main、branch/worktree、freeze work/parent/remote feature SHA、exact changed files、9份冻结正文的 Git blob SHA、仅状态/发布阶段措辞变更的证明、44 WU、73/73唯一primary、100 direct DAG edges/无cycle/无新edge、WU-001..009仅状态变更、WU-010/011完整语义不变、UDR-004未决、A–T与Gate1→9不变、links/anchors与diff-check、protected blob/tree、最终git status及open decisions。Plan V2 为 FROZEN / READY FOR PUBLICATION；这些一致性证据不代表 GPT freeze-work verification 或 publication 已完成，不能称 IMPLEMENTATION_PLAN_V2 PUBLICATION VERIFIED、retention/GC implemented 或部署 Gates PASS。

最终独立 semantic review 已通过；发布必须在 GPT 核验本 Freeze Work Commit 后另行授权执行，本次不修改 IMPLEMENTATION_MANIFEST/DEVELOPMENT_STATUS，不merge main，不授权任何implementation WU。

Next action: Return Plan V2 freeze work to GPT for verification. Do not merge main. Do not publish plan manifest. Do not begin WU-010.
