## WU042 主干工程事实层（2026-10-29，非准入声明）

本次追加事实层不改冻结 Plan23 正文及原条件。受审源码候选为 Work `d7d3851e846056bd2d3b33f656498f292cdd466a` / tree `153b9a7d12f162d4ecfce28f6cace20d1f22ff9b`；原全量基底 feeccbd/cf0ecafd 加本轮必要定向/源码独审，不能称新 RC 全量重测。整体审查唯一 P2 已复审闭合；其后隔离连接及两模板自然排空分别独审。具体原件 SHA256、限定验证、真实停机/Owner 恢复及未完成项见 [v2-core-delta.json](evidence/WU-042/v2-core-delta.json)。

**MMA-PREDEPLOY/最低现场准入仍 NOT_PASSED；WU042 IN_TRIAL_ACCEPTANCE_PENDING、40/44、S/E=null。** 新 RC 的真实 age、监测、核心 HTTPS/重启/停止闭包及独立集成仍须完成后才起月。自动原文清理保持关闭，G3/full G4/G6/G7 月内逐项验收。该事实层自身提交/远端结果由仓库外事后回执记录，不预报未来 SHA。

---

## V23 受审执行设计与计划

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/superpowers/specs/2026-10-29-wu042-staged-trial-latest-market-design.md` | `9495d8cc24cfa9e3cd7f877563a3a8a98a01e287` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/superpowers/plans/2026-10-29-wu042-staged-trial-latest-market.md` | `5bc4d689ea9c9d3bc7791ec291d09bcfb097ee9c` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |

这些是受审工程执行合同，不替代独立运行回执。

---

# IMPLEMENTATION_PLAN_V23 冻结发布

`IMPLEMENTATION_PLAN_V23=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`

2026-10-29：UDR012/UDR013、BCR012、ACR025、IPCR022按Owner“先调整已经冻结WU42，再按新方案执行”的明确授权前瞻生效。Product12/Architecture26/Plan23，Frontend4与79需求/44WU/100边保持。旧正文/基线/失败完整继承，以下旧时点记录不覆盖本段。

受审Work `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` / tree `520c472ae5af59c47ee1bb562723749dce30d338`，普通main工程merge `dcfb3c592edb789aeca427399d1f44837ee547c9` 的完整树相等；三方面最终独审PASS/0P1/P2，原JSON SHA256：product `e1b7b807cce38a6e3863246ab71c20fc93ea229dd747246d46492f458ff39fbf`、architecture `d9aa44eb3eaa55d6e7a1a4252ff8e0b25c6320196edc2edaee657f2d119e0211`、plan `4e181d4f59a9db9ef682162009f915d3696a4b33dd038b7f748c7ff165c8c4dc`。此为已发生的治理集成，不是实际runtime准入。

V2先实际完成最低备份恢复、持续备份/容量、可信监测、核心HTTPS、G1/G2差异兼容、预算/唯一停止/日历月及独立集成，才记录一次S/E；G3两轮真实日期和完整G4/G6/G7移入月内，保持PENDING至真实关闭。WU042仍未完成、40/44、S/E=null；只有所有验收真实闭合/独审/集成才41/44。个人恢复点保留，普通采集备份按key最新有效业务日成功替代；目前实现仍PENDING，未改主机/运行配置/数据/包或执行清理。

Owner不重复全量要求前瞻替代本次冲突条款：feeccbd/cf0ecafd full是基底证据，新RC作必要差异定向/安全/恢复/集成并独审，不称新RC全量重测。原期限2026-11-04 09:10:56 Asia/Shanghai在S前有效；真实S后E=本地加一日历月<=31日，到E停止/report/pause。正式独立副本Gate5、OwnerGate8、生产Gate9和WU039/043/044保持原门槛，无新增费用/来源/真实资产/关机。

下面固定本版delta的既存Work/blob。未变规范从 `daead9494b5223298a2783eaf1365b61832bbb34` 的上一manifest继承；新MMA仅允许追加已列明的publication/runtime/progress事实层，表中yaml正文绑定不被误作当前文件完全相等。此次metadata自己的精确SHA/独审/merge/push/fresh远端结果由仓库外 `D:/Asset Manage/wu041-wu042-trial-20261028/wu042/v2/governance-publication-return.json` 事后记录，不预报自身SHA。

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/implementation/WORK_UNITS.md` | `c44faf948ac23585c324b99f11105a99e79b7d21` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/implementation/DEPENDENCY_GRAPH.md` | `e2df1c0e6587770c8c18d50373544d1f77e70844` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/implementation/TEST_GATES.md` | `25c2a8f8a09a5880e6d538e2cf03c9a33e0f77ba` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/implementation/USER_DECISIONS.md` | `5d1891c6de3f2d53db357769c29b8de486f8cfbf` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/implementation/REQUIREMENT_MAPPING.md` | `06bc96a7b2d0870622914ae7a9fb4b177c434628` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/implementation/LOCAL_ACCEPTANCE_PLAN.md` | `055a26aea4d95058e2f1abcc11dd8f1b1acc887c` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/implementation/changes/IPCR-022-wu042-staged-trial.md` | `91f9b795bb72142d46afa1487bef4a12f52b9911` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |

---

## 2026-10-29 WU041 trial-profile 完成事实层

本段对应MMA顶层 `wu041_wu042_trial_completion_publication`，仅追加已发生的完成事实。WU041=`INTEGRATED_COMPLETE_TRIAL_PROFILE`，**40/44（90.91%）**，完成集合WU001–WU038,WU040–WU041。唯一受测source `feeccbd05abd3bd9e07c94e6c157a025b12b6048`、execution `cf0ecafd-3cda-4e92-8cf0-0310c54c16d0` 的完整自动报告通过，独立完成评审PASS0/specPASS/qualityPASS、0P1/P2；普通工程merge `998452def83c5bdb7dcac3ed660a364e1ec4f34d` 的完整tree `855de0b773215a822f6dfc4985e5137e272b6591` 与受测候选相同。证据、hash、八项既有裁定和限制见 [WU041完成记录](../work-units/WU041-COMPLETION-20261029.md)。

Product V11 / Architecture V25 / Plan V22 / Frontend V4及79需求/44WU/100边不变。WU042实际trial验收未执行；S/E为空、一个月NOT_STARTED。WU039整体/WU043/WU044未完成；正式Gate1 NOT_CLAIMED、Gate5 BLOCKED_INDEPENDENT_COPY、Gate8 OWNER_ONLY_UNCLAIMED、Gate9 PRODUCTION_NOT_AUTHORIZED、MMA-PREDEPLOY NOT_PASSED，正式Gate6/7不宣称通过。实际Linux保持旧WU040 profile及原到期；本轮无WU042 activation。历史失败/真实guard停止恢复事件保留，不声明持续无中断或生产资格。

本metadata没有在自身新SHA重跑全套；代码/测试等价seal及实际后续publication审查、普通merge/push、fresh远端结果由root在仓库外事后记录：`D:/Asset Manage/wu041-wu042-trial-20261028/wu041-completion-publication-return.json`。不预报自身SHA或未来结果。下方原规范、blob表与历史状态完整保留，不新建baseline。

---

# IMPLEMENTATION_PLAN_V22 冻结清单

## 2026-10-28 WU041/WU042 非生产trial与一个日历月观察治理发布

`IMPLEMENTATION_PLAN_V22=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；前版IMPLEMENTATION_PLAN_V21及历史规范继承。配套ProductV11/BCR011、ArchitectureV25/ACR024、PlanV22/IPCR021、UDR011，FrontendV4不变。Owner已明确选择trial-profile收口041/042、月末再逐项独立备份/用户验收/生产授权。

受审Work `95e0a7df6afb9e43e369148a2933e96b120bf5c0` / tree `d45f843255a28dab567503d77a2d999e07762663` 经普通no-ff merge `a4bd6570cb8947c357a5220934315f0dd5c0a9d5` 集成本地main，parents为 `99e07c967917b9f6571ea59852955caa0729b9da` / Work，完整tree相同；三类独立治理审查PASS/0。当前仍39/44，工程与trial验收尚待完成，一个月未起算。真实trial验收/审查/集成后分别按profile计40/41of44，不表示formalGate1–9通过。正式Gate5仍BLOCKED_INDEPENDENT_COPY，WU039/043/044及生产/MMA-PREDEPLOY不因政策发布而完成。

真实S在两个trial验收完成后按Owner本次预授权记录，E=S在Asia/Shanghai加一个日历月；当前S/E为空，不从治理/自动化时间起算。旧7日profile兼容、资源/来源/隐私与操作范围约束、所有实际工程和多周期/故障/恢复证据要求见受审正文。79/primary、44WU、100边、FrontendV4与业务规则不变。

本表仅新规范delta，不自引用manifest；未变规范按前版及 `99e07c967917b9f6571ea59852955caa0729b9da:docs/implementation/IMPLEMENTATION_MANIFEST.md` 继承。spec/三实施计划为受审执行设计，计划澄清不默改冻结合同。MMA以后仅允许明确publication/reconciliation事实层，不用旧map假称实际新部署。

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/implementation/WORK_UNITS.md` | `92b56a6d748a95caf57164f26668a8df95415591` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/implementation/DEPENDENCY_GRAPH.md` | `ef1ef5a25746e855b8511ad549633d901681c04c` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/implementation/TEST_GATES.md` | `0cd816a3bb6e7b3b50cc5b530c3c57f787805897` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/implementation/USER_DECISIONS.md` | `09f131aefa61c09db7db7cd45e6e6ded29c4e0c9` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/implementation/REQUIREMENT_MAPPING.md` | `e22e239f0ed30426ed3933025001285d9379aa60` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/implementation/changes/IPCR-021-one-month-nonproduction-trial.md` | `1aac26379707b7b3bffb25b71ecb6d4063cc0d30` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |

本publication不预报自身SHA、后续独立审查和push结果；实际后续回执见 `D:/Asset Manage/wu041-wu042-trial-20261028/governance-publication-return.json`。

---

# IMPLEMENTATION_PLAN_V21 冻结清单

## 2026-10-28 WU040 Phase1完成准入正式治理发布（本地，远端待核验）

`IMPLEMENTATION_PLAN_V21=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；前版`IMPLEMENTATION_PLAN_V20`及历史清单原样继承。配套Product V10/BCR-010、Architecture V24/ACR-023、Plan V21/IPCR-020与UDR-010，Frontend V4不变。

精确受审正文Work `25d392fd685d322447cdfc5f1b871bb4431c0c30` / tree `13bba47fffc79a1d19b03436d9f1e8dae37840a4`；普通no-ff merge `0e91cd7a703958a0f9ae9a4e9a209c94b93cdfd7`，parents `4b2f02acedfb298d8fd0c3c2654a6f71823df41f` / Work，merge tree与Work相同，17个受审文件blob一致。Product、Architecture/security、Plan/DAG审查均PASS/0实质发现，回执及SHA见`D:/Asset Manage/wu040-completion-20261028/`。

仅WU039→WU040边对WU040的完成准入改为Phase1已受审集成足够；WU040自身工程/验收/审查/普通集成仍必须完成。当前仍38/44，WU039整体未完成；WU040完成后才可为WU001–038加WU040、39/44。79需求/primary、44WU、100边不变。

不豁免WU041完整RC/完整功能与前置/79正反例/A–T，不自动开始或通过正式Gate1。Gate5仍BLOCKED_INDEPENDENT_COPY，Gate8用户本人、MMA-PREDEPLOY和独立Gate9生产授权保持。无来源/scheduler/业务GC/真实备份恢复/费用或期限扩展。

下表仅绑定新delta正文，不自引用manifest；未改正文按前版冻结清单继承。旧完整manifest可在`4b2f02acedfb298d8fd0c3c2654a6f71823df41f:docs/implementation/IMPLEMENTATION_MANIFEST.md`读取。MMA后续允许的publication/reconciliation层仅记录实际事实与等价证明，不改本次受审规范。

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/implementation/WORK_UNITS.md` | `0ded356c99fd1dc4b9a9b45c29832dbe961240b2` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/implementation/DEPENDENCY_GRAPH.md` | `0395a40c41e28ac64fa9653711c6342376af324b` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/implementation/TEST_GATES.md` | `1774a3b9041fa53fdeb4ea1b36713b5b829ff224` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/implementation/USER_DECISIONS.md` | `e38378b6dacaa33d6593b730712f82ade4ad4e58` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/implementation/REQUIREMENT_MAPPING.md` | `2156194aa1bd1810d41b3018e8a1e0c8f1efe95f` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/implementation/changes/IPCR-020-wu040-phase1-completion.md` | `45ea788f9aa16da0777289bc4848241c0218c756` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |

本metadata提交不预报自身SHA、独立publication审查或未来push结果；待竞争检查、普通main push与fresh远端核验后，以仓库外`governance-publication-return.json`为REMOTE_PUBLISHED依据。

---

# IMPLEMENTATION_PLAN_V20 冻结清单

## 2026-10-26 IPCR-019 / Plan V20 正式治理发布

`IMPLEMENTATION_PLAN_V20=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；`IPCR019_STATUS=REVIEWED_PUBLISHED`。配套 Product V9/BCR-009、Architecture V23/ACR-022、UDR-002 Phase 1 本地过渡政策生效；下方 V20 候选 blob 表成为正式正文绑定，V19、旧 STOP 和历史时点文字保留。Owner 授权 exact candidate `869b36def6c047ed7cbc97da78c996a53be2730e`；ordinary no-ff merge `6feb0d3ede055c79159ea6b84c2004a062c62d8b` parents 为 `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83` / exact candidate，完整 tree `ed272887068a1f900d3e0b2ba039a2d3caedcf91` 相等。

WU039 Phase 1 代码尚未实施；未来须另获实施授权、通过定向测试/独立审查且正式集成后，才可记 `PHASE1_IMPLEMENTED_REVIEWED_LOCAL_ONLY`，仍不计 `INTEGRATED_COMPLETE`。独立加密副本与从独立介质取回恢复仍属 Phase 2 完整义务。WU040 仍未实施，受限非生产准入须 Phase 1 受审集成并另获 WU040/测试部署/具体操作授权；原 WU039→WU040 直接依赖保留。Gate5 仍 `BLOCKED_INDEPENDENT_COPY`，Gate6–9 不能正式 PASS，WU044 无生产授权。79 requirements /44 WUs /100 direct edges /完成 WU001–WU038 /进度 38/44 不变。

本 commit 创作时 `REMOTE_PUBLICATION_PENDING`；fresh publication review、远端竞争检查、普通 main push 与 fresh 验证未在本文预报，实际证明写于仓库外 `D:/Asset Manage/udr002-phased-local-backup-final-integration-20261026/owner-return.json`。

## 2026-10-26 IPCR-019 / Plan V20 分阶段准入治理候选

`IMPLEMENTATION_PLAN_V20=CANDIDATE_NOT_PUBLISHED`；published predecessor `IMPLEMENTATION_PLAN_V19=FROZEN/PUBLISHED`。Exact base main `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`；候选分支 `governance/udr002-phased-local-backup-20261026`。配套 Product V9/BCR-009、Architecture V23/ACR-022、UDR-002；当前已发布 V19 和旧清单保留。WU001–WU038 仍为唯一已完成集合，79 requirements /44 WUs /100 direct DAG edges 不变。

| 候选正文 | Git blob SHA |
| --- | --- |
| [USER_DECISIONS.md](USER_DECISIONS.md) | `2cb6a93cfa013c598883479ed2cad6a7d34f7a1f` |
| [WORK_UNITS.md](WORK_UNITS.md) | `deca921b210adaca7fa15a66fec05dbeeb4ec4f4` |
| [TEST_GATES.md](TEST_GATES.md) | `7736604d363c7465bebbf5f41aaa9d820dd281e7` |
| [DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `c7e2b189f2bf9984469790d393ff14e6350a8d4a` |
| [IPCR-019](changes/IPCR-019-phased-local-backup-admission.md) | `fee0d4a7d9fdadfc9a771a95a2687c95f050f0af` |

本表不自引用 manifest。Phase 1 本地包可成为受审阶段成果但不增加 38/44；WU039 完整义务、WU039→WU040 正式依赖与 Gate1–9 不被阶段例外消除。尚无 WU039 runtime 授权或 Linux Gate PASS；本候选需 fresh exact 独立审查和 Owner 正式集成。

## 2026-10-26 IPCR-018 / Plan V19 正式治理发布

`IMPLEMENTATION_PLAN_V19=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；`IPCR018_STATUS=REVIEWED_PUBLISHED`。Product V8/BCR008、Architecture V22/ACR021 同步发布；Frontend V4 不变。下方 Plan V19 candidate inventory 所列 8 份正文 blob/source 绑定在本次发布中生效；V18 和旧 STOP 历史完整保留。WU001–WU038 仍为已集成集合，79 requirements / 44 WUs / 100 direct DAG edges 不变。

Owner 已授权对 exact reviewed candidate `e29855bc2029b0da28bffb6700773d49d88643d5` 正式集成与治理发布；ordinary no-ff merge `b574e8b0ee04a738052ad6695a315aa85bb0e469` 的 parents 依次为 `dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a` / `e29855bc2029b0da28bffb6700773d49d88643d5`，merge tree `092c5d1ac878787e2388a2def2ee3e7b8d3a4b89` 与 reviewed candidate 完全相同。26 个受审变更文件及 21 份 candidate body blob 在 merge 中完全等价；正文不因 publication 改写。

原候选外部目录只有汇总 owner-return；前次证据缺口及 STOP 保留于 `D:/Asset Manage/linux-first-governance-final-integration-20261026/owner-return.json`。本轮从 Codex 完成的独立审查会话日志恢复三类原始回执，并完成三份独立补充审查，原始/新证据路径与 SHA-256 见 `D:/Asset Manage/linux-first-governance-recovery-20261026/evidence-recovery.json`。`CURRENT_INTEGRATION_REVIEW_GATE=PASS`；这不追认缺失的原始外部回执文件，也不删除前次 STOP。

本 publication commit 创作时仅为本地正式治理发布，`REMOTE_PUBLICATION_PENDING`；fresh 独立状态审查、推送前远端竞争检查、普通 main push 和远端核验完成后，才依据仓库外 owner-return 宣称 REMOTE_PUBLISHED。候选段和更早历史段保留其创作时点语义，不覆盖本最新发布状态。治理发布不表示 Linux 测试环境已建设、Gate1–9 已通过、WU039–WU044 已实施或生产部署已获授权。

## 2026-10-26 Plan V19 / IPCR-018 Linux-first 候选（未发布）

`IMPLEMENTATION_PLAN_V19=CANDIDATE_NOT_PUBLISHED`；`IPCR018_STATUS=PENDING_INDEPENDENT_REVIEW_AND_OWNER_PUBLICATION`。已发布权威仍为 Plan V18；下方 V18/历史记录、失败和 STOP 完整保留。配套 Product V8/BCR008、Architecture V22/ACR021 同为候选，Frontend V4 不变。Owner 本轮仅授权治理候选和分支普通推送，不授权 WU039–WU044 runtime 或正式 production release。

Base `origin/main=dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a`；精确初始正文 Work Commit `494bb0c7d0491a3015d2bb28c5a23a673313fc75`；审查修复 Work Commit `80243150563735173691743ba0b76022719ccebd`；需求与索引对齐 Work Commit `9a15625c7adc77fff8d96b2229b152ae0866a2b0`。WU001–WU038 已集成，WU039–WU044 尚未实施/验收，Gate1–9 未因候选而 PASS。79 requirements / 44 WUs / 100 direct edges 保持。

| Candidate Implementation body | Git blob | Source commit |
| --- | --- | --- |
| [README.md](README.md) | `3da70748e25220cdf9b59ae20dd6a92c77d4b9bc` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [WORK_UNITS.md](WORK_UNITS.md) | `6292495bbaed4c7f65d494893dc27b58768f3d76` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `b0ea8d837bef6fb4f20e18019b63e287ea6cb500` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [TEST_GATES.md](TEST_GATES.md) | `fef6153e53b00d205980445b6e62d10b8d5fce04` | `80243150563735173691743ba0b76022719ccebd` |
| [LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `ebd1db78850d3e56dcf8d3e94845518c90a859f4` | `80243150563735173691743ba0b76022719ccebd` |
| [USER_DECISIONS.md](USER_DECISIONS.md) | `35ce026e4bfbfbc31e507a56d18c01f06891e541` | `80243150563735173691743ba0b76022719ccebd` |
| [DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `e754e10c8384e183a473cc348e3d80acb13a5ae6` | `80243150563735173691743ba0b76022719ccebd` |
| [IPCR-018](changes/IPCR-018-linux-server-first-testing.md) | `974d73da0154c391d65a99a2b7a9b792a486a5a4` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |

本表是候选 delta inventory；旧 Plan V18 frozen inventory 和 immutable Git 引用继续保留。WU039–044 的 future sequence、Gate1 独立自动化、Gate2–7 Linux 实测、Gate8 用户签署和 Gate9 正式生产许可见 IPCR018；不新增 WU 或边。

## 2026-10-24 ACR-020 / IPCR-017 最新权威发布 — Durable API Mutation Idempotency

`IMPLEMENTATION_PLAN_V18=FROZEN/PUBLISHED`；`IPCR017_STATUS=REVIEWED_PUBLISHED`。Architecture V21 / ACR020 同步 FROZEN/PUBLISHED / REVIEWED_PUBLISHED。predecessor V17 完整保留于下方及 `d6d4928aeea4a765a50d7df062258f4ac5c65f56:docs/implementation/IMPLEMENTATION_MANIFEST.md` 的 immutable Git 引用。

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`；`MANUAL_GIT_GOVERNANCE`。Owner 明确授权本次 FINAL GOVERNANCE PUBLICATION + FORMAL INTEGRATION；授权 scope 与原指令 SHA256 见 `D:/Asset Manage/acr020-ipcr017-publication-20261024/owner-authorization-scope.json`。封存 `.gpt-codex` 不改。

`BASE_MAIN=d6d4928aeea4a765a50d7df062258f4ac5c65f56`；`REVIEWED_GOVERNANCE_CANDIDATE=81143fe23360e89b6214adc5991167f446e47213`；candidate branch=`governance-wu026-durable-idempotency-20261024`；actual `GOVERNANCE_MERGE_COMMIT=d1b40105894a96d4d79b32751a966ac63204cb5c`，parents 顺序为 BASE_MAIN / reviewed candidate，普通 no-ff、无冲突。merge complete tree=`a3af0641363ea875982ed52c761cf9a3e0c32305` 与 candidate 完全相等；5份受审正文 blobs 均精确相等。

本独立 publication/status commit 仅修改 Architecture manifest、Implementation manifest、DEVELOPMENT_STATUS 及 MD/YAML 两份 machine map；不改 ACR020/IPCR017/DB/API/WU026 的受审正文。正文中的 CANDIDATE / NOT PUBLISHED、BLOCKED 与旧测试策略保留作者时点；当前发布状态、eligibility 与本轮明确的高风险测试例外由本最新 overlay 前瞻生效。旧 FAIL/STOP 和全部原证据不删除、不改写。

创作时 `REMOTE_PUBLICATION_PENDING`，不预写自身 status SHA、fresh publication review 或 push 成功。actual status commit 须经 fresh review（同时核对 actual merge）PASS / 0 material findings，再 fresh fetch 确认 origin/main 仍 BASE_MAIN，才普通 push main；其后 fresh fetch 与直接 remote refs 确认 local main=origin/main=actual status HEAD、remote governance branch 仍 exact candidate、Git clean，方为 REMOTE_PUBLISHED。实际 SHA/review/push/remote 回执事后写 `D:/Asset Manage/acr020-ipcr017-publication-20261024/owner-return.json`，不为未来自身 SHA 重写已审 metadata。

### Exact frozen body delta

| Frozen body | Candidate Git blob | Source content commit |
| --- | --- | --- |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `471bf3e6127166d7379f11740154a4cff5664714` | `81143fe23360e89b6214adc5991167f446e47213` |
| [docs/implementation/changes/IPCR-017-durable-api-mutation-idempotency.md](changes/IPCR-017-durable-api-mutation-idempotency.md) | `8726c1051fa16ddb1059d4ff9408a76ffee3809f` | `81143fe23360e89b6214adc5991167f446e47213` |

其余 Plan frozen bodies 和 immutable source commit/blob 继承 predecessor V17 完整 inventory；不改 DEPENDENCY_GRAPH、REQUIREMENT_MAPPING 或 TEST_GATES。受审 WORK_UNITS 的 candidate/blocked行保持 exact blob，由本最新发布状态及DEVELOPMENT_STATUS前瞻覆盖；其余43个WU正文不改，WU026前置不变。

### Future implementation order — 全部 PLANNED_NOT_IMPLEMENTED

1. shared core ApiMutationReceipt model。
2. 一个 forward core migration（编号依未来 graph），无 history key/hash字段。
3. shared idempotency service。
4. WU023 transaction-aware amendment primitive，保留 existing standalone run_short_write wrapper。
5. 先证明 standalone WU023 wrapper / 原 domain 行为完全回归，再进入 history API。
6. WU026 history read / amendment APIs，复用既有 HistoryView/preview/chain/evidence规则。
7. crash/concurrency/idempotency/restart 与 WU026 targeted/dependency/security tests。
8. fresh independent whole-runtime-candidate review；其后执行下述一次 high-risk full backend。
9. exact runtime implementation candidate 回执。
10. Owner另行决定普通integration；本publication不提前实施或集成runtime。

正式架构为 `DURABLE_SHARED_API_MUTATION_RECEIPT + TRANSACTION_AWARE_DOMAIN_MUTATION_PRIMITIVE`：CORE-owned `ApiMutationReceipt`，immutable、成功结果唯一 `(owner, mutation_kind, idempotency_key)`，canonical semantic request SHA256、typed exact result UUID + immutable amendment manifest_hash。future single outer run_short_write 内完成 receipt lookup → amendment in-transaction primitive → receipt creation，同一 BEGIN IMMEDIATE commit/rollback；旧 WU023 standalone wrappers 行为不变，禁止 nested root / on_commit / 跨事务补写。

same key/same semantic request exact replay，different request409；root commit前无本次receipt/amendment，commit后response丢失/重启从durable receipt replay。replay仍当前owner auth/session/CSRF，首次写入仍独立验证base/domain token/preview/session-bound challenge，不能以receipt/key替代；成功retry先识别receipt，不因旧base/challenge过期抹除成功证明。session/cache/memory、signed-token-only、CoreAudit及账户/策略/job私有ledger替代均禁止。receipt不保存request/response body、cookie/session/CSRF/challenge secret、金融敏感payload或任意metadata JSON。

`NEW_HISTORY_SCHEMA=NO`；`NEW_CORE_SCHEMA=YES`、`FUTURE_CORE_MIGRATION_REQUIRED=YES`仅为未来实施合同。本轮 `API_MUTATION_RECEIPT_RUNTIME_IMPLEMENTED=NO`、`CORE_MIGRATION_CREATED=NO`、`MIGRATIONS_EXECUTED=NO`；不把 planned model/primitive/API 标为现存runtime。WU023_PUBLIC_DOMAIN_CONTRACT_CHANGED=NO，NESTED_ROOT_TRANSACTION_ALLOWED=NO。

本轮仅 docs/governance publication：`BACKEND_TESTS_RERUN=NO_DOCS_ONLY_PUBLICATION`、`FULL_BACKEND_RUN=NO`、`MIGRATION_TESTS_RUN=NO`；未创建/执行 migration，未启 scheduler，未执行 real source request，未开始 WU026/WU027 runtime。

**Owner 本次明确 supersede 旧 WU026 standalone-full 延后策略：** `WU026_RUNTIME_FULL_BACKEND_REQUIRED=YES_DUE_TO_CORE_SCHEMA_AND_TRANSACTION_CHANGE`。未来 WU026 因 core schema / transaction composition / high-impact write primitive 属 HIGH_RISK；完成 targeted + dependency cone + crash/idempotency/concurrency + fresh independent review 后，在 exact runtime candidate 运行一次 fresh full backend；本轮不运行。`API_CLUSTER_FULL_GATE=PENDING_UNTIL_WU027_EXACT_CANDIDATE` 继续保留；到 WU027 时是否重复 complete backend，依据 WU026 exact full evidence 与 WU027 实际 scope 再判断，不预先豁免也不无条件重复。这是高风险例外，不恢复每 WU full。受审 IPCR017 §8 和旧 overlays 中的 standalone-full deferred 文字仅其原时点，由本发布决定覆盖，不修改原 blob。

Product=`PRODUCT_BASELINE_V7`、Frontend=`FRONTEND_BASELINE_V4` 均 UNCHANGED；NO_PRODUCT_SEMANTICS_CHANGE=YES、NO_FRONTEND_CHANGE=YES、NO_BCR_REQUIRED=YES。重新机器核对 79 requirements / 44 WUs / 100 direct DAG edges，WU026 predecessors 仍 WU023/WU024，无新增ID、WU或edge；PROJECT_PROGRESS=28/44，不因治理发布增加 completed WU。

ACR020/IPCR017 已发布，架构阻塞正式关闭：原 `STOP_WU026_DURABLE_IDEMPOTENCY_GAP` 的证据保留，`ROOT_STOP_CLOSURE=CLOSED_BY_PUBLISHED_ACR020_IPCR017`；这仅关闭 architecture blocker，runtime 缺口尚未实施。WU026_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU027_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER。主线仍 WU026 → WU027，publication 不授权 runtime；完成后 STOP，NEXT_ACTION=RETURN_TO_OWNER_FOR_WU026_RUNTIME_IMPLEMENTATION_DECISION。

原三审均为 `81143fe23360e89b6214adc5991167f446e47213` / PASS_0_MATERIAL_FINDINGS；原报告SHA与实际证据核验见 Architecture manifest 和仓库外candidate-evidence-check.json。本轮actual merge/status须另做fresh publication review，不继承原代码/文档审查来预称publication review已PASS。

---

## 历史 published predecessor — 以下保留 V17 及更早原始正文

# IMPLEMENTATION_PLAN_V17 冻结清单

## 2026-10-22 最新权威状态 — SOURCE05 exact newIssue strict-v2治理发布与validator准入

Local publication: IMPLEMENTATION_PLAN_V17=FROZEN/PUBLISHED；创作时REMOTE_PUBLICATION_PENDING，fresh remote equality后按条件收口REMOTE_PUBLISHED。
Change record: IPCR-016=REVIEWED/PUBLISHED（状态键 IPCR016=REVIEWED_PUBLISHED）。Exact reviewed正文中CANDIDATE/NOT PUBLISHED及旧停止点保留作者时点，当前生效状态由本节及DEVELOPMENT_STATUS表达，不改已审正文。predecessor IMPLEMENTATION_PLAN_V16完整保留于下方及 afb0bd238e14b01ad6617cad643a9aa201e4bab2:docs/implementation/IMPLEMENTATION_MANIFEST.md。

Repository: xqc2098948451-byte/Personal-Asset-Management / ID 1403500640；MANUAL_GIT_GOVERNANCE。Owner本轮明确授权SOURCE05 STRICT-V2 FINAL INTEGRATION + FORMAL ADMISSION；规范化授权scope见 D:/Asset Manage/source05-strict-v2-final-admission-20261022/owner-authorization-scope.json。封存Framework不作为当前执行门禁。

BASE_MAIN=afb0bd238e14b01ad6617cad643a9aa201e4bab2；exact reviewed candidate=946ce70af61ed08a2cf678ebe79bb77099588dbe；branch=source05-strict-v2-newissue-candidate-20261022。Ordinary no-ff merge=2a226cb5e62dcbac716c03afe0646a6d52ac6e9d，parents依次为BASE/candidate，无conflict。merge完整树=b7f4eff19241b8d4b3c7ce9b38c83afe9f7f9426与candidate完全相等；backend=7766eb02cc65122755e7c8acfc9194d2d544f915、tests=b89d6bfb576836eb4990328260a5bd0351da11f6亦exact equal。

本独立publication/admission metadata commit只改Architecture manifest、Implementation manifest、DEVELOPMENT_STATUS及两份machine map共五份文件；reviewed ACR019/IPCR016/结构metadata、全部runtime/tests、其他治理正文不改。publication自身SHA由实际Git历史和 D:/Asset Manage/source05-strict-v2-final-admission-20261022/owner-return.json 绑定，不预写未来自身SHA或fresh review/push成功。

原fresh independent security review覆盖全部15个candidate文件（含ACR/IPCR/结构metadata），PASS/0 material，report SHA256=34b01051f54b2fe6e86f36334a23379ad30f41ddaa006eb8f1c2993c60c9d6d8。Targeted670/670 PASS及full2584 collected/2581 passed/0 failed/0 errors/3既有Windows PowerShell entrypoint skips/exit0均来自同一candidate，原始回执哈希已复核。本轮TARGETED_RERUN=NO_EXACT_TREE_EQUIVALENCE；FULL_BACKEND_RERUN=NO_EXACT_TREE_EQUIVALENCE；SECURITY_REVIEW_RERUN=NO_RUNTIME_CHANGE。前次invalid full=1/MISSING_GIT_CONTEXT历史及全部旧FAIL/STOP证据保留，不计valid gate、不覆盖删除。

创作时REMOTE_PUBLICATION_PENDING。只有actual metadata HEAD的fresh admission/status review PASS/0 material、fresh fetch确认origin/main仍BASE、普通push main成功，其后fresh fetch证明local main=origin/main=actual metadata HEAD、remote candidate仍exact candidate且clean，当前权威remote状态才为REMOTE_PUBLISHED。真实head/review/race/push/fetch回执写入仓库外owner-return；不为未来自身SHA再改写已审正文。

Aligned: PRODUCT_BASELINE_V7 / FRONTEND_BASELINE_V4均UNCHANGED；ARCHITECTURE_BASELINE_V20 / IMPLEMENTATION_PLAN_V17本轮发布。无BCR/Product semantics/Frontend/WU DAG变更；79 requirements/44 WU/100 direct edges/21 completed保持。strict-v2独立准入不等于newIssue business admission、整体SOURCE05 PASS、WU017、live或部署授权。


### Exact frozen body inventory

继承predecessor完整冻结正文及各自已存在的immutable source content commit，新增精确candidate正文。INHERITED不重述后续runtime metadata overlay全字节；旧frozen machine map核心blob/source locator保持，实际map overlay分层由本轮actual metadata HEAD fresh admission/status review封口。新增元数据不包含任何sensitive field value。

| Path | Git blob SHA | Classification | Source content commit |
| --- | --- | --- | --- |
| [docs/implementation/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `e5c3de167fe7dbdbf841269354ae88062251c41f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `ca75944d30db87d847e4f9af79dc8a7dadbbcecf` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/README.md](README.md) | `24cd4772a577a43eedb3434c399107459bf85ce1` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `72181557b984a14eaae483935b37c6fc31fbe589` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/TEST_GATES.md](TEST_GATES.md) | `48eafa087a7547c1c26e3a52b827f56fa687c0ca` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/USER_DECISIONS.md](USER_DECISIONS.md) | `e2e57843f38505314a465e822f26dbee71fc6353` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `bf3f59b6999c07e2dd6b4ea46fa6fea27396ad19` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-003-chinabond-abc-source-role.md](changes/IPCR-003-chinabond-abc-source-role.md) | `4b76effb90940dd59dd98a902cf8cc9c20bc19ee` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-004-source05-minimum-production-transport.md](changes/IPCR-004-source05-minimum-production-transport.md) | `e9c3dfe3f8bc009dd6cbcbbfd8249dd1e930f2d9` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-005-official-snapshot-availability-evidence.md](changes/IPCR-005-official-snapshot-availability-evidence.md) | `771c94410a90fd84330252a6e8cf0ad9fa10874f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-006-source05-one-time-private-quarantine.md](changes/IPCR-006-source05-one-time-private-quarantine.md) | `1fc99acafd1c6f26a358b3ab86159b3af96a6bcd` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-007-source05-exact-issueracct-role-risk.md](changes/IPCR-007-source05-exact-issueracct-role-risk.md) | `09959bcf8cc4cad6ac69688158a71f490a33de42` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-008-source05-layered-transport-source-budget.md](changes/IPCR-008-source05-layered-transport-source-budget.md) | `47cec5be0a69403366cb0cbdb6ff6f3c18d472e1` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-009-source05-option-a-reservation-ledger.md](changes/IPCR-009-source05-option-a-reservation-ledger.md) | `29dd701fbf123686a937cf5df7ac686e25ba14c7` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-010-current-use-refresh-maintenance.md](changes/IPCR-010-current-use-refresh-maintenance.md) | `7fe450a929318d06d77e38d3104b3b12abeef053` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-011-linux-unified-source-infrastructure.md](changes/IPCR-011-linux-unified-source-infrastructure.md) | `aa45d324b0dedf3767dcbcd1c3c5e781a70d8f8d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-012-source02-eid-unified-formal-source.md](changes/IPCR-012-source02-eid-unified-formal-source.md) | `83847acdddd00355046a213c3d4dacc0e1a5a054` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-013-source02-owner-default-direct-sales.md](changes/IPCR-013-source02-owner-default-direct-sales.md) | `e1b8ddde8611827aba8e15b3b89f25489599077f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-014-source05-normalized-quote-semantics.md](changes/IPCR-014-source05-normalized-quote-semantics.md) | `79272ba8aa4bb536a9f9da52999bbad8e39d6315` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md](changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md) | `f75b57495c414a55fd11961e2f36400e89241929` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/changes/IPCR-016-source05-strict-v2-minimal-candidate.md](changes/IPCR-016-source05-strict-v2-minimal-candidate.md) | `ab460df0355926fa28eab55c4ecb0fe1e4ca5f84` | NEW | `946ce70af61ed08a2cf678ebe79bb77099588dbe` |

本scope冻结24份正文：23 INHERITED + 1 NEW。IPCR-016精确增量前瞻supersede旧scope；历史ACR010/strict-v1/基线不覆盖。Architecture仅接纳v1 cash不变+exact newIssue schema+精确K02 path及必要raw1/v1、raw2/v2 binding；Plan仅匹配已审delta，不新增WU/依赖边。

STRICT_VALIDATOR_STATUS=ADMITTED，binding=S05-REAL-OBSERVED-STRICT-v2；newIssue issuerAcct role=UNKNOWN_USER_ACCEPTED_RESIDUAL_RISK，例外仅exact path/STRING/ASCII fullmatch/11；禁止role推断/join/business identity/字段值输出。其他unknown fields/K02/sensitive key/value继续REJECT；newIssue/issuerAcct business output=NO。transport/BodyStore/adapter保持ADMITTED、cash业务mapping/date/time边界及lifecycle/network不变。

SOURCE05_STATUS=NOT_PASS / FINAL_SOURCE_CLOSURE_PENDING；WU017_STATUS=NOT_IMPLEMENTED；WU020_STATUS=NOT_ELIGIBLE；PROJECT_PROGRESS=21/44。scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED。无live ChinaBond/原validation DB migration/WU017。NEXT_ACTION=RETURN_TO_OWNER_FOR_SOURCE05_FINAL_SOURCE_CLOSURE_DECISION。

---

## 历史 publication metadata — 以下原样保留原时点

# IMPLEMENTATION_PLAN_V16 冻结清单

## 2026-10-20 最新权威状态 — BodyStore durable write-intent lifecycle 正式治理发布

Local publication: `IMPLEMENTATION_PLAN_V16 = FROZEN / PUBLISHED`；本 publication commit 创作时点：`IMPLEMENTATION_PLAN_V16 = FROZEN / PUBLISHED / REMOTE_PUBLICATION_PENDING`。fresh remote equality 成立后按下述条件收口为 `IMPLEMENTATION_PLAN_V16 = FROZEN / PUBLISHED / REMOTE_PUBLISHED`。

Change record: `IPCR-015 = REVIEWED / PUBLISHED`。reviewed body 的 CANDIDATE / NOT PUBLISHED 与“本轮不publication”保留候选创作时点；本次 Owner 明确 publication 授权后，当前生效状态由本节表达，不改 reviewed 正文。published predecessor `IMPLEMENTATION_PLAN_V15` 的全文及历史表在下方原样保留。

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`；Governance: `MANUAL_GIT_GOVERNANCE`。Owner authority: BODY STORE DURABLE WRITE-INTENT LIFECYCLE FORMAL GOVERNANCE PUBLICATION / APPROVE PUBLICATION OF EXACT REVIEWED GOVERNANCE CANDIDATE；原指令 SHA-256 `78951afd38e386a8d01b84bc3693c653142f8ab3f7eafbea13b21116eefc0086`。

BASE_MAIN=`3b0dfd081811c91ef1e3659966bbbbcb4550039e`；exact reviewed Work=`490b7436f04b9976f0ad5709e745814a46257b06`；candidate branch=`governance/bodystore-intent-lifecycle-20261020`。Work branch普通push及其后fresh fetch已确认remote candidate等于exact Work。Ordinary Work merge commit=`36c812bef2ffa811ab8809ef6fe29336a9128168`，parents依次为BASE_MAIN和exact Work；ORDINARY_NO_FF_MERGE / conflicts NONE / MERGE_TREE_EQUALS_REVIEWED_CANDIDATE=YES。禁止squash/rebase/cherry-pick replacement/amend/force，11份reviewed changed/new bodies均保留actual blob。

本独立metadata-only publication commit仅修改两份Architecture/Implementation manifests和DEVELOPMENT_STATUS共三份文件；不改Product manifest、Frontend、README、architecture/implementation正文或machine map。自身publication SHA不写入正文，由真实Git parent/history与仓库外`D:/Asset Manage/bodystore-intent-governance-publication-20261020/owner-return.json`绑定；fresh independent publication review须绑定实际存在的exact publication HEAD，PASS / 0 material findings后并通过fetch race gate才可普通push main。

Remote状态：本commit创作时为REMOTE_PUBLICATION_PENDING；只有普通push成功且其后fresh fetch证明local main=origin/main=actual final publication HEAD、remote candidate仍为exact Work且working tree clean，当前权威状态才为REMOTE_PUBLISHED。push/fetch/equality/clean实证写入上述仓库外owner-return，不为未来自身SHA额外改写正文。未满足前不声称remote已完成。

Aligned baselines：PRODUCT_BASELINE_V7 / FRONTEND_BASELINE_V4（已发布、UNCHANGED），ARCHITECTURE_BASELINE_V19 / IMPLEMENTATION_PLAN_V16（本次治理发布）。Product manifest不改，不新增BCR，不重开Frontend。

### Original fresh governance review evidence

三类review均绑定同一exact Work；原receipt实际字节SHA-256及candidate manifest/blob map已重新核验，证据检查位于`D:/Asset Manage/bodystore-intent-governance-publication-20261020/candidate-evidence-check.json`。本publication review不代替原正文review，也不预先声称自身已通过新review。

| Scope | Review exact HEAD | Original external receipt | SHA-256 | Result |
| --- | --- | --- | --- | --- |
| product | `490b7436f04b9976f0ad5709e745814a46257b06` | `D:/Asset Manage/bodystore-intent-governance-20261020/product-review-490b743.json` | `697d1687a7b2b4cc51ab0eede07fa0d4b3df4e5602705365e5ec1393f3ddeeed` | PASS / 0 material findings |
| architecture | `490b7436f04b9976f0ad5709e745814a46257b06` | `D:/Asset Manage/bodystore-intent-governance-20261020/architecture-review-490b743.json` | `c0afb512e0e8c3243839dbd96b008326b0c6b140bc2d9b92b32ecc2aa8a01cb2` | PASS / 0 material findings |
| implementation | `490b7436f04b9976f0ad5709e745814a46257b06` | `D:/Asset Manage/bodystore-intent-governance-20261020/implementation-review-490b743.json` | `e1b588cf3f81887aae720acdb8b5de13153a30744ac251f4e6ffdfb6855f3a85` | PASS / 0 material findings |

### Exact frozen body inventory

下表逐项使用actual reviewed Work的Git blob SHA。CHANGED/NEW相对BASE_MAIN；INHERITED与BASE_MAIN同路径实际blob一致。Source content commit是可复取该exact内容的immutable locator，不冒充原始创作commit。全部正文冻结于exact Work，publication不修改；旧manifest lineage保留于`3b0dfd081811c91ef1e3659966bbbbcb4550039e:docs/implementation/IMPLEMENTATION_MANIFEST.md`及下方完整历史。

| Path | Git blob SHA | Classification | Source content commit |
| --- | --- | --- | --- |
| [docs/implementation/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `e5c3de167fe7dbdbf841269354ae88062251c41f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `ca75944d30db87d847e4f9af79dc8a7dadbbcecf` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/README.md](README.md) | `24cd4772a577a43eedb3434c399107459bf85ce1` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `72181557b984a14eaae483935b37c6fc31fbe589` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/TEST_GATES.md](TEST_GATES.md) | `48eafa087a7547c1c26e3a52b827f56fa687c0ca` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/USER_DECISIONS.md](USER_DECISIONS.md) | `e2e57843f38505314a465e822f26dbee71fc6353` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `bf3f59b6999c07e2dd6b4ea46fa6fea27396ad19` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/implementation/changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-003-chinabond-abc-source-role.md](changes/IPCR-003-chinabond-abc-source-role.md) | `4b76effb90940dd59dd98a902cf8cc9c20bc19ee` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-004-source05-minimum-production-transport.md](changes/IPCR-004-source05-minimum-production-transport.md) | `e9c3dfe3f8bc009dd6cbcbbfd8249dd1e930f2d9` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-005-official-snapshot-availability-evidence.md](changes/IPCR-005-official-snapshot-availability-evidence.md) | `771c94410a90fd84330252a6e8cf0ad9fa10874f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-006-source05-one-time-private-quarantine.md](changes/IPCR-006-source05-one-time-private-quarantine.md) | `1fc99acafd1c6f26a358b3ab86159b3af96a6bcd` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-007-source05-exact-issueracct-role-risk.md](changes/IPCR-007-source05-exact-issueracct-role-risk.md) | `09959bcf8cc4cad6ac69688158a71f490a33de42` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-008-source05-layered-transport-source-budget.md](changes/IPCR-008-source05-layered-transport-source-budget.md) | `47cec5be0a69403366cb0cbdb6ff6f3c18d472e1` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-009-source05-option-a-reservation-ledger.md](changes/IPCR-009-source05-option-a-reservation-ledger.md) | `29dd701fbf123686a937cf5df7ac686e25ba14c7` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-010-current-use-refresh-maintenance.md](changes/IPCR-010-current-use-refresh-maintenance.md) | `7fe450a929318d06d77e38d3104b3b12abeef053` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-011-linux-unified-source-infrastructure.md](changes/IPCR-011-linux-unified-source-infrastructure.md) | `aa45d324b0dedf3767dcbcd1c3c5e781a70d8f8d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-012-source02-eid-unified-formal-source.md](changes/IPCR-012-source02-eid-unified-formal-source.md) | `83847acdddd00355046a213c3d4dacc0e1a5a054` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-013-source02-owner-default-direct-sales.md](changes/IPCR-013-source02-owner-default-direct-sales.md) | `e1b8ddde8611827aba8e15b3b89f25489599077f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-014-source05-normalized-quote-semantics.md](changes/IPCR-014-source05-normalized-quote-semantics.md) | `79272ba8aa4bb536a9f9da52999bbad8e39d6315` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/implementation/changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md](changes/IPCR-015-bodystore-durable-write-intent-lifecycle.md) | `f75b57495c414a55fd11961e2f36400e89241929` | NEW | `490b7436f04b9976f0ad5709e745814a46257b06` |

本scope 23 正文：3 CHANGED / 1 NEW / 19 INHERITED。

### Published contract and unchanged boundaries

本次只发布已审 storage lifecycle architecture 与实施顺序；Product V7 / Frontend V4 原 blob、BOND-005 / SOURCE05 field provenance / UI / 策略不变，NO_PRODUCT_SEMANTICS_CHANGE / NO_BCR_REQUIRED，无 BCR-008。既有 WU012 tests/acceptance 保留历史，forward correction 不静默迁移已准入 source。

正式合同：ORPHAN_ROOT_CAUSE=FILESYSTEM_BODY_CAN_BECOME_DURABLE_BEFORE_ANY_DURABLE_GOVERNANCE_IDENTITY；WRITE_ORDER=VALIDATE_THEN_DURABLE_INTENT_THEN_BODY_THEN_ATOMIC_PUBLICATION；DURABLE_INTENT_MODEL=RAW_BODY_WRITE_INTENT；四态 PREPARED / PUBLISHED / CLOSED_NO_BODY / BLOCKED_INTEGRITY；RECOVERY_STRATEGY=RECOVERY_TO_PUBLICATION_FAIL_CLOSED_ON_INTEGRITY。strict schema/security/sensitive scan 和 exact transport/profile/request/hash/MIME/size/UTC PASS 后才 durable PREPARED commit，然后唯一 BodyStore write/fsync/replace/readback，再同一 DB transaction 完成 RawBody/Evidence/direct validation pin/linkage/PUBLISHED。无效 response 零 intent/filesystem/RawBody/Evidence/pin，intent commit 未确认成功不得写 filesystem。

PREPARED+no file 只在已审安全协调及无 RawBody/published evidence 条件下 CLOSED_NO_BODY；exact valid file 用同一 idempotent atomic finalizer publication；corrupt/mismatched/unsafe/unknown → BLOCKED_INTEGRITY_NO_DELETE（nonterminal hold）；untracked final hash → UNTRACKED_BODY_INTEGRITY_FAILURE / INTEGRITY_STOP_NO_AUTO_DELETE；PUBLISHED → IDEMPOTENT_NO_OP。N request contexts/intents → one content-addressed RawBody → N independent RawMarketEvidence/provenance/pins，一个失败 writer 不删其他 writer 所需 shared body。writer/reconciler/retention 协调及 generation recheck 合同完整保留。

direct body pin 仅正式允许未来实现，复用 RetentionPin / ProtectionOwner / PIN_CLASSES / existing generations/release transaction；SOURCE_VALIDATION durable / explicit owner / explicit release audit，resolver True活跃、False明确retired、None未知fail closed，无TTL/PID/process-exit自动release。SINGLE_GENERIC_BODY_STORE=YES / WU012_BODYSTORE_REUSED=YES / SECOND_GENERIC_STORE=PROHIBITED。root audit 未来只读受控路径/hash/DB/nonterminal identity，未知文件不删；active operation 自己 private temp 可best-effort cleanup，crash stale temp 仍 TEMP_ARTIFACT_REQUIRES_EXPLICIT_RECONCILIATION，本V1无自动destructive cleanup。无 blind/TTL delete、PID recovery、第二store/retention或后台scheduler。

79 Requirement IDs / 44 WU / 100 direct DAG edges / PROJECT_PROGRESS=21/44 不变；WU017 predecessor仍仅WU012。GENERIC_OFFICIAL_SOURCE_TRANSPORT_STATUS=ADMITTED；PRODUCTION_TRANSPORT_STATUS=ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1；BODYSTORE_STATUS=NOT_ADMITTED；SOURCE05_BODYSTORE_STATUS=NOT_IMPLEMENTED_PENDING_PUBLISHED_LIFECYCLE_RUNTIME；SOURCE05_STATUS=NOT_PASS；WU017_STATUS=NOT_IMPLEMENTED；WU020_STATUS=NOT_ELIGIBLE。scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED、server NOT_AUTHORIZED，SOURCE02/04与WU014/016既有状态继承。

已闭合的是 orphan lifecycle 设计治理，runtime 未实现：SOURCE05_CURRENT_BLOCKER=BODYSTORE_LIFECYCLE_GOVERNANCE_PUBLISHED_RUNTIME_NOT_IMPLEMENTED_SOURCE_SPECIFIC_FINAL_CLOSURE_PENDING。machine map 保持 exact reviewed PLANNED_NOT_IMPLEMENTED body，不改成IMPLEMENTED。backend/frontend/ops runtime trees 与BASE_MAIN相同；FULL_BACKEND_RERUN=NO_DOCS_ONLY_IDENTICAL_RUNTIME_TREE。既有runtime证据只在exact tree相同时继承，不把2193 passed / 3 skipped描述为本轮新运行。无真实ChinaBond请求、migration、BodyStore runtime、WU017/WU020启动或scheduler/cleanup启用；发布及fresh remote核验后停止。NEXT_ACTION=RETURN_TO_OWNER_FOR_BODYSTORE_DURABLE_INTENT_RUNTIME_IMPLEMENTATION_DECISION。

---

## 历史 publication metadata — 下列全部原样保留原时点

下方旧V18/V15及更早标题、candidate/pending/remote/phase状态与blob表属于各自历史。当前版本和source/WU状态由上方最新权威节及DEVELOPMENT_STATUS决定；历史transport NOT_ADMITTED等表述不覆盖当前已准入transport基础。

# IMPLEMENTATION_PLAN_V15 冻结清单

## 2026-10-19 当前权威状态 — SOURCE-05 residual business semantics 正式发布

Local publication: `IMPLEMENTATION_PLAN_V15 = FROZEN / PUBLISHED`；Commit 创作时点：`IMPLEMENTATION_PLAN_V15 = FROZEN / PUBLISHED / REMOTE_PUBLICATION_PENDING`。远端核验后的正式状态按下述条件为 `IMPLEMENTATION_PLAN_V15 = FROZEN / PUBLISHED / REMOTE_PUBLISHED`。

Change record: `IPCR-014 = REVIEWED / PUBLISHED`；正文仍保留 candidate 创作时点字样，当前生效状态由本节表达，不改正文。历史 LOCAL_BRANCH_ONLY/pending/旧版本/旧WU状态不得覆盖本节。

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`。Governance: `MANUAL_GIT_GOVERNANCE`。

Owner authority: SOURCE-05 RESIDUAL SEMANTICS GOVERNANCE FORMAL PUBLICATION；批准 exact reviewed Work `f25cddc9d4379cf37d02d8b996d461f6cf223a80`，原指令 SHA-256 `ba5dbc823658c39e370be8b6159b11c8e44f63b778b96b5b4fc0961a1e9eba1b`。Owner 另明确确认 BCR-007 使用该 exact HEAD 的实际路径 `docs/changes/BCR-007-source05-derived-ytm-and-quote-semantics.md`，保留文件名与正文；指令中的 quote-time 路径不新增、不重命名。

Exact reviewed Work / original review exact HEAD: `f25cddc9d4379cf37d02d8b996d461f6cf223a80`；BASE_MAIN: `469b0c87d674d949cc3761e620cc62cff4dcbaaf`。Ordinary Work merge commit: `ddfebbc37dab3985252c770a8e87051865c3a0fe`，parents 依次为 BASE_MAIN 和 exact Work，`ORDINARY_NO_FF_MERGE`、无 conflict，完整 merge tree 等于 reviewed Work。禁止 squash/rebase/cherry-pick/force/history rewrite；11份 reviewed changed/new body blobs 原样保存。

本独立 publication commit 仅修改三份 manifest 和 DEVELOPMENT_STATUS 四份 metadata/status，不修改 reviewed 正文或 README。Publication commit 自身 SHA 不写入本文，以真实 Git parent/history 和仓库外 `D:/Asset Manage/source05-governance-publication-20261019/owner-return.json` 绑定；fresh publication metadata review 也绑定该实际存在的 exact commit。未经 fresh PASS/0 material findings 与 push 前 race gate，不推 main。

当前 aligned governance: `PRODUCT_BASELINE_V7` / `ARCHITECTURE_BASELINE_V18` / `IMPLEMENTATION_PLAN_V15`。`FRONTEND_BASELINE_V4 = FROZEN / PUBLISHED / REMOTE_PUBLISHED` 继承，视觉正文及 BCR-006 原 blob 不变；不重新打开前端设计或另行 FE-01 alignment ACR。

Remote 状态解释：本 commit 创作时远端尚未发布，明确为 `REMOTE_PUBLICATION_PENDING`；普通 `git push origin main` 成功且其后 fresh fetch 证明 local main = origin/main = actual publication HEAD 后，本节 authoritative remote 状态才收口为 `FROZEN / PUBLISHED / REMOTE_PUBLISHED`。未满足之前不作远端完成声明。真实 push/fetch/equality/clean 证据写入上述仓库外 owner-return；无需为未来自身 SHA 改写 reviewed body 或再提交一个未审发布状态。

三类 original fresh independent governance review 均绑定下列 exact Work，不以 publication review 替代原正文审查；回执已按实际字节 SHA-256 核验：

| Scope | Review exact HEAD | 仓库外原始 receipt | SHA-256 | Result |
| --- | --- | --- | --- | --- |
| product | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` | `D:/Asset Manage/source05-semantics-governance-20261019/product-review-f25cddc.json` | `4042986e1842b523982cc3f3d9c53140ef9cb6e072995375f3a86f7021656ba4` | PASS / 0 material findings |
| architecture | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` | `D:/Asset Manage/source05-semantics-governance-20261019/architecture-review-f25cddc.json` | `6d436ca98da11d064f8520d96b2d20de9b6f425bafe3ad3ef771bccd0510774d` | PASS / 0 material findings |
| implementation | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` | `D:/Asset Manage/source05-semantics-governance-20261019/implementation-review-f25cddc.json` | `c2821a27606d149f253af63502b768092f8ba7c9d157ce52cb548e64cfb52730` | PASS / 0 material findings |


### Exact frozen body inventory

下表逐项使用 actual reviewed Work 的 Git blob SHA。CHANGED/NEW 相对 exact BASE_MAIN；INHERITED 与 BASE_MAIN 的同一路径实际 blob相同。Source content commit 是可复取该内容的 immutable commit locator，不声称是原始创作commit。旧 manifest/source/work/review lineage 在下方历史和 `469b0c87d674d949cc3761e620cc62cff4dcbaaf:docs/implementation/IMPLEMENTATION_MANIFEST.md` 保留，不以旧表的历史blob替代本表。

| Path | Git blob SHA | Classification | Source content commit |
| --- | --- | --- | --- |
| [docs/implementation/README.md](README.md) | `fbcb3bacfd94c72eefbbd87394e2dcf14d937bb9` | CHANGED | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `6c90ceff691489ff2c1830bdb198d1f2bca89671` | CHANGED | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |
| [docs/implementation/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `e5c3de167fe7dbdbf841269354ae88062251c41f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `72181557b984a14eaae483935b37c6fc31fbe589` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/TEST_GATES.md](TEST_GATES.md) | `ee0b275a89317f03d5884fda44832f0cb8daab6e` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `ca75944d30db87d847e4f9af79dc8a7dadbbcecf` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/USER_DECISIONS.md](USER_DECISIONS.md) | `e2e57843f38505314a465e822f26dbee71fc6353` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-003-chinabond-abc-source-role.md](changes/IPCR-003-chinabond-abc-source-role.md) | `4b76effb90940dd59dd98a902cf8cc9c20bc19ee` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-004-source05-minimum-production-transport.md](changes/IPCR-004-source05-minimum-production-transport.md) | `e9c3dfe3f8bc009dd6cbcbbfd8249dd1e930f2d9` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-005-official-snapshot-availability-evidence.md](changes/IPCR-005-official-snapshot-availability-evidence.md) | `771c94410a90fd84330252a6e8cf0ad9fa10874f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-006-source05-one-time-private-quarantine.md](changes/IPCR-006-source05-one-time-private-quarantine.md) | `1fc99acafd1c6f26a358b3ab86159b3af96a6bcd` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-007-source05-exact-issueracct-role-risk.md](changes/IPCR-007-source05-exact-issueracct-role-risk.md) | `09959bcf8cc4cad6ac69688158a71f490a33de42` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-008-source05-layered-transport-source-budget.md](changes/IPCR-008-source05-layered-transport-source-budget.md) | `47cec5be0a69403366cb0cbdb6ff6f3c18d472e1` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-009-source05-option-a-reservation-ledger.md](changes/IPCR-009-source05-option-a-reservation-ledger.md) | `29dd701fbf123686a937cf5df7ac686e25ba14c7` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-010-current-use-refresh-maintenance.md](changes/IPCR-010-current-use-refresh-maintenance.md) | `7fe450a929318d06d77e38d3104b3b12abeef053` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-011-linux-unified-source-infrastructure.md](changes/IPCR-011-linux-unified-source-infrastructure.md) | `aa45d324b0dedf3767dcbcd1c3c5e781a70d8f8d` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-012-source02-eid-unified-formal-source.md](changes/IPCR-012-source02-eid-unified-formal-source.md) | `83847acdddd00355046a213c3d4dacc0e1a5a054` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-013-source02-owner-default-direct-sales.md](changes/IPCR-013-source02-owner-default-direct-sales.md) | `e1b8ddde8611827aba8e15b3b89f25489599077f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/implementation/changes/IPCR-014-source05-normalized-quote-semantics.md](changes/IPCR-014-source05-normalized-quote-semantics.md) | `79272ba8aa4bb536a9f9da52999bbad8e39d6315` | NEW | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |

本 scope 22 正文：2 CHANGED / 1 NEW / 19 INHERITED。

BOND-005 仍11项=7 SOURCE_OBSERVED（code/name/type/coupon/remaining maturity/client buy price/client sell price）+1 WU018_SOURCE06_ENRICHED maturity+2 SYSTEM_CALCULATED YTM+1 NORMALIZED_VALIDATED_RESULT_SET_CONTEXT quote date。sellDirtyPrice=CLIENT_BUY_FULL_PRICE，buyDirtyPrice=CLIENT_SELL_FULL_PRICE，不反转。两侧YTM分别由该侧全价+exact accepted WU018 BondConventionsRevision 经既有 validated solver求解；mandatory convention不完整为NOT_EVALUATED，不猜惯例、不冒充官方YTM。bondMaturity/bondMaturityStr 仅original tenor，maturity date来自同券accepted WU018/SOURCE06合同。

QUOTE_DATE_BASIS=VALIDATED_RESULT_SET_CONTEXT，保留source row quotationDate/quotationDateStr=NULL；仍须ACR017五条件AND逐次验证，不伪装source scalar。QUOTE_TIMEZONE=Asia/Shanghai、UTC_OFFSET=+08:00、TIMEZONE_BASIS=OWNER_CONFIRMED_BEIJING_TIME_V1、OFFICIAL_SOURCE_TIMEZONE_CLAIM=NO。strict time+validated date+有效Owner policy及raw/date/basis保留条件不变。

NORMAL_CYCLE_EVIDENCE_COUNT=2：2026-10-16非休223行、2026-10-19非休233行；MULTI_NORMAL_CYCLE_STATUS=PASS_FOR_V1_BOUNDED_SCOPE。CHINABOND_BUSINESS_CALENDAR_STATUS=PASS_FOR_V1_BOUNDED_SOURCE05_CALENDAR_USE；2026-10-18标休且无符合条件数据，HOLIDAY_NONTRADING_STATUS=PASS_FOR_V1_OBSERVED_REST_DAY_BEHAVIOR。三项不再是V1业务阻断，只限已审bounded用途，不外推永久/所有future holiday/suspension。

NO_QUOTE_SEMANTICS=FAIL_CLOSED_NO_NEW_QUOTE；ONE_SIDED_SEMANTICS=INDEPENDENT_SIDE_AVAILABILITY_NO_FILL；SUSPENSION_SEMANTICS=UNKNOWN_UNLESS_SOURCE_EXPLICIT；STALE_FALLBACK_SEMANTICS=KEEP_LAST_ACCEPTED_ORIGINAL_DATE。不造零价/行/日期、不由缺行推停牌、不填另一侧、不把旧日改今天。当前strict-v1 STRING-only价格schema不被synthetic单侧fixture扩大。

本 publication 只改变治理生效状态：SOURCE05_RESIDUAL_BUSINESS_SEMANTICS_GOVERNANCE=PUBLISHED；SOURCE05_BUSINESS_SEMANTICS=READY_FOR_FRESH_REVIEW（治理状态亦标记GOVERNANCE_PUBLISHED_READY_FOR_FRESH_REVIEW）；SOURCE05_STATUS=NOT_PASS。PRODUCTION_TRANSPORT_STATUS=NOT_ADMITTED；BODYSTORE_STATUS=NOT_ADMITTED；现有strict exact-v1/schema/security/terms/issuerAcct禁业务/STOP roots及全部预算边界继承。Owner XHR attestation与已落盘DOM/原件边界保持ACR017§2，不将缺失的独立XHR原件冒充新的strict validation PASS。

79 Requirement IDs/primary ownership、44 WU、100 direct DAG edges不变，WU017直接依赖仍仅WU012，消费WU018数据不加边。PROJECT_PROGRESS=21/44，remaining23/44；WU014/WU016及SOURCE02/SOURCE04当前有效状态保留。WU017_STATUS=NOT_IMPLEMENTED；WU020_STATUS=NOT_ELIGIBLE；scheduler/cleanup=DISABLED；Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED，服务器未获授权。

backend/frontend/ops runtime tree 与 BASE_MAIN 完全相同；本次不重跑 full backend。既有 WU016 2047 PASS 仅是 unchanged exact runtime result retained，不称 publication 本轮新运行。不做ChinaBond请求/source research/transport/BodyStore/WU017/WU020或下一工程动作。发布与fresh remote核验后停止，RETURN_TO_OWNER_FOR_SOURCE05_ENGINEERING_ADMISSION_DECISION。

---

## 历史 publication metadata — 下列全部保留原时点

下列旧标题、LOCAL_BRANCH_ONLY、未集成/未push、旧版本、旧source/WU状态与正文blob表仅作历史；本次当前版本/生效/remote状态由上方最新权威节及其remote核验条件决定。

# IMPLEMENTATION_PLAN_V14 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `IMPLEMENTATION_PLAN_V14` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`

Publication branch: `wu014-close-source02-owner-default-direct-sales-20261019`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。

Aligned local baselines: `PRODUCT_BASELINE_V6` / `ARCHITECTURE_BASELINE_V17` / `IMPLEMENTATION_PLAN_V14`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-19 `CLOSE WU-014 SOURCE02 WITH OWNER DEFAULT DIRECT-SALES POLICY + COMPLETE FORMAL WU-014 RUNTIME CANDIDATE`；原指令字节 SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。Change record: `IPCR-013`。仅改变既有WU014/SOURCE02的direct-sales证据要求及关联gate/本轮执行停止点，不改业务分类。

Exact reviewed Work: `2b22eec80320b414f384247495aac41a2ec1e00c`；ordinary parent `2604d623a891ff062008b7572c6c2a6f05c8cca3`。Candidate inventory SHA256 `61f98b1b75c3ef54c8b716cec7a967fe47aa2f4abae54f5a4a9a5af564d61007`。72份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。

以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。

| Review scope | Durable receipt | SHA256 | Result |
| --- | --- | --- | --- |
| Product | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json) | `eb43e1ab72e1b50ff2350b486ea1194ddc1748fba8e1a952001af19664d0cd9b` | PASS / 0 material findings |
| Architecture/security/maintainability | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json) | `50e7c64ad2392bb2ad9d6ff658ab8164f4b57add7530ddabc353ed1edc37c02e` | PASS / 0 material findings |
| Implementation/DAG | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json) | `a93347e6686ef254addbcacd676369ac450db0dba78fadf0f368ea432c8d6822` | PASS / 0 material findings |

Prior published manifest / immutable origin chain: `2604d623a891ff062008b7572c6c2a6f05c8cca3:docs/implementation/IMPLEMENTATION_MANIFEST.md`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/implementation/README.md](README.md) | `ba8444e3301d76cdccbc1d96ce5d1defa644e5ba` | CHANGED |
| [docs/implementation/WORK_UNITS.md](WORK_UNITS.md) | `b70dafdd3a928b3fc3f3f19150748b18c6d2ecde` | CHANGED |
| [docs/implementation/DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) | `e5c3de167fe7dbdbf841269354ae88062251c41f` | INHERITED |
| [docs/implementation/REQUIREMENT_MAPPING.md](REQUIREMENT_MAPPING.md) | `72181557b984a14eaae483935b37c6fc31fbe589` | INHERITED |
| [docs/implementation/TEST_GATES.md](TEST_GATES.md) | `ee0b275a89317f03d5884fda44832f0cb8daab6e` | INHERITED |
| [docs/implementation/GIT_WORKFLOW.md](GIT_WORKFLOW.md) | `e0035adce2d0e60d32fff14ca87d2ae73af65e98` | INHERITED |
| [docs/implementation/LOCAL_ACCEPTANCE_PLAN.md](LOCAL_ACCEPTANCE_PLAN.md) | `ca75944d30db87d847e4f9af79dc8a7dadbbcecf` | CHANGED |
| [docs/implementation/USER_DECISIONS.md](USER_DECISIONS.md) | `e2e57843f38505314a465e822f26dbee71fc6353` | INHERITED |
| [docs/implementation/changes/IPCR-001-market-data-rolling-retention.md](changes/IPCR-001-market-data-rolling-retention.md) | `611731bd0bf11174b3aa12db9410398c2b630c31` | INHERITED |
| [docs/implementation/changes/IPCR-002-direct-sales-fund-universe.md](changes/IPCR-002-direct-sales-fund-universe.md) | `f185a6698d4cefa45d8dc25cb302bf108dbb664c` | INHERITED |
| [docs/implementation/changes/IPCR-003-chinabond-abc-source-role.md](changes/IPCR-003-chinabond-abc-source-role.md) | `4b76effb90940dd59dd98a902cf8cc9c20bc19ee` | INHERITED |
| [docs/implementation/changes/IPCR-004-source05-minimum-production-transport.md](changes/IPCR-004-source05-minimum-production-transport.md) | `e9c3dfe3f8bc009dd6cbcbbfd8249dd1e930f2d9` | INHERITED |
| [docs/implementation/changes/IPCR-005-official-snapshot-availability-evidence.md](changes/IPCR-005-official-snapshot-availability-evidence.md) | `771c94410a90fd84330252a6e8cf0ad9fa10874f` | INHERITED |
| [docs/implementation/changes/IPCR-006-source05-one-time-private-quarantine.md](changes/IPCR-006-source05-one-time-private-quarantine.md) | `1fc99acafd1c6f26a358b3ab86159b3af96a6bcd` | INHERITED |
| [docs/implementation/changes/IPCR-007-source05-exact-issueracct-role-risk.md](changes/IPCR-007-source05-exact-issueracct-role-risk.md) | `09959bcf8cc4cad6ac69688158a71f490a33de42` | INHERITED |
| [docs/implementation/changes/IPCR-008-source05-layered-transport-source-budget.md](changes/IPCR-008-source05-layered-transport-source-budget.md) | `47cec5be0a69403366cb0cbdb6ff6f3c18d472e1` | INHERITED |
| [docs/implementation/changes/IPCR-009-source05-option-a-reservation-ledger.md](changes/IPCR-009-source05-option-a-reservation-ledger.md) | `29dd701fbf123686a937cf5df7ac686e25ba14c7` | INHERITED |
| [docs/implementation/changes/IPCR-010-current-use-refresh-maintenance.md](changes/IPCR-010-current-use-refresh-maintenance.md) | `7fe450a929318d06d77e38d3104b3b12abeef053` | INHERITED |
| [docs/implementation/changes/IPCR-011-linux-unified-source-infrastructure.md](changes/IPCR-011-linux-unified-source-infrastructure.md) | `aa45d324b0dedf3767dcbcd1c3c5e781a70d8f8d` | INHERITED |
| [docs/implementation/changes/IPCR-012-source02-eid-unified-formal-source.md](changes/IPCR-012-source02-eid-unified-formal-source.md) | `83847acdddd00355046a213c3d4dacc0e1a5a054` | INHERITED |
| [docs/implementation/changes/IPCR-013-source02-owner-default-direct-sales.md](changes/IPCR-013-source02-owner-default-direct-sales.md) | `e1b8ddde8611827aba8e15b3b89f25489599077f` | NEW |

本 scope 21正文（3 changed / 1 new / 17 inherited）；总72正文＝Product10 + Architecture41 + Plan21（9 changed / 3 new / 60 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`保持。仅BCR005明确21个exact code的DIRECT_SALES_ELIGIBILITY允许OWNER_POLICY_DEFAULT（policy_id OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / version V1 / effective2026-10-19），不扩至其他字段/份额。当前explicit official negative > positive > Owner default；Owner保留policy provenance、official_source_claim=false、source_id=null/NOT_APPLICABLE，不造official URL/document locator。58个EID direct-sales保留官方证据；其他八组632格仍official required；九business格711=690EID+21Owner，绝不称official/EID711。availability原basis/五分类不改，manager历史仍仅historical/corroboration/manual reference。

`SOURCE02_STATUS=NOT_PASS`，直至独立closure审查验证79/79 exact mapping、632/632 official-required、direct-sales79/79（58EID+21Owner）、business711/711（690EID+21Owner）、business守恒及当前用途条件，并fresh review PASS/0 material。治理publication不自授SOURCE02/source/transport/BodyStore/runtime PASS。NAV/WU013/SOURCE01独立不改。不得从manager/parent/已知值或额外Owner默认填其他缺格，不继续找manager/第三方。

最终业务freeze保持23parents /79shares /29可购48暂排2不合0未决，INELIGIBLE不因default YES重分类。本治理发布时WU014 runtime=NO；新指令明确closure fresh review PASS后本轮直接继续WU014候选，targeted→fresh独立code/security/maintainability review→最终exact tree fresh full后STOP返回Owner作集成决定，不开始WU016/WU020/下一WU，scheduler/cleanup仍DISABLED，不push/merge。Machine V4冻结基图+固定路径WU014 exact-runtime actual overlay协议按ACR016；overlay须code/tree/hash匹配并同受fresh review/full，缺失/失配MACHINE_MAP_STALE。其他WU/策略/UI/风险、安全/HTTP production/BodyStore/部署Gate不变；本docs-only治理不运行backend full、不把历史1946称fresh。
