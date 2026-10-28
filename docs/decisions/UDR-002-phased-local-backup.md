## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](UDR-011-one-month-nonproduction-trial.md) / [BCR-011](../changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](../architecture/changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](../implementation/changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

## 2026-10-28 WU040 Phase1完成准入候选 — 未发布

[UDR-010](UDR-010-wu040-phase1-completion.md) / [BCR-010](../changes/BCR-010-wu040-phase1-completion.md) / [ACR-023](../architecture/changes/ACR-023-wu040-phase1-completion.md) / [IPCR-020](../implementation/changes/IPCR-020-wu040-phase1-completion.md)仅前瞻修订WU039→WU040边：WU039 Phase1代码已受审并集成main，可以满足WU040前置；WU040自身完整验收、审查和普通集成仍必须完成。治理发布不计完成，正式完成后集合只能为WU001–038加WU040，39/44；WU039整体仍未完成。

WU041完整RC/完整冻结功能与前置、79需求/A–T及原Gate条件不变，不自动开始或通过WU041。Gate5仍阻断、独立副本和真实取回未交付，Gate8/9及生产/MMA-PREDEPLOY原门槛不变；无来源、scheduler、业务清理、真实备份恢复、额外费用或期限扩展授权。79需求、primary归属、44WU、100直接边保持。以下旧正文均保留原出版时点，只有新manifest发布后本候选生效。

# UDR-002 — 两个月本地备份过渡决策

Decision: `PHASE1_OWNER_DECIDED / GOVERNANCE_CANDIDATE_NOT_PUBLISHED`；Phase 2 为 `PENDING_OWNER_DECISION`。
Decision date: 2026-10-26（Asia/Shanghai）。Authority: Owner 本次明确决定；治理基线 `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`，发布前仍以 Product V8 / Architecture V22 / Plan V19 为当前冻结权威。配套 BCR-009、ACR-022、IPCR-019 须经独立审查与另一次 Owner 正式集成批准。

## Phase 1：限定于 tencent-pam 的本地过渡

Owner 选择初期在现有 Linux 主机 `tencent-pam` 的 PAM 专用持久目录保存备份，暂不购买、配置或连接独立云对象存储。该目录与运行 DB 同属单机故障域；任何 health、报告或验收都必须标记 `LOCAL_ONLY / NO_INDEPENDENT_FAILURE_DOMAIN`，不得称为独立副本、容灾已具备或完整 WU039/Gate5 通过。Bond Decision 的数据库、账号、密钥、文件与 PAM 分离；服务器清理的既有回执不构成 PAM 目录/权限已部署的证据。

Phase 1 仍须用 SQLite Online Backup 创建一致性快照，协调 backup lease 与 GC/PRUNING，包含永久业务和历史、current/window/fallback、required/pinned/PRESENT body、非秘密配置与 policy/pins/lifecycle；生成 BackupPackageManifest、BackupRecord 和独立 RestoreTestRecord，逐文件/hash、SQLite integrity/FK、历史/策略/证据完整性验证。恢复只能到全新空的隔离目录，不覆盖运行库。合法备份前 GC/PRUNED 缺席可接受，意外 required/PRESENT 缺失必须失败，完整历史 replay 只在输入确实完整保留时宣称。

age X25519 公钥加密能力方向保留，公钥与恢复私钥分离，私钥不常驻 `tencent-pam`。正式密钥生成、保管人、备用保管、恢复操作人和一次性授权尚未决定；未完成不得宣称正式加密备份验收。本地加密包仍是本地包，不因加密变为独立故障域副本。任何真实备份/恢复、服务创建、scheduler、测试部署、数据迁移或自动删除均须各自另获精确授权。

## Phase 2：真实运行满两个日历月后再决策

`ACTUAL_OPERATIONAL_START` 只能由后来获批的非生产测试/初期运行记录确认：准确 RC、主机、数据类别、授权范围、服务开始时间（Asia/Shanghai）和 Owner 确认。治理候选日期、代码合并、SSH 成功、服务安装或空跑均不自动起算。若存在重大停运，应记录实际可用时段，由 Owner 判断是否已满足“两个月实际运行”；不能用日历届满掩盖缺失观测。

复审日期按起点当地日期增加**两个日历月**，若目标月没有同一日则取目标月最后一日；该日只是提交复审材料的最早触发条件，非自动授权。届时提交 DB 大小与增长、evidence/body 数量与字节、包大小、备份/校验/恢复耗时、失败/重试、剩余空间与峰值、恢复成功率和恢复点间隔，以及独立存储容量/费用测算。不得为采集这些指标额外读取个人敏感内容或未经授权执行真实备份。

Owner 届时另行决定独立介质与故障域、密钥保管、保留周期、自动删除权限、RPO/RTO、预算及迁移/远端取回验证计划；未作决定时维持未决与既有风险披露，**不会**在到期日自动购买、删除、迁移或配置。原候选 daily7/weekly4/monthly12、RPO≤24h/RTO≤4h 不视为本次批准值。

## 完成状态与发布门禁

WU039 Phase 1 只有在单独 WU 授权、合成/隔离测试、独立审查且代码按常规流程正式集成 main 后，才可记录 `PHASE1_IMPLEMENTED_REVIEWED_LOCAL_ONLY`；在此之前仅为未完成的阶段实施候选。即使达到该阶段状态，WU039 **不**计为 `INTEGRATED_COMPLETE`，项目仍为 38/44。WU039 Phase 2 须交付独立加密副本及从该介质取回的真实新目录恢复，才可审查完整完成。WU040 仅可在 Phase 1 代码受审并实际集成、且另获限范围授权后开展受限测试运行准备；此为明确的阶段准入例外，不消除 WU039→WU040 的直接 DAG 边，WU040 完整完成仍须 WU039 全部完成。

Phase 1 本地恢复可记 `LOCAL_RESTORE_CHECK`，绝非 `BACKUP_RESTORE_PASS`。同一 Linux RC 的 Gate1–9 顺序、Gate8 用户本人签署及 Gate9 独立正式生产授权保持；Gate5 缺独立副本时 `BLOCKED_INDEPENDENT_COPY`，不能正式推进后续 Gate6–9。受限非生产观察可在独立测试部署及相关操作授权下进行，但不产生发布 Gate PASS，也不构成正式生产上线。

容量以真实包字节、恢复峰值、日志与安全余量判定；约 47G 的旧观察值不是准入 PASS。空间/完整性不足时停止相关备份、产生健康告警、保留旧可恢复包和证据；严禁删唯一包换空间，严禁未经授权自动删除。业务历史 retention 与备份包保留分离。

本记录只证明 Owner 对 Phase 1 方向的明确决策；长期与密钥的未决项、所有实际操作许可和完整发布门禁仍独立存在。
