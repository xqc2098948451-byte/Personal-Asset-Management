# ARCHITECTURE_BASELINE_V26 冻结发布

`ARCHITECTURE_BASELINE_V26=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`

2026-10-29：UDR012/UDR013、BCR012、ACR025、IPCR022按Owner“先调整已经冻结WU42，再按新方案执行”的明确授权前瞻生效。Product12/Architecture26/Plan23，Frontend4与79需求/44WU/100边保持。旧正文/基线/失败完整继承，以下旧时点记录不覆盖本段。

受审Work `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` / tree `520c472ae5af59c47ee1bb562723749dce30d338`，普通main工程merge `dcfb3c592edb789aeca427399d1f44837ee547c9` 的完整树相等；三方面最终独审PASS/0P1/P2，原JSON SHA256：product `e1b7b807cce38a6e3863246ab71c20fc93ea229dd747246d46492f458ff39fbf`、architecture `d9aa44eb3eaa55d6e7a1a4252ff8e0b25c6320196edc2edaee657f2d119e0211`、plan `4e181d4f59a9db9ef682162009f915d3696a4b33dd038b7f748c7ff165c8c4dc`。此为已发生的治理集成，不是实际runtime准入。

V2先实际完成最低备份恢复、持续备份/容量、可信监测、核心HTTPS、G1/G2差异兼容、预算/唯一停止/日历月及独立集成，才记录一次S/E；G3两轮真实日期和完整G4/G6/G7移入月内，保持PENDING至真实关闭。WU042仍未完成、40/44、S/E=null；只有所有验收真实闭合/独审/集成才41/44。个人恢复点保留，普通采集备份按key最新有效业务日成功替代；目前实现仍PENDING，未改主机/运行配置/数据/包或执行清理。

Owner不重复全量要求前瞻替代本次冲突条款：feeccbd/cf0ecafd full是基底证据，新RC作必要差异定向/安全/恢复/集成并独审，不称新RC全量重测。原期限2026-11-04 09:10:56 Asia/Shanghai在S前有效；真实S后E=本地加一日历月<=31日，到E停止/report/pause。正式独立副本Gate5、OwnerGate8、生产Gate9和WU039/043/044保持原门槛，无新增费用/来源/真实资产/关机。

下面固定本版delta的既存Work/blob。未变规范从 `daead9494b5223298a2783eaf1365b61832bbb34` 的上一manifest继承；新MMA仅允许追加已列明的publication/runtime/progress事实层，表中yaml正文绑定不被误作当前文件完全相等。此次metadata自己的精确SHA/独审/merge/push/fresh远端结果由仓库外 `D:/Asset Manage/wu041-wu042-trial-20261028/wu042/v2/governance-publication-return.json` 事后记录，不预报自身SHA。

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/architecture/05-market-data-architecture.md` | `7b81ae65f457997ed69b8d5c439622e1548dbc54` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/architecture/10-testing-strategy.md` | `1e7144b538e13d7a660d877de1dc321dfd71ed6b` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/architecture/11-backup-recovery.md` | `965eb3b1ca7cb6ccfbd60de0023e7d918f95f007` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/architecture/12-deployment-design.md` | `131acc5b91c7984eea2522bea7b24468cc279a58` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md` | `e8a3fd22f20b9c7208a1061d1769d6fe54782440` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml` | `94864a381e2ce15928f49b7e3c8c7f49eaa58d25` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |
| `docs/architecture/changes/ACR-025-latest-market-staged-trial.md` | `431696261c3047e158f047387a5edfb86f0844d8` | `9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9` |

---

## 2026-10-29 WU041 trial-profile 完成事实层

本段对应MMA顶层 `wu041_wu042_trial_completion_publication`，仅追加已发生的完成事实。WU041=`INTEGRATED_COMPLETE_TRIAL_PROFILE`，**40/44（90.91%）**，完成集合WU001–WU038,WU040–WU041。唯一受测source `feeccbd05abd3bd9e07c94e6c157a025b12b6048`、execution `cf0ecafd-3cda-4e92-8cf0-0310c54c16d0` 的完整自动报告通过，独立完成评审PASS0/specPASS/qualityPASS、0P1/P2；普通工程merge `998452def83c5bdb7dcac3ed660a364e1ec4f34d` 的完整tree `855de0b773215a822f6dfc4985e5137e272b6591` 与受测候选相同。证据、hash、八项既有裁定和限制见 [WU041完成记录](../work-units/WU041-COMPLETION-20261029.md)。

Product V11 / Architecture V25 / Plan V22 / Frontend V4及79需求/44WU/100边不变。WU042实际trial验收未执行；S/E为空、一个月NOT_STARTED。WU039整体/WU043/WU044未完成；正式Gate1 NOT_CLAIMED、Gate5 BLOCKED_INDEPENDENT_COPY、Gate8 OWNER_ONLY_UNCLAIMED、Gate9 PRODUCTION_NOT_AUTHORIZED、MMA-PREDEPLOY NOT_PASSED，正式Gate6/7不宣称通过。实际Linux保持旧WU040 profile及原到期；本轮无WU042 activation。历史失败/真实guard停止恢复事件保留，不声明持续无中断或生产资格。

本metadata没有在自身新SHA重跑全套；代码/测试等价seal及实际后续publication审查、普通merge/push、fresh远端结果由root在仓库外事后记录：`D:/Asset Manage/wu041-wu042-trial-20261028/wu041-completion-publication-return.json`。不预报自身SHA或未来结果。下方原规范、blob表与历史状态完整保留，不新建baseline。

---

# ARCHITECTURE_BASELINE_V25 冻结清单

## 2026-10-28 WU041/WU042 非生产trial与一个日历月观察治理发布

`ARCHITECTURE_BASELINE_V25=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；前版ARCHITECTURE_BASELINE_V24及历史规范继承。配套ProductV11/BCR011、ArchitectureV25/ACR024、PlanV22/IPCR021、UDR011，FrontendV4不变。Owner已明确选择trial-profile收口041/042、月末再逐项独立备份/用户验收/生产授权。

受审Work `95e0a7df6afb9e43e369148a2933e96b120bf5c0` / tree `d45f843255a28dab567503d77a2d999e07762663` 经普通no-ff merge `a4bd6570cb8947c357a5220934315f0dd5c0a9d5` 集成本地main，parents为 `99e07c967917b9f6571ea59852955caa0729b9da` / Work，完整tree相同；三类独立治理审查PASS/0。当前仍39/44，工程与trial验收尚待完成，一个月未起算。真实trial验收/审查/集成后分别按profile计40/41of44，不表示formalGate1–9通过。正式Gate5仍BLOCKED_INDEPENDENT_COPY，WU039/043/044及生产/MMA-PREDEPLOY不因政策发布而完成。

真实S在两个trial验收完成后按Owner本次预授权记录，E=S在Asia/Shanghai加一个日历月；当前S/E为空，不从治理/自动化时间起算。旧7日profile兼容、资源/来源/隐私与操作范围约束、所有实际工程和多周期/故障/恢复证据要求见受审正文。79/primary、44WU、100边、FrontendV4与业务规则不变。

本表仅新规范delta，不自引用manifest；未变规范按前版及 `99e07c967917b9f6571ea59852955caa0729b9da:docs/architecture/ARCHITECTURE_MANIFEST.md` 继承。spec/三实施计划为受审执行设计，计划澄清不默改冻结合同。MMA以后仅允许明确publication/reconciliation事实层，不用旧map假称实际新部署。

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/architecture/10-testing-strategy.md` | `9c88dc889cdd8a47844541a8e52d1a75800534b1` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/architecture/11-backup-recovery.md` | `babfbd275957a0bad7acd731b9d23a79f782ef31` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/architecture/12-deployment-design.md` | `ad37ee19f1a688360c9c74da3479867a976a2ce1` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md` | `2fd1dec965897f8787225f2373487907feca24b7` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml` | `a679d67f1c3b5fe376aefb180a3baa78c063c513` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |
| `docs/architecture/changes/ACR-024-one-month-nonproduction-trial.md` | `0c7a3f4bdf10b79dc2efc1c5e87c2a0939421754` | `95e0a7df6afb9e43e369148a2933e96b120bf5c0` |

本publication不预报自身SHA、后续独立审查和push结果；实际后续回执见 `D:/Asset Manage/wu041-wu042-trial-20261028/governance-publication-return.json`。

---

# ARCHITECTURE_BASELINE_V24 冻结清单

## 2026-10-28 WU040 Phase1完成准入正式治理发布（本地，远端待核验）

`ARCHITECTURE_BASELINE_V24=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；前版`ARCHITECTURE_BASELINE_V23`及历史清单原样继承。配套Product V10/BCR-010、Architecture V24/ACR-023、Plan V21/IPCR-020与UDR-010，Frontend V4不变。

精确受审正文Work `25d392fd685d322447cdfc5f1b871bb4431c0c30` / tree `13bba47fffc79a1d19b03436d9f1e8dae37840a4`；普通no-ff merge `0e91cd7a703958a0f9ae9a4e9a209c94b93cdfd7`，parents `4b2f02acedfb298d8fd0c3c2654a6f71823df41f` / Work，merge tree与Work相同，17个受审文件blob一致。Product、Architecture/security、Plan/DAG审查均PASS/0实质发现，回执及SHA见`D:/Asset Manage/wu040-completion-20261028/`。

仅WU039→WU040边对WU040的完成准入改为Phase1已受审集成足够；WU040自身工程/验收/审查/普通集成仍必须完成。当前仍38/44，WU039整体未完成；WU040完成后才可为WU001–038加WU040、39/44。79需求/primary、44WU、100边不变。

不豁免WU041完整RC/完整功能与前置/79正反例/A–T，不自动开始或通过正式Gate1。Gate5仍BLOCKED_INDEPENDENT_COPY，Gate8用户本人、MMA-PREDEPLOY和独立Gate9生产授权保持。无来源/scheduler/业务GC/真实备份恢复/费用或期限扩展。

下表仅绑定新delta正文，不自引用manifest；未改正文按前版冻结清单继承。旧完整manifest可在`4b2f02acedfb298d8fd0c3c2654a6f71823df41f:docs/architecture/ARCHITECTURE_MANIFEST.md`读取。MMA后续允许的publication/reconciliation层仅记录实际事实与等价证明，不改本次受审规范。

| Frozen delta body | Git blob | Source Work |
| --- | --- | --- |
| `docs/architecture/12-deployment-design.md` | `cc3d5dc3617ed17cddde1287a85340796ea0455a` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md` | `4247505af10f5d6b8f13b4f7b0d2d6e0abec6dff` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml` | `09c28072c86b5ed2b4a3cc8f7531bd9493004d45` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |
| `docs/architecture/changes/ACR-023-wu040-phase1-completion.md` | `127bf9ef776747c8f7877ec7a9d1251b2aab7ad1` | `25d392fd685d322447cdfc5f1b871bb4431c0c30` |

本metadata提交不预报自身SHA、独立publication审查或未来push结果；待竞争检查、普通main push与fresh远端核验后，以仓库外`governance-publication-return.json`为REMOTE_PUBLISHED依据。

---

# ARCHITECTURE_BASELINE_V23 冻结清单

## 2026-10-26 ACR-022 / Architecture V23 正式治理发布

`ARCHITECTURE_BASELINE_V23=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；`ACR022_STATUS=REVIEWED_PUBLISHED`；配套 Product V9/BCR-009、Plan V20/IPCR-019 与 UDR-002 Phase 1 政策同步生效。Owner 授权 exact candidate `869b36def6c047ed7cbc97da78c996a53be2730e`；ordinary no-ff merge `6feb0d3ede055c79159ea6b84c2004a062c62d8b` 的 parents 为 `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83` / exact candidate，完整 tree `ed272887068a1f900d3e0b2ba039a2d3caedcf91` 相等。下方 V23 候选 blob 表成为本次正式正文绑定；V22 与全部历史保留。

架构政策只允许 `tencent-pam` 的 PAM 专用同机本地备份目标；一致性、age 加密能力、公私钥分离、新空目录恢复及隔离要求仍为未来 WU039 实施合同。实际密钥保管人、恢复操作人和授权、独立故障域介质尚未决定或交付；同机本地包不满足完整 Gate5。`ACTUAL_OPERATIONAL_START` 未建立，未来 MMA-PREDEPLOY 仍须按真实拓扑重核。当前远端状态仅 `REMOTE_PUBLICATION_PENDING`，实际远端完成证明保存在仓库外最终集成回执。

## 2026-10-26 ACR-022 / Architecture V23 分阶段本地备份治理候选

`ARCHITECTURE_BASELINE_V23=CANDIDATE_NOT_PUBLISHED`；published predecessor `ARCHITECTURE_BASELINE_V22=FROZEN/PUBLISHED`。Exact base main `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`；候选分支 `governance/udr002-phased-local-backup-20261026`。配套 Product V9/BCR-009、Plan V20/IPCR-019、UDR-002；当前 Linux-first V22 及旧历史清单保留。实际 WU039 backup/restore、主机目录/权限、独立副本与 Gate 均未实施/通过。

| 候选正文 | Git blob SHA |
| --- | --- |
| [09-security.md](09-security.md) | `7ac9921ea6afd1a706a2b75473817b7acf268dc4` |
| [10-testing-strategy.md](10-testing-strategy.md) | `829c41c3039ba4b7be3c44cf01b3173184458496` |
| [11-backup-recovery.md](11-backup-recovery.md) | `2cb316b30da39312661608b018b90dea3a07cabf` |
| [12-deployment-design.md](12-deployment-design.md) | `f997de373e47b5170f0f058dc74e98048bd70eed` |
| [MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `14e366296531169c7055ce73f6b62809f5da27e6` |
| [MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `208d85da66aa2eda32ab7aec625e65260b1b25e7` |
| [ACR-022](changes/ACR-022-phased-local-backup-recovery.md) | `aae80bcaf9097a26b0aba9aeed12fd05dceec62f` |

本表只绑定候选正文，不自引用 manifest。V22 冻结完整独立加密副本与真实恢复合同在 Phase 2 保留，Phase 1 仅受限非生产本地检查，未获完整 WU039/Gate5；未来 MMA-PREDEPLOY 必须重新绑定届时 exact main/实际拓扑，不以本候选图替代。

## 2026-10-26 ACR-021 / Architecture V22 正式治理发布

`ARCHITECTURE_BASELINE_V22=FROZEN/PUBLISHED/REMOTE_PUBLICATION_PENDING`；`ACR021_STATUS=REVIEWED_PUBLISHED`。Product V8/BCR008、Plan V19/IPCR018 同步发布；Frontend V4 不变。下方 Architecture V22 candidate inventory 所列 10 份正文 blob/source 绑定在本次发布中生效；V21 与旧 STOP 历史完整保留。Linux 测试拓扑仍为 PLANNED，须待 WU040/041 实际 reconciliation。

Owner 已授权对 exact reviewed candidate `e29855bc2029b0da28bffb6700773d49d88643d5` 正式集成与治理发布；ordinary no-ff merge `b574e8b0ee04a738052ad6695a315aa85bb0e469` 的 parents 依次为 `dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a` / `e29855bc2029b0da28bffb6700773d49d88643d5`，merge tree `092c5d1ac878787e2388a2def2ee3e7b8d3a4b89` 与 reviewed candidate 完全相同。26 个受审变更文件及 21 份 candidate body blob 在 merge 中完全等价；正文不因 publication 改写。

原候选外部目录只有汇总 owner-return；前次证据缺口及 STOP 保留于 `D:/Asset Manage/linux-first-governance-final-integration-20261026/owner-return.json`。本轮从 Codex 完成的独立审查会话日志恢复三类原始回执，并完成三份独立补充审查，原始/新证据路径与 SHA-256 见 `D:/Asset Manage/linux-first-governance-recovery-20261026/evidence-recovery.json`。`CURRENT_INTEGRATION_REVIEW_GATE=PASS`；这不追认缺失的原始外部回执文件，也不删除前次 STOP。

本 publication commit 创作时仅为本地正式治理发布，`REMOTE_PUBLICATION_PENDING`；fresh 独立状态审查、推送前远端竞争检查、普通 main push 和远端核验完成后，才依据仓库外 owner-return 宣称 REMOTE_PUBLISHED。候选段和更早历史段保留其创作时点语义，不覆盖本最新发布状态。治理发布不表示 Linux 测试环境已建设、Gate1–9 已通过、WU039–WU044 已实施或生产部署已获授权。

## 2026-10-26 Architecture V22 / ACR-021 Linux-first 候选（未发布）

`ARCHITECTURE_BASELINE_V22=CANDIDATE_NOT_PUBLISHED`；`ACR021_STATUS=PENDING_INDEPENDENT_REVIEW_AND_OWNER_PUBLICATION`。已发布权威仍为 Architecture V21；下方 V21 和旧版本/STOP 记录完整保留。配套 Product V8/BCR008 与 Plan V19/IPCR018 同为候选，Frontend V4 不变。Owner 本轮只授权治理候选及分支普通推送，不授权 main 合并、服务器或生产发布。

Base `origin/main=dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a`；精确初始正文 Work Commit `494bb0c7d0491a3015d2bb28c5a23a673313fc75`；审查修复 Work Commit `80243150563735173691743ba0b76022719ccebd`；需求与索引对齐 Work Commit `9a15625c7adc77fff8d96b2229b152ae0866a2b0`。候选不声称 WU039–WU044 实现或任何 Linux Gate PASS；WU001–WU038 已集成，79 requirements / 44 WUs / 100 edges 保持。

| Candidate Architecture body | Git blob | Source commit |
| --- | --- | --- |
| [README.md](README.md) | `2956846941f997e4033e839acf82d983518566ed` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [09-security.md](09-security.md) | `3ad9997eb42517f85a42b71ba858005961d9d407` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [10-testing-strategy.md](10-testing-strategy.md) | `8d579058b1285f2373144b8430a2ec29d3765ed1` | `80243150563735173691743ba0b76022719ccebd` |
| [11-backup-recovery.md](11-backup-recovery.md) | `625effba0c564d4e2889ec996c62cff402677934` | `494bb0c7d0491a3015d2bb28c5a23a673313fc75` |
| [12-deployment-design.md](12-deployment-design.md) | `aabc0dfe912f5197bae0196199ce926c4f2c359f` | `80243150563735173691743ba0b76022719ccebd` |
| [13-requirements-mapping.md](13-requirements-mapping.md) | `cf0408cde29ff3744012d1a268e17dba4270bbfc` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `f780d9622bef95fa250e5cb75e458bcaac97a105` | `494bb0c7d0491a3015d2bb28c5a23a673313fc75` |
| [MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `63af47989a168127c3073659e2f7cb4037a3c5ab` | `80243150563735173691743ba0b76022719ccebd` |
| [MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `08d07573cef64f7906fc7f57aa98178bb4bf5c59` | `9a15625c7adc77fff8d96b2229b152ae0866a2b0` |
| [ACR-021](changes/ACR-021-linux-server-first-testing.md) | `642c21cb965a4b7fc65d33d67d4c5b27cb3d0afc` | `80243150563735173691743ba0b76022719ccebd` |

本表是 candidate delta inventory，旧 V21 frozen inventory 继续由下方及 immutable Git 引用保存。未来真实 Linux 拓扑需按 WU040/041/044 重新 reconcile；本候选的 PLANNED/TBD 图不满足部署前 machine gate。

## 2026-10-24 ACR-020 / IPCR-017 最新权威发布 — Durable API Mutation Idempotency

`ARCHITECTURE_BASELINE_V21=FROZEN/PUBLISHED`；`ACR020_STATUS=REVIEWED_PUBLISHED`。配套 `IMPLEMENTATION_PLAN_V18=FROZEN/PUBLISHED`、`IPCR017_STATUS=REVIEWED_PUBLISHED`。predecessor V20 完整保留于下方及 `d6d4928aeea4a765a50d7df062258f4ac5c65f56:docs/architecture/ARCHITECTURE_MANIFEST.md` 的 immutable Git 引用。

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`；`MANUAL_GIT_GOVERNANCE`。Owner 明确授权本次 FINAL GOVERNANCE PUBLICATION + FORMAL INTEGRATION；授权 scope 与原指令 SHA256 见 `D:/Asset Manage/acr020-ipcr017-publication-20261024/owner-authorization-scope.json`。封存 `.gpt-codex` 不改。

`BASE_MAIN=d6d4928aeea4a765a50d7df062258f4ac5c65f56`；`REVIEWED_GOVERNANCE_CANDIDATE=81143fe23360e89b6214adc5991167f446e47213`；candidate branch=`governance-wu026-durable-idempotency-20261024`；actual `GOVERNANCE_MERGE_COMMIT=d1b40105894a96d4d79b32751a966ac63204cb5c`，parents 顺序为 BASE_MAIN / reviewed candidate，普通 no-ff、无冲突。merge complete tree=`a3af0641363ea875982ed52c761cf9a3e0c32305` 与 candidate 完全相等；5份受审正文 blobs 均精确相等。

本独立 publication/status commit 仅修改 Architecture manifest、Implementation manifest、DEVELOPMENT_STATUS 及 MD/YAML 两份 machine map；不改 ACR020/IPCR017/DB/API/WU026 的受审正文。正文中的 CANDIDATE / NOT PUBLISHED、BLOCKED 与旧测试策略保留作者时点；当前发布状态、eligibility 与本轮明确的高风险测试例外由本最新 overlay 前瞻生效。旧 FAIL/STOP 和全部原证据不删除、不改写。

创作时 `REMOTE_PUBLICATION_PENDING`，不预写自身 status SHA、fresh publication review 或 push 成功。actual status commit 须经 fresh review（同时核对 actual merge）PASS / 0 material findings，再 fresh fetch 确认 origin/main 仍 BASE_MAIN，才普通 push main；其后 fresh fetch 与直接 remote refs 确认 local main=origin/main=actual status HEAD、remote governance branch 仍 exact candidate、Git clean，方为 REMOTE_PUBLISHED。实际 SHA/review/push/remote 回执事后写 `D:/Asset Manage/acr020-ipcr017-publication-20261024/owner-return.json`，不为未来自身 SHA 重写已审 metadata。

### Exact frozen body delta

| Frozen body | Candidate Git blob | Source content commit |
| --- | --- | --- |
| [docs/architecture/03-database-design.md](03-database-design.md) | `b243b80fe5e85592bb74cdd0a5819beaede30b78` | `81143fe23360e89b6214adc5991167f446e47213` |
| [docs/architecture/04-api-design.md](04-api-design.md) | `741092ddabbf359b8bf825fcbfb8198bb9b1f65e` | `81143fe23360e89b6214adc5991167f446e47213` |
| [docs/architecture/changes/ACR-020-durable-api-mutation-idempotency.md](changes/ACR-020-durable-api-mutation-idempotency.md) | `e0f30f0fcb17960acd3dfcf4b24d6772aea0b457` | `81143fe23360e89b6214adc5991167f446e47213` |

其余 Architecture frozen bodies 及各自 immutable source commit/blob 继承 predecessor V20 的完整 inventory；本轮只更新上述3份正文的冻结绑定。machine map 的新增 publication overlay 是状态与未来目标元数据，不重新解释旧runtime inventory为已实现receipt。配套 WU026/IPCR017 的两个精确正文绑定见 Implementation manifest。

### 原候选独立审查（证据已逐项核验）

| Perspective | Exact reviewed HEAD | Report SHA256 | Result |
| --- | --- | --- | --- |
| architecture | `81143fe23360e89b6214adc5991167f446e47213` | `042febfb34b1ff5a5e8c599d62d0594d5e2102f2ee9a55d93eebbeb8152e1b7f` | PASS / 0 material |
| security | `81143fe23360e89b6214adc5991167f446e47213` | `6ac7657a0a0aaa9ae852c6bc9b588972a3413802450e92546d72850ec2342368` | PASS / 0 material |
| implementation | `81143fe23360e89b6214adc5991167f446e47213` | `6e591c87c3789269a11a41d1cf690391e5bc70dae69aa1569d328f06752c4bd5` | PASS / 0 material |

原审查范围是 exact 5-doc candidate，不声称 future runtime PASS；12项外部candidate evidence hashes已核验，详见本轮 candidate-evidence-check.json。当前 actual merge + metadata 的 fresh publication review 仍须单独完成。

正式架构为 `DURABLE_SHARED_API_MUTATION_RECEIPT + TRANSACTION_AWARE_DOMAIN_MUTATION_PRIMITIVE`：CORE-owned `ApiMutationReceipt`，immutable、成功结果唯一 `(owner, mutation_kind, idempotency_key)`，canonical semantic request SHA256、typed exact result UUID + immutable amendment manifest_hash。future single outer run_short_write 内完成 receipt lookup → amendment in-transaction primitive → receipt creation，同一 BEGIN IMMEDIATE commit/rollback；旧 WU023 standalone wrappers 行为不变，禁止 nested root / on_commit / 跨事务补写。

same key/same semantic request exact replay，different request409；root commit前无本次receipt/amendment，commit后response丢失/重启从durable receipt replay。replay仍当前owner auth/session/CSRF，首次写入仍独立验证base/domain token/preview/session-bound challenge，不能以receipt/key替代；成功retry先识别receipt，不因旧base/challenge过期抹除成功证明。session/cache/memory、signed-token-only、CoreAudit及账户/策略/job私有ledger替代均禁止。receipt不保存request/response body、cookie/session/CSRF/challenge secret、金融敏感payload或任意metadata JSON。

`NEW_HISTORY_SCHEMA=NO`；`NEW_CORE_SCHEMA=YES`、`FUTURE_CORE_MIGRATION_REQUIRED=YES`仅为未来实施合同。本轮 `API_MUTATION_RECEIPT_RUNTIME_IMPLEMENTED=NO`、`CORE_MIGRATION_CREATED=NO`、`MIGRATIONS_EXECUTED=NO`；不把 planned model/primitive/API 标为现存runtime。WU023_PUBLIC_DOMAIN_CONTRACT_CHANGED=NO，NESTED_ROOT_TRANSACTION_ALLOWED=NO。

本轮仅 docs/governance publication：`BACKEND_TESTS_RERUN=NO_DOCS_ONLY_PUBLICATION`、`FULL_BACKEND_RUN=NO`、`MIGRATION_TESTS_RUN=NO`；未创建/执行 migration，未启 scheduler，未执行 real source request，未开始 WU026/WU027 runtime。

**Owner 本次明确 supersede 旧 WU026 standalone-full 延后策略：** `WU026_RUNTIME_FULL_BACKEND_REQUIRED=YES_DUE_TO_CORE_SCHEMA_AND_TRANSACTION_CHANGE`。未来 WU026 因 core schema / transaction composition / high-impact write primitive 属 HIGH_RISK；完成 targeted + dependency cone + crash/idempotency/concurrency + fresh independent review 后，在 exact runtime candidate 运行一次 fresh full backend；本轮不运行。`API_CLUSTER_FULL_GATE=PENDING_UNTIL_WU027_EXACT_CANDIDATE` 继续保留；到 WU027 时是否重复 complete backend，依据 WU026 exact full evidence 与 WU027 实际 scope 再判断，不预先豁免也不无条件重复。这是高风险例外，不恢复每 WU full。受审 IPCR017 §8 和旧 overlays 中的 standalone-full deferred 文字仅其原时点，由本发布决定覆盖，不修改原 blob。

Product=`PRODUCT_BASELINE_V7`、Frontend=`FRONTEND_BASELINE_V4` 均 UNCHANGED；NO_PRODUCT_SEMANTICS_CHANGE=YES、NO_FRONTEND_CHANGE=YES、NO_BCR_REQUIRED=YES。重新机器核对 79 requirements / 44 WUs / 100 direct DAG edges，WU026 predecessors 仍 WU023/WU024，无新增ID、WU或edge；PROJECT_PROGRESS=28/44，不因治理发布增加 completed WU。

ACR020/IPCR017 已发布，架构阻塞正式关闭：原 `STOP_WU026_DURABLE_IDEMPOTENCY_GAP` 的证据保留，`ROOT_STOP_CLOSURE=CLOSED_BY_PUBLISHED_ACR020_IPCR017`；这仅关闭 architecture blocker，runtime 缺口尚未实施。WU026_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU027_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER。主线仍 WU026 → WU027，publication 不授权 runtime；完成后 STOP，NEXT_ACTION=RETURN_TO_OWNER_FOR_WU026_RUNTIME_IMPLEMENTATION_DECISION。

---

## 历史 published predecessor — 以下保留 V20 及更早原始正文

# ARCHITECTURE_BASELINE_V20 冻结清单

## 2026-10-22 最新权威状态 — SOURCE05 exact newIssue strict-v2治理发布与validator准入

Local publication: ARCHITECTURE_BASELINE_V20=FROZEN/PUBLISHED；创作时REMOTE_PUBLICATION_PENDING，fresh remote equality后按条件收口REMOTE_PUBLISHED。
Change record: ACR-019=REVIEWED/PUBLISHED（状态键 ACR019=REVIEWED_PUBLISHED）。Exact reviewed正文中CANDIDATE/NOT PUBLISHED及旧停止点保留作者时点，当前生效状态由本节及DEVELOPMENT_STATUS表达，不改已审正文。predecessor ARCHITECTURE_BASELINE_V19完整保留于下方及 afb0bd238e14b01ad6617cad643a9aa201e4bab2:docs/architecture/ARCHITECTURE_MANIFEST.md。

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
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/03-database-design.md](03-database-design.md) | `c91018de6dcb09d8b0b2c32d34d7e1f0a221dc0c` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `ce34db31325b4bed7c54d8ffbf2c726a6d3ede46` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `221f09587be1394d8b31bd82b7343251501039dd` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `a4a03bbec2ed39a20ee95738d170dc0768696136` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/09-security.md](09-security.md) | `5ba4287a31a0358cb0e421c825811bd148d89dbb` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `a937a7de455e2651e7c04c6cfbf27b13fb5278a0` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `d6cd3370be6c0c62424b44402e41ca0070efc845` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `f1a1f7d2e73f8a2fd4f8ee3aaf4a93afeda76e16` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `470814c1531aac875e223c61e8f1afaba44d78fc` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/README.md](README.md) | `7643fb235f30eb368f3f20c6fe13ce809abfa748` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `dd36228ac1a1c05e78740b43722943e015a8f953` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8c5a1b3a9b598d73acd2d7a5e797088c3fec05d4` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md](changes/ACR-008-official-snapshot-availability-evidence.md) | `24bd94922f53112c1d1c6f603b225396f6343715` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-009-source05-one-time-private-quarantine.md](changes/ACR-009-source05-one-time-private-quarantine.md) | `570c3359d9f4a134309fa987b9de6fec4c383e1e` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md](changes/ACR-010-source05-exact-issueracct-role-risk.md) | `4bfee9609eccb02b1c37241813c486993014cc90` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-011-source05-layered-transport-source-budget.md](changes/ACR-011-source05-layered-transport-source-budget.md) | `6840df6a353cd3c2643dcd45b1126e26b6cf29ad` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md](changes/ACR-013-current-use-adapters-machine-maintenance.md) | `7de1bb242878b70c62f336ede74a036270743000` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md](changes/ACR-014-linux-unified-source-infrastructure.md) | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md](changes/ACR-015-source02-eid-unified-formal-source.md) | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md](changes/ACR-016-source02-owner-default-direct-sales.md) | `05fa4cbe777d9a9058fd6d852fb52862b0b6506a` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-017-source05-normalized-quote-semantics.md](changes/ACR-017-source05-normalized-quote-semantics.md) | `7130fbcaf61cc36cdd65906a5b50ccbdb012635a` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-018-bodystore-durable-write-intent-lifecycle.md](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md) | `9651f85502c85aba3d3ffa58eeca3516b48a8a27` | INHERITED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/changes/ACR-019-source05-exact-newissue-schema-security-extension.md](changes/ACR-019-source05-exact-newissue-schema-security-extension.md) | `e9970536bcc8cca314717b46906cc30ecfc21d16` | NEW | `946ce70af61ed08a2cf678ebe79bb77099588dbe` |
| [docs/work-units/SOURCE05-newissue-structural-metadata-20261021-v2.json](../work-units/SOURCE05-newissue-structural-metadata-20261021-v2.json) | `1a0628a061deadfe7cb46b6b0514310645ecd231` | NEW | `946ce70af61ed08a2cf678ebe79bb77099588dbe` |

本scope冻结45份正文：43 INHERITED + 2 NEW。ACR-019精确增量前瞻supersede旧scope；历史ACR010/strict-v1/基线不覆盖。Architecture仅接纳v1 cash不变+exact newIssue schema+精确K02 path及必要raw1/v1、raw2/v2 binding；Plan仅匹配已审delta，不新增WU/依赖边。

STRICT_VALIDATOR_STATUS=ADMITTED，binding=S05-REAL-OBSERVED-STRICT-v2；newIssue issuerAcct role=UNKNOWN_USER_ACCEPTED_RESIDUAL_RISK，例外仅exact path/STRING/ASCII fullmatch/11；禁止role推断/join/business identity/字段值输出。其他unknown fields/K02/sensitive key/value继续REJECT；newIssue/issuerAcct business output=NO。transport/BodyStore/adapter保持ADMITTED、cash业务mapping/date/time边界及lifecycle/network不变。

SOURCE05_STATUS=NOT_PASS / FINAL_SOURCE_CLOSURE_PENDING；WU017_STATUS=NOT_IMPLEMENTED；WU020_STATUS=NOT_ELIGIBLE；PROJECT_PROGRESS=21/44。scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED。无live ChinaBond/原validation DB migration/WU017。NEXT_ACTION=RETURN_TO_OWNER_FOR_SOURCE05_FINAL_SOURCE_CLOSURE_DECISION。

---

## 历史 publication metadata — 以下原样保留原时点

# ARCHITECTURE_BASELINE_V19 冻结清单

## 2026-10-20 最新权威状态 — BodyStore durable write-intent lifecycle 正式治理发布

Local publication: `ARCHITECTURE_BASELINE_V19 = FROZEN / PUBLISHED`；本 publication commit 创作时点：`ARCHITECTURE_BASELINE_V19 = FROZEN / PUBLISHED / REMOTE_PUBLICATION_PENDING`。fresh remote equality 成立后按下述条件收口为 `ARCHITECTURE_BASELINE_V19 = FROZEN / PUBLISHED / REMOTE_PUBLISHED`。

Change record: `ACR-018 = REVIEWED / PUBLISHED`。reviewed body 的 CANDIDATE / NOT PUBLISHED 与“本轮不publication”保留候选创作时点；本次 Owner 明确 publication 授权后，当前生效状态由本节表达，不改 reviewed 正文。published predecessor `ARCHITECTURE_BASELINE_V18` 的全文及历史表在下方原样保留。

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

下表逐项使用actual reviewed Work的Git blob SHA。CHANGED/NEW相对BASE_MAIN；INHERITED与BASE_MAIN同路径实际blob一致。Source content commit是可复取该exact内容的immutable locator，不冒充原始创作commit。全部正文冻结于exact Work，publication不修改；旧manifest lineage保留于`3b0dfd081811c91ef1e3659966bbbbcb4550039e:docs/architecture/ARCHITECTURE_MANIFEST.md`及下方完整历史。

| Path | Git blob SHA | Classification | Source content commit |
| --- | --- | --- | --- |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/03-database-design.md](03-database-design.md) | `c91018de6dcb09d8b0b2c32d34d7e1f0a221dc0c` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `ce34db31325b4bed7c54d8ffbf2c726a6d3ede46` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `221f09587be1394d8b31bd82b7343251501039dd` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `a4a03bbec2ed39a20ee95738d170dc0768696136` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/09-security.md](09-security.md) | `5ba4287a31a0358cb0e421c825811bd148d89dbb` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `a937a7de455e2651e7c04c6cfbf27b13fb5278a0` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `d6cd3370be6c0c62424b44402e41ca0070efc845` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `f1a1f7d2e73f8a2fd4f8ee3aaf4a93afeda76e16` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `470814c1531aac875e223c61e8f1afaba44d78fc` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/README.md](README.md) | `7643fb235f30eb368f3f20c6fe13ce809abfa748` | CHANGED | `490b7436f04b9976f0ad5709e745814a46257b06` |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `dd36228ac1a1c05e78740b43722943e015a8f953` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8c5a1b3a9b598d73acd2d7a5e797088c3fec05d4` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md](changes/ACR-008-official-snapshot-availability-evidence.md) | `24bd94922f53112c1d1c6f603b225396f6343715` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-009-source05-one-time-private-quarantine.md](changes/ACR-009-source05-one-time-private-quarantine.md) | `570c3359d9f4a134309fa987b9de6fec4c383e1e` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md](changes/ACR-010-source05-exact-issueracct-role-risk.md) | `4bfee9609eccb02b1c37241813c486993014cc90` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-011-source05-layered-transport-source-budget.md](changes/ACR-011-source05-layered-transport-source-budget.md) | `6840df6a353cd3c2643dcd45b1126e26b6cf29ad` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md](changes/ACR-013-current-use-adapters-machine-maintenance.md) | `7de1bb242878b70c62f336ede74a036270743000` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md](changes/ACR-014-linux-unified-source-infrastructure.md) | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md](changes/ACR-015-source02-eid-unified-formal-source.md) | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md](changes/ACR-016-source02-owner-default-direct-sales.md) | `05fa4cbe777d9a9058fd6d852fb52862b0b6506a` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-017-source05-normalized-quote-semantics.md](changes/ACR-017-source05-normalized-quote-semantics.md) | `7130fbcaf61cc36cdd65906a5b50ccbdb012635a` | INHERITED | `3b0dfd081811c91ef1e3659966bbbbcb4550039e` |
| [docs/architecture/changes/ACR-018-bodystore-durable-write-intent-lifecycle.md](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md) | `9651f85502c85aba3d3ffa58eeca3516b48a8a27` | NEW | `490b7436f04b9976f0ad5709e745814a46257b06` |

本scope 43 正文：6 CHANGED / 1 NEW / 36 INHERITED。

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

# ARCHITECTURE_BASELINE_V18 冻结清单

## 2026-10-19 当前权威状态 — SOURCE-05 residual business semantics 正式发布

Local publication: `ARCHITECTURE_BASELINE_V18 = FROZEN / PUBLISHED`；Commit 创作时点：`ARCHITECTURE_BASELINE_V18 = FROZEN / PUBLISHED / REMOTE_PUBLICATION_PENDING`。远端核验后的正式状态按下述条件为 `ARCHITECTURE_BASELINE_V18 = FROZEN / PUBLISHED / REMOTE_PUBLISHED`。

Change record: `ACR-017 = REVIEWED / PUBLISHED`；正文仍保留 candidate 创作时点字样，当前生效状态由本节表达，不改正文。历史 LOCAL_BRANCH_ONLY/pending/旧版本/旧WU状态不得覆盖本节。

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

下表逐项使用 actual reviewed Work 的 Git blob SHA。CHANGED/NEW 相对 exact BASE_MAIN；INHERITED 与 BASE_MAIN 的同一路径实际 blob相同。Source content commit 是可复取该内容的 immutable commit locator，不声称是原始创作commit。旧 manifest/source/work/review lineage 在下方历史和 `469b0c87d674d949cc3761e620cc62cff4dcbaaf:docs/architecture/ARCHITECTURE_MANIFEST.md` 保留，不以旧表的历史blob替代本表。

| Path | Git blob SHA | Classification | Source content commit |
| --- | --- | --- | --- |
| [docs/architecture/README.md](README.md) | `fa99319b29e3c64d252df73ec9f9a218f58844c9` | CHANGED | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `5cc371e267114dafbe7121a16c6ea560e45337e2` | CHANGED | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `221f09587be1394d8b31bd82b7343251501039dd` | CHANGED | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `a4a03bbec2ed39a20ee95738d170dc0768696136` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/09-security.md](09-security.md) | `fa7bf2aa742f490858041df333046c65725486be` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `356679ae2a4f8fd1240607ea6c2d570a78069d7c` | CHANGED | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `d6cd3370be6c0c62424b44402e41ca0070efc845` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `dd36228ac1a1c05e78740b43722943e015a8f953` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8c5a1b3a9b598d73acd2d7a5e797088c3fec05d4` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md](changes/ACR-008-official-snapshot-availability-evidence.md) | `24bd94922f53112c1d1c6f603b225396f6343715` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-009-source05-one-time-private-quarantine.md](changes/ACR-009-source05-one-time-private-quarantine.md) | `570c3359d9f4a134309fa987b9de6fec4c383e1e` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md](changes/ACR-010-source05-exact-issueracct-role-risk.md) | `4bfee9609eccb02b1c37241813c486993014cc90` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-011-source05-layered-transport-source-budget.md](changes/ACR-011-source05-layered-transport-source-budget.md) | `6840df6a353cd3c2643dcd45b1126e26b6cf29ad` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md](changes/ACR-013-current-use-adapters-machine-maintenance.md) | `7de1bb242878b70c62f336ede74a036270743000` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `0199e289cdb5f06f8a233dda3a5836f7982c9c3f` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `2da5494507a791cf4d6b7bde6a3e661da90d8c40` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md](changes/ACR-014-linux-unified-source-infrastructure.md) | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md](changes/ACR-015-source02-eid-unified-formal-source.md) | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md](changes/ACR-016-source02-owner-default-direct-sales.md) | `05fa4cbe777d9a9058fd6d852fb52862b0b6506a` | INHERITED | `469b0c87d674d949cc3761e620cc62cff4dcbaaf` |
| [docs/architecture/changes/ACR-017-source05-normalized-quote-semantics.md](changes/ACR-017-source05-normalized-quote-semantics.md) | `7130fbcaf61cc36cdd65906a5b50ccbdb012635a` | NEW | `f25cddc9d4379cf37d02d8b996d461f6cf223a80` |

本 scope 42 正文：4 CHANGED / 1 NEW / 37 INHERITED。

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

# ARCHITECTURE_BASELINE_V17 冻结清单

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`

Baseline: `ARCHITECTURE_BASELINE_V17` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`

Publication branch: `wu014-close-source02-owner-default-direct-sales-20261019`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。

Aligned local baselines: `PRODUCT_BASELINE_V6` / `ARCHITECTURE_BASELINE_V17` / `IMPLEMENTATION_PLAN_V14`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。

Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-19 `CLOSE WU-014 SOURCE02 WITH OWNER DEFAULT DIRECT-SALES POLICY + COMPLETE FORMAL WU-014 RUNTIME CANDIDATE`；原指令字节 SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。Change record: `ACR-016`。仅改变既有WU014/SOURCE02的direct-sales证据要求及关联gate/本轮执行停止点，不改业务分类。

Exact reviewed Work: `2b22eec80320b414f384247495aac41a2ec1e00c`；ordinary parent `2604d623a891ff062008b7572c6c2a6f05c8cca3`。Candidate inventory SHA256 `61f98b1b75c3ef54c8b716cec7a967fe47aa2f4abae54f5a4a9a5af564d61007`。72份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。

以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。

| Review scope | Durable receipt | SHA256 | Result |
| --- | --- | --- | --- |
| Product | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-product-review.json) | `eb43e1ab72e1b50ff2350b486ea1194ddc1748fba8e1a952001af19664d0cd9b` | PASS / 0 material findings |
| Architecture/security/maintainability | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-architecture-review.json) | `50e7c64ad2392bb2ad9d6ff658ab8164f4b57add7530ddabc353ed1edc37c02e` | PASS / 0 material findings |
| Implementation/DAG | [SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json](../work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-implementation-review.json) | `a93347e6686ef254addbcacd676369ac450db0dba78fadf0f368ea432c8d6822` | PASS / 0 material findings |

Prior published manifest / immutable origin chain: `2604d623a891ff062008b7572c6c2a6f05c8cca3:docs/architecture/ARCHITECTURE_MANIFEST.md`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。

| Path | Git blob SHA | Classification |
| --- | --- | --- |
| [docs/architecture/README.md](README.md) | `e9664e1d4143004bee91a40a5a26eaf38463a4b0` | CHANGED |
| [docs/architecture/01-system-architecture.md](01-system-architecture.md) | `008ba8d70da812f3ca84ddf982347914c887300b` | INHERITED |
| [docs/architecture/02-domain-model.md](02-domain-model.md) | `ee8d21730f5ac481cfa7d6e30189bdacdf38f30f` | INHERITED |
| [docs/architecture/03-database-design.md](03-database-design.md) | `2ba919388ced2cdf3d81f83e5422f4bcd9bbc655` | INHERITED |
| [docs/architecture/04-api-design.md](04-api-design.md) | `0fa5e9314d9e0f9cdbe9e25448ebaa6206383628` | INHERITED |
| [docs/architecture/05-market-data-architecture.md](05-market-data-architecture.md) | `1eea6d45c0b5fc7b7903e7e0cd53b73e4aa674dc` | CHANGED |
| [docs/architecture/06-risk-calculation-engine.md](06-risk-calculation-engine.md) | `5478341a50bf6da64e26d13c9d67394c6a9cf1f6` | INHERITED |
| [docs/architecture/07-frontend-architecture.md](07-frontend-architecture.md) | `8dc7f583ae9e76390f8a81901021cf086ebb22ff` | INHERITED |
| [docs/architecture/08-background-jobs.md](08-background-jobs.md) | `a4a03bbec2ed39a20ee95738d170dc0768696136` | INHERITED |
| [docs/architecture/09-security.md](09-security.md) | `fa7bf2aa742f490858041df333046c65725486be` | INHERITED |
| [docs/architecture/10-testing-strategy.md](10-testing-strategy.md) | `d5a3c6d19af370df7f1557e7d65e3a243afc1a7a` | INHERITED |
| [docs/architecture/11-backup-recovery.md](11-backup-recovery.md) | `a606077b3a902a784bd29c33e0aed8931fd700c6` | INHERITED |
| [docs/architecture/12-deployment-design.md](12-deployment-design.md) | `d6cd3370be6c0c62424b44402e41ca0070efc845` | INHERITED |
| [docs/architecture/13-requirements-mapping.md](13-requirements-mapping.md) | `e3a9e25f2ba88d643ab92a18452fed95a86de1d5` | INHERITED |
| [docs/architecture/adr/ADR-001-backend.md](adr/ADR-001-backend.md) | `d5c8c6192cf3e57b6944f4e4f820240c1dd3924d` | INHERITED |
| [docs/architecture/adr/ADR-002-frontend.md](adr/ADR-002-frontend.md) | `4d00dd94e4628dbbe60a2e25e9b8acced3746c0d` | INHERITED |
| [docs/architecture/adr/ADR-003-database.md](adr/ADR-003-database.md) | `bf281b701309ffef90f9f93fed4899d13518a6a1` | INHERITED |
| [docs/architecture/adr/ADR-004-scheduler.md](adr/ADR-004-scheduler.md) | `99f411370f60453f15ad9dd7f95bd079bf7fa75f` | INHERITED |
| [docs/architecture/adr/ADR-005-charting.md](adr/ADR-005-charting.md) | `3791e60d7fc5063ed17e5ee1ade9a355b843a3e2` | INHERITED |
| [docs/architecture/adr/ADR-006-native-runtime.md](adr/ADR-006-native-runtime.md) | `dd36228ac1a1c05e78740b43722943e015a8f953` | INHERITED |
| [docs/architecture/adr/ADR-007-authentication.md](adr/ADR-007-authentication.md) | `be2577e2a3cadcf7a273fce1071a81a2fc0ea699` | INHERITED |
| [docs/architecture/adr/ADR-008-calculation.md](adr/ADR-008-calculation.md) | `a4bd3a0284ac999bb970dfa8c919d6c2c3364a8f` | INHERITED |
| [docs/architecture/adr/ADR-009-public-data.md](adr/ADR-009-public-data.md) | `8c5a1b3a9b598d73acd2d7a5e797088c3fec05d4` | INHERITED |
| [docs/architecture/changes/ACR-001-market-data-rolling-retention.md](changes/ACR-001-market-data-rolling-retention.md) | `7b8afa7c81063feccf4c9afcc75941f0164d6b7d` | INHERITED |
| [docs/architecture/changes/ACR-002-chinabond-assessment-post.md](changes/ACR-002-chinabond-assessment-post.md) | `1bfe8a461287680afb8d89e8a42610e8c7ad490c` | INHERITED |
| [docs/architecture/changes/ACR-003-chinabond-assessment-safe-projection.md](changes/ACR-003-chinabond-assessment-safe-projection.md) | `ac760e7d1f157e4a1c8a13d40e28fde38918b984` | INHERITED |
| [docs/architecture/changes/ACR-004-chinabond-corrected-selector-time.md](changes/ACR-004-chinabond-corrected-selector-time.md) | `6c1c37492ae7a75d0516a874e6177efc8043379a` | INHERITED |
| [docs/architecture/changes/ACR-005-direct-sales-fund-universe.md](changes/ACR-005-direct-sales-fund-universe.md) | `5a8b16735e501f0d3b1153e3fc8514a9d235cd6b` | INHERITED |
| [docs/architecture/changes/ACR-006-chinabond-abc-source-role.md](changes/ACR-006-chinabond-abc-source-role.md) | `1997f8a2030b1050fc89a267f891d709dde969f5` | INHERITED |
| [docs/architecture/changes/ACR-007-source05-minimum-production-transport.md](changes/ACR-007-source05-minimum-production-transport.md) | `61ab4e201ecb7fb1a01df50bbbde549872737a8b` | INHERITED |
| [docs/architecture/changes/ACR-008-official-snapshot-availability-evidence.md](changes/ACR-008-official-snapshot-availability-evidence.md) | `24bd94922f53112c1d1c6f603b225396f6343715` | INHERITED |
| [docs/architecture/changes/ACR-009-source05-one-time-private-quarantine.md](changes/ACR-009-source05-one-time-private-quarantine.md) | `570c3359d9f4a134309fa987b9de6fec4c383e1e` | INHERITED |
| [docs/architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md](changes/ACR-010-source05-exact-issueracct-role-risk.md) | `4bfee9609eccb02b1c37241813c486993014cc90` | INHERITED |
| [docs/architecture/changes/ACR-011-source05-layered-transport-source-budget.md](changes/ACR-011-source05-layered-transport-source-budget.md) | `6840df6a353cd3c2643dcd45b1126e26b6cf29ad` | INHERITED |
| [docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md](changes/ACR-012-source05-option-a-reservation-ledger.md) | `e872e7c4e56ab001b2563971ef5cd13b5cad1f90` | INHERITED |
| [docs/architecture/changes/ACR-013-current-use-adapters-machine-maintenance.md](changes/ACR-013-current-use-adapters-machine-maintenance.md) | `7de1bb242878b70c62f336ede74a036270743000` | INHERITED |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md](MACHINE-MAINTENANCE-ARCHITECTURE.md) | `0199e289cdb5f06f8a233dda3a5836f7982c9c3f` | CHANGED |
| [docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) | `2da5494507a791cf4d6b7bde6a3e661da90d8c40` | CHANGED |
| [docs/architecture/changes/ACR-014-linux-unified-source-infrastructure.md](changes/ACR-014-linux-unified-source-infrastructure.md) | `3954af3de423bdf9cb6373bf0887be32f44f76d2` | INHERITED |
| [docs/architecture/changes/ACR-015-source02-eid-unified-formal-source.md](changes/ACR-015-source02-eid-unified-formal-source.md) | `dbdbd36b668a7b7177c4c1f0eb447d0e0405a638` | INHERITED |
| [docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md](changes/ACR-016-source02-owner-default-direct-sales.md) | `05fa4cbe777d9a9058fd6d852fb52862b0b6506a` | NEW |

本 scope 41正文（4 changed / 1 new / 36 inherited）；总72正文＝Product10 + Architecture41 + Plan21（9 changed / 3 new / 60 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`保持。仅BCR005明确21个exact code的DIRECT_SALES_ELIGIBILITY允许OWNER_POLICY_DEFAULT（policy_id OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / version V1 / effective2026-10-19），不扩至其他字段/份额。当前explicit official negative > positive > Owner default；Owner保留policy provenance、official_source_claim=false、source_id=null/NOT_APPLICABLE，不造official URL/document locator。58个EID direct-sales保留官方证据；其他八组632格仍official required；九business格711=690EID+21Owner，绝不称official/EID711。availability原basis/五分类不改，manager历史仍仅historical/corroboration/manual reference。

`SOURCE02_STATUS=NOT_PASS`，直至独立closure审查验证79/79 exact mapping、632/632 official-required、direct-sales79/79（58EID+21Owner）、business711/711（690EID+21Owner）、business守恒及当前用途条件，并fresh review PASS/0 material。治理publication不自授SOURCE02/source/transport/BodyStore/runtime PASS。NAV/WU013/SOURCE01独立不改。不得从manager/parent/已知值或额外Owner默认填其他缺格，不继续找manager/第三方。

最终业务freeze保持23parents /79shares /29可购48暂排2不合0未决，INELIGIBLE不因default YES重分类。本治理发布时WU014 runtime=NO；新指令明确closure fresh review PASS后本轮直接继续WU014候选，targeted→fresh独立code/security/maintainability review→最终exact tree fresh full后STOP返回Owner作集成决定，不开始WU016/WU020/下一WU，scheduler/cleanup仍DISABLED，不push/merge。Machine V4冻结基图+固定路径WU014 exact-runtime actual overlay协议按ACR016；overlay须code/tree/hash匹配并同受fresh review/full，缺失/失配MACHINE_MAP_STALE。其他WU/策略/UI/风险、安全/HTTP production/BodyStore/部署Gate不变；本docs-only治理不运行backend full、不把历史1946称fresh。
