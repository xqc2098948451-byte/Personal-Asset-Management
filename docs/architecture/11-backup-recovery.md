## 2026-10-29 Architecture V26 个人/最新市场分拆恢复候选 — 未发布

Authority：[ACR-025](changes/ACR-025-latest-market-staged-trial.md) / [UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md)，承接[UDR-012](../decisions/UDR-012-personal-backup-latest-market-data.md)。目标ProductV12/ArchitectureV26/PlanV23，FrontendV4不变；精确独审、普通集成及manifest发布后前瞻生效。以下旧BR合同保留原字节/时点，仅全库包/普通行情保留与起点冲突部分由本段及ACR-025替代。

个人恢复组件必须自足保存事实、策略版本、风险/历史原件与报告、更正链、必要审计和紧凑输入证明，并继续保留个人恢复点；不因行情更新删除整份个人包。普通市场组件仅含每精确语义key最新有效业务日完整accepted代和必要当前低频资料；新包完整校验并原子接受后才替换旧市场包，失败/休市/QDII滞后保留last-good原日期。个人包不能继续夹带全部普通旧行情，市场包替换不得作用个人恢复点、唯一好包或独立不可变验收/失败证据。

分拆格式显式版本化；manifest绑定组件类型/release/schema/cutoff、key/代/date、file与个人payload/策略/历史/更正链hash、低频资料/lineage、保护/lifecycle和合法预期缺席。以一致性snapshot及受审分拆接口构建，lease保护快照集合直到hash验证；不手工SQL删除、不关闭FK或修改live库。旧全库格式保持明确可识别的恢复路径，不重标旧包为新格式。

必须真实age加密并在全新空隔离目录验证两条路径：个人+兼容最新市场组合恢复，以及仅个人组件降级恢复；均核对integrity/FK与个人不变hash/历史链。缺市场时诚实MISSING/NE，有确证last-good才STALE原日期；不得拿当前行情重写旧报告或宣称旧时点exact replay。合法PRUNED可缺席，PRESENT/required意外缺失、坏包、缺key及版本不支持须拒绝。清session/禁作业/清临时lease等sanitize差异显式列出，以业务hash核验，禁止live覆盖restore、自动migration/VACUUM。测试key只在获准窗口使用后撤回，不能代用formal key。

S前最低准入须实际完成上述加密/组合/降级恢复、获准日常备份调度及失败状态、峰值容量/互斥预算、保留个人点和好包的替换策略；fixture里插备份记录或一次手动包不能替代持续能力。code/runtime≤4GiB、private≤2GiB、free≥10GiB；全部备份/解密/临时包/恢复目录、monitor和worker计入1008MiB/100%共同上限（业务992/99，唯一停止16/1）。容量不足停止/报告，不自行删除个人点腾空间。

本地备份仍LOCAL_ONLY/NO_INDEPENDENT_FAILURE_DOMAIN，formalGate5仍BLOCKED_INDEPENDENT_COPY。V2最低准入/独审后可记真实S，但WU042仍IN_TRIAL_ACCEPTANCE_PENDING、40/44；完整G3/G4/G6/G7月内真实关闭/独审/普通集成后才41/44。S前原上海2026-11-04 09:10:56截止有效，E=实际S上海加一个日历月（≤31天），到E停止全部业务、报告、暂停；不自动续期或完成WU039/043/044、Gate8/9及MMA-PREDEPLOY。

---

## 2026-10-28 一个日历月非生产试运行准入候选 — 未发布

[UDR-011](../decisions/UDR-011-one-month-nonproduction-trial.md) / [BCR-011](../changes/BCR-011-one-month-nonproduction-trial.md) / [ACR-024](changes/ACR-024-one-month-nonproduction-trial.md) / [IPCR-021](../implementation/changes/IPCR-021-one-month-nonproduction-trial.md)根据Owner明确选择，为WU041/WU042建立独立trial验收序列及 `INTEGRATED_COMPLETE_TRIAL_PROFILE`，与正式Gate1–9严格区分。两WU分别实际验收/审查/集成后才可按profile记40/44、41/44；当前仍39/44。TRIAL_G5_LOCAL仅同机真实加密/新目录恢复，formalGate5仍BLOCKED_INDEPENDENT_COPY，WU039整体和WU043/044未完成。

Owner预先授权在两trial验收后真实记录S并开始一个日历月，期末逐项落实独立备份、用户验收和生产授权；替换原两个月复审等待及七日profile对本轮明确月profile的限制，不改旧七日profile或正式生产门槛。月末无问题不自动完成其余WU。仅有界合成资料/既有准入来源/操作清单、现IP/ACL/资源/费用范围，实际能力/日期/多周期/故障和所有停止保护必须验证，不能靠新名称绕过缺工程。

下方正文保留其原时点；新目标ProductV11/ArchV25/PlanV22仅在精确独立审查和普通集成、manifest发布后生效。79需求/primary、44WU、100边不变，FrontendV4及业务规则不变。

---

# 备份与恢复设计

2026-10-26 **ACR-022 / Architecture V23 治理候选（未发布）**：Owner 决定 Phase 1 在 `tencent-pam` 使用 PAM 专用本地包，两个月实际运行后再决定独立介质，见 [UDR-002](../decisions/UDR-002-phased-local-backup.md)。本地包仍执行下方 BR-02/03 的 Online Backup、lease/PRUNING、manifest/hash、age 能力与新目录真实恢复；但 `LOCAL_ONLY` 绝不是下方 BR-01/04 所要求的独立故障域加密副本。Phase 1 可记阶段实现和本地恢复检查，不能记 WU039 完成或 Gate5 PASS；独立副本及其真实取回恢复完整义务保留在 Phase 2，正式生产前仍须满足。实际密钥责任、真实备份/恢复、自动删除和服务器部署另获授权。下方原冻结完整合同仍为已发布 V22 权威，直到 ACR-022 经审查及 Owner 正式集成。

ACR-009 / V10 排除：一次SOURCE-05未知raw quarantine必须位于应用DB/BodyStore/备份/云同步/仓库之外，绝不加入任何本项目backup package或restore集合。执行前核对隔离位置及已配置本地同步/备份范围；仅非敏感capture metadata/hash/size/结构摘要可进入评估记录，不备份raw。

Published baseline: `ARCHITECTURE_BASELINE_V1`（原 manifest / Git 引用不变）

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

本工作副本固定 [ACR-001](changes/ACR-001-market-data-rolling-retention.md) 已通过最终独立评审的 ARCHITECTURE_BASELINE_V2 冻结正文，等待单独 publication；未变更的 V1 正文按原 Git blob 继承到 V2。文中原冻结阶段/未实施记录仅代表当时阶段，本次无应用实现或部署授权。

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="br-01"></a>
## BR-01 范围、目标与介质

Requirement IDs: OPS-007、OPS-DEPLOY-001、HIST-003、HIST-004、SYS-010。

备份范围：SQLite数据库（账户facts、不可变策略、历史、amendments、risk/audit/jobs、当前 retained market observations）、schema/version与release/dependency metadata、非秘密运维/retention policy配置、必要/pinned raw evidence body与来源/完整性 metadata、source/calendar/reference版本、pins/protection/lifecycle metadata。备份 cutoff 前合法 GC 的公开行/body 不要求复活；包 manifest 区分 PRESENT/PRUNED 与必要保留集合。服务secret按独立受控密钥恢复策略保存；不备份金融凭证（系统本来不存储）。

本地和未来server使用同一备份格式与流程。候选频率每日及维护/发布前，保留daily7/weekly4/monthly12；候选RPO≤24小时、RTO≤4小时，需用户确认并通过真实演练测量后才能承诺。它们是运维候选，不是修改产品规则；磁盘容量及副本费用尚未确认。

同盘备份便于操作恢复，不能单独抵御磁盘故障。至少另有用户批准的独立介质加密副本（外置盘/已有私有存储）；本阶段不采购或连接任何server/云存储。密钥保管人、介质、保留策略/RPO/RTO属于重大USER_DECISION_REQUIRED。

<a id="br-02"></a>
## BR-02 一致性 package 创建

Requirement IDs: OPS-001、HIST-003、OPS-DEPLOY-001。

使用Python sqlite3 Online Backup API生成独立一致性DB副本，不能在live DB写入时直接copy主文件当备份。[SQLite Online Backup API](https://www.sqlite.org/backup.html)。

程序架构流程（本轮未实现/执行）：

1. 获取backup lease，在 DB snapshot 之前协调 body PRUNING 与引用变化并阻止相关剪除；检查空间与目标权限，创建隔离临时package目录。
2. Online Backup获得DB副本，读取副本的schema/release/config、retention/pin/lifecycle及全部 evidence metadata/body引用；后续live DB变化不进入这个package。
3. 从副本确定并保护 PRESENT/required/pinned body 集合，复制 immutable body和所需非秘密配置版本，直到复制/hash验证完成才释放保护。副本中 PRUNED 不要求文件存在；未协调 PRUNING 不允许包 READY。GC不能按live引用代替副本保护；DB引用之前raw文件必须已atomic rename完整写入。
4. 校验DB完整性/外键、每个应有文件content hash及manifest count，记录snapshot cutoff、version、retained row counts、pins/lifecycle、策略/历史payload/input-root/manifest hashes。
5. 写package manifest，完成后atomic rename为READY，再写BackupRecord；任何步骤失败只有FAILED/partial记录，不能提前标成功。
6. local受限权限副本 + age加密独立介质副本；记录encryption recipient指纹、encrypted/plain manifest hashes，不包含解密私钥。

选age CLI（X25519 recipient）作独立副本加密，替代方案Python cryptography封装（依赖更少但需自行定义安全格式/密钥管理）或GPG（配置更复杂）；选现成审计格式减小自制加密风险，代价为额外原生binary/密钥保管，迁移难度中（历史包需保留旧解密工具）。[age官方项目](https://github.com/FiloSottile/age)。系统运行不需要持有解密私钥才能加密备份；用户/受控restore operator另行保管private identity。

配置/secret备份不能在public web根目录，不经浏览器提供下载restore。日志可以单独轮转，不以保留debug日志代替原始业务证据。

<a id="br-03"></a>
## BR-03 真正恢复与完整性

Requirement IDs: HIST-002、HIST-003、HIST-004、RISK-007、OPS-DEPLOY-001。

1. 选择指定BackupRecord和release/schema；在全新隔离目录解密，验证package/文件hash、schema支持与证据完整性。
2. 启动隔离恢复实例，默认collector/scheduler对外访问和snapshot/backup发布全部禁用，不能在验证时污染运行库或远端资料。
3. SQLite integrity_check、foreign_key_check、关键row counts、strategy/parameter hash、所有snapshot原件/报告/amendment链、risk lineage核对；不在本轮执行这些PRAGMA。
4. 读取典型持仓/现金/确认、旧策略、原历史/更正、retained/pinned公开证据，验证当前 valuation/risk/活动窗口输入、latest STALE fallback真实日期和source/semantic key、自足历史manifest/hash、pins与policy/lifecycle一致；完整同version replay只在全输入仍在/显式pin时验证。合法GC缺席不导致FAIL，PRESENT/required意外缺失仍必须失败；允许session重新登录，不将secret丢失变成资产不可恢复。
5. 测试重启持久化、缺证据/损坏/无密钥/版本不兼容的失败行为，记录恢复耗时与明确RestoreTestRecord；“能打开DB文件”不足以PASS。
6. 用户授权实际恢复后，停止web/scheduler写入，先保留现运行库回退副本，在受控位置atomic切换、校验启动，清session、恢复job lease与源状态，不重复发布旧任务。
7. 若校验/启动失败，回到原运行目录；任何迁移或算法升级须独立授权与新备份，不在restore中自动做。

恢复试验在副本上进行，当前架构阶段不能触碰真实数据库、执行restore或访问服务器。

<a id="br-04"></a>
## BR-04 Linux 测试、生产与验收

Requirement IDs: OPS-DEPLOY-001、OPS-007。

V22 候选生效后，Gate5 必须在隔离 Linux 测试环境真实从加密备份恢复到独立新目录并验证 UI 与业务历史，不能仅检测 file exists；Windows 本地恢复不再是发布前置。恢复目标与运行测试 DB、生产 DB/密钥/网络分离，使用非生产数据、专用非 root 身份、受限 umask/权限，scheduler 和 collectors 保持关闭。测试部署授权不包含 backup/restore 操作；UDR-002 与精确操作授权先满足。正式生产部署还需获批生产备份路径及独立 Gate9，后续周期演练与维护前备份继续使用同协议，失败只显示健康问题，不主动通知。

备份成功和恢复成功独立状态；metadata明确last_backup、last_restore_test、key availability review以及副本位置类别，不公开私有路径/secret。备份包保留策略只处理已批准过期包，不清理live市场数据或历史；live市场GC只能走retention service。READY包独立immutable文件不随live GC变化。

当前BackupRecord/RestoreTestRecord只是逻辑模型，实际备份、密钥和restore test都为NOT RUN。

<a id="br-05"></a>
## BR-05 GC 后恢复、预期缺席与回退

Requirement IDs: OPS-001、OPS-007、OPS-DEPLOY-001、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、SYS-010。

Restore PASS证明当前保留集合及必要输入完整、latest STALE语义保持、历史原件/报告/策略/算法/date/source/hash/amendment仍可读可验证、pinned evidence和retention metadata一致。原有来源缺口仍可显示原有降级，不能伪造完整窗口；清理不能新增必要输入缺口。意图过期的market row或PRUNED body缺席允许，required/PRESENT/pinned缺席或FK/hash不一致拒绝。HISTORICAL ARTIFACT INTEGRITY不是默认完整旧行情重执行保证，详见 [ACR-05](changes/ACR-001-market-data-rolling-retention.md#acr-05-历史产物独立证据契约)。

未来上线前增加 [TEST-06 / M](10-testing-strategy.md#test-06) 和backup/GC并发、PRUNING协调失败、损坏/缺pin/config场景。退回旧代码前检查旧强引用假设是否兼容；先禁用GC保留数据，不能靠配置回退复活已删公开内容。恢复仅能使用确实含该数据的可验证旧包或另外授权可靠重新采集，不能保证当时原响应重现；不自动schema downgrade。完整备份/迁移/回退边界见 [ACR-09](changes/ACR-001-market-data-rolling-retention.md#acr-09-sqlite迁移备份与回退)。
