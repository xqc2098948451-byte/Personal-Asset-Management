# IPCR-019 — WU039 分阶段准入与 Gate5 保持

Status: `CANDIDATE / NOT PUBLISHED`。Target: `IMPLEMENTATION_PLAN_V20`；published predecessor: V19。Date: 2026-10-26（Asia/Shanghai）；base main: `7cc68ebd11e8628ad3fbd975e15a2f6835f31d83`。Companions: UDR-002、BCR-009、ACR-022。

## WU 与 DAG 解释

WU039 保持原编号和全部最终交付：Phase 1 交付一致性本地包、age 加密能力、manifest/hash、backup 与 restore 独立状态、真实新目录恢复及 Linux 安全/GC 协调；Phase 2 交付经批准的独立故障域密文副本、长期保留合同和从独立介质取回的真实恢复。Phase 1 通过定向测试/独立审查且代码正式集成后仅标 `PHASE1_IMPLEMENTED_REVIEWED_LOCAL_ONLY`，不计 WU039 `INTEGRATED_COMPLETE`，项目进度不增加；Phase 2 通过完整审查/集成后才计入。

WU039→WU040 原有直接依赖边保留，但新增**受限阶段准入例外**：只有 Phase 1 代码在 main 已受审集成、Owner 分别批准 WU040 受限范围和测试部署/具体操作时，WU040 可准备或运行非生产观测环境；其自身不能完整 `INTEGRATED_COMPLETE`，也不能使 WU041→042→043→044 的正式依赖链自动满足。此例外是边的验收条件收窄于非生产阶段工作，绝非将 WU039 记为已完成；若未来需正式放宽 Gate，应另提 Owner 决策。没有新增/删除 WU 节点或 DAG 边，仍为 44/100。

WU041 完整 RC Gate1 只在完整前置和测试范围满足时申报；可在 Phase 1 执行准备性自动测试但不能作为正式 Gate1。WU042 的本地新目录恢复记录为 `LOCAL_RESTORE_CHECK`，Gate5 因独立副本未交付保持 `BLOCKED_INDEPENDENT_COPY`；Gate2–7 必须同 RC 按序，Gate5 BLOCKED 时 Gate6/7 不能登记正式 PASS。WU043 Gate8 必须有完整 Gate1–7，用户对试运行风险的知悉不是 Gate8。WU044 须独立副本/Gate5、Gate1–8、MMA-PREDEPLOY 与 Gate9 全部满足，不能因两个月观察或本地备份而正式生产部署。

`ACTUAL_OPERATIONAL_START` 由未来真实非生产/初期运行记录和 Owner 确认，不以候选日期起算；两个月复审为后续决策输入，无自动采购、删除或迁移。所有实际 backup/restore、测试部署、scheduler、GC、来源、故障演练仍按 Plan V19 的分离授权执行。

当前 WU001–WU038=38/44；WU039–044 未实施/未验收。本文件仅治理候选，无 runtime、tests、migration、服务器或 Gate 状态修改。旧 STOP 和已发布 V19 在候选正式审查/Owner 集成前继续有效。
