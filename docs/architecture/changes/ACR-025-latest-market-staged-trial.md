# ACR-025 — 最新市场代、分拆恢复与分阶段运行

日期：2026-10-29。状态：`CANDIDATE / NOT_PUBLISHED`。  
Architecture V26（前版V25）；配套 Product V12 / Plan V23 / Frontend V4。[UDR-013](../../decisions/UDR-013-wu042-staged-trial-admission.md) / [BCR-012](../../changes/BCR-012-latest-market-staged-trial.md) / [IPCR-022](../../implementation/changes/IPCR-022-wu042-staged-trial.md)。

本变更前瞻替代 ACR-024 的“完整 WU042 先于观察起点”约束，以及 MD-06..08、BR-01..05 中与最新普通输入/分拆恢复冲突的部分。其余来源安全、不可变事实、隔离、lease/PRUNING、完整性和正式生产合同继承；旧正文不重写。经精确独审、普通集成及 manifest 发布后生效，不是已实现证明。

## 1. 数据分类和逐 key 替代

**个人恢复资料**包含账户事实、成本/份额/现金/在途/定投/人工确认、策略版本、估值/风险历史、快照/报告原件与更正链、必要审计及自足紧凑输入证明。其恢复点不因市场更新被淘汰。不得让个人备份持续携带完整旧普通行情库来表面实现“一天行情”。

**普通市场输入**以现有规范化语义 key 为替代单位，至少区分来源/数据种类、标的与份额、币种/单位、报价方向/basis、FX pair/reference type、index variant和约束 scope。保留该 key 最新有效业务日的完整 accepted 代及必要来源/date/hash；fetched_at、全局最新一行或24小时TTL均不能代替。每 key 可有不同最新日期。新代须完成身份/日期/内容/coverage校验，原子发布 current pointer，并验证新市场备份可用，才允许旧代进入清理；同日合法修订保留修订审计后以新完整有效代替换，普通重复抓取不制造新业务日。

失败、空/partial、冲突、节假日、QDII 滞后和未解决日期保持旧 accepted 与原日期。低频身份、合同/conventions、来源定义、日历等保留到兼容替代已接受；不套一天期限。来源准入、SOURCE05严格schema/日期证明和访问预算不放宽，未准入作业继续关闭。

**独立证据**：既有不可变 source-validation 原件、失败/执行/验收审计保留其精确窗口与用途。普通行情不能普遍改挂 SOURCE_VALIDATION、历史 pin 或转目录以规避替代；保护须有真实 owner、scope、所需 row/body 和释放条件，未知继续 fail closed 并报告阻塞，不伪报已达到最新代保留。

## 2. 引用释放和有界清理

个人冻结产物保留输出、当时策略、真实日期、必要来源/单位/版本和紧凑摘要，逐步将其对旧普通行情的长期实体强引用改为可核验紧凑 lineage；实际删除前先验证产物仍可读且哈希不变。精确重算/趋势输入不在时返回 `RECOMPUTE_UNAVAILABLE` / `NOT_EVALUATED`，不重写旧结果、不虚构样本；当前计算若依赖已不在的窗口也须如实 NE。

替代清理仅走受审 retention 服务：解析完整 key/代与保护集合；等 in-flight calculation、read/backup lease、共享 body 引用和仍有效依赖排空；由实际 owner 在同事务协议中释放已结束引用并重查 generations/FK；记录有界 prune intent、执行及恢复状态。新代与好备份先安全可用，旧代后清理，不能出现先删旧再尝试接受新。共享 body 仍有其他有效引用则保留；PRESENT/required 意外缺失仍是完整性失败，合法 PRUNED 明确表示内容已不在。未知、竞争、IO失败或未协调PRUNING保留并报告，不能关闭外键、手工SQL删除或凭磁盘目标强行解除保护。初次清理只在受审专用合成演练根验证后，才按精确运行操作清单执行获准替代。

## 3. 分拆备份及组合/降级恢复

格式显式版本化，区分个人恢复组件与可替换最新市场组件。manifest绑定组件类型、release/schema/格式版本、snapshot cutoff、精确key/accepted代/date、完整文件hash、个人payload/策略/历史/更正链hash、必要低频资料、紧凑lineage、保护/lifecycle及允许缺席的语义。旧全库格式保留可识别的恢复路径；不把旧包重标为新分拆格式，也不为清行情删除旧个人恢复点。

使用一致性 snapshot及受审分拆构建接口生成独立包，lease覆盖 snapshot需要的完整集合直到复制/hash校验完成；分拆不得绕过FK或修改live库。个人包必须自足恢复个人事实、策略、历史和审计。市场包只包含各key最新有效代和恢复必需的当前低频资料，接受新包、验证完成并原子发布后才替换旧普通市场包；失败保留 last-good包。包替换只作用明确属于市场组件的包，不删除个人恢复点、唯一好包或独立验收档案。

恢复先验证版本、hash和兼容性到**全新空隔离目录**，绝不覆盖运行库。提供两条真实路径：

1. 个人组件 + 兼容最新市场组件组合恢复：核验integrity/FK、个人不可变payload/历史/更正链、当前key/date与预期保护，重新建立合法引用，不能用当前行情改写旧报告或宣称旧时点exact replay。
2. 仅个人组件降级恢复：个人历史仍可读可核验，缺市场数据明确为MISSING/NE；若确有可验证last-good才显示STALE与原日期。不得把预期缺席当完整市场恢复，也不得将PRESENT/required意外缺失降格为合法缺席。

恢复环境清session、禁scheduler/collectors/backup发布、清临时lease/activation并保持隔离；这些允许sanitize差异逐项列出，以业务不可变hash证明保持，不能要求sanitize后DB字节相同或静默忽略业务差异。真实age加密/解密、新目录恢复、无key/坏包/不支持版本/缺required内容拒绝须有证据；测试私钥只在获准恢复窗口使用并撤回，不用formal key。本地结果仍 `LOCAL_ONLY / NO_INDEPENDENT_FAILURE_DOMAIN`。

## 4. 最低运行准入与观测闭包

`NON_PRODUCTION_STAGED_TRIAL_V2` 绑定精确RC、授权、root、operation/deployment manifest和一次性实际S/E。最低准入必须实际验证分拆备份/上述恢复、持续备份计划与容量、核心HTTPS认证/CSRF/读写/重启持久化、可信monitor、预算和统一停止。旧G1/G2只按差异兼容矩阵复用未变子系统；触及schema、retention、backup、monitor、stop、profile的部分做必要定向重验，不能继承不兼容证据。既有 `UNKNOWN/lease=STALE` 先查清clock/样本新鲜度/lease时间语义，验证后再声称健康；缺样本、DB忙、权限失败和整机失联仍诚实UNKNOWN。

持续备份不是只在fixture中插记录：须有真实获准调度、上次成功/失败和恢复测试状态、峰值空间/包替换策略、容量预检、失败保留好包及业务互斥。加密/解密/临时包/恢复目录/日志全部计入容量；不靠未经授权删除个人恢复点腾空间。监测独立于Codex，记录脱敏TLS/资源/磁盘/job与来源日期/失败、备份与完整性；不含资产值、raw或秘密。同机monitor不自证整机故障覆盖，不增外发通道。

仍限 `/home/pamtest/pam-wu040`、pamtest uid1006无sudo、可信HTTPS `110.42.240.113`/现ACL、已准入来源、合成资产和500GB月套餐。全部活动含monitor/临时作业≤1008MiB/单CPU100%；业务共同992MiB/99%，唯一停止执行器16MiB/1%在外；code/runtime≤4GiB、private≤2GiB、free≥10GiB。备份/恢复与worker互斥借用既有预算。到期、budget/integrity/授权关键失败由同一停止闭包停web、scheduler、backup worker及其他业务单位；不得只关页面。无新增费用/来源/真实资产/关机、无运行库覆盖restore或自动migration/VACUUM。

S前原2026-11-04 09:10:56（Asia/Shanghai）截止有效。最低准入及独审通过后真实运行才写一次S，E为当地加一个日历月（无同日取月末，≤31天，记录UTC）。完整G3/G4/G6/G7在月内真实执行；E无论是否通过都统一停止、报告、暂停。正式Gate5/8/9、MMA-PREDEPLOY和其他WU不由本架构解除。
