# WU042 分阶段试运行及最新市场备份 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development for disjoint tasks; primary exclusively integrates Git and exact host operations. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修订冻结方案，落实个人/最新市场分包及最低真实准入，再开始一个日历月并在月内关闭剩余WU042验收。

**Architecture:** 保持既有native Linux/Django/Vue/SQLite/Caddy；旧full作基底，新的差异证据和V2准入合同；同快照分包/新目录恢复/受保护替代，以及独立监测。

**Tech Stack:** 已锁定Python3.13/Django5.2/SQLite/age/user-systemd/现前端；不加依赖或付费服务。

**Spec:** `docs/superpowers/specs/2026-10-29-wu042-staged-trial-latest-market-design.md` 与UDR012/013、BCR012、ACR025、IPCR022。

## Global Constraints

- 79需求/44WU/100边/Frontend4不变；目标Product12/Arch26/Plan23。当前40/44，WU042待验收；正式5/8/9和039/043/044不自动通过。
- Owner已批准按新方案执行，无需重问同一授权；不重复全量，仅差异定向/安全/恢复/集成；新RC不称全量重测。
- 现host/root/HTTPS/ACL、合成资产、六NAV与原配额/500GB/无新费用；Windows与Linux不关机。1008MiB100%、业务992/99+唯一停止16/1，code4GiB/private2GiB/free10GiB。
- 旧7日到期在S前有效；S一次性，E为Asia/Shanghai+1日历月<=31日。不得覆盖live恢复、自动迁移/VACUUM、关FK/trigger或删个人包/旧正式证据。
- 复用既有工作树和外部ledger，保留失败/测试/审查原件。Root串行提交/部署，agents仅拥有分配路径。

## Review Focus

1. 个人归档暗含全库/旧原文或缺market恢复丢历史：任务2真实复杂fixture逐表hash和原报告链检查。
2. 最新替代缺验证/租约/备份即删旧值或误删其他key/个人包：任务3受控双代/故障/保护矩阵。
3. 慢system采样导致未来心跳假STALE，或跨expiry假健康：任务4注入clock和真实DB同快照race检查。
4. 新RC直接套旧full/G2收据或七关变成caller布尔：任务5封闭V2输入/差异seal/实际证明反例。
5. max3/autodelete=false导致第三天停备份，私钥缺席仍宣称周期恢复：任务3/6数量容量/单次私钥和实际计划核对。

## Task 1：先发布治理

**Files:** UDR013/BCR012/ACR025/IPCR022及精确增量正文、三manifest、MMA、进度；旧正文后缀保留。

- [ ] 固定Work，只包含治理/设计/计划；验证79/44/100、旧后缀、无runtime变化、链接和封闭MMA新增键。
- [ ] 独立Product、Architecture/security、Plan三视角精确审查并修正；普通main工程集成。
- [ ] 发布仅绑定已存在Work/blob的三manifest/状态，独立publication审查，普通merge/push/fresh远端核验；仍40/44、S/E=null。

## Task 2：个人独立恢复垂直切片，再加入最新NAV附件

**Files:** Create `backend/pam/backup/split_contract.py`, `split_export.py`, `split_restore.py`; Modify `backup/models.py`, `encryption.py`, `restore.py`; smallest reviewed migrations; tests `tests/integration/test_split_backup.py`, `test_split_restore.py`。

**Interfaces:** `create_split_backup(store, root, *, owner, contract) -> SplitBackupResult`; `restore_personal(personal, fresh_target) -> PersonalRestoreReceipt`; `attach_latest_market(market_latest, fresh_target) -> MarketAttachReceipt`。封闭有界格式/manifest、同snapshot_id和个人/市场hash；v1分派不变。

- [ ] RED：复杂个人事实/归档/确认carry/旧策略/风险/六个月报告更正fixture，PERSONAL无market表/全库文件/原文；fresh schema真实guard导入保持个人hash且market缺席可读。
- [ ] GREEN：按可信schema/依赖事件顺序恢复，拒绝包内SQL/额外字段/越界路径/版本漂移，不禁trigger/FK；必要restore-insert仅新受控目标，不允许普通更新删除。
- [ ] RED→GREEN：同快照SOURCE01 latest NAV附件、低频当前资料和精确保护例外，组合/仅个人恢复；错snapshot、缺required、合法PRUNED、坏包/缺key/目标存在分别验证。
- [ ] 运行上述两个新测试及受影响的现有backup_history/backup_restore定向；独立审查后Root提交。不得在vertical slice失败时先铺开其他格式。

## Task 3：安全替代、市场包退休、持续个人备份

**Files:** Create `backend/pam/backup/retirement.py`, `backend/pam/market/latest_retention.py`; Modify `market/retention.py`, `market/adapters/fund_nav.py`, `backup/trial.py`, profile/schema与必要command/unit；tests `test_market_backup_retirement.py`, `test_latest_market_retention.py`, `test_trial_backup.py`。

**Interfaces:** `verify_replacement(...) -> ReplacementReceipt`; `collect_replaced_nav(receipt)`；`retire_market_package(old,new,proof)`。确切类型和封闭字段由Task2实际合同固定，消费者先核对接口，不以dict approved=true替代native依赖核验。

- [ ] RED→GREEN：普通运行不无限追加validation pin，旧正式验证窗口不释放；新date同key+真实已接受/估值/新市场恢复proof+原owner退休+generation/lease全部验证才能使用既有qualified-delete/PRUNING。
- [ ] RED→GREEN：新旧key不同/旧日/同日重抓/失败/冲突/未来/共享body/backup-read窗口/未知owner/陈旧generation阻断，保留last-good和个人historyhash。
- [ ] RED→GREEN：市场两阶段退休只接受MARKET_LATEST，发布/IO/容量/崩溃失败不删上个良好代；个人包32个上限，无自动删除个人恢复点，所有明密文/临时/恢复峰值算容量。
- [ ] 接每日加密及7日恢复检查计划；加密只用公钥，测试私钥单次可用性受审、缺key不得PASS；scheduler互斥和失败后安全恢复。运行精确定向集，独立审查后Root提交。

## Task 4：修正监测采样时序

**Files:** Modify `backend/pam/config/trial_monitor.py`; tests `backend/tests/integration/test_trial_monitor.py`。

**Interfaces:** collector接受可注入`clock`，系统读取后再取DB测量时间，最终时间评估lease/overdue/expiry；lease/heartbeat同SELECT快照。旧显式now测试接口可兼容但真实main不能预冻结慢采样时间。

- [ ] RED：slow system+新heartbeat、跨lease/授权到期、真实future/stale、DB忙、clock回拨、midnight/300秒槽界。
- [ ] GREEN保持15秒门限、未知/空洞和所有STOP分类，不把旧UNKNOWN追改为HEALTHY；实际历史归因与代码缺陷分开。
- [ ] 运行monitor现有相关定向与新增时序用例，独立审查并Root提交。

## Task 5：V2差异资格、最低准入与日历月启动

**Files:** Modify `backend/pam/config/{trial_profile,trial_evidence,trial_lifecycle,trial_operator}.py`及ops/server对应schema/模板；tests现trial_profile/evidence/lifecycle/operator与release治理兼容。

**Interfaces:** 新版本profile/`TrialAdmissionEvidenceV2`分别列明minimum PASS与month required PENDING；V1原七关和7日格式保留。delta seal绑定baseRC/full receipt、新RC/tree/文件hash和实际定向资格/独审；不得复用旧full声称新RC完整重测。

- [ ] RED→GREEN：新冻结commit/Owner/hash/路径/字段/RC差异绑定；缺最低项/错base/未执行或伪造receipt/意外schema或handler变化必须拒绝。
- [ ] RED→GREEN：真实S可在月内G3/G4/G6/G7仍PENDING时建立，但WU042仍未完成；S幂等/失败不重置/E日历月夹取<=31日/到期全部闭包；V1行为不变。
- [ ] 新backup timer纳入共同预算和唯一stop覆盖；生成新精确MMA/code seal/兼容矩阵与测试记录，独立整体审查、普通集成并fresh远端核验。

## Task 6：最低真实验收、实际起月和月内关闭

**Files:** Root外部v2精确操作清单、候选/控制/回执；仓库状态和运行对齐元数据。

- [ ] 新RC/根/输入hash/写集/预算/恢复步骤独审，复用既有运行而不重复源请求或登记作业；升级窗口保留既有anchor/cursor/失败账本。
- [ ] 在新空副本真实age个人及组合恢复、hash/FK/历史原件读取/缺市场降级；实际每日计划、32个人恢复点+市场双代峰值边界和故障路径，移除精确临时测试identity。
- [ ] 实际新监测完成/heartbeat/TLS/预算、核心HTTPS登录/CSRF/非空读写/重启持久化及受影响停止闭包，收据独审并发布最低准入。无实际PASS前保持S/E=null和旧expiry。
- [ ] 实际V2 start后核对S/E/真实expiry timer/单lease/独立monitor/首个有限job，保存私有清单、更新进度与pam；40/44仍待WU042剩余验收。
- [ ] 月内真实G3两日期、完整G4/G6/G7逐项关闭；到E唯一stop/report/pause，无自动续期或正式Gate/039/043/044升级。

## 自查与执行记录

原先七关串行只在V1保持；V2 minimum与month签署分开，名字和状态不混用。Task2先于Task3/5；Task4可在已发布治理后独立实施；Task5消费Task2/3真实接口后再冻结其写集。Task6所有现场动作仅Root串行。实际进度、审查和命令保存在 `D:/Asset Manage/wu041-wu042-trial-20261028/wu042/v2/ledger.md`，不删失败或生成未来PASS。
