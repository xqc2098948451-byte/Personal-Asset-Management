# Backup Isolation and Amount Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复中断备份阻断下一次备份及其不必要停站路径，验证本地恢复与核心金额。
**Architecture:** 保留跨进程锁、短事务、不可变包与估值快照。用明确的失败分类和实际安全前置隔离备份失败；新增只读审计，不在页面补算金额。
**Tech Stack:** Python 3.13、Django、SQLite、systemd。
**Spec:** `docs/superpowers/specs/2026-11-08-backup-isolation-amount-audit-design.md`

## Global Constraints

- 不重跑全量，不关机，不改原 S/E、来源/资源额度或正式 Gate。
- 不清旧失败、包、额度，不修改个人事实或历史估值。
- 真实恢复只用测试身份临时副本、新隔离目录，具体现场写集独审后实施。

## Review Focus

- 同时持锁但调度 lease/JobRun/JobAttempt 活跃：拒绝且不动 BackupLease。
- 旧租约指向非 RUNNING 记录：拒绝，不猜测回收。
- 子进程未 drain、STOP/到期/存储或完整性错误：保持保护停止。
- 可安全拒绝仍保留 FAILED 业务回执，systemd 特殊退出码不能被称为备份成功。
- 现金未设置、净值不全或在途归属未知：审计保留未核对，不能补零通过。

### Task 1: 废弃租约顺序
**Files:** `backend/pam/backup/trial.py`、`trial_v2.py`、`backend/tests/integration/test_trial_backup_recovery.py`。
**Interfaces:** `_quiescent(*, include_backup_lease=True)`；V2 在两项 ProcessLock 内先检查执行者，再于 storage_lock 内调用既有 `_reconcile_abandoned_lease`，然后严格 `_quiescent()`。
- [x] 添加真实 SQLite 回归：中断恢复、活执行者拒绝、非 RUNNING 拒绝、保留原包。
- [x] 先观察失败，再作最小修复；运行该文件及相关既有备份测试。
- [x] 提交代码和证据。

### Task 2: 有证明的备份失败隔离
**Files:** `backend/pam/config/trial_backup_bridge.py`、`trial_backup_finish.py`、新增专用终态校验模块/定向测试、两份 V2 systemd 模板。
**Interfaces:** 结构化失败终态绑定 operation/profile/RC 和本次时间；安全退出码 75。默认/未知仍 1；仅固定类别、完整 drain、实际安全校验全部通过可降级。ExecStopPost 复核后仅恢复原 monitor/scheduler。
- [x] 添加失败/成功/错回执/未退出/STOP/到期负例，观察 RED。
- [x] 实现最小分类与恢复检查；确认旧 schema1 行为保持。
- [x] 定向验证并提交；精确现场 unit/source 更新另附独审计划。

### Task 3: 只读金额与恢复证明
**Files:** `backend/pam/calculation/amount_audit.py`、定向单元测试；任务证据目录中的只读现场工具和实施记录。
**Interfaces:** 审计同批输入和保存指标，返回不含金额的检查结果，拒绝非有限 Decimal、跨批混用及不完整总额。
- [x] 独立公式测试覆盖一致/差异/缺失；实现并运行定向测试。
- [x] 对真实测试账户批次只读执行，按具体差异修复，禁止覆盖旧快照。
- [x] 核对最近可恢复包与当前 schema；实际新目录恢复按受审精确操作执行，缺授权则留下具体待确认事项。
- [x] 现场可用性、监控和审计核对，更新开发状态，准确区分代码通过与实际证明。

## 实施收口

2026-11-08 已完成原生受限备份/恢复与独立金额核对；实际身份、保留的失败、定向验证及尚缺的自然观察详见 `docs/implementation/BACKUP-ISOLATION-AMOUNT-AUDIT-20261108.md` 和 `docs/evidence/backup-isolation-20261108.json`。只放宽实测所需的时间余量，RAM/CPU/storage/来源额度及原S/E保持；未重跑全量、不关机，不升级正式WU/Gate。
