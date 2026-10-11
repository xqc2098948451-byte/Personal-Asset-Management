# Test Gate Policy

Plan: `IMPLEMENTATION_PLAN_V1`

Status: `READY_FOR_REVIEW`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V1`

本文件仅为规划；所有WU尚未开始、未获执行授权，所有兼容/source/deployment检查当前NOT RUN，服务器NOT AUTHORIZED。

## 每个WU的合并门槛

| Gate | 必须提供的证据 | 失败处理 |
| --- | --- | --- |
| WU-A Relevant automated tests PASS | 本WU tests字段的正反例、确定性expected、实际commands/exit codes/report，及受影响已有回归；数据库用真实SQLite磁盘模式 | 返回本WU最小修复，不能删断言求绿 |
| WU-B Frozen requirement regression PASS | 每个primary/supporting ID对应断言/检查；全局禁止能力、scope和历史/状态/单位约束；未受影响的已有测试报告仍须绑定版本 | 有产品/架构冲突STOP并Change Request |
| WU-C Git diff scope PASS | base/commit/parent/changed files、预计路径及必要收益；无无关模块、依赖漂移或生成物 | 拆回所属WU，不一次堆积实现 |
| WU-D Frozen baseline unchanged | 产品5文件及两个manifest、架构23文件、.gpt-codex和研究目录与明确前置commit逐blob/tree一致 | 普通WU不得修改；STOP |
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

## 完整release candidate九级Gate

完整RC由source commit、application/platform dependency锁/hash、frontend dist hash、schema/calculator/rule/adapter、config与source registry版本明确绑定。普通WU-A至E PASS绝不等于部署Gate1。Gate1仅在所有冻结功能和测试已闭合的完整RC，由WU-041统一执行；不能用某个模块pytest结果代替。

| Gate | Frozen name | 责任WU / 证据 | 当前状态 |
| --- | --- | --- | --- |
| 1 | AUTOMATED_TESTS_PASS | WU-041：完整适用金字塔与73需求回归、无未说明skip、版本绑定 | NOT RUN |
| 2 | LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS | WU-042：静态production build+Caddy/HTTPS+Waitress/Django+真SQLite+独立scheduler/collectors；关闭Codex仍独立运行 | NOT RUN |
| 3 | REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS | WU-042：实际T1/条件T1、多个正常披露周期、全市场池、官网核对与许可、来源/evidence/date/unit/coverage | NOT RUN |
| 4 | LOCAL_DATABASE_PERSISTENCE_PASS | WU-042：实际账户/策略/audit/history保存、进程重启仍保留、外键/immutable约束 | NOT RUN |
| 5 | BACKUP_RESTORE_PASS | WU-042：真实加密副本→新隔离目录恢复、hash/FK/counts/历史/策略/原始证据/配置与业务/UI重现 | NOT RUN |
| 6 | FULL_UI_WORKFLOW_ACCEPTANCE_PASS | WU-042：九页、共享确认/摘要/二次确认/归档/历史更正/健康完整流程，技术人工记录加E2E辅助 | NOT RUN |
| 7 | FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS | WU-042：断网/429/parse/partial/conflict/stale/DB/job/backup故障，日期真实/单项NE/有序总体风险/coverage可见 | NOT RUN |
| 8 | USER_ACCEPTANCE_PASS | WU-043：用户本人实际使用对应本地RC后明确确认；Codex/GPT/自动测试不能代签 | NOT RUN / USER ONLY |
| 9 | EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION | WU-044执行授权前，用户针对release/host/入口/费用/范围独立明确批准 | NOT AUTHORIZED |

顺序必须Gate1→2→3→4→5→6→7→8→9，任一失败停在该Gate。单source早期checkpoint通过不是Gate3；backup单模块测试通过不是Gate5；自动E2E不是Gate6人工结论或Gate8用户结论。

Automated tests alone must never authorize server deployment.

任何release、关键依赖/配置/schema/算法/source变化都要评估证据失效：更新绑定，先重跑适用Gate1，随后按顺序重验受影响Gate；改变用户体验或验收范围须重新用户Gate8，部署授权不得复用于另一release/host。禁止把旧PASS复制给新候选。
