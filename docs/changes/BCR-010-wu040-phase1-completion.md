# BCR-010 — 非生产WU040完成与完整备份验收分离

Status: `CANDIDATE / NOT PUBLISHED`；Target `PRODUCT_BASELINE_V10`，predecessor V9。Companions: UDR-010 / ACR-023 / IPCR-020。

本变更是Owner于2026-10-28对“完成WU040剩余任务”的精确前瞻授权。Owner明确选择：“修订 WU040 完成条件，让已完成的 WU039 Phase 1 满足其前置；保持 Gate5 和生产门槛不变”。仅替换WU039→WU040边对WU040的验收条件，不删除依赖边。

发布前仍由Product V9 / Architecture V23 / Plan V20生效；本候选经精确独立审查、普通集成和manifest publication后，目标为Product V10 / Architecture V24 / Plan V21。Frontend V4、79个需求及唯一primary归属、44个WU、100条直接边不变。旧正文、旧manifest表、FAIL/STOP、原始回执及`.gpt-codex/**`历史均不改写。

WU039 Phase1必须已经受审并进入main，状态为`PHASE1_IMPLEMENTED_REVIEWED_LOCAL_ONLY`，且WU040本身的工程/隔离/安全/测试/映射/审查和普通集成均通过，才可把WU040记为`INTEGRATED_COMPLETE`。治理发布本身仍38/44；只有WU040正式集成后，完成集合才为`WU001-WU038,WU040`，39/44（88.64%），绝不写WU001–040全部完成。

WU039整体、Phase2独立故障域密文副本及真实取回义务不变；`GATE5=BLOCKED_INDEPENDENT_COPY`、`BACKUP_RESTORE_PASS=NOT_PASSED`。WU040完成仅满足WU041的直接技术前置，不豁免其完整RC/完整冻结功能与前置、79需求正反例和TEST-06 A–T，不自动开始WU041，也不追认准备性分段回归为正式Gate1。Gate1→9顺序、Gate5对Gate6–9的阻断、Gate8用户本人签署、MMA-PREDEPLOY和独立Gate9生产授权全部保持。

本轮继续沿用已批准的非生产主机、HTTPS IP/ACL、合成数据、预算和七天期限；不新增费用、域名、来源请求、scheduler激活、业务GC、真实备份/恢复、生产migration或正式密钥操作。不从本次提交起算真实运行观察期。旧limited阶段禁止main自动合并，仅对本轮明确要求完成的治理与WU040普通集成被前瞻替换，不成为生产授权。

## 精确影响

前瞻替换UDR-002“WU040完整完成仍须WU039全部完成”的一条完成准入限制；不修改任何业务需求文字、来源政策、投资规则、独立副本定义或发布Gate。PRODUCT_BOUNDARIES的本轮附录与需求追踪说明为产品侧delta。
