# BCR-009 — 两个月本地备份过渡的产品边界

Status: `CANDIDATE / NOT PUBLISHED`。Target: `PRODUCT_BASELINE_V9`；published predecessor: V8。Date: 2026-10-26（Asia/Shanghai）；base main: `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`。Companions: UDR-002、ACR-022、IPCR-019。

## Owner 决策与必要变更

Owner 选择在 `tencent-pam` 上先保留两个月本地备份过渡，不配置独立云介质；实际运行满两个月后根据实测数据再决定长期方案。产品应清楚披露单机原库与备份可同时丢失的风险。原 Product V8 的九 Gate 不因过渡期或本地包自动豁免：独立故障域副本与真实远端取回恢复仍是完整 Gate5 和正式生产前置；缺失时状态为 BLOCKED，不得将有本地文件或本地恢复映射为 `BACKUP_RESTORE_PASS`。

允许另获独立测试部署/备份恢复操作授权后的非生产受限运行，用于收集两个月指标；其“运行”不等于正式生产发布或 Gate2–7 顺序已通过。任何公开展示的健康/维护/验收材料须把 `LOCAL_ONLY` 与 `INDEPENDENT_COPY_UNAVAILABLE` 分开呈现；不存在已批准的长期保留、费用或 RPO/RTO 值。用户 Gate8 只有 Gate1–7 同 RC 完整有效证据后本人实际操作并明确确认；风险披露不能替代前置 Gate。Gate9 仍针对 exact release/host/entry/cost/scope 单独批准。

`ACTUAL_OPERATIONAL_START` 来自真实获批运行记录，不从本 BCR、合并或服务器连接起算。两个月届满只是 Owner 复审材料的时间条件，不触发购买、迁移、自动删除或上线。服务器测试、真实来源、scheduler、GC、backup/restore、故障演练和生产部署的授权分离保持。

影响 OPS-001、OPS-007、OPS-DEPLOY-001、SYS-010 与历史/风险数据完整性要求的验收说明；无新 requirement ID、业务算法或 UI 流程。79 requirements、44 WUs、100 direct edges、WU001–WU038 完成状态不变。本候选不触碰 runtime、服务器或历史 STOP；须独立审查并由 Owner 另行批准正式发布。
