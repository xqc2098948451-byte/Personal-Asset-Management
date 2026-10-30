# 2026-10-31 SOURCE05显式修复provider已部署

原a22/RC9ff封存、web扩展与Caddy保持。独立provider修复导航事件泵、隐藏农行标签、完整嵌套标题及中文日历语言/月份，仅原scheduler入口前移；当前PID 1026794/lease25，web979371/Caddy979421保持，四timer active。6项作业静态定义、profile/scope/原S/E及资源预算保持，闭合MMA.yaml字节不改，由[独立运行差异](../implementation/evidence/SOURCE05-NAVIGATION-FIX-20261030/runtime-map-amendment.json)和[实际证据](../implementation/evidence/SOURCE05-NAVIGATION-FIX-20261030/actual-deployment.json)表达。

现场单次验证通过：HTTP 200，响应147行，官方UI日期、银行、行序和响应身份绑定校验通过。 夜间诊断未写正式JobRun或报价入库，正常来源窗口/账本保持；40/44、WU042/Gate和其他来源/监测/weekly开放问题不变。观察器仅前移scheduler单元pin与prompt，原计划及quiet保持，未运行driver/weekly/crypto。R1真实失败、UI零POST观测和R2仅落盘未启用的记录均保留。

---

# 2026-10-30 债券公开资料：显式web扩展已部署

原a22/RC9ff封存不改；独立web扩展增加Owner GET和公开资料展示，单独清单验证每个新代码字节，不声称新接口属于旧RC。仅web启动入口、Caddy静态root和观察器相应web单元pin前移，scheduler913713/lease22、原数据库schema/来源/备份周期/S/E/预算/停止保护保持。闭合MMA.yaml字节不变，差异由[独立运行地图](../implementation/evidence/UI-BOND-PUBLIC-DATA-20261030/runtime-map-amendment.json)与[实际回执](../implementation/evidence/UI-BOND-PUBLIC-DATA-20261030/actual-deployment.json)表达；40/44和WU042待验收不变。

---

# 2026-10-30 简化持仓录入：独立前端已部署

对应[录入UI差异](../implementation/evidence/UI-MANUAL-ENTRY-20261030/runtime-map-amendment.json)与[实施记录](../implementation/UI-MANUAL-ENTRY-20261030.md)。代码main `999d73b7895b43f14bb6b8b0d70f07ee8af841c1`，112项相关验证、类型检查、构建与三模块合成浏览器通过。基金市值减收益推算成本、债券按Owner确认的100元面值换算且成本取交易总价；辅助输入仅tab草稿，仍走原签名预览/确认协议。仅新增静态包/Caddyroot与一次重启；原backend a22/RC9ff、旧UI目录、closed MMA.yaml、来源/作业/预算/原S/E保持。实际独立目录写入、配置校验、既有Caddy一次重启和三入口公网静态文件哈希核对通过；真实证据由该delta引用。后继metadata main用真实回执绑定相同运行树与受审delta blob，原开放问题和40/44/WU042待验收保持。

---

# 2026-10-30 策略具体校验提示：独立前端已部署

对应[策略UI运行差异](../implementation/evidence/UI-STRATEGY-VALIDATION-20261030/runtime-map-amendment.json)与[实施记录](../implementation/UI-STRATEGY-VALIDATION-20261030.md)。代码main `03df3dde15518dcbe4b93304354ad6f1f0cba719`；82项相关验证、类型检查、构建和合成浏览器通过。具体字段提示、错误定位/展开、修正重验不改变后端策略规则或保存确认。仅独立新静态包及Caddyroot/一次重启，原backend a22/RC9ff、上一UI目录、闭合MMA.yaml、来源/作业/预算/原S/E不变。实际独立目录写入、配置校验、既有Caddy一次重启及公网文件哈希核对通过；真实证据由该delta引用。后继metadata main用真实回执证明运行树与受审delta blob等价，原开放问题和40/44/WU042待验收保持。

---

# 2026-10-30 基金池申购筛选：独立前端已部署

对应独立[UI runtime-map amendment](../implementation/evidence/UI-PURCHASE-FILTER-20261030/runtime-map-amendment.json)，原机器版、封闭schema与顶层键保持原样。Owner要求“当前申购状态/限额”增加筛选；代码已实际集成main `06aafcb8e005f2cd8e1eb91fee74a9beba1a876c`，前端树 `1f06e989faa95ffa19f28af96cf6adb31f221653`。63项定向、类型检查、生产构建与合成数据桌面/390px浏览器检查通过；没有进行全量重测；服务器部署已由独立实际证据确认。

静态包与manifest独立放在新UIrelease，旧a22/RC9ff及其frontend/dist不改。后端实际仍a22、已确认六项作业及profile/月窗保持，原来源与监测问题仍开放。仅Caddyfile静态root精确替换并短暂重启既有Caddy，admin/ACL/TLS/证书/API代理和所有原服务预算不变；失败保留唯一停止保护，不自动撤STOP或恢复其他服务。

UI manifest及前后SHA/路径见独立delta和[实施记录](../implementation/UI-PURCHASE-FILTER-20261030.md)。已通过精确操作审查、真实配置校验、一次既有Caddy重启及公网4文件SHA回读；web/scheduler PID和原月窗不变。实际证据见独立delta引用。最终main为该真实代码main后继时，须证明frontend/backend/ops树等价与受审map blob绑定；真实merge/push/部署回执事后保存，不预报未来SHA。正式40/44、WU042未完成、S/E不重置、无生产授权。以下历史地图与冻结规范保留。

---

# 2026-10-29 V2 冻结政策发布事实层

对应新增 `wu042_staged_trial_v2_policy_publication`。受审Work 9cb6bd5977ac3534ee22ac178bc13e46b2c5c6d9，工程merge dcfb3c592edb789aeca427399d1f44837ee547c9，三方面独审PASS0。仅政策已集成发布，runtime map仍待新RC和实际运行核对；40/44、WU042未完成、S/E=null。此处允许的metadata层不重写下方规范或旧实际证据。

---

# 2026-10-29 WU042 分阶段试运行 V2（治理候选，待独审发布）

[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md) 前瞻替代旧WU042全验收先于起月的冲突条款；目标Product12/Architecture26/Plan23，Frontend4不变。个人备份/最新市场替换按UDR012；正式Gate5/8/9不变。当前40/44、WU042未完成、S/E=null。

MMA新增独立V2候选/发布/运行对齐/进度层。旧节点与资格数据保留历史；不能把旧feeccbd seal、旧G2配置或新治理层冒称新实际运行map。仅新增四个封闭允许键，additional_top_level_keys_allowed=false。

本段不证明已发布或已部署；下方旧正文完整保留其原时点。

---

# 2026-10-29 WU041 trial-profile 完成事实层

当前完成事实对应顶层JSON `wu041_wu042_trial_completion_publication`：WU041=`INTEGRATED_COMPLETE_TRIAL_PROFILE`，40/44（90.91%，WU001–WU038,WU040–WU041）。受测source `feeccbd05abd3bd9e07c94e6c157a025b12b6048` / tree `855de0b773215a822f6dfc4985e5137e272b6591`，execution `cf0ecafd-3cda-4e92-8cf0-0310c54c16d0`；完整native报告通过、独立完成评审PASS0/specPASS/qualityPASS、0P1/P2，实际工程普通merge `998452def83c5bdb7dcac3ed660a364e1ec4f34d` 的完整tree等于受测候选。证据与既有工程裁定见 [完成记录](../work-units/WU041-COMPLETION-20261029.md)。

本层仅更新当前完成进度，不覆盖下层真实WU040运行映射：actual backend7465882/static520dd56、原到期2026-11-04 09:10:56（Asia/Shanghai）保持。WU042实现代码已集成但实际source/jobs/GC/恢复/UI/故障验收未执行，新dispatcher/monitor/profile未激活；S/E为空、一个月NOT_STARTED。Product11/Architecture25/Plan22/Frontend4不变。正式Gate1 NOT_CLAIMED、Gate5 BLOCKED_INDEPENDENT_COPY、Gate8 OWNER_ONLY_UNCLAIMED、Gate9 PRODUCTION_NOT_AUTHORIZED、MMA-PREDEPLOY NOT_PASSED；WU039整体/WU043/WU044未完成。历史失败与真实guard事件保留，不声明无中断或生产资格。

metadata新SHA未重跑全套，实际代码/测试等价seal及publication自身审查/merge/push/远端结果由root外部事后回执记录：`D:/Asset Manage/wu041-wu042-trial-20261028/wu041-completion-publication-return.json`；不预报自身SHA或未来结果。Owner已取消关机，两台电脑保持运行。所有既有对象、closed schema与下方原文完整保留。

---

# 2026-10-28 当前trial准入政策发布 — 工程与观察未开始

对应顶层YAML `wu041_wu042_one_month_trial_policy_publication`，以受审Work `95e0a7df6afb9e43e369148a2933e96b120bf5c0` 与普通merge `a4bd6570cb8947c357a5220934315f0dd5c0a9d5` 发布V11/V25/V22，当前仍39/44；041/042只有实际trial验收/审查/集成后才按profile完成。正式Gate5/8/9及生产保留，S/E尚为空。此层是政策状态而非新dispatcher/monitor已部署；实际运行层仍以旧已验证040为准。root实施裁定要求最终trial签验G6 UI先于G7故障，中央stdlib配置loader及紧急停止预算隔离；实施前澄清draft，不改变原正式Gate。

后续publication review/普通main push/fresh验证结果不预报；下层候选及历史原件保留。实际新runtime reconciliation待工程与现场证据完成后生成。

---

# 2026-10-28 一个月trial政策候选

对应新顶层 `wu041_wu042_one_month_trial_policy_candidate`。这是未发布政策层，非实际dispatcher/monitor/一月运行完成声明；当前39/44，WU040实际映射及原对象保留。批准trial口径与formal Gate严格分离，必须补工程/真实证据后才可完成041/042并开始月计时；formal Gate5/8/9、MMA-PREDEPLOY不自动通过。新schema仅显式加入本轮policy/publication/runtime/completion四个允许键，additional_top_level_keys_allowed保持false。

---

# 2026-10-28 当前运行验收：WU040 完成，39/44

YAML `wu040_completion_publication` 的当前状态已更新为 `WU040_FORMAL_COMPLETION_OWNER_MANUAL_ACCEPTANCE_CLOSED`：Owner 在此前约定的客户端关闭/独立浏览器重新登录/总览与系统设置读取上下文中反馈“验证完毕”。人工结果来源为 Owner 报告，未伪称由 Codex 执行或提供精确操作时间。

当前正式集合 WU001–WU038,WU040，共39/44。新 RC/status 验收件位于 `docs/work-units/evidence/WU040-ACCEPTANCE-20261028/`；顶层 `current_binding_override` 覆盖下层历史待验收字段，旧工程publication完整保留在 `previous_engineering_publication`，其他机器对象及原历史正文不改。源码/配置/拓扑仍与 main d62c151、实际backend7465882/static520dd56绑定；未来metadata descendant须保持等价路径。

WU039整体、Gate5、正式Gate1、Gate8/9、MMA-PREDEPLOY和观察期起点保持原未完成/阻断/未授权状态。本次仅验收记录，不新增业务API、schema、作业、来源动作或费用；下方旧标题和待验收说明只保留其原时点。见[验收闭合记录](../work-units/WU040-ACCEPTANCE-20261028.md)。

---

# 2026-10-28 当前 WU040 工程集成绑定 — 手工验收待完成

对应最高优先级 YAML `wu040_completion_publication`：受审Work `905f233eeacf9d6331453739a82fecdd18645d26` 经普通merge `063b413c18ab8445718eb623c6b5e97e50c7ea27` 集成本地main，tree与Work相同。backend、frontend、ops/server与实际部署源码7465882的canonical子树相同；实际静态产物仍为520dd56，精确导出行尾与dist绑定见既有seal。下层runtime reconciliation的“final main pending”只保留其候选编写时点，当前绑定由本publication明确覆盖。未来metadata descendant只有保持这些路径及受审runtime事实不变才可继承此等价关系。

工程review PASS/0，实际运行核验已交付；**WU040=false、38/44、Codex关闭手工步骤NOT_PERFORMED**。WU039整体、Gate5阻断、Gate1/8/9和MMA-PREDEPLOY原门槛不变。本层不预报后续publication review/push结果，事后回执见工程报告。以下候选/历史层原件保留。

---

# 2026-10-28 WU040 实际运行核对层 — 待最终复审/集成与手工验收

本层对应 YAML `wu040_runtime_completion_reconciliation`，覆盖下方历史部署计划/旧实施时点；只描述本次受限非生产实例。正式进度仍为 WU001–WU038，38/44；WU039 Phase1 满足前置，WU039 整体与 Gate5 仍未完成。

| 实际项目 | 核对结果 |
| --- | --- |
| 后端/前端 | backend release `74658829b71fdeed86e99e46828a04f54d59b29c`；static release `520dd56bef85cd7be11b1c1db61d1a3e194efc80`。app tree `27ba971b75e6a88a1ce54e3216b3d9fbee3969e6`、frontend tree `8c6735e5d7cf43069b7969834d74af9ece9892e2`；实际 dist 匹配既有受审三文件 |
| 运行接口 | Caddy 同源静态/API，经 10.0.0.11/127.0.0.1 TCP443；Waitress 仅127.0.0.1:18000；公开存活、鉴权、既有业务 API，无新业务端点 |
| 运维模块/接口 | `pam.config.{production,runtime,preflight,lifetime,storage_guard}`；实际 CLI/单位/配置与两个 RC/status schema 见机器层和运行手册；start/stop/status/health 是 control.sh 子命令 |
| 版本/依赖 | Python3.13.16、SQLite3.53.1、Django5.2.18、DRF3.18.3、Waitress3.0.2、Caddy2.11.7；锁、migration/calculator/adapter/dist/config 的精确哈希见 ReleaseCandidateManifest |
| 来源/adapter | 原 registry、official_profiles、source_policy 与七个 adapter 文件能力保持；真实请求0，未激活、不追认来源通过 |
| 作业 | 独立 scheduler 模板和持久化实现可用；实际单元未安装/未运行、启用定义0、作业0、NO_LEASE；业务启动另需操作授权 |
| 持久化/配置/秘密 | 根与release分离；SQLite DELETE/FK/60 migrations，DB0600、私有目录0700、日志0600；启动只读预检，不自动 migrate/VACUUM；秘密不入图、不进静态目录 |
| 日志/资源 | 固定 web.log/caddy.log，1MiB阈值、三归档、copytruncate/compress；现有 guard 成功后轮转，异常通过既有 expiry 服务停止入口；活动四单位合计1008MiB/100%单CPU |
| 健康 | 可信 HTTPS、鉴权14个GET、数据库检查通过；scheduler NO_LEASE、来源未激活，不能以存活信号代替全系统/金融数据健康 |
| 保留/回退 | 合成非空 pin/policy/body/checkpoint/batch/prune intent/PRUNING 跨真实进程 old/new/old 保持；实际部署回退保持89张稳定表/结构/body。显式恢复测试与启动不自动恢复分别记录 |
| 备份 | Phase1代码已集成，真实运行备份/恢复未执行，独立副本未交付，Gate5阻断；私有 staging 目录不表示已完成备份 |
| 独立性/期限 | user systemd + linger + SSH断开后的登录核验通过；实际关闭 Codex Desktop 尚未执行。期限仍为北京时间2026-11-04 09:10:56，无费用/域名/权限扩展 |
| 集成/生产 | 实际 source refs 与未来main须通过真实普通merge/tree/blob绑定；当前尚待最终复审/集成。MMA-PREDEPLOY、Gate1/8/9 不由本层通过 |

完整记录见[工程收尾报告](../work-units/WU040-COMPLETION-20261028.md)及[证据索引](../work-units/evidence/WU040-COMPLETION-20261028/evidence-index.json)。下方旧层保留原时点，生产部署时仍须用最终 integrated main 重新核对，不能沿用本测试层跳过前置。

---

# 2026-10-28 WU040完成准入正式治理发布

对应YAML `wu040_phase1_completion_policy_publication`，优先于下方候选/历史层。受审Work `25d392fd685d322447cdfc5f1b871bb4431c0c30` 经普通merge `0e91cd7a703958a0f9ae9a4e9a209c94b93cdfd7` 本地集成，V10/V24/V21政策发布；远端仍待独立publication审查和fresh核验。只改变WU040前置验收，工程完成待自身验收/集成；当前38/44，WU039整体与Gate5仍阻断，Gate1/8/9和生产不因本发布通过。实际runtime/MMA部署层将另行核对。

# 2026-10-28 WU040完成准入候选机器映射

本节对应YAML `wu040_phase1_completion_policy_candidate`，政策目标V10/V24/V21；只调整WU039→WU040的Phase1验收条件，治理发布不计完成。未来WU040工程验收及集成通过后才为39/44，WU039整体与Gate5仍阻断。最新实际runtime映射将在WU040收口时另行记录，不把本政策层当实际部署或MMA-PREDEPLOY通过。旧层原字节/对象保留历史语义。

# 2026-10-28 WU039 Phase 1 代码集成状态机器映射

本节对应 YAML 顶层 `current_wu039_phase1_integration_publication`，优先于下方治理政策及历史实现映射。受审候选 `f6571b1dc97e520e1fb8435514810a91d3efa6cc` 经普通 no-ff merge `bee6bebda6fbb7f3aaf5d677b8fb852c3f9e43e8` 集成；parents 为 `c7d4e2d359219d7b2e14669ce3c43bc41d253114` / `f6571b1dc97e520e1fb8435514810a91d3efa6cc`，完整 tree `5c7ece31ed5526de6e23e52b77edf4892760efae` 与候选一致，23 个变更 blob 相同。状态创建时独立 publication review 与远端推送仍待完成。

| 状态 | 精确含义 |
| --- | --- |
| Phase 1 | `PHASE1_IMPLEMENTED_REVIEWED_LOCAL_ONLY`；代码能力集成，原始 Linux 合成材料全量门禁通过 |
| WU039 整体 | `WU039_INTEGRATED_COMPLETE=NO`；Phase 2 独立副本及真实取回未交付 |
| Gate5 | `BLOCKED_INDEPENDENT_COPY`，`BACKUP_RESTORE_PASS=NOT_PASSED` |
| WU040 | `NOT_STARTED`；只有另获授权才可做有界非生产测试准备 |
| 观察期 | `ACTUAL_OPERATIONAL_START=NOT_ESTABLISHED`，`TWO_MONTH_REVIEW=NOT_STARTED` |
| 计数 | 79 requirements、44 WUs、100 direct edges、完成 WU001–WU038、38/44（86.36%） |

本映射不表示实际服务器运行、备份、恢复、正式密钥、生产迁移或部署。Product V9 / Architecture V23 / Plan V20 / Frontend V4 治理权威及全部旧映射保持；远端最终结论以 `D:/Asset Manage/wu039-phase1-final-integration-20261028/owner-return.json` 的事后核验为准。

# 2026-10-26 UDR-002 Phase 1 正式治理发布机器映射

本节对应 YAML 顶层 `udr002_phased_local_backup_publication`，优先于下方候选与历史状态 overlay。Product V9/BCR-009、Architecture V23/ACR-022、Plan V20/IPCR-019 已本地正式治理发布；`tencent-pam` 的 PAM 专用同机备份仅为获批**过渡政策**，实际目录、账号、服务、密钥、备份及恢复均未实施。exact reviewed candidate `869b36def6c047ed7cbc97da78c996a53be2730e` 经 no-ff merge `6feb0d3ede055c79159ea6b84c2004a062c62d8b` 集成，完整 tree `ed272887068a1f900d3e0b2ba039a2d3caedcf91` 等价。远端发布在本状态创作时待独立审查与普通推送。

| 当前治理状态 | 精确含义 |
| --- | --- |
| Phase 1 | `LOCAL_TRANSITIONAL_BACKUP_POLICY_APPROVED`；无独立故障域，实际 WU039 未开始 |
| Phase 2 | `OWNER_REVIEW_PENDING`；独立介质、正式密钥/恢复责任、保留/容量/费用/RPO/RTO/自动删除未批准 |
| 起算 | `ACTUAL_OPERATIONAL_START=NOT_ESTABLISHED`；两个月观察尚未开始 |
| WU039/WU040 | 均 `NOT_STARTED`；未来 Phase 1 受审集成后才可能单独授权 WU040 有界非生产准备 |
| Gate5/生产 | `BLOCKED_INDEPENDENT_COPY`；Gate1–9 未因治理发布 PASS，Gate9 仍独立授权 |
| 计数 | 79 requirements、44 WUs、100 direct edges、WU001–WU038 完成、38/44 |

本发布 overlay 不证明实际 Linux 拓扑、容量、备份/恢复或 MMA-PREDEPLOY 已验收。下方候选和历史映射保留创建时点；远端最终状态以仓库外 `D:/Asset Manage/udr002-phased-local-backup-final-integration-20261026/owner-return.json` 的 fresh 验证为准。

# 2026-10-26 UDR-002 分阶段本地备份候选机器映射

状态 `CANDIDATE_NOT_PUBLISHED`；当前发布权威仍为 Product V8 / Architecture V22 / Plan V19，精确 base main `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`。本节与 YAML 顶层 `udr002_phased_local_backup_candidate` 对应；旧 Linux-first publication 与所有历史 map 原样留在下方。候选 UDR-002 / BCR-009 / ACR-022 / IPCR-019 不等于 runtime、主机拓扑或 Gate 已实施。

| 绑定 | 阶段候选状态 | 不得推导 |
| --- | --- | --- |
| 主机/路径 | `tencent-pam` 的 PAM 专用 DB/evidence/backup-staging/restore/log/config 根仅为 PLANNED；Bond 清理回执的 47G 为历史空间观察 | 已创建目录/账号、当前容量足够、独立故障域 |
| WU039 Phase 1 | 未来 Online Backup + lease/GC/PRUNING + manifest/hash + age 能力 + 本地新目录恢复；`PHASE1_NOT_IMPLEMENTED` | `INTEGRATED_COMPLETE` 或 independent copy VERIFIED |
| WU039 Phase 2 | off-host/独立故障域密文副本及真实取回恢复；`PENDING_OWNER_LONG_TERM_DECISION` | 两个月到期自动采购/迁移/删除 |
| WU040 | 仅 Phase 1 代码受审集成且另获授权后 `LIMITED_PHASE1_TEST_PREPARATION` | 正式完成或向 WU041 自动传递依赖 |
| Gate5 | 本地恢复仅 `LOCAL_RESTORE_CHECK`，缺独立副本则 `BLOCKED_INDEPENDENT_COPY` | BACKUP_RESTORE_PASS、Gate6–9 PASS |
| 观察期 | `ACTUAL_OPERATIONAL_START=UNRECORDED`，由后续获批非生产真实运行及 Owner 确认 | 从候选提交日期起算 |

服务账号、密钥保管、日志/权限、Caddy/HTTPS、对象介质、费用、包实测尺寸及恢复目标仍须未来 WU040/041 真实 reconcile。正式生产前的 MMA-PREDEPLOY 必须绑定最终 integrated main/拓扑、fresh 审查和 Gate1–9；本候选图不得充作部署前完成证据。79 requirements /44 WUs /100 直接边/38 已完成保持。

# 2026-10-26 Linux-first governance publication status

Status: BCR-008 / ACR-021 / IPCR-018 reviewed and locally published as Product V8 / Architecture V22 / Plan V19. This is a governance status overlay; the candidate planned topology below remains historical and WU039–WU044 runtime remains NOT IMPLEMENTED. The exact reviewed candidate `e29855bc2029b0da28bffb6700773d49d88643d5` and ordinary no-ff merge `b574e8b0ee04a738052ad6695a315aa85bb0e469` have equal complete tree `092c5d1ac878787e2388a2def2ee3e7b8d3a4b89`. Original independent review session logs and separate supplemental reviews are bound in `D:/Asset Manage/linux-first-governance-recovery-20261026/evidence-recovery.json`; the previous STOP record remains at `D:/Asset Manage/linux-first-governance-final-integration-20261026/owner-return.json`. Remote publication is pending independent status review, race gate, ordinary push and fresh verification.

The currently approved Linux-first contract requires Gate1 automation, Gate2–7 isolated Linux testing, Gate8 personal user acceptance and a separate future Gate9 production authorization. Test deployment does not authorize real-source requests, scheduler activation, GC/retention cleanup, backup/restore, destructive drills, production migration or production deployment. The 79 requirements, 44 WUs, 100 direct edges and completed WU001–WU038 remain unchanged; WU039 awaits UDR-002. The actual Linux host, services, paths, keys, TLS and cost remain TBD until separately authorized WU040/041 reconciliation.

# 2026-10-26 ACR-021 / IPCR-018 Linux-first governance candidate

Status: CANDIDATE / NOT PUBLISHED. This is planned topology only; it does not change the actual WU001–WU038 integrated inventory or mark WU039–WU044 implemented. Published Product V7 / Architecture V21 / Plan V18 remain authoritative pending Owner publication. Exact base main: dc8b364d9e1c26e509b84c3c4b1ca6c429584a6a. Companion machine overlay: `linux_first_server_testing_candidate` in YAML. Historical STOP/FAIL and all lower overlays remain.

| Component / boundary | Isolated Linux test target | Current state |
| --- | --- | --- |
| Entry | Caddy static Vue build + same-origin HTTPS API proxy; controlled authenticated ingress; public ingress closed by default | PLANNED; host/TLS/entry TBD |
| Web | Python/Django/DRF/Waitress bound to loopback, DEBUG=False; dedicated non-root systemd unit | PLANNED; unit/path/version TBD |
| Worker | Separate non-root systemd scheduler unit, disabled by default; single lease owner and bounded jobs | PLANNED; activation requires separate authorization |
| Persistence | Dedicated test SQLite DELETE/FK database, evidence/body and config roots, independent secrets/keys, no production mounts | PLANNED; exact paths/permissions TBD |
| Recovery | Encrypted independent backup and separately isolated restore root/identity/key/network | PLANNED WU039/042; operation authorization required |
| Observability | Restricted logs, rotation, service/DB/source health, failure and last maintenance state | PLANNED; retention/path/health probes TBD |
| Resource boundary | Owner approved provider/host, size, cost cap, duration, shutdown/cleanup plan, nonproduction data | UNDECIDED; no purchase or access |

WU040 must reconcile actual code paths, public interfaces, source registry, scheduler/config/safety, storage/backup/health and service topology against the exact future RC. WU041 validates map schema/paths/symbols and Gate1 automation; WU042 records Gate2–7 only after exact test and operation authorizations; WU043 user signs Gate8; WU044 rechecks final integrated main and final production topology with fresh independent architecture/security/maintainability review before production Gate9. Test topology approval, service startup and test release log cannot satisfy MMA-PREDEPLOY or Gate9. Any unresolved critical host, network, key, storage, backup, health or cost binding blocks actual deployment readiness. Rollback stops test services/ingress and preserves evidence; production remains untouched.

本候选将 YAML `contract_schema.allowed_top_level_keys` 精确列入 17 个既有历史 overlay 与本次候选 overlay，保持 `required_top_level_keys` 原基础结构及 `additional_top_level_keys_allowed=false`。未来 WU041 对完整 machine map 验证 required subset、exact allowed superset、唯一键与类型；新增 overlay 必须显式改 allowlist 并受审，不因历史 overlay 而默认允许任意顶层键。实际 GC/retention cleanup 演练也在 machine map 的独立授权清单中，Gate4 前须有范围与恢复点。

# 2026-10-26 WU031–WU038 actual integrated frontend reconciliation

本节与 YAML `current_frontend_wu031_038_integration_reconciliation` 为最新前端实现/状态 overlay；下方所有 overlays 保留原文与原时点。

```text
WU031_STATUS=INTEGRATED_COMPLETE
WU032_STATUS=INTEGRATED_COMPLETE
WU033_STATUS=INTEGRATED_COMPLETE
WU034_STATUS=INTEGRATED_COMPLETE
WU035_STATUS=INTEGRATED_COMPLETE
WU036_STATUS=INTEGRATED_COMPLETE
WU037_STATUS=INTEGRATED_COMPLETE
WU038_STATUS=INTEGRATED_COMPLETE
FRONTEND_BATCH_STATUS=INTEGRATED_COMPLETE
PROJECT_PROGRESS=38/44
PROJECT_PROGRESS_PERCENT=86.36%
COMPLETED_WORK_UNITS=WU001-WU038
REQUIREMENT_COUNT=79
WU_COUNT=44
DIRECT_DAG_EDGES=100
MAIN_BEFORE=25fb69f18f00a4b14f12f1bca8eebf8b6cf9ec63
REVIEWED_CANDIDATE=a2eb71278acab5c31a37241ea2a12898697488e5
CANDIDATE_BRANCH=frontend-wu031-038-complete-20261026
FRONTEND_BATCH_MERGE_COMMIT=f64994935726949d20c0a6045eb681ac80838fce
MERGE_PARENT_1=25fb69f18f00a4b14f12f1bca8eebf8b6cf9ec63
MERGE_PARENT_2=a2eb71278acab5c31a37241ea2a12898697488e5
MERGE_METHOD=ORDINARY_NO_FF_MERGE
MERGE_CONFLICTS=NONE
MERGE_TREE_EQUALS_REVIEWED_CANDIDATE=YES
FRONTEND_TREE_EQUIVALENCE=PASS
TEST_TREE_EQUIVALENCE=PASS
REVIEWED_BLOBS_EQUIVALENCE=PASS_77_FILES
BACKEND_UNCHANGED=YES
SCHEMA_UNCHANGED=YES
MIGRATION_BLOBS_UNCHANGED=YES_52_FILES
FRONTEND_BASELINE=FRONTEND_BASELINE_V4
PRODUCT_BASELINE=PRODUCT_BASELINE_V7
ARCHITECTURE_BASELINE=ARCHITECTURE_BASELINE_V21
IMPLEMENTATION_PLAN=IMPLEMENTATION_PLAN_V18
INTEGRATION_REVIEW=PASS_0_MATERIAL_FINDINGS
WU027_STATUS=INTEGRATED_COMPLETE
API_CLUSTER_FULL_GATE=PASS
WU039_STATUS=TECHNICAL_PREDECESSORS_SATISFIED_WAITING_OWNER_AND_UDR002
WU039_IMPLEMENTED=NO
WU039_MODULE_STATE=PLANNED_NOT_IMPLEMENTED
WU040_STATUS=NOT_ELIGIBLE_UNTIL_WU039_INTEGRATED
WU040_IMPLEMENTED=NO
WU040_MODULE_STATE=PLANNED_NOT_IMPLEMENTED
RUNTIME_TESTS_RERUN=NO_INHERITED_EXACT_CANDIDATE_EVIDENCE
STATUS_REVIEW_AT_AUTHORING=PENDING_FRESH_INDEPENDENT_REVIEW
REMOTE_STATUS_AT_AUTHORING=PENDING_STATUS_REVIEW_AND_ORDINARY_MAIN_PUSH
NEXT_ACTION=RETURN_TO_OWNER_FOR_WU039_IMPLEMENTATION_DECISION
```

原始候选证据通过实际日志、退出码、测试结果及 SHA-256 核验：19 文件 / 310 单元与组件测试、55 E2E、8 补充视觉测试、208 PNG，以及 710 个相关 API/合同/集成/安全测试。typecheck、lint、production build 通过。API 执行 whole HEAD 为 `18fbd0c16fe601ae76940018e0488e92829ff446`，以相同 backend 子树、17 份测试 Git blob 和 3 份依赖 Git 字节绑定本候选；不将其写成相同 whole tree，也不冒称本轮重跑或完整后端测试。原始失败与修复、0b6e4fc 的两项 material finding、最终 a2eb712 的关闭证明及全部历史 STOP 保持。

八个 WU 分别核对冻结需求、scope、DTO、定向测试、业务状态、安全和独立 UI 回滚范围，完整矩阵在外部证据目录。前端只呈现服务端已发布值；缺失、陈旧、冲突和未知不补零或伪造正常。债券贡献/流动性/现金流、指数参考、账户存放资料及历史完整目标假设等既有 DTO 限制保持明确不可评估。WU038 的 backup/restore 仍为 UNKNOWN/null/NOT_AVAILABLE，WU039 provider 未实现。bundle 约 2.37 MB（gzip 772 KB）为原候选保留限制。

WU001–WU030 已逐项依据现有完成记录和实际 Git ancestry/integration 核验，新增八项后完成集合为 WU001–WU038。WU027/system read API 及 API cluster full gate 已集成状态保留。WU039 的直接与传递技术前置已满足，但 UDR-002 的独立介质/容量、密钥保管与恢复操作、保留策略及 RPO/RTO 决策和独立实施授权仍未完成，因此沿用现有 admission 状态。WU040 的已满足前置包括本批八项，剩余直接技术阻塞为 WU039；UDR-001/后续验收授权仍各自适用。两者 module state 均保留既有枚举 PLANNED_NOT_IMPLEMENTED，不启动任何后续 WU。

本独立 status commit 只向 DEVELOPMENT_STATUS 和既有 MD/YAML machine map 追加最新 implementation/status overlay；旧 map、冻结 schema/产品/架构/前端正文、manifest、DAG、历史证据与 STOP 原字节保留。这里记录真实 merge 及已完成 integration review；创作时 status review、status SHA、push 和远端发布尚未发生，不预写成功。实际审查、普通 push 与 fresh remote verification 事后写入 `D:/Asset Manage/frontend-wu031-038-final-integration-20261026/owner-return.json`。完成本轮后返回 Owner 并 STOP，不开始 WU039/040/041，不执行服务器操作。

---

# 2026-10-26 WU027 actual integrated runtime reconciliation

本节与 YAML `current_wu027_integration_reconciliation` 为最新 WU027 completion、system read API、API cluster、30/44 及 WU039 admission 状态权威。下方全部 historical candidate/planned/review/STOP overlays 保留原文和原时点。

```text
WU027_STATUS=INTEGRATED_COMPLETE
WU027_COMPLETION=PASS
PROJECT_PROGRESS=30/44
PROJECT_PROGRESS_PERCENT=68.18%
COMPLETED_WORK_UNITS=WU001-WU030
REQUIREMENT_COUNT=79
WU_COUNT=44
DIRECT_DAG_EDGES=100
MAIN_BEFORE=c94111b4566384a098142543e07ba5e8685956b1
REVIEWED_CANDIDATE=10807c018d3d6c9d8e4ad3cf95152832f1e2a88a
WU027_MERGE_COMMIT=f45e1f6f0d6003be63b8c5599a8b4e0c2ef68a02
MERGE_METHOD=ORDINARY_NO_FF_MERGE
MERGE_CONFLICTS=NONE
MERGE_TREE_EQUALS_REVIEWED_CANDIDATE=YES
SYSTEM_HEALTH_API_IMPLEMENTED=YES
SYSTEM_SETTINGS_API_IMPLEMENTED=YES
SYSTEM_READ_SCHEMA_VERSION=system-read-v1
SYSTEM_SETTINGS_WRITE_HTTP_API=NO_NOT_FROZEN
INDEPENDENT_REVIEW=PASS_0_MATERIAL_FINDINGS
TARGETED=116 passed / 0 failed / 0 errors / 0 skip
DEPENDENCY_CONE=1702 passed / 0 failed / 0 errors / 0 skip
FULL_BACKEND=3394 collected / 3391 passed / 0 failed / 0 errors / 3 existing skips / exit0
FULL_BACKEND_RUN_COUNT=1
FIRST_FULL_RESULT=PASS_EXIT_0
FINAL_FULL_RESULT=PASS_EXIT_0
RUNTIME_TESTS_RERUN=NO_EXACT_TREE_EQUIVALENCE
API_CLUSTER_FULL_GATE=PASS
HIGH_RISK_WU026_FULL_GATE=PASS
NEW_DATABASE_SCHEMA_REQUIRED=NO
MIGRATION=NONE
OLD_MIGRATION_BLOBS_CHANGED=NO
RUNTIME_DB_MIGRATION_EXECUTED=NO
SCHEDULER_STARTED=NO
RETENTION_CLEANUP_EXECUTED=NO
REAL_SOURCE_REQUEST_PERFORMED=NO
WU039_STATUS=TECHNICAL_PREDECESSORS_SATISFIED_WAITING_OWNER_AND_UDR002
WU039_IMPLEMENTED=NO
STATUS_REVIEW_AT_AUTHORING=PENDING_FRESH_LIGHTWEIGHT_INDEPENDENT_REVIEW
REMOTE_STATUS_AT_AUTHORING=PENDING_STATUS_REVIEW_AND_ORDINARY_MAIN_PUSH
NEXT_ACTION=RETURN_TO_OWNER_AND_STOP_NO_AUTOMATIC_WU039
```

ordinary merge complete tree=`544de48b7eb9c2b5211faef0adce6a0ce1bc34cf`；父序 BASE / reviewed candidate、无冲突、9 个 reviewed changed-file blobs 和 backend/runtime/API/tests 树精确相等。实际符号为 `api.system.health/settings`、`SystemHealthDTO/read_system_health`、`AllowedSettingsDTO/read_settings`、`system_retention.retention_health/storage_health`，完整 Git blob bindings 在 YAML。两个 GET routes 使用 system-read-v1，owner/session/no-store/strict query/method/typed allowlist；无 secret/path/raw payload、generic settings dump 或业务写入。

scheduler 独立 lease/heartbeat/generation；source validation / transport / accepted business date 分离，逻辑 source 与 revision scope 明确；retention 当前策略与历史 run/start checkpoint、实际 committed progress 分开；backup/restore 在 WU039 前 UNKNOWN/null，maintenance/release 只来自显式 MaintenanceRecord。现有 52 份 migration Python blobs 保持，无新增 schema、runtime DB migration、scheduler/source/cleanup 执行或 frontend 修改。

116 targeted / 1702 dependency / 3391 full passed + 3 existing skipped / exit0 由 exact reviewed tree、原始 JUnit/node、退出码和 SHA 继承；唯一 full run，API cluster full gate PASS，历史 WU026 high-risk gate 独立保留 PASS。fresh integration review PASS/0 material；本 status 创作时独立 status review 与 remote push pending，不预写自身 SHA 或发布成功；实际绑定见 `wu027-final-integration-20261026/owner-return.json`。

已逐项证明 WU028/029/030 正式集成，完成集合 WU001–WU030=30/44（68.18%），79 requirements / 44 WUs / 100 direct DAG edges 保持。WU039 全部传递技术前置满足，但 UDR-002 与独立实施授权仍 pending；未开始其他 WU、backup/restore、介质连接或部署。Architecture V21 / Plan V18 / Product V7 / Frontend V4 不变。完成后 STOP。

---

# 2026-10-25 WU026 actual integrated runtime reconciliation

本节与 YAML `current_wu026_integration_reconciliation` 为最新 WU026 completion/capability/progress authority；下方 candidate/planned overlays 为历史记录。MAIN_BEFORE=`b585364912775763c48a4e07c42f6486e98a5604`，reviewed candidate=`bc0e49d60228a1ec119a219405e9e8c7191fa219`，actual ordinary no-ff merge=`7e69ff842eb8609f225e800318d47341429af14c`；parents 为 base/candidate，无冲突，complete tree=`e3e87c47e63e80888bd8fb3c48cf332dfe332d92` 与 candidate exact equal。

WU026_STATUS=INTEGRATED_COMPLETE；WU026_COMPLETION=PASS；PROJECT_PROGRESS=29/44（65.91%）。API_MUTATION_RECEIPT、DURABLE_API_IDEMPOTENCY、TRANSACTION_AWARE_HISTORY_AMENDMENT、HISTORY_READ_API、HISTORY_AMENDMENT_API、HISTORY_DTO、AMENDMENT_DTO、CRASH_SAFE_HISTORY_MUTATION 八项 capability 均 INTEGRATED。Architecture V21 / Plan V18、Product V7 / Frontend V4 保持。

| Actual integrated runtime | Exact source binding / boundary |
| --- | --- |
| `core.models.ApiMutationReceipt` | success-only immutable receipt；unique owner/mutation_kind/key；无 body/secret/state/expiry |
| `core.0002_api_mutation_receipt` | INTEGRATED_EXACT_REVIEWED；blob `8114a0314d57dc5d9c337c13c14951fcd3336d2a`；new core schema YES / new history schema NO |
| `core.idempotency` / controlled transaction root | canonical request + receipt-first exact replay；单 outermost BEGIN IMMEDIATE；no nested root/on_commit |
| `history.amendments` | transaction-aware primitives 与原 public wrappers 共用唯一 mutation body，签名及 domain 行为保持 |
| `api.history` / `api.history_mutations` / `api.urls` | history-read-v1 七条 list/detail/snapshot/report preview/commit routes；current owner/session/CSRF/no-store |
| immutable HistoryDTO / AmendmentDTO | original/corrected 分开；original hash/strategy/date/source 保持；GC/PRUNED 仍 VALID；availability unavailable 不等于 integrity failure，无 replay overclaim |

backend/runtime/tests/API/core trees 与 candidate 精确相同（完整 blob/symbol bindings 在 YAML）；51 份旧 migration blobs 保持，唯一新增 migration 仍 core.0002。MIGRATION_CODE_STATUS=INTEGRATED_EXACT_REVIEWED；MIGRATIONS_EXECUTED=NO；RUNTIME_DB_MIGRATION_EXECUTED=NO。没有 integration edit、额外 migration 或实际 DB migrate。

证据继承：targeted110 PASS、dependency1477 PASS（exact current node reconciliation）、security/crash PASS、independent review PASS/0 material；full3278 collected / 3275 passed / failed0 / errors0 / 3 existing Windows PowerShell entrypoint skips / exit0，FULL_BACKEND_RUN_COUNT=1，FIRST_FULL_RESULT=FINAL_FULL_RESULT=PASS_EXIT_0。TARGETED/DEPENDENCY/SECURITY_CRASH/FULL RERUN 均 NO_EXACT_TREE_EQUIVALENCE；INDEPENDENT_CODE_REVIEW_RERUN=NO_RUNTIME_CHANGE。原 failure/interruption/platform supplemental/precheck 证据继续保留，不声称开发期首轮全绿。

ROOT_STOP=STOP_WU026_DURABLE_IDEMPOTENCY_GAP；治理关闭 CLOSED_BY_PUBLISHED_ACR020_IPCR017 保持；WU026_RUNTIME_GAP=CLOSED_BY_INTEGRATED_WU026_IMPLEMENTATION。继承 WU023/022/021、WU020 retention、WU024/025、core transaction、account/strategy idempotency invariants PASS。

API_CLUSTER=WU024_WU025_WU026_WU027；WU024/025/026 integrated，WU027 NOT_IMPLEMENTED。HIGH_RISK_WU026_FULL_GATE=PASS；API_CLUSTER_FULL_GATE=PENDING_UNTIL_WU027_EXACT_CANDIDATE。WU027_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU039_STATUS=NOT_ELIGIBLE_UNTIL_WU027_INTEGRATED。

自动审查临时目录清理此前 POLICY_BLOCKED，TEMP_DIRECTORY_DELETE_EXECUTED=NO，REPOSITORY_IMPACT=RUNTIME_IMPACT=NONE；本轮未尝试或绕过。RUNTIME_TESTS_RERUN=NO，scheduler enabled=NO，real source request=NO，system APIs/WU027 implemented=NO。

本独立 status seal 仅三份 metadata；actual merge/status 的 fresh lightweight review 和 remote publication 以外部 `wu026-final-integration-20261025/owner-return.json` 为事后精确证据，创作时不预写未来自身 SHA/review/push 成功。NEXT_ACTION=RETURN_TO_OWNER_FOR_WU027_IMPLEMENTATION_DECISION。

---

# 2026-10-25 WU026 runtime implementation candidate

本节与 YAML `current_wu026_runtime_candidate` 为本分支最新 WU026 runtime capability overlay；下方治理 publication 的 PLANNED_NOT_IMPLEMENTED 为原时点记录。BASE=`b585364912775763c48a4e07c42f6486e98a5604`，branch=`wu026-history-read-amendment-runtime-20261025`，`CANDIDATE_NOT_INTEGRATED`，正式 progress=`28/44`，WU027 仍等待 Owner。

实际符号：`pam.core.models.ApiMutationReceipt`、`pam.core.idempotency.execute_idempotent_mutation`、WU023 `commit_snapshot_amendment_in_transaction` / `commit_report_amendment_in_transaction`、`pam.api.history` 的 list/detail 及 `pam.api.history_mutations` 的 snapshot/report preview/commit。唯一新增 migration=`core.0002_api_mutation_receipt`，无 history schema；`history-read-v1` 七条路由。原 WU023 public wrappers、WU024 asset-read-v1 与 WU025 risk-goal-read-v1 契约保留。

receipt-first exact replay、单 root atomic commit、typed immutable result verification；原件与 corrected view 分开；无 live-market integrity 依赖或 implicit historical backfill；不能证明 exact evidence 时 UNAVAILABLE，calculation_reproduced=false。当前 auth/session/CSRF/no-store 始终执行；first execution 验证独立 session-bound challenge 与 domain token；成功 replay 不依赖旧 challenge/session。

全部 gate、最终完成状态与精确 Git 绑定见外部 `wu026-history-runtime-20261025/owner-return.json`。本 map 不预写尚未执行的 review/full PASS。WU026 高风险 full required，cluster full gate 仍 PENDING_UNTIL_WU027_EXACT_CANDIDATE；无 actual runtime DB migration、scheduler、real source request 或 main merge/push。

---

# 2026-10-24 ACR-020 / IPCR-017 current governance publication reconciliation

本节与 YAML `current_acr020_ipcr017_publication` 为最新 baseline publication、WU026 eligibility 与 future full-backend policy overlay；现有 WU025/WU024 等actual-runtime overlays仍保留各自能力/证据权威，不新增runtime symbol。下方旧candidate/blocked/full-deferred文字仅保留原时点，不覆盖本节；其他来源/业务状态不变。

Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`；`MANUAL_GIT_GOVERNANCE`。Owner 明确授权本次 FINAL GOVERNANCE PUBLICATION + FORMAL INTEGRATION；授权 scope 与原指令 SHA256 见 `D:/Asset Manage/acr020-ipcr017-publication-20261024/owner-authorization-scope.json`。封存 `.gpt-codex` 不改。

`BASE_MAIN=d6d4928aeea4a765a50d7df062258f4ac5c65f56`；`REVIEWED_GOVERNANCE_CANDIDATE=81143fe23360e89b6214adc5991167f446e47213`；candidate branch=`governance-wu026-durable-idempotency-20261024`；actual `GOVERNANCE_MERGE_COMMIT=d1b40105894a96d4d79b32751a966ac63204cb5c`，parents 顺序为 BASE_MAIN / reviewed candidate，普通 no-ff、无冲突。merge complete tree=`a3af0641363ea875982ed52c761cf9a3e0c32305` 与 candidate 完全相等；5份受审正文 blobs 均精确相等。

本独立 publication/status commit 仅修改 Architecture manifest、Implementation manifest、DEVELOPMENT_STATUS 及 MD/YAML 两份 machine map；不改 ACR020/IPCR017/DB/API/WU026 的受审正文。正文中的 CANDIDATE / NOT PUBLISHED、BLOCKED 与旧测试策略保留作者时点；当前发布状态、eligibility 与本轮明确的高风险测试例外由本最新 overlay 前瞻生效。旧 FAIL/STOP 和全部原证据不删除、不改写。

创作时 `REMOTE_PUBLICATION_PENDING`，不预写自身 status SHA、fresh publication review 或 push 成功。actual status commit 须经 fresh review（同时核对 actual merge）PASS / 0 material findings，再 fresh fetch 确认 origin/main 仍 BASE_MAIN，才普通 push main；其后 fresh fetch 与直接 remote refs 确认 local main=origin/main=actual status HEAD、remote governance branch 仍 exact candidate、Git clean，方为 REMOTE_PUBLISHED。实际 SHA/review/push/remote 回执事后写 `D:/Asset Manage/acr020-ipcr017-publication-20261024/owner-return.json`，不为未来自身 SHA 重写已审 metadata。

ARCHITECTURE_BASELINE_V21 / IMPLEMENTATION_PLAN_V18 = FROZEN_PUBLISHED；ACR020 / IPCR017 = REVIEWED_PUBLISHED；ProductV7 / FrontendV4 UNCHANGED，no BCR。exact5正文和runtime/tests/migrations/frontend/ops/.gpt-codex均保持受审candidate；本status commit仅五份metadata。未来符号如下，全部 **PLANNED_NOT_IMPLEMENTED / runtime_available=false**：

| Future target | Status / boundary |
| --- | --- |
| backend/pam/core/models.py::ApiMutationReceipt | PLANNED_NOT_IMPLEMENTED；shared core success-only immutable receipt，当前文件存在不代表新model存在 |
| backend/pam/core/migrations/\<next\>_api_mutation_receipt.py | PLANNED_NOT_IMPLEMENTED；一个forward migration，actual number由future graph决定，本轮未创建/执行 |
| backend/pam/core/idempotency.py（或规范等价shared module） | PLANNED_NOT_IMPLEMENTED；receipt-first root command，typed result resolver |
| backend/pam/history/amendments.py::_commit_in_transaction / snapshot/report in-transaction adapters | PLANNED_NOT_IMPLEMENTED；不改变原public wrapper合同，不nested root/on_commit |
| backend/pam/api/history.py 与urls适配 | PLANNED_NOT_IMPLEMENTED；WU026七条既定route，未实现 |

正式架构为 `DURABLE_SHARED_API_MUTATION_RECEIPT + TRANSACTION_AWARE_DOMAIN_MUTATION_PRIMITIVE`：CORE-owned `ApiMutationReceipt`，immutable、成功结果唯一 `(owner, mutation_kind, idempotency_key)`，canonical semantic request SHA256、typed exact result UUID + immutable amendment manifest_hash。future single outer run_short_write 内完成 receipt lookup → amendment in-transaction primitive → receipt creation，同一 BEGIN IMMEDIATE commit/rollback；旧 WU023 standalone wrappers 行为不变，禁止 nested root / on_commit / 跨事务补写。

same key/same semantic request exact replay，different request409；root commit前无本次receipt/amendment，commit后response丢失/重启从durable receipt replay。replay仍当前owner auth/session/CSRF，首次写入仍独立验证base/domain token/preview/session-bound challenge，不能以receipt/key替代；成功retry先识别receipt，不因旧base/challenge过期抹除成功证明。session/cache/memory、signed-token-only、CoreAudit及账户/策略/job私有ledger替代均禁止。receipt不保存request/response body、cookie/session/CSRF/challenge secret、金融敏感payload或任意metadata JSON。

`NEW_HISTORY_SCHEMA=NO`；`NEW_CORE_SCHEMA=YES`、`FUTURE_CORE_MIGRATION_REQUIRED=YES`仅为未来实施合同。本轮 `API_MUTATION_RECEIPT_RUNTIME_IMPLEMENTED=NO`、`CORE_MIGRATION_CREATED=NO`、`MIGRATIONS_EXECUTED=NO`；不把 planned model/primitive/API 标为现存runtime。WU023_PUBLIC_DOMAIN_CONTRACT_CHANGED=NO，NESTED_ROOT_TRANSACTION_ALLOWED=NO。

本轮仅 docs/governance publication：`BACKEND_TESTS_RERUN=NO_DOCS_ONLY_PUBLICATION`、`FULL_BACKEND_RUN=NO`、`MIGRATION_TESTS_RUN=NO`；未创建/执行 migration，未启 scheduler，未执行 real source request，未开始 WU026/WU027 runtime。

**Owner 本次明确 supersede 旧 WU026 standalone-full 延后策略：** `WU026_RUNTIME_FULL_BACKEND_REQUIRED=YES_DUE_TO_CORE_SCHEMA_AND_TRANSACTION_CHANGE`。未来 WU026 因 core schema / transaction composition / high-impact write primitive 属 HIGH_RISK；完成 targeted + dependency cone + crash/idempotency/concurrency + fresh independent review 后，在 exact runtime candidate 运行一次 fresh full backend；本轮不运行。`API_CLUSTER_FULL_GATE=PENDING_UNTIL_WU027_EXACT_CANDIDATE` 继续保留；到 WU027 时是否重复 complete backend，依据 WU026 exact full evidence 与 WU027 实际 scope 再判断，不预先豁免也不无条件重复。这是高风险例外，不恢复每 WU full。受审 IPCR017 §8 和旧 overlays 中的 standalone-full deferred 文字仅其原时点，由本发布决定覆盖，不修改原 blob。

Product=`PRODUCT_BASELINE_V7`、Frontend=`FRONTEND_BASELINE_V4` 均 UNCHANGED；NO_PRODUCT_SEMANTICS_CHANGE=YES、NO_FRONTEND_CHANGE=YES、NO_BCR_REQUIRED=YES。重新机器核对 79 requirements / 44 WUs / 100 direct DAG edges，WU026 predecessors 仍 WU023/WU024，无新增ID、WU或edge；PROJECT_PROGRESS=28/44，不因治理发布增加 completed WU。

ACR020/IPCR017 已发布，架构阻塞正式关闭：原 `STOP_WU026_DURABLE_IDEMPOTENCY_GAP` 的证据保留，`ROOT_STOP_CLOSURE=CLOSED_BY_PUBLISHED_ACR020_IPCR017`；这仅关闭 architecture blocker，runtime 缺口尚未实施。WU026_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU027_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER。主线仍 WU026 → WU027，publication 不授权 runtime；完成后 STOP，NEXT_ACTION=RETURN_TO_OWNER_FOR_WU026_RUNTIME_IMPLEMENTATION_DECISION。

原STOP证据 `D:/Asset Manage/wu026-history-api-20261024/` 与candidate三审/12项证据根 `D:/Asset Manage/wu026-idempotency-governance-20261024/`只读保留。当前actual-runtime树和原受审5正文blob绑定见同名YAML新overlay，actual status/review/push等事后回执见本publication证据根。此map无cookie/session/CSRF/challenge秘密或金融payload。

---

# 2026-10-24 current implementation reconciliation — WU025 integrated complete

本节与 YAML `current_wu025_integration_reconciliation` 是最新 WU025 completion/capabilities、28/44 与 WU026/WU027 eligibility overlay；旧 inventory/overlays 仅保留原时点，不改 frozen baseline 或 DAG。MAIN_BEFORE=`0ab923e599b8de116fe15c50b30898d573d1711d`，reviewed candidate=`4f070ca1e17a73119d05a4f93c501eb5d29a1372`，actual ordinary no-ff merge=`0757df60ddf471e6edfc83cb17cff8c966a77aa0`，parents 为 base/candidate，无冲突。

Merge complete tree=`f73a53e8788a595f5097f496ef3c38b71d86cea0`、backend=`7ef6e553cc252231af9b1bc9c67c3caaf7bb35bf`、runtime=`d9b8401216908c10855da8be352c2a09df94465d`、tests=`288bd2856a96d1fb1d65c4ddfb976734f0cb737a`、API=`7d90821f88f784edca48581973208f4e3f48c752` 与 candidate exact equal；51项 migration blobs 不变。status seal 仅三份授权文档；runtime/tests/API 必须在实际 status HEAD 继续精确相等，未执行 migration。

WU025_STATUS=INTEGRATED_COMPLETE；WU025_COMPLETION=PASS；PROJECT_PROGRESS=28/44。RISK_READ_API_CAPABILITY、GOAL_READ_API_CAPABILITY、RISK_DTO_CAPABILITY、GOAL_DTO_CAPABILITY、RC02_API_CONTRACT_CAPABILITY、GOAL_PATH_READ_CAPABILITY 均 INTEGRATED；schema=`risk-goal-read-v1`。实际 source paths/AST symbols/Git blobs、继承测试与来源版本在 YAML。

- `pam.api.risk.risk` 发布 persisted RiskAssessment/CurrentAssessment 与 Finding，current/resolved 分离；overall无重聚合，RC-02 RED+unknown、NOT_EVALUATED+known YELLOW、coverage、Data Status、INFO、six display fields/provenance 保持。resolved 两端 owner scope、resolution reasons、created_at/id 稳定分页不影响 current。
- `pam.api.goals.goals` 默认 current run strategy 与 overview 一致，历史 exact immutable strategy/hash/假设 + latest matching published owner/version run，排序 valuation_at/created_at/id DESC；无 current strategy/account/market 回填。无 matching run 为200 explicit NOT_EVALUATED。六项已有 goal metrics 用共享 MetricDTO，RC06既有 assess_goal 仅提供未持久化 path/status/basis，无重复公式；BEHIND 不改风险，规划不是保证收益。
- `common.py` 共享 owner/auth/error/no-store/query/transaction 边界；WU024 CurrentAssetReadContext 与 MetricDTO、九条 asset routes 语义保持。decimal string/null、原 dates/provenance/reasons 不变。GET业务零写，无独立goal写/交易/通知接口；overview原 placeholder 保持，standalone goals已集成。

证据继承：67 targeted PASS、510 unique cone PASS=509 native+1 Linux、145 auth/security PASS、independent code review PASS_0_MATERIAL_FINDINGS；77项 evidence hashes和38项 Linux artifacts已核验，原 native平台失败与两次precheck/所有历史记录保留，不声称首轮全绿。计划哈希 minor 已最终刷新核验。runtime/tests/API 未变，本轮无 backend tests、安全suite或代码审查重跑，仅对 actual merge/status 做 fresh 轻量 metadata review。

API_CLUSTER=WU024_WU025_WU026_WU027；FULL_BACKEND_REQUIRED=NO_DEFERRED_TO_API_CLUSTER_GATE；FULL_BACKEND_RUN=NO；FULL_BACKEND_RERUN=NO_API_CLUSTER_POLICY；API_CLUSTER_FULL_GATE=PENDING_UNTIL_WU027_EXACT_CANDIDATE。完成集合 WU001–WU025+WU028/029/030=28/44，79 requirements/44 WUs/100 direct edges不变。WU026(WU023/WU024)、WU027(WU019/WU020/WU022/WU024)前置均已集成，均 ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；无 downstream implementation。

Scheduler enabled/started=NO；真实source请求=NO；schema/migration=NONE，未执行migration。WU009/WU008-goal/WU021/WU024/strategy invariants按不变runtime继承PASS。status创作时review/push pending；actual status SHA、fresh integration review、race gate、ordinary main push与fresh remote verification事后回执见 `D:/Asset Manage/wu025-final-integration-20261024/owner-return.json`。下一主线WU026，随后WU027 exact candidate完成再运行一次API-cluster full；本轮停止返回Owner。

---

# 2026-10-24 current implementation reconciliation — WU024 integrated complete

本节与 YAML `current_wu024_integration_reconciliation` 为最新 WU024 completion/capabilities、27/44、WU025/WU026/WU027 eligibility overlay；原 inventory、baseline 与历史 overlays 保留原时点和范围。MAIN_BEFORE=`bffdc08648e20c942a5267af0ce8adf3c2cef8f5`；reviewed candidate=`4dc444d7f7ca9b725c5d4af9ac16dd9b260931b7`；actual ordinary no-ff merge=`5ac3758e61f59bc7a02b0153c58b611615e85644`，parents 为 base/candidate，无冲突。

Merge complete tree=`7b9cd809d34e48efaeb508eba484fe5430daf468`、backend=`197f8bcb121fddd9bd7aa2e6eab2c1d57d26c8f8`、runtime=`720b9a3273e09c8dafb924d2b53fa77fb9eb106b`、tests=`3fd3799a6ddf38363627479139ccf6ede267f4ae`、API=`0b102a2f82f8c80e59cbae6050a9e6c4e112c504` 与 candidate exact equal；status seal 仅三份授权文档，runtime/tests/API/migration blobs 继续精确相等。WU024_STATUS=INTEGRATED_COMPLETE；WU024_COMPLETION=PASS；PROJECT_PROGRESS=27/44。全部九个 read API capability 与 MetricDTO capability=INTEGRATED，NEW_DATABASE_SCHEMA_REQUIRED=NO，MIGRATION=NONE；未执行 migration。

- `backend/pam/api/urls.py` 在既有 `/api/v1/` 注册 overview、holdings、equity、equity/fund-pool、bonds、bonds/quotes、bonds/cashflows、gold、cash 九条 GET。config 只加 include；既有 accounts/strategy/auth handlers 保留。统一 owner-only、no-store、safe error envelope、稳定分页 default50/max100，拒绝未知/重复 query。
- `common.py::CurrentAssetReadContext.load/envelope` 在短事务固定 CurrentAssessmentView/run/capture/strategy/metrics 和 exact confirmation IDs；无 current account ORM 混用。`metrics.py::metric_dto` 提供 asset-read-v1 MetricDTO，decimal string/null、原 NOT_EVALUATED reason、provenance/input dates 保留；无 null-to-zero、JSON float 或字段级状态伪造，无金融重算。
- `overview.py` 读取持久化 assessment 摘要；goal/history resource 未实现。`holdings.py/equity.py/gold.py/cash.py` 消费 run-bound facts，pending allocation 保持 cash、intended asset 只是用途、emergency 分母不变；未持久化聚合指标明确 null/METRIC_NOT_PERSISTED_IN_RUN。
- `equity.py::fund_pool` 保留 WU014 exact accepted manifest、OWNER_POLICY_DEFAULT 和 WU016 LIMITED 非自动不合格语义；low-vol 返回 400/FUND_POOL_NOT_APPLICABLE。来源 snapshot/evaluation/formal dates 分开，无事实则明确 null/reason。
- `bonds.py::quotes` 保留 CLIENT_BUY=sellDirtyPrice / CLIENT_SELL=buyDirtyPrice、SYSTEM_CALCULATED YTM、exact quote identity/run binding，无 issuerAcct/raw body 输出。`cashflows` 无新算法，输入不足保持 200/NOT_EVALUATED/CASHFLOW_INPUT_UNAVAILABLE。缺单项数据不变整页503；缺 current assessment 才返回503/CURRENT_ASSESSMENT_UNAVAILABLE。
- FE03–FE06 frozen field coverage=PASS_PRESENT_OR_EXPLICIT_NULL_REASON；完整 field matrix、九个 routes、auth/security、分页、actual source/test paths、AST symbols 与 Git blobs 见 YAML overlay。未创建 trade/XIRR/tax endpoint，GET_BUSINESS_WRITES=0；WU021/WU014/WU016/WU017/WU018 invariants 继承 PASS。

证据根 `D:/Asset Manage/wu024-current-asset-read-api-20261024`：194 evidence hashes、22 source/docs hashes、10 foundation bindings 与精确 testcase reconciliation 只读通过。157 targeted / 504 dependency-cone 均0 failed/errors/skips；security PASS；independent review PASS_0_MATERIAL_FINDINGS。原 Linux659=658PASS/1旧路由断言FAIL、native source6/account2 replacement、901中断计0PASS、158预检未执行、独立探针配置/fixture失败与最终3PASS全部保留。这里按 exact tree 继承，不声称首轮全绿，也未重跑 runtime tests/security/code review。性能容量未验证。

API_CLUSTER=WU024_WU025_WU026_WU027；FULL_BACKEND_REQUIRED=NO_DEFERRED_TO_API_CLUSTER_GATE；FULL_BACKEND_RUN=NO；FULL_BACKEND_RERUN=NO_API_CLUSTER_POLICY；API_CLUSTER_FULL_GATE=PENDING_UNTIL_WU027_EXACT_CANDIDATE。完整 backend gate 延后到 WU027 exact candidate，未提前通过。完成集合 WU001–WU024+WU028/029/030=27/44，79 requirements/44 WUs/100 DAG edges 不变。WU025(WU021/WU024)、WU026(WU023/WU024)、WU027(WU019/WU020/WU022/WU024) 前置均已 integrated，三者均 ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；本轮未开始。后续推荐 WU025 integrate → WU026 integrate → WU027 candidate/full cluster gate/integrate，保持单 WU。

历史 delete-probe=POLICY_BLOCKED，recursive delete=NO，scratch 已移至独立可逆位置，repository/runtime impact=NONE；属于操作记录，无 runtime finding/test failure/material deviation。scheduler enabled/started=NO；real source request=NO。创作时 actual status review/push pending；事后回执 `D:/Asset Manage/wu024-final-integration-20261024/owner-return.json` 记录 actual status SHA、fresh merge/status review、race gate、ordinary push、fresh remote equality/clean，不预写未来成功。冻结基线/DAG/ACR/BCR/IPCR 正文不改。NEXT_ACTION=RETURN_TO_OWNER_FOR_WU025_IMPLEMENTATION_DECISION。

---

# 2026-10-24 current implementation reconciliation — WU023 integrated; history stage PASS

本节及 YAML `current_wu023_integration_reconciliation` 为最新 completion/capabilities、26/44、WU022+WU023 history-stage gate 与 downstream eligibility 权威 overlay；旧 inventory/overlays 保留历史时点。MAIN_BEFORE=`47e496c7470b1f514145b71952a27d87209ed5a8`；reviewed candidate=`2353fd6e0251398a4d75a65edc0c53e7ab3a1a3c`；actual ordinary no-ff merge=`7f1ddad6cb407c6152947c9efaa8938b83f9f10b`，parents 为 base/candidate，无冲突。

Merge complete tree=`9c5754462e93476b895b8dd83b441382adebed27`、backend=`0dc6e8e9a4eb592b3d6f317125e2477340815d9d`、tests=`caf4dba34d1f6d9f756fd9edb2f706af1150a55b`、history=`30790c1aeef86ae9b7c50a6a9818921508181221` 与 candidate exact equal，全部 history migration blobs 相等。status seal 仅三份授权文档；runtime/tests/history/migrations 持续精确相等。WU023_STATUS=INTEGRATED_COMPLETE；WU023_COMPLETION=PASS；PROJECT_PROGRESS=26/44。

- `history/models.py` 的 HistoricalReport、HistoricalReportItem、SnapshotAmendment、ReportAmendment、HistoryCorrectionRun 与 replay evidence/release metadata 已集成；HistoryView 位于 `history/views.py`。精确 paths、AST symbols、Git blobs 见 YAML。
- `reports.py` 连续6/12月报告冻结原 snapshot/strategy/date/provenance/compact manifest，missing month 与 INCOMPLETE 分开；明确 NO_INVESTMENT_RETURN_ATTRIBUTION，不表述为完整收益归因、交易流水或投资绩效归因引擎。
- `amendments.py` signed preview/commit、独立证据重建、append-only chain、stale preview rejection 与 concurrency 单一赢家保持 PASS；snapshot correction 不自动更新 derived report，必须显式 report amendment。v1 verified narrow correction 使用原策略，full recompute 缺历史输入返回 RECOMPUTE_UNAVAILABLE；无 current data/strategy/zero default 补齐或虚构 full replay。
- `replay.py` 独立验证原 WU021 输入与版本、完整 observation/window/boundary、必要 body 和 complete explicit pin set；单 hash/row 不足，unsupported adapter fail closed。HISTORICAL_ARTIFACT_INTEGRITY 与 EXACT_REPLAY_AVAILABILITY 分开，replay 不可用时完整历史仍可 VALID；availability 不等于执行 full replay。
- compact history/GC independence/hash stability PASS；正常 artifacts 不永久 pin market，不复制 full series/raw body，其他 owner 保护及既有 retention/pin lifecycle 不变。WU022 cutoff/confirmation/actual confirmed_at/no today balance/INCOMPLETE/guards、WU021 valuation/risk、WU020 history-retention invariants 均继承 PASS。
- `history.0003_reports`、`0004_amendments`、`0005_replay_evidence`、`0006_history_guards` code status=INTEGRATED_EXACT_REVIEWED；MIGRATIONS_EXECUTED=NO。scheduler、monthly snapshot 和自动历史任务未启用/启动；real source request=NO。

证据只读核验：138 targeted / 166 dependency-cone 全部通过、fresh independent review PASS_0_MATERIAL_FINDINGS；20 项 evidence index、15 项 replacement full artifacts 与3698 source hashes 匹配。HISTORY_STAGE=WU022_WU023；HISTORY_STAGE_GATE=PASS。full 共2次：首次2947/2943 passed/1 failed/0 errors/3既有 Windows PowerShell skips/exit1，原因 legacy upgrade fixture adaptation；minimal fixture correction → affected regression PASS → fresh independent review PASS → exactly one replacement full PASS（2947 collected /2944 passed /0 failed /0 errors /3同类 skips /exit0）。首次失败保留。combined full 已覆盖 WU022+WU023+全 backend regression；本轮按 exact tree 继承，没有重跑 backend tests/runtime code review。

完成集合 WU001–WU023 + WU028/029/030，共26/44；79 requirements/100 DAG edges 不变。WU024 前置 WU021/WU014/WU017/WU018 均已集成，状态 ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU025/WU026/WU027=NOT_ELIGIBLE_UNTIL_WU024_INTEGRATED，WU039=NOT_ELIGIBLE_UNTIL_WU027_INTEGRATED。无 downstream implementation。

后续 WU024 默认 targeted + API/auth/security regression + direct dependency-cone；standalone FULL_BACKEND_REQUIRED=NO，实际修改 foundation/transaction/migration-global contract/security-global middleware 时重新判断；下次阶段 full 在 API cluster/release milestone。创作时 remote publication/review pending，actual status SHA 与 fresh actual merge/status lightweight review、race gate、普通 push/fresh fetch 回执见 `D:/Asset Manage/wu023-final-integration-20261024/owner-return.json`。NEXT_ACTION=RETURN_TO_OWNER_FOR_WU024_IMPLEMENTATION_DECISION；本轮不开始 WU024。

---

# 2026-10-24 current implementation reconciliation — WU022 integrated complete

本节及 YAML `current_wu022_integration_reconciliation` 为当前 WU022 completion/history capabilities、25/44 与 WU023/WU024 eligibility overlay；下方记录保留历史时点。BASE_MAIN=`f6816b77b16fb7d8dfa440479bfe55d5a35c87d2`；reviewed candidate=`47f082225b2feb7c4a444d18615b859384bf7d28`；actual ordinary no-ff merge=`9b87bb194765123c1bdd3464adde21f0fe628bb6`，无冲突。merge complete tree=`41db7b60bd3fdc6c6a4f294d6b976c8bec8869f4`、backend=`6df7702c454f799054a2ada5b83e1bf5739293cb`、tests=`382c83673f534e1e52de37508085eab8ca9d6352` 与 candidate exact equal；history migration blobs 精确保留。status seal 只改三份授权文档，MIGRATIONS_EXECUTED=NO。

WU022_STATUS=INTEGRATED_COMPLETE；WU022_COMPLETION=PASS；PROJECT_PROGRESS=25/44。Monthly snapshot / monthly cutoff / compact history integrity / monthly-snapshot job capability 均 INTEGRATED。WU023 唯一前置 WU022 已集成；WU024 的 WU021/WU014/WU017/WU018 已集成，二者均 ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER，未启动实现。完成集合 WU001–WU022 + WU028/029/030，共25；79 requirements / 44 WUs / 100 direct DAG edges 不变。

- `backend/pam/history/apps.py::HistoryConfig` 经 `backend/pam/config/settings.py` 登记；`models.py::MonthlySnapshot/MonthlySnapshotItem` 使用 immutable history 模型与 SQL guards。
- `history/provenance.py::strategy_at/account_at/eligible_publication/selection` 实施 cutoff 选择；`snapshots.py::period_bounds` 使用月末自然日与次月6日 Asia/Shanghai earliest capture，确认窗口次月1–5日；实际 captured_at/confirmed_at 保留，不以 capture date 替换 period_end。
- `snapshots.py::capture_snapshot` 只绑定合格历史 WU021 run，缺失则保存 INCOMPLETE；重复 INITIAL 幂等，原 snapshot 不变。无 current rerun、synthetic run 或 today/late-market/post-cutoff-strategy backfill。
- `snapshots.py::validate_snapshot_integrity/snapshot_replay_status` 读取 compact history payload/manifest/items/root/hash；不复制 full series/raw body，不持有永久 market pin；GC 不损历史可读性/hash，replay 在 inputs GC 后默认不可用，explicit replay pin 独立。
- `WU022_SNAPSHOT_CAPTURE` 当前只消费 immutable WU021 compact inputs，不读取 GC-managed live rows，因此无需/不创建 temporary market pin，无 release-before-publication；durable publication、其他 owner 与 retention 保护保持，不扩大永久 retention。
- `backend/pam/jobs/snapshot.py::register_snapshot_job/MonthlySnapshotJob` 接既有 WU019 fencing/commit_batch/checkpoint，monthly-snapshot 显式 enabled=False，scheduler 未启动/启用；真实 source request=NO。
- `history.0001_initial` / `history.0002_immutable_guards` code status=INTEGRATED_EXACT_REVIEWED；本轮不执行任何 DB migration。

验证继承：69 targeted / 0 failed / 0 errors + 165 Linux dependency-cone / 0 failed / 0 errors + independent review PASS_0_MATERIAL_FINDINGS。69 绑定 archive correction；165 绑定初始实现且 dependency files 不变；证据 SHA256、14项 Linux artifacts 与 exact tree 已核验，未重跑 runtime/tests/review。WU021/WU020/WU019/strategy invariants 继承 PASS。

FULL_BACKEND_REQUIRED=NO_DEFERRED_TO_WU022_WU023_STAGE_GATE；FULL_BACKEND_RUN=NO；FULL_BACKEND_RESULT=NOT_RUN_BY_TIERED_TEST_POLICY。HISTORY_STAGE_FULL_BACKEND_GATE=AFTER_WU023_CANDIDATE_COMPLETE：届时先 WU023 targeted、WU022/WU021/history cone、migration regression、independent review，再对 combined history-stage exact candidate tree 运行 ONE FRESH COMPLETE BACKEND。本轮不开始 WU023/WU024。

Actual paths/symbols/blobs、migration hashes、cutoff/compact/protection contract、证据和 Git anchors 见 YAML overlay。冻结基线、DAG、source/retention semantics 保持。创作时 remote publication/review 仍待执行；actual merge/status fresh review 与普通 push/fresh fetch 回执写入 `D:\Asset Manage\wu022-final-integration-20261024\owner-return.json`；NEXT_ACTION=RETURN_TO_OWNER_FOR_WU023_IMPLEMENTATION_DECISION。

---

# 2026-10-23 current implementation reconciliation — WU021 integrated complete

本节及 YAML `current_wu021_integration_reconciliation` 是当前 WU021 completion/capability、24/44 progress 与 downstream eligibility overlay；下方 WU020/WU017、原 inventory/planned jobs 与 candidate 文档保留各自历史时点。source/retention semantics 与冻结基线/DAG 保持。

BASE_MAIN=`737ad6f362a08520b3258cf8f2462d8e41f30b64`；reviewed candidate=`f32f527c6609ec352275ef09aa4e2febfd2df544`；actual ordinary no-ff merge=`1aa678cd5f84fe4b230180ce1ff8e9d83472c6a5`，无冲突，parents 为 base/candidate。merge complete tree=`11d39bb37bb2bdfc0e98de3bcd84afa13a9443f0` 与 candidate exact equal；backend=`59bcd3ee7fe44e650e19dabde2f799c322cead1d`、tests=`59275177edb0fd94ec6fd4b66c11b76b5ca2059f`、pam=`128e0d908a9c7a2d5a6af2cf21270f0de55ad883` 同样 exact equal。status seal 仅三份授权文档；migration blobs 0001=`433568daf4ec73b1d09c45700da9a3e86c0ce896`、0002=`a02c560e7efd3a387892c7ee3e0afac5a211e73c`、0003=`d4c3f53b5709d42e82bd001acc14fef7ddc71c6a` 精确保留，MIGRATIONS_EXECUTED=NO。

WU021_STATUS=INTEGRATED_COMPLETE；WU021_COMPLETION=PASS；PROJECT_PROGRESS=24/44。Valuation publication / risk publication / risk lifecycle / rebalance assessment / valuation refresh job 五项 capability 均 INTEGRATED。WU022/WU024_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU023_STATUS=NOT_ELIGIBLE_UNTIL_WU022_INTEGRATED；WU025/026/027 仍受实际未集成前置约束。前置状态、actual Git anchors、六项下游 dependency 对账见 YAML，未实施下游。

`pam.calculation.apps.CalculationConfig` 已登记。`models.py` 实际有 InputCapture、CaptureClosure、ValuationRun、CalculatedMetric、RiskAssessment、Finding、ResolvedRiskEvent、CurrentAssessment 与 ExactReplayEvidence。`inputs.py::capture_inputs` 同短事务抓取 inputs/generations 并登记 current/inflight pins/windows/boundaries；`assessment.py::calculate` 复用 WU008/WU009；`publication.py::publish` 在事务外重建完整 typed result，检查双 generation CAS 和 WU019 fencing/config/version 后原子写 run/metrics/assessment/findings/resolutions/current pointer；`CurrentAssessmentView.get` 只读 CURRENT findings。

`inputs.py::release_superseded/release_capture/pin_exact_replay` 与既有 retention primitives 对接。current/inflight 强保护，历史 compact manifest/root/hash 无 ordinary Observation required FK；替换发布后释放非历史 temporary groups，其他 owner 保护保留，qualified GC 不损历史 hash。旧 run 不永久 pin 全部 market rows，exact replay 必须显式 pin；无 dangling required market FK。`risk/lifecycle.py::append_findings/append_resolutions` append-only，resolution 理由区分且幂等，旧 finding 不改为 RESOLVED，resolved 不进 current。pending cash、独立 execution finding、assessment-only rebalance 与 new cash→coupon/maturity→existing assets 顺序继承 PASS。

`jobs/valuation_refresh.py::register_valuation_job/ValuationRefreshJob.__call__` 提供 `valuation-risk-refresh`，default enabled=False，复用 WU019 fencing/version/checkpoint。SCHEDULER_ENABLED=NO；VALUATION_JOB_ENABLED=NO；VALUATION_AUTO_REFRESH_ENABLED=NO；PRODUCTION_AUTO_REFRESH_ENABLED=NO；REAL_SOURCE_REQUEST_PERFORMED=NO。八项 WU020 jobs 与其 transaction-aware retention 合同保留；capability integrated 不表示 operational job 已运行。SOURCE05_STATUS=PASS_FOR_WU017_V1_SCOPE；WU020 retention / WU017 / strategy invariants 继承 PASS。

证据继承 exact backend/tests：915 targeted passed / 0 failed/errors/skips；independent review PASS_0_MATERIAL_FINDINGS；final full 2810 collected / 2807 passed / 0 failed/errors / 3 existing Windows PowerShell entrypoint skips / exit0，VALID_FULL_BACKEND_FINAL=PASS_EXIT_0。原首次 full 两处 legacy fixture adaptation failures / exit1 完整保留，修复与独立复审后才 final PASS，FULL_BACKEND_RETRY_REASON=TWO_LEGACY_FIXTURE_ADAPTATION_FAILURES；额外 full 的历史 deviation 仍保留。TEST_RERUN_AT_INTEGRATION=NO_EXACT_TREE_EQUIVALENCE；INDEPENDENT_CODE_REVIEW_RERUN=NO_RUNTIME_CHANGE；RUNTIME_TESTS_RERUN=NO。本轮静态 paths/blobs/AST symbols、migration blobs、changed tests 与 evidence hashes 见 YAML。

status commit 创作时 REMOTE_PUBLICATION_PENDING；actual merge/status commits 的 fresh 轻量 review、race gate、普通 main push 及 fresh remote verification 回执见 `D:/Asset Manage/wu021-final-integration-20261023/owner-return.json`。本轮不修改 Product/Architecture/Frontend/Implementation Plan、WU DAG 或 ACR/BCR/IPCR，不提升 Release/Deployment/Gate 状态；完成后返回 Owner。

---

# 2026-10-23 current implementation reconciliation — WU020 integrated complete

本节与 YAML `current_wu020_integration_reconciliation` 为最新 WU020 capability/completion、WU021 eligibility 和 23/44 progress overlay。下方原 inventory、sources、scheduler planned jobs 和 prior overlays 保留历史范围；source admission 与冻结基线/DAG 不改。

BASE_MAIN=`bcd7fd8ab392ddcb483c673473420642ee1cf691`；reviewed candidate=`9ab0ab1d830a02853235ab0e207eaead66b4c059`；ordinary no-ff merge=`16f839a438734b0843621ec3a6fc9d512cf9a787`，无 conflict。merge complete tree=`43e2452aa64921afe161f93c022d1248b47224c9` 与 candidate exact equal；backend=`934fd4eb028c8319a70010e509a8a78d3d4eca8c`、tests=`5c41fd8d1dd10e52f20f12decc1cc02b789b07cb` 亦 exact equal。status seal 仅三份授权文档，runtime/tests 持续与 candidate 相同，不重新运行测试。

WU020_STATUS=INTEGRATED_COMPLETE；WU020_COMPLETION=PASS；MARKET_REFRESH_CAPABILITY=INTEGRATED；MARKET_RETENTION_CAPABILITY=INTEGRATED；PROJECT_PROGRESS=23/44。WU021 七前置的 Git/status 对账通过，仅 WU021_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER，不开始实施。

实际入口为 `backend/pam/jobs/market_refresh.py::register_market_jobs/MarketRefreshJobs.handlers` 与 `backend/pam/jobs/market_retention.py::MarketDataRetentionJob`。八项 job key 与既有 adapter/publisher/retention 依赖、代码/tests Git blobs/SHA256/符号位置见 YAML。所有新 definitions 显式 enabled=False，exact mismatch fail closed，registration/construction 不执行任务。ALL_NEW_JOBS_DEFAULT_DISABLED=YES；SCHEDULER_ENABLED=NO；CLEANUP_ENABLED=NO；PRODUCTION_AUTO_REFRESH_ENABLED=NO。capability ready 不表示 automation activated。

WU020_RUNTIME_ROOT_FAILURE_COUNT=1；TRANSACTION_GAP_STATUS=CLOSED_BY_TRANSACTION_AWARE_RETENTION_PRIMITIVES。`RetentionService._delete_observation_in_transaction` 重验完整资格与 generations，existing guarded DELETE 与 actual counts/checkpoint 进入 unchanged commit_batch root；legacy public delete API 保留。Body existing storage_lock → durable PRUNING PREPARE → file IO outside DB → active service-issued frozen receipt → PRUNED/actual bytes/count/checkpoint in commit_batch → release lock。legacy prune API、run_short_write root rule、commit_batch atomic contract 保持。无新 retention engine/BodyStore/source transport/lease/fencing。

刷新继续使用 admitted WU013/WU014/WU016/WU017/WU018 contracts 和 accepted artifacts，网络/解析/staging 在写事务外；failure 保留 last valid business date/price，JobRun/attempt/fence/version/actual counts/checkpoint 复用 WU019。未 admitted live reference/FX/index 显式 skip；freshness 不造 Observation/date/GREEN；未知 protection fail closed。retention fixed cutoff、deterministic/bounded batches、generation/pins/windows/fallback/FK、PREPARED/BLOCKED_INTEGRITY、shared body、same-hash race、PRUNING recovery 继承 PASS。普通维护失败不变投资风险/数据状态，无自动 source-validation pin release、VACUUM 或任意删除 API。

既有 exact runtime evidence：761 unique targeted passed / 0 failed/errors/skips；fresh independent code review PASS/0 material；唯一 full 2760 collected / 2757 passed / 0 failed/errors / 3 existing Windows PowerShell entrypoint skips / exit0。TEST06 A–K/N、WU014/WU016/WU017/strategy invariants PASS。TARGETED_RERUN=NO_EXACT_TREE_EQUIVALENCE；FULL_BACKEND_RERUN=NO_EXACT_TREE_EQUIVALENCE；INDEPENDENT_CODE_REVIEW_RERUN=NO_RUNTIME_CHANGE；RUNTIME_TESTS_RERUN=NO。

SOURCE05_STATUS=PASS_FOR_WU017_V1_SCOPE；NEW_DATABASE_SCHEMA_REQUIRED=NO；MIGRATION=NONE；REAL_SOURCE_REQUEST_PERFORMED=NO；AUTO_VACUUM=NO；ARBITRARY_DELETE_API=NO。无 scheduler/cleanup/production refresh 激活、real source I/O、schema/migration、Product/Architecture/Plan/Frontend/BCR/ACR/IPCR 正文或 WU DAG 修改。79 requirements/44 WU/100 edges、Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED 不变。

创作时 REMOTE_PUBLICATION_PENDING；实际 status HEAD 的轻量 fresh review、race gate、普通 push 与 fresh fetch 以 `D:/Asset Manage/wu020-final-integration-20261023/owner-return.json` 回执为准，不预写未来成功。NEXT_ACTION=RETURN_TO_OWNER_FOR_WU021_IMPLEMENTATION_DECISION。

---

## 历史 WU017 reconciliation — 以下保留原时点

# 2026-10-23 current implementation reconciliation — WU017 integrated complete

本节与 YAML `current_wu017_integration_reconciliation` 为最新 WU017 actual-runtime/completion、WU020 eligibility 和项目进度 overlay；下方 SOURCE05 closure/admission、原 V4 inventory/counts/tree 与旧 WU 状态均保留其历史时点。SOURCE05_STATUS 继续为 PASS_FOR_WU017_V1_SCOPE，source closure 内容与证据不改。

BASE_MAIN=`625f0e210769318659b233217b48758c1857b676`；exact reviewed candidate=`1735266a6a8b01cd269206f021e3e7b7cecc3f62`；ordinary no-ff merge=`03ab3840a1a85b89aadd1224dc02bcb0a9e26bea`，无 conflict。merge 完整 tree=`0fd822a2dba8d56fea63b95e1d2ecccde3f98b3f` 与 candidate 相等；backend=`eb75ba2ba7db7c7df9a6ac43204afcf28905fc2e`、tests=`7deee6911ad063de6d9b8f03953936ddc1f6307d` 亦 exact equal。状态提交只改三份文档；runtime/tests 和 reviewed migrations 不改、不重跑测试。

WU017_STATUS=INTEGRATED_COMPLETE；WU017_COMPLETION=PASS；WU017_IMPLEMENTED=YES；PROJECT_PROGRESS=22/44。新增实际表/模型为 BondQuoteSnapshot、BondQuoteSide、BondQuotePublication、BondQuoteCurrent、BondQuoteRefreshState；前向 migrations 0019_bond_quotes（blob `81b920eebb572a9b9b85060df494330c2a8d4fa4`）与 0020_bond_quote_guards（blob `50b295f19cecc62e78cb71fb4f7fa63b534f721f`）均 exact reviewed，0001–0018 不变，未执行 migration。

`bond_quotes.py::normalize` 形成 typed 业务报价，`bond_quote_store.py::BondQuoteStore` 原子发布 snapshot/sides/completion、独立 semantic-side current pointers、refresh state 与 durable body pins。SOURCE05 只接受 exact v2 / strict-v2 / accepted evidence / PUBLISHED intent，JSON 仍在 adapter 内；不伪造 Observation。WU018 bridge 只消费 exact accepted WU017 side identity，同券 accepted SOURCE06 revision 可选补 maturity；原始期限不转到期日，conventions 不全则保留价格、YTM NOT_EVALUATED。

Provenance=7 source-observed + 1 maturity-enriched + 2 system-calculated YTM + 1 normalized-context date；buy←sellDirtyPrice、sell←buyDirtyPrice。日期五条件 AND 与 response/query/raw hash binding 保持，raw row quotation date=NULL，不自动提升 request date；Asia/Shanghai 依据 OWNER_CONFIRMED_BEIJING_TIME_V1，official_source_timezone_claim=false。五类覆盖、无六券白名单、newIssue/issuerAcct 无业务输出。fallback 保留原 accepted price/date，body protection/retention、WU014/WU016/strategy invariants PASS；无默认 conventions、无 source/runtime 语义变化。

既有 exact candidate evidence：164 targeted PASS、66 supplemental PASS、独立审查 PASS/0 material、2710 collected/2707 passed/0 failed/0 errors/3 既有 Windows PowerShell entrypoint skips/exit0。原始报告哈希/JUnit/source bundle 已核验；三类测试不重跑，独立 code review 不重跑。首次 full 的 HARNESS_ERROR_125_TRUNCATED_LOG_EMPTY_JUNIT 原样保留为历史无效 harness run，不计最终 runtime failure。具体代码/tests blobs、SHA256、runtime 符号位置、树和既有报告 binding 见 YAML。

WU013/WU014/WU015/WU016/WU017/WU018/WU019 全部已集成；Git anchors 及 completion evidence 见 YAML 与 DEVELOPMENT_STATUS 最新段。WU020_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU020_IMPLEMENTED=NO；scheduler/cleanup DISABLED。79 requirements/44 WU/100 edges、ProductV7/FrontendV4/ArchitectureV20/PlanV17 与冻结正文保持。完成数仅因 WU017 从 21 增至 22，不修改原历史 counts。

实际 status HEAD 的一次轻量 integration/status review、race gate、ordinary push 与 fresh remote equality 以 `D:/Asset Manage/wu017-final-integration-20261023/owner-return.json` 为准；创作时 REMOTE_PUBLICATION_PENDING，不预写自身 SHA 或未完成的 review/push 成功。无 live request、测试重跑、migration 执行、WU020/job/scheduler/cleanup 启动。NEXT_ACTION=RETURN_TO_OWNER_FOR_WU020_IMPLEMENTATION_DECISION。

---

## 历史 SOURCE05 final closure checkpoint — 以下保留原时点

# 2026-10-22 current source checkpoint — SOURCE05 final closure

本节与 YAML `current_source05_final_closure_checkpoint` 是最新 SOURCE05 来源门槛状态，覆盖下方旧 checkpoint 的 NOT_PASS / FINAL_SOURCE_CLOSURE_PENDING / WU017 NOT_IMPLEMENTED；既有 `current_implementation_reconciliation` 的 strict-v2 actual code、admissions、blob 与 baseline bindings 保留为准入时点证据，不改运行时或架构基线。

SOURCE05_FINAL_CLOSURE=PASS；SOURCE05_STATUS=PASS_FOR_WU017_V1_SCOPE；SOURCE05_CURRENT_BLOCKER=NONE_FOR_WU017_V1_SOURCE_GATE。strict-v2 / generic transport / BodyStore / adapter 继续 ADMITTED；validator binding=`S05-REAL-OBSERVED-STRICT-v2`。本 PASS 仅是既定 WU017 V1 scope 的真实 production response bounded end-to-end source proof，不是业务 quote/date publication、永久稳定性、所有未来日期可用性或 commercial licence。

既有唯一 live request：quotationDate=2026-10-21（REQUEST_CONTEXT_ONLY），actual captured_at=`2026-10-22T10:52:45.972589Z`（CAPTURE_DATE=2026-10-22），HTTP200、cash230/newIssue2，strict-v2/BodyStore/adapter PASS，PUBLISHED intent 与 durable SOURCE_VALIDATION pin PRESENT。RawMarketEvidence.as_of_date=NULL、所有 raw row quotationDate=NULL，ROW_SOURCE_DATE 不从请求或采集日期推导；TODAY_2026_10_22_QUOTE_CLAIM=NO。

NEWISSUE_SECURITY_VALIDATION=PASS；NEWISSUE_BUSINESS_OUTPUT=NO；ISSUERACCT_BUSINESS_OUTPUT=NO，role 保持 UNKNOWN accepted residual risk。完整 raw 私有存储、不导出字段值；NORMALIZED_QUOTE_DATE_PUBLICATION=NOT_PERFORMED_IN_SOURCE_CLOSURE；BUSINESS_QUOTE_PUBLISHED=NO。无 business Observation / BondQuoteSnapshot / YTM / maturity date。SOURCE05_FINAL_REVIEW=PASS_0_MATERIAL_FINDINGS，report SHA256=`05ebe231aa83617db32e939b6f7eac3bc60168814322d29bf3c20c2f2d555e7d`；exact live/storage/provenance hashes 见 YAML 与 `D:/Asset Manage/source05-final-closure-status-publication-20261022/evidence-binding.json`，原 closure evidence root=`D:/Asset Manage/source05-final-bounded-prior-business-day-20261022/`。

WU017_STATUS=ELIGIBLE_NOT_IMPLEMENTED_WAITING_OWNER；WU020_STATUS=NOT_ELIGIBLE；PROJECT_PROGRESS=21/44。SOURCE05 closure 不是 WU completion。runtime/tests/schema/transport/BodyStore/adapter 不变，不运行 backend tests；scheduler/cleanup DISABLED；Product/Frontend、Architecture/Plan、ACR019/IPCR016 与 WU DAG 不变。状态提交的轻量独立 review 与 ordinary push/fresh remote equality 以本轮仓库外回执为准；不预写未来自身 SHA 或未完成的 publication。NEXT_ACTION=RETURN_TO_OWNER_FOR_WU017_IMPLEMENTATION，随后停止，不开始 WU017。

---

## 历史 strict-v2 implementation/admission map — 以下保留原时点

# 2026-10-22 current implementation reconciliation — SOURCE05 strict-v2 admission

本节及YAML current_implementation_reconciliation为当前strict-v2 actual-runtime/status overlay；旧adapter-v1 overlay完整保留为historical_adapter_v1_implementation_reconciliation，BodyStore历史overlay保持。下方旧current/v1 binding/blob/counts均属原作者时点，不覆盖本节。新Architecture V20/PlanV17治理增量仅是exact candidate ACR019/IPCR016；map仅对齐实际实现与准入状态，不增加治理规则。

Repository: xqc2098948451-byte/Personal-Asset-Management / ID 1403500640；MANUAL_GIT_GOVERNANCE。Owner本轮明确授权SOURCE05 STRICT-V2 FINAL INTEGRATION + FORMAL ADMISSION；规范化授权scope见 D:/Asset Manage/source05-strict-v2-final-admission-20261022/owner-authorization-scope.json。封存Framework不作为当前执行门禁。

BASE_MAIN=afb0bd238e14b01ad6617cad643a9aa201e4bab2；exact reviewed candidate=946ce70af61ed08a2cf678ebe79bb77099588dbe；branch=source05-strict-v2-newissue-candidate-20261022。Ordinary no-ff merge=2a226cb5e62dcbac716c03afe0646a6d52ac6e9d，parents依次为BASE/candidate，无conflict。merge完整树=b7f4eff19241b8d4b3c7ce9b38c83afe9f7f9426与candidate完全相等；backend=7766eb02cc65122755e7c8acfc9194d2d544f915、tests=b89d6bfb576836eb4990328260a5bd0351da11f6亦exact equal。

本独立publication/admission metadata commit只改Architecture manifest、Implementation manifest、DEVELOPMENT_STATUS及两份machine map共五份文件；reviewed ACR019/IPCR016/结构metadata、全部runtime/tests、其他治理正文不改。publication自身SHA由实际Git历史和 D:/Asset Manage/source05-strict-v2-final-admission-20261022/owner-return.json 绑定，不预写未来自身SHA或fresh review/push成功。

原fresh independent security review覆盖全部15个candidate文件（含ACR/IPCR/结构metadata），PASS/0 material，report SHA256=34b01051f54b2fe6e86f36334a23379ad30f41ddaa006eb8f1c2993c60c9d6d8。Targeted670/670 PASS及full2584 collected/2581 passed/0 failed/0 errors/3既有Windows PowerShell entrypoint skips/exit0均来自同一candidate，原始回执哈希已复核。本轮TARGETED_RERUN=NO_EXACT_TREE_EQUIVALENCE；FULL_BACKEND_RERUN=NO_EXACT_TREE_EQUIVALENCE；SECURITY_REVIEW_RERUN=NO_RUNTIME_CHANGE。前次invalid full=1/MISSING_GIT_CONTEXT历史及全部旧FAIL/STOP证据保留，不计valid gate、不覆盖删除。

创作时REMOTE_PUBLICATION_PENDING。只有actual metadata HEAD的fresh admission/status review PASS/0 material、fresh fetch确认origin/main仍BASE、普通push main成功，其后fresh fetch证明local main=origin/main=actual metadata HEAD、remote candidate仍exact candidate且clean，当前权威remote状态才为REMOTE_PUBLISHED。真实head/review/race/push/fetch回执写入仓库外owner-return；不为未来自身SHA再改写已审正文。

Aligned: PRODUCT_BASELINE_V7 / FRONTEND_BASELINE_V4均UNCHANGED；ARCHITECTURE_BASELINE_V20 / IMPLEMENTATION_PLAN_V17本轮发布。无BCR/Product semantics/Frontend/WU DAG变更；79 requirements/44 WU/100 direct edges/21 completed保持。strict-v2独立准入不等于newIssue business admission、整体SOURCE05 PASS、WU017、live或部署授权。


STRICT_VALIDATOR_STATUS=ADMITTED；STRICT_VALIDATOR_BINDING=S05-REAL-OBSERVED-STRICT-v2。cash/v1合同不变；v2只新增已观察newIssue的55 required fields及唯一精确newIssue K02 path。两条issuerAcct例外仅STRING/ASCII fullmatch ^[A-Za-z][0-9]{10}$，无trim/normalization/secondary decode；其他unknown field/K02 fail closed，所有key/value及sensitive-value detectors保持活动。newIssue issuerAcct role仍UNKNOWN，Owner仅接受exact field residual role risk；不证明issuer/account/commercial/legal role，不输出值、不用于join/business identity/WU017。

wire profile仍CHINABOND_ABC_0002/version1；current raw source2/v2与historical source1/v1精确并存，spec_kind=RAW_EVIDENCE_V1。0018仅前向替换source-version/validator insert predicate，其他trigger/lifecycle/retention/pin不变；本轮不执行migration或部署到原validation DB。实际15个candidate文件blob/SHA256、runtime AST位置及31份受保护foundation见YAML。没有raw response或sensitive field value写入map。

adapter只投影cashBondList；newIssue/issuerAcct均无business output。buy←sellDirtyPrice/sell←buyDirtyPrice；raw row date=NULL、request date=REQUEST_CONTEXT_ONLY、raw time=SOURCE_OBSERVED_TIME_STRING_ONLY，无quote timestamp/maturity/YTM/business Observation/BondQuoteSnapshot新输出。

transport/BodyStore/adapter仍ADMITTED且business mapping/lifecycle/network不变。SOURCE05=NOT_PASS / FINAL_SOURCE_CLOSURE_PENDING；WU017=NOT_IMPLEMENTED；WU020=NOT_ELIGIBLE；21/44，scheduler/cleanup DISABLED、Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED。本轮无live/WU017/scheduler/cleanup。NEXT_ACTION=RETURN_TO_OWNER_FOR_SOURCE05_FINAL_SOURCE_CLOSURE_DECISION。

---

## 历史 adapter-v1 map — 以下全部保留原时点

# Machine Maintenance Architecture V4

## 2026-10-20 current implementation reconciliation — ChinaBond adapter admission

本节与 YAML `current_implementation_reconciliation` 为当前 adapter actual-runtime delta/status；覆盖历史 ChinaBond adapter planned/未准入及旧 blocker。旧 BodyStore V19 overlay 完整保留在 YAML `historical_bodystore_v19_implementation_reconciliation`，旧正文/行号/counts/trees 保持历史时点。不是新 Architecture baseline 或最终 deployment topology freeze。

MAIN_BEFORE=`87283c0277d900206ceda8b0af3edce971ecc0f5`；reviewed candidate=`26a61808d08d66aaba52372f8b81df4ed8e8df80`；ordinary no-ff merge=`a994e9ec543662e091d05db6bbafc07a97444ee8`，无 conflict。完整 merge/candidate tree=`5a63b54f5f2743d4aed93811dc96dcfc0e1ea976`、backend=`8957af85c097df74f3ada284da1b39c41b51ebef`、backend/tests=`14adf94904cb27d2f84431ea03620da4261f05c6`，均 exact equality PASS。独立 metadata seal 后 runtime/tests 继续等于 candidate；完整 seal tree 因三份 docs 更新而变化。

| 实际路径 | public symbols / 实际职责与证据 |
| --- | --- |
| `backend/pam/market/adapters/chinabond_abc.py` | `ChinaBondQuoteRowCandidate`、`ChinaBondQuoteCandidate`、`ChinaBondAdapterRejected`、`ChinaBondABCAdapter.__init__` / `.fetch`；IMPLEMENTED / ADMITTED。exact blob=`8e794e56e92bda9f0e478c5eb904028a3a03c4aa`。 |
| `backend/tests/collector/test_chinabond_abc_adapter.py` | 56 collector tests；safe projection/五类 synthetic rows/empty/fail closed/exact provenance/date-time boundary。blob=`3e5b6f79c0a4f2490da19529649e1b887d6cee54`。 |
| `backend/tests/integration/test_chinabond_abc_adapter_linux.py` | 4 Linux integration tests；真实本地 TLS/coordinator/V19 storage、durable credentials；无外部路由。blob=`e0337606df8266f841ad720056b96c1daef94b3b`。 |

所有实际 AST symbol/method line、DTO fields、文件 SHA-256 和 foundation exact blob 见 YAML。依赖：fixed `registered_profile` → `GenericOfficialSourceTransport.request` → `source05_evidence.store_source05`（strict validator → durable intent → 唯一 WU012 `BodyStore` → atomic raw evidence/pin/PUBLISHED）→ exact evidence/intent provenance → strict JSON parser → safe frozen candidate DTO/tuple。transport、BodyStore、models/migrations/registry/strict validator 原 blob 相对 MAIN_BEFORE 不变；没有新增存储、business publisher 或 job wiring。

fixed profile=`CHINABOND_ABC_0002`，version=`1`，validator=`S05-REAL-OBSERVED-STRICT-v1`；client buy ← sellDirtyPrice、client sell ← buyDirtyPrice。source JSON 不穿过 adapter；issuerAcct 不输出；数值保留源字符串。row quotation date=NULL；request date=REQUEST_CONTEXT_ONLY；raw time=SOURCE_OBSERVED_TIME_STRING_ONLY；captured_at 仅 raw capture time；original tenor 不转 maturity date。没有 quote timestamp/YTM/maturity/business Observation/BondQuoteSnapshot/business quote publication。

准入仅覆盖 fixed-profile adapter、JSON 封装、strict binding、raw linkage、安全投影。adapter/transport/BodyStore=ADMITTED；SOURCE05=NOT_PASS，blocker=`BOUNDED_LIVE_OBSERVATION_AND_FINAL_SOURCE_CLOSURE_PENDING`；WU017=NOT_IMPLEMENTED（BLOCKED_BY_SOURCE05_NOT_PASS / FINAL_SOURCE_CLOSURE_PENDING）；WU020=NOT_ELIGIBLE；21/44、79/44/100、WU014/WU016/strategy invariants 不变；scheduler/cleanup=DISABLED。

证据继承 exact candidate Linux targeted609 pass/0 fail/0 error/0 skip、fresh independent review PASS/0 material、full2384 collected/2381 passed/3 Windows PowerShell entrypoint skips/exit0。本轮未重跑 targeted/full；transport355 包含 security206，分类不能相加替代609 unique tests。原始 JUnit/hash/SHA binding 复核 PASS；详见 DEVELOPMENT_STATUS 和 YAML。

仅本 map、YAML、DEVELOPMENT_STATUS 修改；BCR/ACR/IPCR、Product/Frontend、ArchitectureV19/PlanV16 baseline 与 reviewed runtime 均未改。本 seal 创作时 remote pending；fresh review 必须绑定 actual merge+seal 并 PASS/0 material，再过 fetch race gate、普通 push、fresh fetch/equality/candidate-ref/clean 才 remote published。实际 receipt 位于 `D:/Asset Manage/source05-chinabond-adapter-final-integration-20261020/`，不预写自身 SHA 或未完成 review/push 成功。本轮无 live source request/observation、WU017/WU020、scheduler/cleanup/部署；返回 Owner 决定下一轮 bounded live observation + final source closure。

---

## 2026-10-20 current implementation reconciliation — BodyStore V19 admission

本节和 YAML `current_implementation_reconciliation` 是当前实际 BodyStore V19 integration/admission delta，覆盖历史 planned/not-admitted 状态。旧 V4 基图、`bodystore_write_intent_planned_contract`、transport 章节及 counts/trees/行号保留各自作者时点。不是新 Architecture baseline 或最终部署地图冻结；ACR018/IPCR015、ArchitectureV19/PlanV16、Product/Frontend 正文不变。

MAIN_BEFORE=`8c73b7d8d3f2e38b88f7547f42c22ba72c0c7bc6`；reviewed candidate=`ec989bc499938c95eb0b3412c1a4a9465b74f67e`；ordinary no-ff merge=`b064d0e6e3fe9ed66208aa1eb569be40701f1bcb`，无 conflict。完整 merge/candidate tree=`3774ad5253819fa2b83922f072e30d2c82e1a171`、backend=`3d9e9963332fb2882b8f90aa50077b59516c5a09`、backend/tests=`5dd97691cc27621595d88f9c44f7e91b5d3fcecb`，均 exact equality。当前 overlay 对全部实际 delta 与继承 transport 路径重新绑定此 candidate 的 Git blob、SHA-256、AST symbol/method 和实际行号；历史 inventory 无新全量认证含义。

| 实际路径 | 接口 / 实际职责 |
| --- | --- |
| `backend/pam/market/body_intents.py` | `_durable_write` / `storage_lock` / `publish_intent` / `reconcile_intent` / `audit_store` / `register_source05_validation_owner`；durable PREPARED、协调写入、原子 publication、explicit recovery、只读 root audit 与 owner 三值协议。 |
| `backend/pam/market/source05_evidence.py` | `prepare_source05` / `store_source05`；exact registered profile/request/strict-v1/hash/MIME/UTC gate 在 intent 前；本模块无 network 或 business normalization。 |
| `backend/pam/market/evidence.py` | 唯一现有 WU012 `BodyStore`；Linux private root、no-follow/single-link/hash、atomic replace、directory durability；未创建第二 store。 |
| `backend/pam/market/models.py` | 新 `RawBodyWriteIntent` / `market_rawbodywriteintent`；既有 MarketSource/RawMarketEvidence 接受 exact RAW_EVIDENCE_V1 raw-only provenance；MIME storage capacity 仍 64。 |
| `backend/pam/market/migrations/0017_raw_body_write_intent.py` | 接 0016；intent table/constraints/guarded lifecycle、raw-only provenance/Observation guard 和 protection generation triggers；无历史 backfill/job seed。 |
| `backend/pam/market/registry.py` | `source05_raw_evidence_spec` / `validate_market_source_spec` / `raw_evidence_json_mime`；既有 SourceSpec class unchanged，无 EvidenceSourceSpec，raw source timezone 不存。 |
| `backend/pam/market/retention.py` | `pin_body` / existing release 与 RetentionService；direct durable body pin、PREPARED/BLOCKED protection、同一 storage coordination 和 generation invalidation。 |
| `backend/tests/collector/test_body_write_intents.py` / `test_body_write_publication.py` / `test_body_write_recovery.py` | durable intent、零效应 prewrite、atomic/idempotent/shared-hash publication、explicit recovery/race。 |
| `backend/tests/collector/test_body_pins.py` / `test_body_store_audit.py` / `test_body_intent_migrations.py` / `test_raw_evidence_spec.py` | direct pin/owner/audited release、unknown root/temp STOP、fresh/0016 upgrade、raw-only provenance。 |
| `backend/tests/integration/test_source05_bodystore_linux.py` / `backend/tests/security/test_session.py` | Linux SIGKILL/filesystem/process races；完整 schema inventory 含 0017 intent table。 |

write order=VALIDATE → DURABLE PREPARED INTENT → BODY WRITE → ATOMIC PUBLICATION；states=PREPARED/PUBLISHED/CLOSED_NO_BODY/BLOCKED_INTEGRITY。SQLite 每次新 body DB write 先确认 EXTRA/DELETE/FK，再复用既有 short-write boundary；flock 绑定既有 disk SQLite identity，writer/reconciler/retention 共用。无文件→协调证明后 CLOSED_NO_BODY；valid file→幂等原子 publication；corrupt/unsafe→BLOCKED_INTEGRITY；untracked final body→INTEGRITY STOP/NO AUTO DELETE；temp→explicit reconciliation。N request contexts 保留 N evidence/provenance/protection，仅 body/file 可共享。pin 为 SOURCE_VALIDATION/body/durable，owner=SOURCE05_SOURCE_VALIDATION，只有 resolver=False+audited reason+existing transaction 可释放，无 TTL/PID/restart/SOURCE05 PASS 自动释放。

当前：BodyStore V19=`INTEGRATED`；SOURCE05_BODYSTORE=`ADMITTED`；BODYSTORE=`ADMITTED_FOR_SOURCE05_RAW_EVIDENCE_V1`；single generic store/WU012 reused=YES，second store=NO。未来 source 仍各自需要 raw-storage admission。generic transport=`ADMITTED` / production=`ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1`，transport 三个指定文件及 official_profiles exact blobs unchanged，355 regression PASS。SOURCE05=`NOT_PASS`；blocker=`TRANSPORT_AND_BODYSTORE_ADMITTED_SOURCE_SPECIFIC_ADAPTER_AND_FINAL_SOURCE_CLOSURE_PENDING`；WU017=`NOT_IMPLEMENTED`（SOURCE05_NOT_PASS/source-specific adapter/final closure pending），WU020=`NOT_ELIGIBLE`，progress=21/44；scheduler/cleanup=DISABLED，deployment=NOT_AUTHORIZED。

candidate Linux evidence：549 targeted passed/0 failed/error/skip；fresh runtime independent review PASS/0 material；2324 full collected/2321 passed/0 failed/errors/3 Windows PowerShell entrypoint skips/exit0。只通过 exact merge tree equality 继承，`FULL_BACKEND_RERUN=NO_EXACT_TREE_EQUIVALENCE`。Ubuntu24.04.4/x86_64/ext4/Python3.13.16；fsync/directory durability/symlink/hardlink/path traversal/dedup/SIGKILL/writer-reconciler PASS。未做物理断电实验，candidate review 已接受 V19 证据范围；未新增门槛。设计 gap 历史1；runtime 六项 distinct diagnosed roots 各 occurrence1、全部 closed，ROOT_FAILURE_POLICY=PASS_DISTINCT_ROOTS_ALL_CLOSED；详见 YAML roots 与原 failure-root-ledger。

raw timezone=NOT_STORED，row quotation date=NULL_UNCHANGED，quotationDate 仅 intent context；Owner Asia/Shanghai 留给后续 normalized business provenance。无 BondQuoteSnapshot/YTM/maturity/side availability/business Observation。WU014/WU016/strategy 不变；无 live ChinaBond 请求、adapter、WU017/WU020、scheduler/cleanup 或服务器部署。

此 seal 仅三份获准文档；fresh independent admission review 绑定实际 merge+metadata HEAD，PASS/0 后才执行 race gate/普通 push/fresh fetch。metadata commit、review、remote exact equality/clean 回执保存在 `D:/Asset Manage/source05-bodystore-final-integration-20261020/`；当前创作时 remote pending，不自引用未来 SHA。完成后返回 Owner，下一轮 adapter+bounded observation+final closure 由 Owner 决定。

---

## 2026-10-20 current implementation reconciliation — generic transport admission

本节与 YAML `current_implementation_reconciliation` 是 Owner 本轮授权的 **transport integration delta + current status**。它覆盖下方历史 V4/V3/V2/V1 相应 planned/not-admitted 描述；旧行号、counts、runtime trees、旧 WU014 overlay 保留原作者/受审时点，不能单独冒充当前完整 topology。不是新 Architecture baseline 或最终部署地图冻结；BCR007/ACR014/ACR017/IPCR011/IPCR014 及 ProductV7/ArchitectureV18/PlanV15 正文不变。依据 ACR014 §7、IPCR011 tasks4/10，实际集成须同步精确代码映射。

BASE_MAIN=`cfaee8a25b32f6b0c461baf954dfc02aab89b12b`；reviewed candidate=`46ae08ebb0b0259c1e9685f27a088e6671a996dd`；ordinary no-ff merge=`a623f3686a46832971b191b7b6aa86b412e12f91`，无 conflict。完整 candidate/merge tree=`c5ca477e5cda630677e89c7b615e3f90b8efba5a`；backend=`4b28a01a53e9445df2506665111cfb75b907ce30`；backend/tests=`49b8c14aec78b61bba4b123d38f60ce7612fccd5`。完整 tree equality PASS；证据继承有效，本轮没有新跑 full backend。此 metadata seal 只有 DEVELOPMENT_STATUS 和两份机器地图；其 exact commit/fresh review/最终 push+fetch 回执保存在 `D:/Asset Manage/source05-transport-integration-20261020/`，不预写自身 SHA 或尚未完成的 review PASS。remote publication 待 exact metadata review PASS/0、race gate、普通 push、fresh equality/clean 核验后才生效。

| 实际路径 | 接口 / 实现责任 |
| --- | --- |
| `backend/pam/market/source_policy.py` | `SourceCoordinator.acquire_one_shot`；内部 `_claim_send` / `_authorize` / `_complete`；`configure_policy`。配置应用 SQLite + `run_short_write`，独立 policy/source/shared-host 状态，durable spent slot/send claim，无 refund/TTL recovery。 |
| `backend/pam/market/official_profiles.py` | `RegisteredProfile` / `registered_profile`；仅登记 CHINABOND_ABC_0002 V1 固定 HTTPS POST/seven strings/strict validator binding；非 source admission。 |
| `backend/pam/market/official_network.py` | `_resolve_public` / `_connect_tls` / `_tls_context`；public DNS、numeric/actual peer、original hostname、explicit approved system OpenSSL trust、CERT_REQUIRED、ambient CA/keylog isolation。 |
| `backend/pam/market/official_transport.py` | `GenericOfficialSourceTransport.request` -> ephemeral `WireResponse`；唯一 sendall 前纯条件 final authorization，受限 h11，无 retry/redirect/raw storage/normalized publication。 |
| `backend/pam/market/models.py` | SourceRefreshPolicy / market_sourcerefreshpolicy；SourceRefreshState / market_sourcerefreshstate；SourceRefreshAttempt / market_sourcerefreshattempt。既有业务模型未改。 |
| `backend/pam/market/migrations/0015_source_refresh_policy.py` | 接 0014；创建上述三表；seed fund_refresh/bond_refresh，enabled=false；policy/source/host states。不是 job seed。 |
| `backend/pam/market/migrations/0016_source_refresh_policy_guards.py` | in-flight config/version/bounds guards；不开放 pending recovery。 |
| `backend/tests/collector/test_source_refresh_policy.py` / `test_official_transport.py` | policy/wire 边界；既有 `test_source05_security.py` 仍在 targeted matrix。 |
| `backend/tests/integration/test_source_refresh_processes.py` / `test_official_transport_linux.py`；`backend/tests/source_refresh_worker.py` | 跨进程/crash、actual Linux synthetic TLS/peer/timeout/final-write/ambient isolation。 |

上述路径 Git blobs、SHA-256、实际 AST symbol/line 及 methods 均绑定 existing reviewed candidate，详见 YAML 当前 reconciliation。`h11==0.16.0` 在既有锁文件中，pyproject 将其声明为直接依赖；未加 CA package。当前没有既有业务 consumer 接入 generic transport；WU019 fencing 是未来 job-owned publication 边界，transport 自身未调用它。无 active scheduler/cleanup/refresh job、无新 source/network connection。

准入：GenericOfficialSourceTransport=`ADMITTED`；production transport=`ADMITTED_FOR_REGISTERED_PROFILE_INFRASTRUCTURE_V1`；ChinaBond profile=`REGISTERED_NOT_SOURCE_ADMITTED`；BodyStore=`NOT_ADMITTED`；SOURCE05=`NOT_PASS` / business semantics=`READY_FOR_FRESH_REVIEW`。当前 blocker=`TRANSPORT_ADMITTED_BODY_STORE_NOT_ADMITTED_SOURCE_SPECIFIC_FINAL_CLOSURE_PENDING`。WU017=`NOT_IMPLEMENTED`（SOURCE05/BodyStore/source-specific adapter 阻断），WU020=`NOT_ELIGIBLE`（仍待 WU017），progress=21/44；scheduler/cleanup=DISABLED。

Linux exact evidence：focused TLS24 PASS；targeted355 PASS、0failed/errors/skips；fresh runtime review PASS/0；fresh full2196 collected、2193passed、0failed/errors、3 Windows-entry-specific skips、exit0。三个 skip 仅 default/absolute/relative PowerShell entrypoint，不是 Linux admission gaps。TLS root AMBIENT_CA_TRUST_OVERRIDE CLOSED on failure #1；TLS loader 本轮未改，env 未全局变更。证据继承依据 exact tree equality，不声称 merge 后重跑。

已集成上游能力沿用既有 exact receipts：[WU014 r2 overlay](../work-units/WU014-IMPLEMENTATION-20261019-machine-reconciliation-r2.json) 及 [WU016 seal](../work-units/WU-016-integration-20261019.md)。实际 offline 路径为 `universe.py` / `universe_store.py` / `adapters/fund_universe.py`、`purchase_constraints.py` / `purchase_constraint_store.py` / `adapters/purchase_constraints.py` / `execution_constraints.py`（均在 backend/pam/market）。WU014七模型与0011/0012、WU016四模型与0013/0014 已存在，旧基图中相应 planned 语句仅历史。source02/source04 resources 与这些模块 Git blobs 未变：23/79/29/48/2/0、632/632、711/711=690+21、直销58+21；SOURCE04 bounded79/79及3/3QDII不提升scope。StrategyVersion/targets/ranges/DCA不变，无订单。旧 overlay models.py blob 仍属其历史 SHA，本轮新增三模型由当前 candidate 精确绑定。

现有 `evidence.py:BodyStore` 仅 foundation；ChinaBondABCAdapter、SOURCE05-specific storage admission、WU017/WU020、generic fund network adapters/job connection 与最终部署 reconciliation/review/freeze 仍待后续授权。不访问真实 ChinaBond，不部署；本轮完成后返回 Owner。

---

## 历史 V4 基图与治理作者时点记录（当前状态优先读上节及 YAML current reconciliation）

当前有效机器图按ACR016定义为本冻结V4基图加 `docs/work-units/WU014-IMPLEMENTATION-20261019-machine-reconciliation.json` / `.md` 的WU014实际overlay（实现后才存在）。overlay须绑定已存在runtime code SHA/backend tree、基图blob及真实模型/模块/migration/tests差量，由fresh code/security/maintainability review同时审查，并与最终fresh full相同backend tree；缺失/失配即MACHINE_MAP_STALE，不能宣称WU014完整候选。禁止事后无审查修改基图或overlay；无新scheduler/source/部署授权。

V4 evidence-policy candidate：[ACR-016](changes/ACR-016-source02-owner-default-direct-sales.md) / ProductV6 / ArchitectureV17 / PlanV14，工作起点2604d623a891ff062008b7572c6c2a6f05c8cca3。仅当前精确21code的直销字段Owner default，八官方必需组632格、58EID直销、21Owner及690/711官方 vs711/711业务分开；official negative>positive>Owner，Owner无official URL/claim。实际code map/runtime trees本治理作者时点未变，SOURCE02仍待closure review、future路径仍PLANNED_NOT_IMPLEMENTED；closure PASS后可本轮实现WU014候选并reconcile实际映射，fresh code review/最终fresh full后STOP，不016/020/activation/push/merge。历史V3/V2/V1仅原时点；三类fresh治理review及manifest publication前NOT PUBLISHED。

V3 SOURCE02 superseding candidate：[ACR-015](changes/ACR-015-source02-eid-unified-formal-source.md) / ProductV5 / ArchitectureV16 / PlanV13。generated_from_main=f8755c497314995171a86ea1c009ebcef819b83c；本候选工作起点5f208c4e0b0378fa6bf72f52b783c8dab241803b。PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID，MANAGER_PRODUCTION_DEPENDENCY=NO；EID 内管理人依法披露且 exact scope/语义/时点可验证的字段可正式使用，不预断能力。未来 fund adapter inventory 为 CSRCIndexAdapter/CSRCEIDAdapter，不再强制 ManagerDirectStatusAdapter；manager 历史保留且不填 EID-only 覆盖。实际 runtime trees/code map、其他来源、现有 WU013 NAV、安全/HTTP production授权及部署前门槛不变；全部 runtime 仍待独立实施。下述 V2/V1 盘点为历史时点，本候选须 exact fresh reviews 与 manifest publication 后生效，当前 NOT PUBLISHED。本轮不实施014/016/020，不激活 scheduler/cleanup。

V2 superseding contract: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) / ArchitectureV15 / PlanV12; ProductV4/FrontendV3 unchanged. The V1 phase inventory below is retained historical text; current machine metadata version is MACHINE_MAINTENANCE_ARCHITECTURE_V2 and generated_from_main is d6a31d4a48b361e633db50468322e0d957af1370. Backend/frontend/ops trees and actual code map are unchanged at governance authoring. V2 is candidate until exact review and manifest publication.

Production is Linux; Windows is development-only. `source_infrastructure` in the machine contract explicitly separates PLANNED_NOT_IMPLEMENTED shared GenericOfficialSourceTransport, fund adapters and ChinaBondABCAdapter, FundRefreshPolicy/fund_refresh and BondRefreshPolicy/bond_refresh. Both start Asia/Shanghai 08:00:00..19:00:00 inclusive, min interval3600s, max12 opportunities/day, enabled=false; config/schema are shared, state/budgets/last attempt/success/Retry-After/errors/metrics are independent. Each request consumes one opportunity. Actual same-host safety remains shared. Ordinary lower-frequency tuning is independent configuration, not StrategyVersion. Operational timezone proves no source business timezone.

Reuse application SQLite/run_short_write and job fencing; no Registry/ACL/KnownFolder/Named Mutex/path-derived identity in Linux production graph. Linux integration/security evidence is required. WINDOWS_DEV_ONLY_DEFECT cannot independently reject Linux admission; PLATFORM_NEUTRAL_DEFECT/LINUX_PRODUCTION_DEFECT can. Four STOP roots stay immutable; the new planned root starts at count0. A live Linux CI test path can be used, without provisioning services or production hosts. Missing Linux environment blocks only affected admission and is recorded explicitly.

SOURCE02/05 remain NOT_PASS and generic transport/BodyStore NOT_ADMITTED. Current SOURCE05 currency CNY accepted only for exact ABC0002 cash full-price scope; nine business blockers, cycles0/TIME_ONLY_UNZONED remain. The source inventory records existing code separately from planned paths; this governance update does not invent implemented adapters/jobs/models. After any actual integration reconcile the map with new code/tree/version/evidence. SourceRefreshJob capability is a target; no active FundRefreshJob/BondRefreshJob exists. WU020 still requires013..019 integrated. Scheduler/cleanup DISABLED, Figma031..038 HOLD, Release/Deployment NOT_PASSED, Gate8/9 UNCLAIMED, server NOT_AUTHORIZED. Final-main/actual-Linux-topology reconciliation + fresh independent review + final freeze before deployment remains pending; V2 publication cannot satisfy it in advance.

## 历史 V1 盘点（旧正文语境，以 V2 superseding contract 为当前合同）

Target: `PRODUCT_BASELINE_V4` / `ARCHITECTURE_BASELINE_V14` / `IMPLEMENTATION_PLAN_V11`；Frontend 保持 `FRONTEND_BASELINE_V3`。

Publication status: `CANDIDATE_UNTIL_MANIFEST`。精确独立审查、冻结正文 blob 和 Work SHA 由正式 manifest / 外部回执绑定；本正文不引用自身或未来 SHA。当前已发布起点仍为 Product/Frontend V3、Architecture V13、Plan V10。

本文与 [机器合同](MACHINE-MAINTENANCE-ARCHITECTURE.yaml) 是维护导航及变更约束索引，不是新的产品规则权威。业务含义来自已发布 [BUSINESS_BASELINE](../BUSINESS_BASELINE.md)、[Product Boundaries](../PRODUCT_BOUNDARIES.md) 和 [项目治理](../PROJECT_GOVERNANCE.md)。代码用于核对实际实施拓扑，不能以实现偏差覆盖冻结产品规则；发现冲突须停止受影响变更并按当前授权纠正/调和。

<a id="mma-scope"></a>
## 1. 起点与状态

`generated_from_main = 508e325425c84b046af25fc1543e0a10cd9e658f`。只读盘点得到：

| 组件 | 精确 Git tree |
| --- | --- |
| backend | `ccccfc77c8c7a7dc78e59707830e12bdd15d677d` |
| frontend | `e847ae2331797cda47ae039ae92bc2d36e0947c8` |
| ops | `15900aa9ffabaea9c6c09b1eab5a5162bd459e40` |

这波只修改治理文档；不导入或执行应用，不运行 pytest/完整后端回归、不查询来源、不读取私有 DB/body、不扫描或修补 STOP 分支。历史 `1946 PASS / 0 failures / 0 errors / 0 skipped / exit 0` 仅对应上述 backend tree；本文不声称 fresh regression。

SOURCE-02 / SOURCE-05 `NOT_PASS`；transport / SOURCE05 BodyStore `NOT_ADMITTED`；WU-014/016/017/020 `NOT_IMPLEMENTED`，WU-020 `NOT_ELIGIBLE`。scheduler / destructive cleanup `DISABLED`，Release / Deployment `NOT_PASSED`，Gate8 / Gate9 `UNCLAIMED`，server `NOT_AUTHORIZED`。WU-031..038 formal Figma `HOLD`。已停止的 transport root 保持永久封存，本波不设计新 root。

<a id="mma-authority"></a>
## 2. 变更权限与版本

精确适用 [GOV-02](../PROJECT_GOVERNANCE.md#gov-02-当前权威来源)、[GOV-06](../PROJECT_GOVERNANCE.md#gov-06-项目修改权限分类)、[GOV-07](../PROJECT_GOVERNANCE.md#gov-07-精确用户授权与工程控制)。项目顺序在更高层平台、安全及适用法律约束下为：当前用户精确明确授权 → 当前已发布基线/治理 → 已发布维护架构 → 实施惯例 → Codex 判断。

| 类别 | 维护边界 |
| --- | --- |
| MUTABLE | 仅在既有明确实施授权范围修改；仍需适用测试、审查和普通集成。本治理波不产生 runtime 授权。 |
| PROTECTED_FROM_AUTONOMOUS_CHANGE | 冻结产品/架构/计划、安全/来源政策、scheduler 启用、部署及受保护配置不得自主变更。当前用户明确指令可授权精确范围，并履行 change record、版本化、独立审查、发布等控制。 |
| HISTORICAL_IMMUTABLE | 历史 FAIL/STOP、回执、旧发布正文、快照及 Git 事实不得重写；更正/新决定另行追加。已授权 market retention 生命周期按其独立合同，不借此取消合法 GC 或允许改业务历史。 |

维护架构自身版本化；实质模块、路径、接口、依赖、source、snapshot、job、config、存储或部署变化必须同步新版本和验证。维护文档与代码/基线不一致时，不默认为旧文档永远正确，也不以文档静默授权行为变化。

<a id="mma-code-map"></a>
## 3. 系统与代码地图

运行设计为静态 Vue SPA + 同源 Django/DRF/Waitress 模块化单体 + 独立 APScheduler + 本机 SQLite；完整生产运行尚未组装。表内仅列实际可读路径；未来路径在 YAML 的 `planned_paths` 中逐条标 `PLANNED_NOT_IMPLEMENTED`。完整 interface `path/symbol/line` 绑定、静态 imports 和禁止依赖见 YAML `modules` / `code_file_map`。

| 模块 / 状态 | 当前路径 | 责任与公开接口 | 依赖 / 禁止边界 |
| --- | --- | --- | --- |
| frontend_shell / IMPLEMENTED | `frontend/src/main.ts`<br>`frontend/src/App.vue`<br>`frontend/src/router/index.ts`<br>`frontend/src/layouts/AppShell.vue`<br>`frontend/src/components/`<br>`frontend/src/charts/options.ts` | Vue SPA shell, exactly nine fixed navigation entries, authentication guard, common independent status displays and chart options.<br>navigation, nextRoute, createAppRouter, AppShell.vue | 依赖：Vue, Vue Router, Element Plus, ECharts, frontend/src/api/client.ts<br>禁止：financial calculation/risk source of truth, direct database or external source access, financial-account login, additional product navigation |
| frontend_api / IMPLEMENTED | `frontend/src/api/client.ts`<br>`frontend/src/api/types.ts` | Same-origin JSON/session/CSRF client, safe errors, tab-memory draft continuity.<br>ApiClient, ApiError, api, draftMemory | 依赖：Fetch API, Vue reactive<br>禁止：arbitrary cross-origin URLs, persistent credential/draft storage, raw exception/error leakage |
| frontend_strategy / IMPLEMENTED | `frontend/src/features/strategy/`<br>`frontend/src/views/StrategyView.vue` | Preview and create immutable strategy versions using backend schema and challenge binding.<br>parameterFields, goalFields, parseInput, StrategyView.vue, FieldControl.vue | 依赖：frontend_api, strategy API<br>禁止：client-only financial-rule authority, history rewrite, save without backend preview |
| frontend_manual / IMPLEMENTED | `frontend/src/features/manual/` | Shared manual confirmation protocol for fund/bond/cash facts, preview/high-impact/commit flow.<br>ManualSession, basesForDraft, admitContext, admitPreview, ManualConfirmationDrawer.vue, HighImpactDialog.vue | 依赖：frontend_api, accounts confirmation API<br>禁止：account imports, trade/order creation, automatic balance changes |
| frontend_asset_pages / SHELL_ONLY_BUSINESS_IMPLEMENTATION_HOLD | `frontend/src/views/OverviewView.vue`<br>`frontend/src/views/EquityView.vue`<br>`frontend/src/views/BondsView.vue`<br>`frontend/src/views/GoldView.vue`<br>`frontend/src/views/CashView.vue`<br>`frontend/src/views/RiskView.vue`<br>`frontend/src/views/HistoryView.vue`<br>`frontend/src/views/SettingsView.vue` | Current shell placeholders; WU-031..038 product screens remain HOLD for formal Figma confirmation.<br>PagePlaceholder.vue | 依赖：frontend_shell<br>禁止：claiming complete asset/risk/history/health UI |
| backend_bootstrap_api / IMPLEMENTED | `backend/manage.py`<br>`backend/pam/config/settings.py`<br>`backend/pam/config/urls.py`<br>`backend/pam/config/wsgi.py` | Django/DRF development/test bootstrap, same-origin route composition and anonymous minimal liveness.<br>alive, urlpatterns | 依赖：Django, DRF, authentication, accounts, strategy, SQLite<br>禁止：production environment acceptance, scheduler startup inside web, automatic migrations, public detailed health |
| authentication / IMPLEMENTED | `backend/pam/authentication/` | Exactly one owner using Django auth.User, Argon2 passwords, DB sessions, CSRF, idle/absolute expiry, login rate limits and local recovery.<br>csrf, login, logout, session, IsOwner, get_owner, is_owner, change_owner_password | 依赖：Django auth/session, settings, authentication.LoginAttempt<br>禁止：registration/admin/public password recovery, bearer authentication, financial credentials, raw secrets in logs |
| core / IMPLEMENTED | `backend/pam/core/` | Exact typed values, references, UTC/business-date distinction, immutable revision/audit primitives and short-write generation CAS.<br>DecimalValue, ScaledInteger, BusinessDate, EntityRef, RevisionRef, SourceRef, EvidenceRef, ImmutableModel, AcceptedRevision, run_short_write, read_generation, compare_generation, bump_generation, publish, record_audit | 依赖：Python stdlib, Django/SQLite in persistence modules<br>禁止：float financial facts, hidden external network, generic unprotected entity revisions |
| strategy / IMPLEMENTED | `backend/pam/strategy/` | Frozen schema and immutable StrategyVersion/parameters/goal with append-only activation; owner/session-bound preview before save.<br>preview, create_version, configuration, current_activation, reactivate, StrategyVersion, StrategyParameter, GoalDefinition, StrategyActivation | 依赖：core, authentication, Django signing, SQLite<br>禁止：market-source selection changes, purchase constraints changing strategy, historical version mutation |
| accounts / IMPLEMENTED | `backend/pam/accounts/` | Manual account facts for equity/gold fund holdings, DCA, bonds and three cash kinds; atomic confirmation/carry/archive/audit.<br>context, preview, commit, context, normalize_candidate, quantity, normalize_change, normalize_candidate | 依赖：core, authentication, SQLite<br>禁止：public NAV/contract substitution for account facts, scheduler confirmation, trading, account ingestion/financial login |
| calculation / IMPLEMENTED | `backend/pam/calculation/` | Pure explicit dated immutable inputs -> valuation/allocation/goal/drawdown metrics. Bonds use explicit pure contracts plus isolated QuantLib technical adapter; portfolio consumes typed risk domain.<br>CalculationContext, CalculatedMetric, value_fund, calculate_allocation, assess_goal, maximum_drawdown, calculate_single_bond, calculate_bond_portfolio | 依赖：Python stdlib, core.values, core.references, isolated QuantLib adapter for bonds, risk typed domain for bond portfolio evaluation<br>禁止：database/network/environment/clock sampling in pure domain, account model lookups, implicit current strategy, guessing bond conventions |
| quantlib_adapter / IMPLEMENTED | `backend/pam/calculation/bonds/quantlib_adapter.py` | Narrow technical adapter to QuantLib using explicit bond terms/quote/date; isolates mutable global evaluation date.<br>redemption_payment_date, accrued_amount_per_100, solve_ytm, modified_duration, symmetric_dv01_prices, normalized_cashflows | 依赖：QuantLib, calculation.bonds.contracts<br>禁止：parallel unsafe global evaluation date, assumed missing terms, production quote source admission |
| risk / IMPLEMENTED | `backend/pam/risk/` | Pure typed interval/execution rules, coverage and ordered investment/data status aggregation; persistence/lifecycle still planned.<br>evaluate_interval, evaluate_execution, aggregate_data_status, RuleEvaluation, DataEvaluation, aggregate_risk, RiskEvaluation, evaluation_coverage, EvaluationCoverage | 依赖：calculation context/metrics, core references/values, Python stdlib<br>禁止：database/network/clock/environment, Goal Path assigned risk severity, unknown represented as GREEN/zero, strategy mutation |
| market_foundation / IMPLEMENTED | `backend/pam/market/registry.py`<br>`backend/pam/market/http.py`<br>`backend/pam/market/contracts.py`<br>`backend/pam/market/observations.py`<br>`backend/pam/market/freshness.py`<br>`backend/pam/market/models.py` | Reviewed literal anonymous public GET contract, typed semantic inputs, atomic accepted observations/corrections, independent dates/freshness.<br>SourceSpec, SourceRegistry, register_source, BUSINESS_SOURCES, PublicHTTP.get, NAV, FX, Index, Gold, Quote, Constraint, accept, select_latest, record_attempt, publish_complete_manifest, Calendar, evaluate | 依赖：core short writes, SQLite, httpx<br>禁止：arbitrary caller URL/header/query/auth/cookie/proxy, generic production POST, HTTP success implies freshness, partial universe promotion, account fact writes |
| fund_nav_adapter / IMPLEMENTED | `backend/pam/market/funds.py`<br>`backend/pam/market/adapters/fund_nav.py`<br>`backend/pam/market/data/source01-v1.json` | Six exact independently admitted held-fund official unit NAV contracts, identity metadata revision and current fallback/protection.<br>NAVContract, NAV_CONTRACTS, NAV_SOURCES, FundNAVAdapter.current, FundNAVAdapter.refresh, parse_nav, DisclosureSchedule | 依赖：market_foundation, BodyStore, retention.OwnerRegistry, xlrd for SOUTH_BIFF8<br>禁止：fund-universe completeness inference, shared assumed QDII calendar, metadata status guessed from identity, cumulative NAV substitution |
| reference_adapter / IMPLEMENTED | `backend/pam/market/adapters/references.py` | Accepted typed input consumers for optional references, exact dated FX floor and complete history capture; no admitted live feeds/calendars.<br>unavailable_reference, fx_requirements, capture_fx, convert_amount, capture_history, calendar_digest, ADMITTED_INPUT_SOURCES, ADMITTED_CALENDARS | 依赖：market_foundation, retention pins, core<br>禁止：invented active source, FX default 1/inversion/wrong pair, unknown inventory treated no FX, fixture feed admission |
| bond_contract_adapter / IMPLEMENTED | `backend/pam/market/bond_conventions.py`<br>`backend/pam/market/adapters/bond_contracts.py`<br>`backend/pam/market/data/source06-v1.json` | Seven admitted CFETS literal documents as limited venue-reported dated facts, immutable C revisions and generic missing/enrichment queue.<br>DocumentContract, DOCUMENTS, parse_listing, select_facts, calculation_readiness, ADMITTED_ABC_QUOTE_SOURCES, BondContractAdapter.publish, BondContractAdapter.select, BondContractAdapter.readiness, BondContractAdapter.read_revision, BondContractAdapter.collect_code, BondContractAdapter.enrich_codes, BondContractAdapter.enrich_quote_snapshot | 依赖：market_foundation, BodyStore, retention, five-category contract<br>禁止：complete legal effectivity/conventions inferred from listing, six-code production whitelist, unadmitted ABC quote bridge, arbitrary discovery URL |
| source05_schema_security / IMPLEMENTED | `backend/pam/market/source05_security.py`<br>`backend/pam/market/data/source05-shape-v1.json` | Integrated strict exact-context/schema/sensitive-content validator; distinct from production transport, BodyStore admission and business source acceptance.<br>validate_source05_response, SecurityResult | 依赖：Python stdlib, reviewed exact strict schema resource<br>禁止：network transport, BodyStore persistence, business quote normalization, global K02 relaxation, unknown-field tolerance |
| source05_assessment_ops / ASSESSMENT_ONLY_PRODUCTION_NOT_ADMITTED | `backend/pam/market/chinabond_assessment.py`<br>`ops/source05_assessment/`<br>`ops/source05_quarantine/`<br>`ops/source05_schema_review/` | Historical/manual bounded assessment, diagnostic/quarantine/schema tooling. Preserved STOP roots are not reusable production adapters.<br>ChinaBondAssessment.quote, ChinaBondAssessment.detail | 依赖：existing assessment/security documents, private operator-controlled quarantine only when separately authorized<br>禁止：scheduler registration, production POST adapter, quarantine raw in repository/log/chat/normal BodyStore/backup/cloud, reopen stopped transport roots |
| evidence / IMPLEMENTED | `backend/pam/market/evidence.py`<br>`backend/pam/market/guards.py` | Atomic content-addressed raw byte files before DB provenance; controlled private root, hash verification and guarded physical removal.<br>BodyStore.path, BodyStore.read, BodyStore.write, archive | 依赖：core short writes, RawBody, RawMarketEvidence, filesystem<br>禁止：caller arbitrary browser paths, links/reparse/hardlink aliases, silently repairing PRESENT loss, unqualified deletion, SOURCE05 raw automatic admission |
| retention / IMPLEMENTED | `backend/pam/market/retention.py`<br>`backend/pam/market/migrations/0002_market_guards.py`<br>`backend/pam/market/migrations/0003_undeclared_protection.py` | Fail-closed policy/owner/pin/read-lease/eligibility primitives and sole qualified market B delete/body prune boundary; no production job activation.<br>Policy, configure_policy, OwnerRegistry, activate_scope, pin_inputs, release_pin_group, declare_window, read_lease, RetentionService.candidate, RetentionService.body_candidate, RetentionService.delete_observation, RetentionService.prune_body, universe_eligible | 依赖：core generation/short writes, market models, BodyStore<br>禁止：business/history/strategy/audit deletion, unknown protection assumed empty, age-only deletion, automatic VACUUM, activation without WU-020 |
| jobs / IMPLEMENTED | `backend/pam/jobs/` | Independent APScheduler foundation, process lock and DB CAS lease, explicit handlers, durable slots/attempts/batches, versioned settings and health.<br>SchedulerRuntime, begin_run, commit_batch, finish_run, recover_interrupted, reconcile_slots, set_setting, read_health, record_maintenance, ProcessLock, FencingToken, acquire, heartbeat, release | 依赖：core short writes, Django/SQLite, APScheduler BlockingScheduler/MemoryJobStore<br>禁止：web-started scheduler, dynamic handler import, network/file IO inside DB batch mutation, delete lease/run history, implicit market deletion permission, business activation now |
| valuation_publication_history / PLANNED_NOT_IMPLEMENTED | 无当前模块；见未来路径 | Future WU-021/022/023 run/risk persistence, immutable monthly snapshot/reports/amendments and history API.<br>PLANNED: CurrentAssessmentView；PLANNED: MonthlySnapshotRef/FrozenSnapshotPayload；PLANNED: HistoricalReportRef/HistoryView/AmendmentPreview | 依赖：planned WU-020, implemented pure calculation/risk, core/strategy/accounts/market protection<br>禁止：overwrite original history, current values fill missing old inputs, ordinary snapshot duplicates full raw/series for replay |
| backup_restore / PLANNED_NOT_IMPLEMENTED | 无当前模块；见未来路径 | Future WU-039 consistent SQLite Online Backup + required body/config manifest + encrypted independent copy and isolated restore verification.<br>PLANNED: BackupPackageManifest；PLANNED: BackupRecord；PLANNED: RestoreTestRecord | 依赖：planned history/health services, read/backup leases, SQLite Online Backup API, age<br>禁止：live main DB file copy while writing, browser restore upload, quarantine raw included, restore activates network, running DB switch without specific authorization |
| native_operations_deployment / DEVELOPMENT_ONLY_PRODUCTION_PLANNED | `ops/local/dev.ps1`<br>`ops/local/Caddyfile.smoke`<br>`ops/local/native-runtime.json`<br>`ops/local/README.md` | Current development entrypoints and native compatibility record; complete local-production/server topology remains planned.<br>ops/local/dev.ps1 -Target backend\|frontend -Port/-PythonPath/-NodeDirectory；ops/local/Caddyfile.smoke: fixed loopback liveness only | 依赖：Waitress, Node/Vite development, Caddy smoke binary<br>禁止：deployment authorization inference, automatic migrations/services/CA install, Codex-dependent production supervision, secrets in repository |

Web 启动不创建 scheduler。`run_scheduler` 仅构造无业务 handlers 的 `SchedulerRuntime`；当前代码不 seed 生产采集/cleanup JobDefinition。`JobDefinition.enabled` 的模型默认值不等于已启用任何任务。`BodyStore` 基础已实现不等于 SOURCE05 原件准入；strict validator 集成不等于 transport、BodyStore 或 business PASS。

<a id="mma-domain"></a>
## 4. 领域对象与数据流

| 概念 | 实际名称 / 状态 | 边界 |
| --- | --- | --- |
| Holdings / Equity / Gold | FundInstrument, Holding, HoldingRevision, DCAPlan, DCAPlanRevision, AccountConfirmation<br>IMPLEMENTED_ACCOUNT_FACTS | Holding.module equity\|gold; equity buckets sp500/nasdaq100/china_low_vol_dividend; gold bucket null. Public metadata/NAV separate from user facts. |
| Bonds | BondInstrument, BondHolding, BondHoldingRevision<br>IMPLEMENTED_MANUAL_FACTS | Five-category market scope TREASURY/LOCAL_GOVERNMENT/CDB/ADBC/EXIMBANK. Manual quantity basis DIRECT_FACE_AMOUNT or exact UNITS_CONVERSION with explicit original_units, face_value_per_unit and USER_MANUAL unit_source. |
| Investment Cash / Emergency Cash / Pending Allocation | CashPosition, CashPositionRevision<br>IMPLEMENTED | EMERGENCY/INVESTMENT/PENDING_ALLOCATION; intended future asset does not change actual cash; emergency excluded from strategic denominator by default. |
| StrategyVersion | StrategyVersion, StrategyParameter, GoalDefinition, StrategyActivation<br>IMPLEMENTED_IMMUTABLE_VERSIONED | 对应源码/机器合同；持久事实与 pure dataclass 分开。 |
| FundUniverseSnapshot | FundUniverseSnapshot (architecture only)<br>PLANNED_WU014_NO_TABLE_OR_ADAPTER | Versioned source-independent accepted complete snapshot, provenance/current member states; failed/partial refresh preserves last accepted complete snapshot. No current persisted accepted complete universe. |
| Fund / NAV snapshots | NAV, Observation, FundMetadataRevision, SourceAdmission<br>IMPLEMENTED_TYPED_NAV_OBSERVATIONS_NOT_FUNDUNIVERSE | No separate implemented NAVSnapshot model. Date/value/revision/hash/source/evidence form accepted NAV; read returns NAVResult. |
| BondQuoteSnapshot | Quote (typed foundation), BondQuote (pure calculation input)<br>NORMALIZED_PRODUCTION_SNAPSHOT_PLANNED_WU017 | No BondQuoteSnapshot table/model exists; do not mistake pure input/assessment data for accepted production quotes. |
| Bond contractual facts | BondSourceAdmission, BondInstrumentRevision, BondRevisionEvidence, BondEnrichmentRequest, BondCollectionFailure<br>IMPLEMENTED_LIMITED_DATED_FACTS | 对应源码/机器合同；持久事实与 pure dataclass 分开。 |
| RiskFinding / RiskAssessment | RuleEvaluation, RiskEvaluation, DataEvaluation, EvaluationCoverage<br>PURE_DOMAIN_IMPLEMENTED_PERSISTENCE_PLANNED_WU021 | Architecture RiskAssessment/RiskFinding and WU-021 Finding/ResolvedRiskEvent are future persistence concepts, no current ORM table. |
| History / Snapshot | MonthlySnapshot, SnapshotItem, HistoricalReport, SnapshotAmendment, ReportAmendment (architecture/WU concepts)<br>PLANNED_WU022_WU023_NO_MODULE_TABLE | Append-only original payload/strategy/date/source/hash with separate correction chain. No implemented historical artifacts yet. |
| ValuationRun / CalculatedMetric | CalculatedMetric, CalculationContext<br>PURE_DATACLASSES_IMPLEMENTED_PERSISTENT_RUN_PLANNED | Pure context/metrics are not ORM records; consistent publication/input lifecycle WU-021 remains future. |
| Backup state | BackupRecord, RestoreTestRecord, BackupPackageManifest (planned)<br>PLANNED_WU039_NO_TABLE | 对应源码/机器合同；持久事实与 pure dataclass 分开。 |

`FundUniverseSnapshot`、规范化生产 `BondQuoteSnapshot`、持久 `ValuationRun/RiskFinding`、history 与 backup 表均未实现。现有 `CalculatedMetric` / `CalculationContext` 是纯值对象；`Quote`/`BondQuote` 是基础或纯计算输入，不能冒充已接受生产快照。

| 数据流 | 当前能力 → 未来发布边界 |
| --- | --- |
| fund | manual HoldingRevision -> explicit units/cost/date；SOURCE01 literal official body -> parse_nav -> typed NAV + RawMarketEvidence -> atomic Observation/FundMetadataRevision -> exact current/fallback pins；explicit inputs -> pure value_fund/allocation/risk<br>未来：SOURCE02 official QDII snapshot -> legal target/share classification -> FundUniverseSnapshot；SOURCE04 constraints -> execution feasibility；WU020 refresh -> WU021 persistent consistent run -> API/UI |
| bond | manual BondHoldingRevision with explicit units/date；SOURCE06 exact dated documents -> C BondInstrumentRevision/partial facts -> readiness with missing fields；explicit validated BondTerms/BondQuote -> isolated QuantLib single/portfolio -> pure risk<br>未来：SOURCE05 accepted transport/schema/business semantics -> normalized accepted bond quote snapshot；WU017 -> WU020 -> WU021 persistent valuation/risk |
| gold | manual gold HoldingRevision -> SOURCE01 exact held gold fund unit NAV -> pure valuation/allocation<br>未来：consistent WU021 publication -> gold page WU034<br>禁止：Gold market spot/reference cannot substitute held fund unit NAV; no full gold universe. |
| cash | owner typed confirmation preview -> atomic CashPositionRevision + AccountConfirmation + audit/generation；explicit EMERGENCY/INVESTMENT/PENDING_ALLOCATION values -> pure allocation/goal/risk<br>未来：<br>禁止：Scheduler balance/confirmation changes; pending treated as bought target asset. |
| strategy | schema/current version/generation -> preview -> owner/session challenge -> immutable StrategyVersion/parameters/goal + activation + audit<br>未来：invalidate/rebuild consistent run; future snapshots bind actual cutoff activation<br>禁止：Purchase availability mutates strategy intent or historical versions. |
| risk | explicit versioned strategy + metrics + required dependency reliability -> pure rules -> coverage/known_findings/unknown_rules -> ordered risk and independent data status<br>未来：WU021 persist lifecycle -> WU025 read API -> WU036 UI<br>禁止：Goal Path as Investment Risk, missing=zero/GREEN, resolved/historical findings in current aggregate. |
| history | <br>未来：WU021 consistent assessment -> WU022 cutoff snapshot -> compact self-contained immutable manifest/root/hash -> WU023 reports/amendments -> WU026 read/preview/commit API -> WU037 UI -> WU039 backup<br>禁止：Today values backfilled into old dates; ordinary history depends on live rows after valid GC; rewrite original payload. |

<a id="mma-sources"></a>
## 5. 来源与可替换边界

SOURCE-01..06 是治理 checkpoint；具体生产身份是 `MarketSource.identifier/version` 与精确 `SourceSpec`。generic `BUSINESS_SOURCES=()` 不否定专用已准入 SOURCE01 `NAV_SOURCES` 和 SOURCE06 `DOCUMENTS`；source validation 基础记录的 `NOT_VALIDATED` 不能被擅自改写为全源或 Gate3 PASS。SOURCE-00 是全源协议 checkpoint，SOURCE-07 是未来完整 RC 实际采集 checkpoint，均不是新增外部 feed。

| 来源 | 角色 / 当前 adapter / 准入 | 输出、配置与失败 |
| --- | --- | --- |
| SOURCE-01 | Official dated unit NAV and identity metadata for exact held fund shares; equity/QDII/gold current holdings only.<br>adapter: backend/pam/market/adapters/fund_nav.py, backend/pam/market/funds.py<br>PASS_OFFICIAL_DATED_NAV_ONLY | NAV typed contract, Observation(kind=nav), FundMetadataRevision, RawMarketEvidence, SourceValidationRecord, current/validation/conflict protection<br>cadence: WU-020 JobDefinition.interval_seconds/config/version_bindings, non-secret SystemSetting; no active fund refresh job.<br>Refresh failure preserves accepted exact NAV/source/date and returns CONFLICT, else STALE if old NAV exists, else MISSING; calendar absence yields CALENDAR_UNKNOWN/STALE, no fabricated FRESH. |
| SOURCE-02 | Official QDII-first fixed published snapshot -> legal S&P500/Nasdaq100 target relations/exact share vector -> manager personal direct-sales current eligibility.<br>adapter: 无生产 adapter<br>NOT_PASS | PLANNED FundUniverseSnapshot/versioned complete manifest/member states<br>cadence: WU-020 operational interval/config; daily incremental/weekly reconcile are initial policy candidates, exact operational values require future implementation.<br>Planned atomic complete publication only; failed/partial refresh retains last accepted complete snapshot/version. No currently implemented accepted universe exists. |
| SOURCE-03 | Optional official index/actual benchmark/gold references and conditional reliable FX for verified non-CNY exposure.<br>adapter: backend/pam/market/adapters/references.py<br>CLOSED_AS_ALLOWED_OPTIONAL_UNAVAILABILITY_CONDITIONAL_FX_FAIL_CLOSED | ReferenceResult, FXRequirement, typed FX/index accepted-input capture + exact pins<br>cadence: WU-020 operational config after separate exact feed/calendar admission.<br>Optional missing reference is MISSING/UNAVAILABLE_AS_ALLOWED; unknown currency inventory UNKNOWN; actual foreign exposure with unavailable exact dated FX makes related totals NOT_EVALUATED; no default FX=1. |
| SOURCE-04 | QDII purchase status/limits per exact share/channel/currency/scope/effective date; execution feasibility only.<br>adapter: 无生产 adapter<br>NOT_IMPLEMENTED_NOT_VALIDATED_NO_PASS_EVIDENCE | PLANNED Constraint typed observations and execution availability state<br>cadence: WU-020 JobDefinition/SystemSetting operational config after SOURCE-04 validation.<br>Unknown/conflict never fabricates purchasability; exact prior source/date/constraints retained with degraded state. Does not change StrategyVersion/target ranges/DCA strategic intent. |
| SOURCE-05 | ChinaBond professional public market candidate as provider of exact ABC quote institution rows; safe ABC official fallback/cross-check only.<br>adapter: 无生产 adapter<br>NOT_PASS | PLANNED accepted bond quote/normalized snapshot; no current production quote output<br>cadence: WU-020 versioned operational frequency; frozen safety ceilings/source budget separately reviewed. No scheduled job/production transport exists.<br>Unknown schema/sensitive/context/time/unit/institution/side fails closed before business publication; no inferred row date/zone/FRESH. Retain valid previous normalized snapshot when future implementation exists; current accepted quotes=0. |
| SOURCE-06 | Limited CFETS VENUE_REPORTED_DATED_LISTING_FACT for five allowed bond categories; not complete currently effective contract/conventions.<br>adapter: backend/pam/market/adapters/bond_contracts.py, backend/pam/market/bond_conventions.py<br>PASS_LIMITED_DATED_FACT_ROLE | BondInstrumentRevision immutable C partial facts, BondRevisionEvidence, BondEnrichmentRequest, BondCollectionFailure, readiness with explicit missing fields<br>cadence: WU-020 initial/weekly/event config; static dated facts do not use quote freshness TTL.<br>Unmapped new code queues MISSING without arbitrary URL fetch; partial facts/unknown current effectivity stay explicit; inadequate conventions make corresponding yield/duration/DV01/cashflow NOT_EVALUATED. |

SOURCE01 为 6 个精确 held-fund share contracts；SOURCE06 为 7 份精确 CFETS 原件的有限 dated-listing-fact 角色；维护图仅列 code/category/url 并绑定 resource canonical hash/role，legal name/issuer 以受审 resource/parser 为准，不作新身份认定。SOURCE03 仅可选不可用/条件 FX 安全退化闭合，`ADMITTED_INPUT_SOURCES` / `ADMITTED_CALENDARS` 仍空；SOURCE04 无 adapter、无 PASS 证据，不发明新的已准入状态。SOURCE02 已评估 82 行为 `22/0/27/18/15`，关系 `13/13`、manager `40/40`；完整 QDII/target/share universe 仍 UNKNOWN。SOURCE05 10 required business blockers、正常周期 0、`curTimeStr=TIME_ONLY_UNZONED`。

全部 source adapter 可替换为符合已审查规范化 domain/snapshot 合同的新版本；这不是自动准入或绕过受保护边界。当前使用准入要求当前事实、限定 V1 用途、无明确当前禁止、精确安全运输/适配和自动刷新能力；不要求证明来源/API/schema/自动可用性无限期不变。当前私人非商业有界使用/残余 terms uncertainty 不能写成 explicit source licence；后续明确禁止须 fail closed。

基金未来 SOURCE02 固定官方 QDII 快照 → 官方法律关系 → 精确 target/share vector → 当前状态 → `FundUniverseSnapshot`；EID 法律/身份角色、NAV 披露新鲜度与可申购状态分开。债券未来 SOURCE05 只在 adapter 内处理 ChinaBond endpoint/schema，业务消费 accepted normalized snapshot。staging 全量校验后原子发布；失败/partial 不替换最后有效版本。已有 holder/DCA 不因池资格变化删除；申购约束不改 StrategyVersion/target/DCA 战略意图。

SOURCE05 保持 Option A：防正常程序 bug、重复/并发、重启/retry/crash、clock/persistence failure，不追加恶意当前 OS owner 自删改状态的 anti-tamper 准入要求。硬上限仍为配置时区 `08:00≤time≤19:00`、每小时最多一次、每天最多 12 次、同 quote 至少 3600 秒、同 host 请求至少 5 秒；它们是 ceiling，实际频率可以更低。降低/调整 ceiling 内的运维频率不要求产品治理；改变 hard ceiling 走适用治理。

<a id="mma-freshness"></a>
## 6. 时间、状态与快照合同

| 字段 / 状态 | 语义 |
| --- | --- |
| source_date | Exact official date field/meaning, not fetch clock. Source-specific and may be unknown. |
| business_date | core.BusinessDate/as_of_date with explicit calendar/timezone; DateField rejects accidental datetime conversion. |
| nav_date | Typed NAV.as_of_date from official unit NAV disclosure, separately from publication date, fetched_at and collected event. |
| publication_date | Only official published_at/disclosure metadata when source supplies it; not page URL/fetch time or time-only field. |
| fetched_at | UTC collection system timestamp in RawMarketEvidence; cannot advance NAV/quote business date or last_success_data_date. |
| snapshot_version | Future complete immutable source-independent accepted snapshot/manifest revision; not HTTP response time or merely successful access. |
| STALE | Accepted dated value remains but exceeds known calendar/disclosure freshness, or freshness calendar unknown; value/date preserved. |
| MISSING | No reliable accepted required input. Null never becomes zero. |
| CONFLICT | Unresolved same semantic source/date surviving revisions with differing payloads; preserve conflicting inputs and lineage. |
| NOT_EVALUATED | Calculation/risk evaluation state caused by unreliable/insufficient applicable inputs; separate from DataStatus and known risk severity. |
| current_source05_time | curTimeStr=TIME_ONLY_UNZONED. Request quotationDate is not proof of returned row date/timezone. |

future snapshot 必须绑定 source/adapter/schema/version、真实 business/source/publication/fetched dates、provenance/hash、coverage/completeness/current state 及失败原因。普通历史保留紧凑自足 payload/manifest、leaf digests、input root/hash、output/hash、原 strategy/calculator/rule/date/source；完整 exact replay 必须有覆盖全部输入/必要 body/version 的显式 evidence pin，不能把单 hash 或普通原件 integrity 当完整 replay。

<a id="mma-jobs"></a>
## 7. Scheduler 与任务目录

所有下列业务任务均为 `PLANNED_NOT_REGISTERED_DISABLED`；job identifier 来自架构目录，不是当前 handler_key。WU-020 的 7 个前置为 013/014/015/016/017/018/019，014/016/017 未实施，所以 NOT_ELIGIBLE。未来统一使用独立 `SchedulerRuntime`、实际 DB 绝对路径派生进程锁、CAS lease/fencing、每 job max_instances=1/coalesce、唯一 slot、原 config/version checkpoint；`JobDefinition.interval_seconds/config/version_bindings` 与非秘密 `SystemSetting` 保存频率。未知 handler 不能动态 import 或假成功。

| Job / owner | 输入 → 输出 / 依赖 | cadence 与失败 |
| --- | --- | --- |
| market-reference-refresh / WU-020 | admitted sources/calendars/scope/version → typed observations/evidence<br>依赖：WU-015, SOURCE-03 live feed admission when applicable | source disclosure windows<br>Optional unavailable reference does not block unrelated T1; conditional FX fails closed. |
| fund-nav-refresh / WU-020 | SOURCE-01 exact contracts, per-fund disclosure cycle → NAV Observation + evidence + date<br>依赖：WU-013 | per-fund disclosure window; configurable<br>Same old NAV never advances NAV business date; retain valid fallback. |
| fund-universe-refresh / WU-020 | SOURCE-02, FundUniverseSnapshot → new atomic complete manifest/version<br>依赖：WU-014 | incremental/full cadence configurable; prior daily/weekly initial design<br>Partial/failed refresh cannot replace accepted complete snapshot. |
| purchase-constraint-refresh / WU-020 | SOURCE-04, exact share/channel/date → Constraint state<br>依赖：WU-016 | business-day/announcement cadence configurable<br>Does not rewrite strategy or automatically substitute/purchase. |
| bond-quote-refresh / WU-020 | SOURCE-05 admitted transport/schema/business contract → normalized quote snapshot + evidence/status<br>依赖：WU-017 | actual cadence configurable within separately frozen safety ceilings<br>Fail closed on schema/unit/time/institution/side; retain last valid snapshot. |
| bond-contract-refresh / WU-020 | SOURCE-06, exact codes/protected identities → C revisions/enrichment/failure evidence<br>依赖：WU-018 | initial/periodic/event configurable<br>No inferred conventions/effectivity; incomplete calculation remains NOT_EVALUATED. |
| freshness-evaluation / WU-020 | accepted dates, admitted calendar/disclosure cycle → current data status view<br>依赖：WU-013, WU-015, WU-017 | lightweight periodic/read-time check<br>Unknown calendar never fabricates FRESH or changes business dates. |
| valuation-risk-refresh / WU-021 | fact/strategy/data generations, exact refs/metrics → ValuationRun/assessment/resolved events<br>依赖：WU-020, WU-008, WU-009, WU-011 | generation/freshness changes<br>Changed generation/fence discards stale result; no partial/green default. |
| monthly-snapshot / WU-022 | historical cutoff, existing account confirmations, strategy activation, assessment → MonthlySnapshot/Item immutable payload/manifest<br>依赖：WU-021, WU-019 | Asia/Shanghai cutoff after next-month confirmation window<br>Missing facts record incomplete; never backfill past with today balance. |
| semiannual/annual-report / WU-023 | specific snapshots, original strategy → HistoricalReport and amendments<br>依赖：WU-022 | configured review months/year-end<br>Missing months visible; original artifacts never overwritten. |
| system-health / WU-027 | DB/lease/heartbeat/attempt/source/backup/maintenance records → private SystemHealth DTO/log view<br>依赖：WU-019, WU-021, WU-023 | architecture approximate 60 seconds; foundation heartbeat currently separate 5 seconds<br>Unknown remains null/unknown; web liveness does not prove scheduler healthy. |
| backup / WU-039 | DB snapshot, required body/config/source/pin versions → BackupPackageManifest/BackupRecord<br>依赖：WU-023, WU-027 | future approved operational schedule, candidate daily/pre-maintenance<br>No READY/SUCCESS before DB/body/hash/manifest completion; partial package failed. |
| restore-verification / WU-039 | specified validated package/key/schema → RestoreTestRecord<br>依赖：WU-039 backup implementation | future approved cycle/pre-deploy<br>No production DB overwrite/network activation; corruption/key/schema/missing required body fails. |
| MarketDataRetentionJob / WU-020 | versioned Policy, all owners/pins/windows/current fallback/read-backup lease, fixed run time/generations → actual bounded deletes/prunes/checkpoints/maintenance summary<br>依赖：WU-012, WU-019, WU-013..018 | Policy.cadence plus bounded budgets; default primitive WEEKLY is not activation<br>Unknown config/protection/generation/fence denies deletion; partial actual commits retained, no false success; ordinary failure only maintenance warning. |

foundation 默认 lease TTL 30s / heartbeat 5s；TTL 2..300s、heartbeat < TTL/2。最多 3 attempts，config/checkpoint 4096 UTF-8 bytes，MemoryJobStore 只存本进程触发器。`commit_batch` 仅 DB-only 实际 mutation，在短事务复核 fence/version、保存实际 BatchResult/checkpoint；网络、解析、全库扫描及文件 IO 均不占长写事务。中断保存 attempt/batch/history，不清 lease/run 绕 fence。完整 GC job 与 PRUNING 中断/backup 协调仍属未来 WU-020/039。

<a id="mma-storage"></a>
## 8. 实际存储与 retention

当前有 46 个 concrete application ORM tables，静态源码及迁移核对；未检查任何运行 DB。Django auth/session/contenttypes/migration 表是 framework-owned，机器合同另列预期集合。`ImmutableModel`、`AcceptedRevision`、`ExactRevision` 为 abstract，无独立表。

| App | 实际应用表 | 生命周期 |
| --- | --- | --- |
| core | `core_systemstate`, `core_coreaudit` | SystemState generation mutable；CoreAudit immutable。 |
| authentication | `authentication_loginattempt` | LoginAttempt mutable rate-limit evidence；真实用户/session 用 Django。 |
| strategy | `strategy_strategyversion`, `strategy_strategyparameter`, `strategy_goaldefinition`, `strategy_strategyactivation` | 版本/参数/goal/activation append-only immutable。 |
| accounts | `accounts_fundinstrument`, `accounts_holding`, `accounts_accountconfirmation`, `accounts_holdingrevision`, `accounts_dcaplan`, `accounts_dcaplanrevision`, `accounts_bondinstrument`, `accounts_bondholding`, `accounts_bondholdingrevision`, `accounts_cashposition`, `accounts_cashpositionrevision` | 确认/revisions/identity immutable；Holding/BondHolding controlled archive lifecycle。 |
| market | `market_marketsource`, `market_retentionpolicy`, `market_marketstate`, `market_rawbody`, `market_rawmarketevidence`, `market_observation`, `market_evidenceparse`, `market_bodyreference`, `market_protectionowner`, `market_retentionpin`, `market_pinrelease`, `market_activescope`, `market_sourcevalidationrecord`, `market_sourceadmission`, `market_fundmetadatarevision`, `market_bondsourceadmission`, `market_bondinstrumentrevision`, `market_bondrevisionevidence`, `market_bondenrichmentrequest`, `market_bondcollectionfailure` | metadata/admission/revision/protection immutable；Observation/BodyReference 仅 retention exception；MarketState operational；RawBody guarded lifecycle。 |
| jobs | `jobs_jobdefinition`, `jobs_schedulerlease`, `jobs_schedulerheartbeat`, `jobs_jobrun`, `jobs_jobattempt`, `jobs_jobbatch`, `jobs_systemsetting`, `jobs_maintenancerecord` | definition/setting versioned mutable；lease/heartbeat operational；run/attempt controlled terminal evidence；batch/maintenance immutable，无删除历史。 |

A 类账户/策略/审计/未来历史原件长期保留；B 类公开 observations/universe 可滚动但必须解析全部 current/fallback/windows/conflict/correction/pins/FK/backup/read lease 后重查；C 类 identity/contracts/conventions/sources/calendars 不盲套 quote TTL。`MarketState.protection_complete=False`，空 owner registry 不证明保护完整。

`BodyStore(root)` 为 operator 传入的私有根，无已配置生产全局路径；文件为 `root/hash[:2]/hash`。完整原字节 durable 后才建 RawMarketEvidence FK，read 校验 SHA256；links/reparse/shared hardlink identities 拒绝。RawBody hash/size immutable，availability 经 `PRESENT→PRUNING→PRUNED`；合法同 hash 新采集可在协调后恢复 PRESENT。意外 PRESENT 缺失/损坏必须失败，不能静默修补或改 PRUNED 掩盖。RawMarketEvidence metadata/hash 在合法 body prune 后保留。

`RetentionService` 是唯一具资格的 market B 删除/prune 入口，typed candidate 与同事务 generation/policy/protection/FK 复查。Policy primitive defaults `730/180/365 days, WEEKLY` 不表示正式运维配置、job 或 destructive cleanup 已获准。旧 latest accepted STALE fallback 仍保护；未知 owner/date/reference/integrity/config fail closed；普通删不动只维护警告，真实必要证据损坏另报 integrity failure。无每轮 VACUUM。

BackupRecord/RestoreTestRecord/backup package 均未来 WU-039。Online Backup 副本 + required/PRESENT/pinned body/config/hash manifest + age 独立加密副本；先协调 PRUNING/read-backup lease，不直接 copy 写入中的 live DB。合法 pre-backup GC/PRUNED 缺席允许，unexpected required/PRESENT 缺席拒绝 restore。quarantine raw 永不进入正常 BodyStore/DB/backup/cloud/Git/chat/log。

<a id="mma-config"></a>
## 9. 配置分类

| 配置组 | 类别 | 当前位置 / 状态 |
| --- | --- | --- |
| four strategic assets, cash denominator, pending semantics, ranges/tolerances, risk order | business-frozen | docs/BUSINESS_BASELINE.md, backend/pam/strategy/schema.py, backend/pam/calculation/allocation.py, backend/pam/risk/aggregate.py<br>EXISTING_BUSINESS_INVARIANTS |
| exact source target/schema/allowed categories/SSRF/TLS/no auth/size and request ceilings | security-frozen | backend/pam/market/registry.py, backend/pam/market/http.py, backend/pam/market/source05_security.py, backend/pam/market/bond_conventions.py<br>EXISTING_SECURITY_CONTRACTS; SOURCE05 transport not admitted |
| PAM_ENVIRONMENT | deployment-configurable | backend/pam/config/settings.py<br>EXISTING; production rejected |
| PAM_DB_PATH / PAM_AUTH_DB_PATH | deployment-configurable | backend/pam/config/settings.py<br>Canonical and legacy paths must resolve equal when both provided; single auth/core DB; no automatic move/migration. |
| PAM_SECRET_KEY | secret/external | backend/pam/config/settings.py<br>Never include actual value, command argument, file content or logs in artifacts. |
| PAM_TRANSPORT_MODE | deployment-configurable | backend/pam/config/settings.py<br>Secure session/CSRF cookies when https; current value choice does not pass HTTPS Gate. |
| session and login limits | security-frozen | backend/pam/config/settings.py<br>Existing knobs accept positive integers, current defaults explicitly dev/test; changing protected security policy needs exact authorization/review, not autonomous operational weakening. |
| ALLOWED_HOSTS / SQLite pragmas / timezone / upload bound | security-frozen | backend/pam/config/settings.py<br>具体类型/默认/上限见 YAML |
| JobDefinition.interval_seconds/config/version_bindings | runtime-configurable | backend/pam/jobs/models.py, backend/pam/jobs/scheduler.py<br>FOUNDATION_IMPLEMENTED_NO_BUSINESS_DEFINITIONS_SEEDED |
| SystemSetting | runtime-configurable | backend/pam/jobs/models.py, backend/pam/jobs/scheduler.py<br>EXISTING_NON_SECRET_CAS_VERSIONED_CONTAINER |
| scheduler lease/heartbeat/log path | runtime-configurable | backend/pam/jobs/scheduler.py, backend/pam/jobs/lease.py, backend/pam/jobs/health.py, backend/pam/jobs/management/commands/run_scheduler.py<br>具体类型/默认/上限见 YAML |
| RetentionPolicy/Policy | runtime-configurable | backend/pam/market/retention.py, backend/pam/market/models.py<br>IMPLEMENTED_PRIMITIVE_NO_ACTIVATION |
| fund and bond automatic refresh cadence | runtime-configurable | <br>PLANNED_NOT_IMPLEMENTED_DISABLED |
| SOURCE01 disclosure schedules / calendars | runtime-configurable | backend/pam/market/adapters/fund_nav.py<br>DISCLOSURE_DATACLASS_EXISTS_ADMITTED_NAV_CALENDARS_EMPTY |
| persistent BodyStore / logs / backup root / service owner / TLS host | deployment-configurable | backend/pam/market/evidence.py, docs/architecture/12-deployment-design.md<br>BODYSTORE_EXPLICIT_CONSTRUCTOR_ROOT_EXISTS_FINAL_PERSISTENT_DEPLOYMENT_PATHS_TBD |
| backup recipient/identity/medium/retention/RPO/RTO | secret/external | docs/architecture/11-backup-recovery.md<br>PLANNED_WU039_USER_DECISION_BEFORE_EXECUTION |
| SOURCE05 safety ceiling versus actual cadence | security-frozen | docs/decisions/UDR-006-initial-collection-cadence.md, docs/architecture/changes/ACR-012-source05-option-a-reservation-ledger.md<br>Actual lower cadence is runtime-configurable and empirically tuned using observability; changing a hard ceiling requires applicable governance, no source/transport activation granted. |

业务冻结约束与可配置 strategy 参数版本分开；security knobs 当前只允许受控正整数且仍是 dev/test defaults，不能借 runtime-configurable 弱化冻结安全前提。`PAM_SECRET_KEY` / backup private identity 只在独立秘密渠道，本文不保存真实值。`SystemSetting` 禁 secret/password/balance/session/CSRF/token 内容；settings/definitions 变更须递增版本，不能重绑旧 checkpoint。

最终刷新最优频率不必预先预测。未来观察 last attempt/success、真实 source date、fetched_at、outcome/category、latency、changed/unchanged、stale、adapter/version 后经验调节；完整生产观测 DTO/job 仍待 WU-020/027。

<a id="mma-tests"></a>
## 10. 最小测试与变更矩阵

| 变更类别 | 当前最小 targeted / security / frontend 路径 |
| --- | --- |
| authentication/security bootstrap | `backend/tests/security/`<br>`backend/tests/api/test_authentication.py`<br>`backend/tests/test_runtime_smoke.py`<br>`backend/tests/security/test_owner.py`<br>`backend/tests/security/test_session.py`<br>`backend/tests/security/test_rate_limit.py`<br>`backend/tests/security/test_http_auth.py` |
| core values/revisions/audit/storage | `backend/tests/unit/`<br>`backend/tests/database/test_values.py`<br>`backend/tests/database/test_core_persistence.py`<br>`backend/tests/security/` |
| strategy schema/preview/versioning | `backend/tests/unit/test_strategy_schema.py`<br>`backend/tests/database/test_strategy_publish.py`<br>`backend/tests/database/test_strategy_immutable.py`<br>`backend/tests/database/test_strategy_upgrade.py`<br>`backend/tests/api/test_strategy_versions.py`<br>`backend/tests/api/test_authentication.py`<br>`backend/tests/security/`<br>`frontend/src/features/strategy/strategy.spec.ts`<br>`frontend/src/features/strategy/review.spec.ts`<br>`frontend/tests/strategy.spec.ts` |
| manual fund/bond/cash/confirmation | `backend/tests/database/`<br>`backend/tests/api/test_confirmation_challenge.py`<br>`backend/tests/api/test_bond_confirmation.py`<br>`backend/tests/api/test_cash_confirmation.py`<br>`backend/tests/api/test_authentication.py`<br>`backend/tests/security/`<br>`frontend/src/features/manual/manual.spec.ts`<br>`frontend/src/features/manual/manual-components.spec.ts`<br>`frontend/tests/manual-confirmation.spec.ts` |
| pure valuation/allocation/goal/drawdown | `backend/tests/calculation/`<br>`backend/tests/calculation/test_purity.py` |
| pure risk/coverage | `backend/tests/risk/`<br>`backend/tests/risk/test_purity.py` |
| bond QuantLib/single/portfolio | `backend/tests/calculation/test_single_bond_vectors.py`<br>`backend/tests/calculation/test_bond_portfolio.py`<br>`backend/tests/unit/test_bond_quantity.py`<br>`backend/tests/calculation/test_purity.py` |
| market transport/semantic contract/evidence/retention | `backend/tests/collector/test_source_contract.py`<br>`backend/tests/collector/test_exact_public_query.py`<br>`backend/tests/collector/test_retention_foundation.py`<br>`backend/tests/collector/test_source05_security.py` |
| SOURCE01 NAV adapter | `backend/tests/collector/test_fund_nav.py`<br>`backend/tests/collector/test_fund_nav_regressions.py`<br>`backend/tests/collector/test_source_contract.py` |
| SOURCE03 references/conditional FX | `backend/tests/collector/test_reference_data.py`<br>`backend/tests/collector/test_source_contract.py` |
| SOURCE06 bond dated facts | `backend/tests/collector/test_bond_contracts.py`<br>`backend/tests/collector/test_source_contract.py` |
| SOURCE05 strict schema/security | `backend/tests/collector/test_source05_security.py` |
| scheduler/lease/settings/health | `backend/tests/integration/test_scheduler_lifecycle.py` |
| frontend shell/API/client/navigation/common components | `frontend/src/api/client.spec.ts`<br>`frontend/src/router/router.spec.ts`<br>`frontend/src/components/status.spec.ts`<br>`frontend/src/runtime.spec.ts`<br>`frontend/tests/auth-real.spec.ts`<br>`frontend/tests/shell.spec.ts`<br>`frontend/tests/smoke.spec.ts` |
| future WU014/016/017/020/021/022/023/039/runtime topology | 未来适用测试合同；YAML planned_test_paths_not_existing 明示未实施。 |

runtime 变化：适用 targeted/security → fresh exact 独立 code review 零实质问题 → fresh 完整 backend regression → 普通集成；结果绑定实际 tree/版本。frontend/API/schema/session/manual/strategy 变更还需受影响 Vitest/component/Playwright + typecheck/build，release 全适用套件由 WU-041 统一。

本 docs-only 波 runtime tree 未改，仅做机器结构/路径/符号、links/anchors、requirements/WU DAG/IDs/traceability、baseline/frozen manifests、Git diff/check 与精确独立审查；不跑不必要 backend 全回归。future snapshot/backup/GC/integration tests 不是现有文件，YAML 单独列 PLANNED_NOT_IMPLEMENTED。源真实周期、restore、Gate8 用户验收与 Gate9 独立授权不能被 fixture/自动测试替代。

<a id="mma-failure"></a>
## 11. 故障与恢复地图

| 故障 | 安全状态 | 恢复 |
| --- | --- | --- |
| data_source_failure | Keep accepted old source/semantic key/date; STALE or MISSING; dependent unreliable calculations NOT_EVALUATED. No automatic source substitution. | Review source current-use availability/adapter contract, bounded operational retry only when admitted; append new evidence/revision. |
| schema_change | Reject publication; SOURCE05 unknown response never normal BodyStore; maintain last valid accepted snapshot when implemented. | New adapter/schema version + fixtures/security + fresh independent review + required regression + ordinary integration; old STOP roots immutable. |
| stale_data | Preserve date/value with STALE; missing is no accepted value; unresolved same-key/date differing values CONFLICT; no FRESH with unknown calendar/time. | New accepted actual dated observation or reviewed calendar; no overwrite/zero fill. |
| corrupt_snapshot | Fail read/publication/restore integrity; preserve original bytes and disable affected publication. | Verified backup or append independently evidenced amendment; never silently regenerate original with current inputs. |
| body_integrity_failure | Fail closed; no silent repair or reclassify to PRUNED to hide unexpected loss. | Investigate and controlled verified restore/new evidence event; keep metadata/failed evidence. |
| db_failure | Rollback short writes/publication; refuse false persistent success; scheduler health in-memory error when DB unavailable. | Resolve actual storage/locking cause; preserve current database; schema/restore operations separately controlled. |
| scheduler_failure | No stale owner publication; current data dates unchanged; healthy web not scheduler health. | Stop faulty process, preserve run/attempt/batches/checkpoint, wait real lease expiry, fresh process lock/CAS owner recovers boundedly without deleting history. |
| adapter_replacement | Normalize source-independent domain boundary; last accepted complete version preserved; independent source/date provenance and conflicts. | Change record if protected boundary affected -> current-use evidence + new exact source/adapter/schema version -> targeted/security -> independent review zero material -> fresh full backend for runtime -> ordinary integration -> registry/maintenance architecture reconcile; no automatic activation. |
| backup_restore | Failed/partial stays failed; isolate restore with collectors/scheduler network disabled; legitimate pre-backup GC/PRUNED absent allowed, unexpected required/PRESENT absent fails. | Choose verified supported package and separately controlled key, restore new directory, validate current/fallback/history/config, measure; running database cutover separately authorized and rollback copy retained. |
| retention_failure | Refuse delete/prune; ordinary failure is maintenance warning not artificial investment RED/DataStatus missing. Partial actual commits and PRUNING intents retained. | Resolve exact protection/config/storage issue and re-evaluate whole eligibility under fresh generation/fence; production recovery job remains future WU020. |

<a id="mma-deployment"></a>
## 12. 当前部署拓扑与最终硬门槛

| 组件 | 当前实际 / 未来 TBD |
| --- | --- |
| environment | development/test only; production PAM_ENVIRONMENT rejected |
| frontend | Vite loopback development through dev.ps1; Vue static build tooling exists, complete prod static runtime not assembled. |
| backend | Waitress loopback dev entrypoint with Django config.settings, no production.py |
| reverse_proxy | ops/local/Caddyfile.smoke responds alive only on 127.0.0.1:18080 with auto_https off; not frontend/API routing/TLS deployment. |
| scheduler | Independent command/foundation exists, no production handlers activated, DISABLED |
| database | SQLite single default file; DELETE journal/IMMEDIATE short transactions; canonical env path; explicit migrations only. |
| persistent_paths | Default dev DB ops/local/.artifacts/auth.sqlite3; scratch test DB separate. No live/private file inspected. BodyStore root explicit argument; production data/body/log/config/backup roots not finalized. |
| logs | Scheduler JSON allowlisted events/fields; private optional --log-path rotates 1MiB x3. Full native operator logging/service topology future. |
| health | /alive/ anonymous minimal web liveness; read_health private Python foundation; full system-health HTTP/UI future WU027/038. |
| backup | No package/restore/encryption module or tables; age binary selection metadata does not imply implemented backups. |
| service_manager | No complete local native start/stop/status/services; current dev.ps1 foreground command. Full WU040 not implemented. |

未来 Linux 候选：Caddy HTTPS/静态 Vue，同源 loopback Waitress Web 与独立 APScheduler systemd units，本地 SQLite/私有 evidence/config/log/backup roots，age 加密独立副本。Node 只 build。真实主机/provider/规格/入口/域名/TLS/费用、service owner/权限、持久路径、日志、backup key/介质/保留/RPO/RTO、完整 health checks 仍 TBD；此初始拓扑允许记录 TBD，任何安全关键 TBD 未解决均阻止实际部署。

**部署前必须重新以最终 exact integrated main 调和本文及 YAML**，不是沿用本 V1 冻结来宣称未来 Gate：

1. 对最终代码/modules/paths/public interfaces、实际 source adapter registry、scheduler/jobs/config、存储/persistent paths、reverse proxy/frontend/backend/worker/DB/logs/backup/health 拓扑逐项核对并完成版本更新。
2. 关闭重大 stale/missing/critical TBD，取得 fresh 独立 architecture/security/maintainability review，零 material findings，精确 Work/blob 绑定后 FROZEN / PUBLISHED。
3. 全部原 Gate1→Gate9 仍有效：automated tests、完整 local-production-like、真实 applicable public data、disk persistence、真实 backup/restore、full UI、failure/degradation、用户实际验收、独立精确 server deployment authorization。
4. 维护架构 materially stale、registry/config/topology 未核对、critical TBD、review 未完成或未发布，deployment readiness 必须 FAIL。当前本文件以后发布也不授予 server authorization、scheduler/cleanup activation 或真实部署。

对应正式维护/predeployment WU 及需求见 [Implementation Work Units](../implementation/WORK_UNITS.md) 与 [Requirements Traceability](../REQUIREMENTS_TRACEABILITY.md)；最终 ID/依赖由同期 Plan/traceability 冻结，不能跳过现有 predecessor 或改变 Gate8/9 用户权威。

<a id="mma-change"></a>
## 13. 维护变更流程

确认 main/基线/status/source/WU 与精确授权 → 区分实际缺陷/受保护规则/历史事实 → impact + 必需 BCR/ACR/IPCR → source-independent/versioned contract → 当前实施授权下的定向/security 验证 → fresh exact 独立 review → runtime 变化时 fresh 完整回归 → 普通集成 → 维护架构/registry/config/topology/traceability/status 同步。历史 FAIL/STOP 不变，后续 PASS 只能新证据。

治理本波则为：impact/change records → 新 MD + deterministic YAML → schema/path/symbol/DAG/link/manifest 检查 → fresh 独立审查零实质 → 普通冻结/发布/集成 → 最终 seal → STOP，返回包后不自动开启下一 runtime 波。

机器合同 `metadata.schema_version=1`，`contract_schema` 固定 required/allowed top-level keys、权限/配置/状态 enums、unique ID fields、entry required fields 与 actual/planned path 规则。静态验证按此执行，JSON 禁 duplicate object keys，不增加项目依赖。当前静态规模：25 major modules、46 application tables、88 Python source files、6 external checkpoints + SOURCE00/07、14 planned jobs；实际接口绑定数与配置/测试组数以 YAML `metadata.counts` 为准。

验证限制：表/路径/接口由源码、迁移文本和 AST 核对，未连接运行 DB；未实施能力明确保留未来状态。旧冻结正文的阶段性“未建 migration”等描述保留历史时点，实际拓扑由当前代码与最新 DEVELOPMENT_STATUS 核对，不能从旧阶段文字推导当前完成或权限。
