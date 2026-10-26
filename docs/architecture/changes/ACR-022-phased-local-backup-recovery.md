# ACR-022 — 分阶段本地备份与独立副本恢复架构

Status: `CANDIDATE / NOT PUBLISHED`。Target: `ARCHITECTURE_BASELINE_V23`；published predecessor: V22。Date: 2026-10-26（Asia/Shanghai）；base main: `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`。Companions: UDR-002、BCR-009、IPCR-019。

## 保留的技术不变量

SQLite Online Backup、backup lease/GC 与 BodyStore PRUNING 协调、快照后从副本解析 PRESENT/required/pinned 集合、包 manifest/hash/READY 原子发布、业务与历史/策略/config/pins/lifecycle 完整性、合法 GC/PRUNED 与意外缺失区分、age X25519 公钥/私钥分离及新目录隔离恢复，均保持 BR-01–05 和 SEC-05 的冻结要求。不能通过直接复制 live DB、将 required 缺失重标 PRUNED、伪称 full replay 或覆盖运行库简化 Phase 1。

## Phase 1：同机本地包，仅支撑受限测试

目标是 `tencent-pam` 的 PAM 专用持久备份根，和 DB/evidence、日志、恢复测试根分离权限；但这些目录仍同属单机故障域。包可加密且接受 hash/内容验证，`BackupRecord` 必须明确 `copy_scope=LOCAL_ONLY`、独立副本 `NOT_AVAILABLE`，`RestoreTestRecord` 独立记录本地新目录恢复。无正式密钥保管决定时只能使用测试密钥做隔离能力验证，正式加密备份状态为 UNKNOWN/NOT_ACCEPTED。不得凭本地 READY 包声称独立容灾或完整 WU039/Gate5。

本地容量门槛按实测 DB/evidence/manifest、加密中间包、恢复展开峰值、日志、其他工作负载及安全余量计算；主盘约 47G 可用的历史 `df -h` 值不直接判 PASS。空间不足/写入中断/包损坏/密钥不可用时 fail closed，保留旧可恢复包与诊断，不自动删除。专用非 root 账号、最小权限、`umask 077`、no-follow 安全路径及禁外部作业的恢复实例保持。不得复用 Bond Decision 账号、DB、密钥或备份路径；旧 Bond 清理证据不代替 PAM 新隔离验收。

## Phase 2：独立故障域副本及完整验收

运行两个月后的 Owner 决策若批准介质/容量/费用与密钥责任，再在独立故障域制作/核验 age 密文副本，从该介质实际取回，解密至新 Linux 隔离目录，复核 hash、SQLite、业务历史、current/window/fallback、policy/pins/lifecycle 与 required/PRESENT，记录耗时和恢复点。只有上述实际证据与同 RC Gate5 所需负例齐全，才能考虑 `BACKUP_RESTORE_PASS`；长期包 retention 和自动删除另需批准。两个月届满不执行任何自动迁移或介质配置。

Phase 1 只能进入明确标记的非生产观察路径；不能降低 TEST-03/TEST-06 M/S/T、Gate1–9、MMA-PREDEPLOY 或生产独立授权。真实备份、恢复、测试部署、生产切换各需独立授权。本 ACR 不创建目录、密钥、服务或备份。
