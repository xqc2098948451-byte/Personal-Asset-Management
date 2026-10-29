# IPCR-022 — WU042 最低准入、月内验收与收尾

日期：2026-10-29。状态：`CANDIDATE / NOT_PUBLISHED`。  
Plan V23（前版V22）；配套 Product V12 / Architecture V26 / Frontend V4。[UDR-013](../../decisions/UDR-013-wu042-staged-trial-admission.md) / [BCR-012](../../changes/BCR-012-latest-market-staged-trial.md) / [ACR-025](../../architecture/changes/ACR-025-latest-market-staged-trial.md)。

本次仅前瞻替代 IPCR-021 中 WU042 全验收先于月起点及重复完整套件的冲突要求，并加入最新市场/个人备份分拆的必要实现和定向验证。精确独立审查、普通集成及 manifest 发布前仍为候选。79需求/唯一primary、44WU、100直接边不变，不创建平行WU或删除依赖。

## 现有事实与证据复用

WU041 已 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，已发布main事实 `6ffe316ef77617c0eb3b604bd62f08414bfb5090`；完整受测source `feeccbd05abd3bd9e07c94e6c157a025b12b6048` / execution `cf0ecafd-3cda-4e92-8cf0-0310c54c16d0` 保留。WU042实际G2证据及失败链见 [进度记录](../../work-units/WU042-PROGRESS-20261029.md)，G3两次来源披露周期尚未通过。当前正式完成集合WU001–038,WU040–041，40/44；S/E为空。本治理不计WU完成。

按Owner要求不重复已完成全量套件。实施者须先建立旧seal→新RC的差异/兼容矩阵，列出代码、schema、policy、config、deployment、运行协议与证据范围；只复用确实未变子系统的实际G1/G2。新差异执行必要定向、安全、分拆恢复、集成及影响到的G2验证，保存真实命令、退出码、skip/xfail与原件hash；旧full仅称基底full，不称新RC完整重测。exactRC/树/部署差异、操作allowlist及证据适用性须由独立审查确认。

## S 以前必须实际通过的最低准入

| 准入项 | 必须有的实际依据 |
| --- | --- |
| 基线与兼容 | V12/V26/V23治理已发布；精确RC、部署/操作清单、G1/G2复用范围及影响差异独审通过。无future PASS占位。 |
| 个人/市场实现 | 安全逐key接受/替代、引用释放与受保护拒删；个人恢复点保留、最新有效业务日市场组件；冻结输出/紧凑摘要保持、缺输入诚实NE。不能仅把retention_days改为1或继续全库备份冒称完成。 |
| 真实本地加密恢复 | 受审测试key真实age包→全新空隔离目录；组合恢复和仅个人降级恢复；业务hash/FK/历史/更正链、合法PRUNED与required/PRESENT意外缺失拒绝；坏包/无key/不支持版本失败。标LOCAL_ONLY，不覆盖运行库。 |
| 持续备份与容量 | 真实启用的获准备份计划、状态与失败路径，包替换只作用市场组件、保留个人恢复点/好包；峰值含密文/临时包/解密与恢复目录，满足4GiB/2GiB/free≥10GiB和既有内存/CPU互斥预算。不是fixture记录或一次手动包代替日常能力。 |
| 可信监测 | 诊断既有UNKNOWN/lease=STALE与实时租约差异，验证clock/采样/新鲜度/权限/DB忙口径；新样本、故障与缺样本不假绿。主机独立于Codex运行，脱敏记录TLS、资源、job/source日期/失败、完整性与备份状态。 |
| 核心HTTPS烟雾 | 真实可信HTTPS登录、会话保持、退出后拒绝旧会话、CSRF正反例；合成账户经UI/API完成核心读取、授权写入和服务重启后持久化，不能用空列表代替非空个人数据验证。 |
| 预算/停止/期限 | 所有活动共同1008MiB/100%，业务992MiB/99%与唯一停止16MiB/1%；实际同一停止闭包覆盖web/scheduler/backup及其他业务。旧七日兼容和一个日历月边界定向验证；S/E一次性绑定且拒绝任意延期。 |
| 精确独审与部署 | 工程/安全/恢复证据、固定root/RC/jobs/sources/次数/时限/恢复点清单、部署配置及普通集成独审通过，实际部署与受审文件hash一致；真实准入事件可核验后才记录S。 |

旧G2不兼容的差异或上述任一未通过均阻断S；不得把监测UNKNOWN改名为健康、将缺工程列成“月内待办”或先延长旧期限。以上是允许开始观察的最低集合，不等于完整G4/G6/G7已通过。

## 月内仍必须关闭的 WU042 验收

最低准入后状态为 `IN_TRIAL_ACCEPTANCE_PENDING`，完成数仍40/44。按实际依赖及安全恢复点安排以下项目，逐项保留PENDING/FAIL及修复；最低准入中已形成的有效子证据可精确复用，不重复同一完整套件，也不能提升为整个阶段PASS。

| 月内项目 | 真实关闭条件 |
| --- | --- |
| 完整TRIAL_G3 | 全部六个已准入代码出现两组确实推进的官方披露业务日期，关联真实估值/风险持久化及日期/coverage/失败证据。旧包、同日重抓、调度次数或经过时间不算推进；未知来源日历继续未知。 |
| 完整TRIAL_G4 | 独立合成副本的完整重启持久化、FK/完整性、current/inflight/superseded/共享body及保护释放/阻断、逐key有界GC与恢复；个人原件/更正链/紧凑证明保持，不以最低烟雾替代完整套件。 |
| 完整TRIAL_G6 | 正常运行与隔离恢复fixture的完整九页工作流，包括策略预览/版本、人工确认/高影响确认、归档、非空历史原件及更正、风险/goal和retention health；技术验收不代签Owner Gate8。 |
| 完整TRIAL_G7 | 完整受控来源/数据库/存储/lease/backup/PRUNING故障矩阵与恢复，含last-good/date、未知/降级、真实停止闭包。故障只作用获准隔离副本/受控源，不锁坏运行库、不向官方制造故障。 |

只有剩余全部真实关闭、最低准入持续有效、独立完成/集成审查通过并普通集成后，WU042才 `INTEGRATED_COMPLETE_TRIAL_PROFILE`、41/44。任何blocked、未观察、多周期不足、unexpected skip或missing oracle均不能称PASS。

## 时间、范围与结束

真实最低准入后运行事件记录不可改写S，E=S按Asia/Shanghai加一个日历月（目标月无同日取月末，保留当地时刻，UTC并记，≤31天）。S前原截止2026-11-04 09:10:56继续有效。启用失败/暂停/空洞如实计入，不以重启、换RC或重做验收重置S。

到E由同一停止执行器停止全部试运行业务，保留数据/日志/好包，提交完成项、失败、真实可用时段与空洞、资源/容量、来源日期、备份恢复及剩余事项报告；即使WU042未完成也暂停，不自动续期、清备份、采购或生产部署。WU039整体/WU043/WU044、formalGate5独立副本、OwnerGate8、生产Gate9和MMA-PREDEPLOY不自动通过。

只限tencent-pam `/home/pamtest/pam-wu040`、pamtest uid1006无sudo、`110.42.240.113`可信HTTPS/现ACL、既有准入来源/请求上限、合成资产、500GB月套餐及原预算，无费用/来源扩展、真实资产或关机。备份/恢复/GC和故障按精确清单串行，禁止直接SQL删库、关闭FK、live覆盖restore、自动migration/VACUUM。旧失败/STOP/基线/证据和`.gpt-codex/**`原样保留。
