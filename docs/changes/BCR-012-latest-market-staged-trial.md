# BCR-012 — 最新市场输入与分阶段非生产试运行

日期：2026-10-29。状态：`CANDIDATE / NOT_PUBLISHED`。  
目标：Product V12（前版V11）/ Architecture V26 / Plan V23；Frontend V4 不变。决定见 [UDR-012](../decisions/UDR-012-personal-backup-latest-market-data.md)、[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md)，配套 [ACR-025](../architecture/changes/ACR-025-latest-market-staged-trial.md)、[IPCR-022](../implementation/changes/IPCR-022-wu042-staged-trial.md)。

## 原因与前瞻替代

Owner 已明确授权先调整冻结 WU042，再按已提出的新方案执行。旧 [BCR-011](BCR-011-one-month-nonproduction-trial.md) 要求 WU042 的完整 trial 序列先于一个月观察；旧普通市场输入的按日龄保留及全库个人备份又会积累已被替代行情。本变更将最低安全准入与月内剩余验收分开，并将个人恢复点与可替换市场输入分开。只在精确独立审查、普通集成及 manifest 发布后生效；历史正文和原始证据不改。

| 受影响边界 | 新规则 |
| --- | --- |
| OPS-DEPLOY-001 的非生产 trial 分支 | 使用 `NON_PRODUCTION_STAGED_TRIAL_V2`。实际最低准入与独立审查通过可记真实 S，WU042 仍 `IN_TRIAL_ACCEPTANCE_PENDING`、40/44。真实 G3 两个推进披露日期周期（全部六个已准入代码）、完整 G4 持久化/GC、完整 G6 工作流、完整 G7 故障矩阵在月内完成，不能预记 PASS。全部关闭、独审及普通集成后才41/44。正式九 Gate 定义、顺序和生产授权不变。 |
| OPS-001/004/006/010、EQ-010 的来源/日期与保留 | 普通公开输入按精确标的/份额/币种/方向等语义 key，只保留和备份最新有效业务日/完整代；完整校验并接受的新数据安全替代旧代。失败、休市、QDII 滞后、重复旧日期不刷新日期、不删 last-good。低频有效身份/合同/日历直到替代可用。来源准入与抓取上限不变。 |
| SYS-010、HIST-001..005、RISK-007 的个人历史 | 个人事实、策略、历史原件/报告、风险、更正链及必要审计继续保存并备份，保留个人恢复点。冻结输出和紧凑输入证明可读、可核验；不承诺已删除普通旧输入的精确重算或完整行情趋势。 |
| EQ-007、RISK-001..003、OPS-002 的依赖不足 | 删除旧普通输入后，缺失的重算/趋势窗口诚实为 `RECOMPUTE_UNAVAILABLE` / `NOT_EVALUATED`；不得伪造 GREEN、篡改旧报告或把维护告警转成投资风险。该明确能力限制前瞻替代旧“必留所有历史窗口输入”在普通采集数据上的冲突部分。 |

79个稳定 Requirement ID、唯一 primary 归属、44 WU 与100条直接边保持；未新增需求或改变投资配置、估值/风险算法、基金池、用户输入方式或前端设计。个人历史产物保存与市场序列可重算性明确分开。现有不可变来源验证、失败/验收审计独立保留，不通过普遍 pin 或转目录长期保留全部普通旧行情。

## 最低准入与完成语义

最低准入须有：未变部分 G1/G2 的精确兼容复用；真实本地加密备份及全新隔离恢复；分拆备份/组合与降级恢复；持续备份与容量就绪；可信 monitor；HTTPS 登录/会话/退出/CSRF/读写/持久化烟雾；共同资源预算、统一停止和正确月期限；exact RC/操作/部署/集成独审。每项必须有实际证据，现有 `UNKNOWN/lease=STALE` 须先诊断验证。细目以 IPCR-022 为准。

本地加密恢复仍为 `LOCAL_ONLY / NO_INDEPENDENT_FAILURE_DOMAIN`，formal Gate5 为 `BLOCKED_INDEPENDENT_COPY`；Gate8 必须用户本人，Gate9 必须独立生产授权。WU041 已完成，当前40/44；本治理发布、开始月观察或经过一个月均不新增完成 WU。WU039/WU043/WU044 和 MMA-PREDEPLOY 保持各自未完成。

真实 S 只在最低准入后的实际运行事件记录一次。E为S按Asia/Shanghai加一个日历月，月末截同日、保留当地时刻并记UTC，跨度≤31天；S前原截止2026-11-04 09:10:56继续有效。到E即停止全部试运行业务、报告并暂停，即使WU042尚未通过；不重置S、自动续期或转生产。

## 验证和授权边界

依 Owner 要求不重复既有完整套件；WU041 feeccbd/cf0ecafd 完整 seal 保留为基底，新增差异须通过定向、安全、恢复和集成验证及独审。只对确实未变子系统复用旧 G1/G2，不把新 RC 称为完整重测。

仍限 `/home/pamtest/pam-wu040`、非root `pamtest` uid1006无sudo、同公网IP可信HTTPS/现ACL、合成资产和既有准入来源、500GB月套餐；不增费用、来源、真实资产或关机。总1008MiB/100%，业务992MiB/99%加唯一停止16MiB/1%，code/runtime4GiB、private2GiB、free≥10GiB。清理必须安全逐 key、排空引用并经精确操作清单审查；不直接SQL删除、关闭外键、覆盖运行库或改个人历史。
