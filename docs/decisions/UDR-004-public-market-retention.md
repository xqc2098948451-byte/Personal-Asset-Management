# UDR-004 — Public Market Retention Defaults

Decision: `APPROVED / RESOLVED`

Decision date: `2026-10-12`（Asia/Shanghai）

Authority: 用户在持续执行会话中的明确决议；对应冻结 Plan V2 UDR-004 / ARCHITECTURE_BASELINE_V2 ACR-08。

本记录解决冻结规划中的用户配置待决项，不修改 Product、Frontend、Architecture 或 Plan V2 冻结正文，不授予部署权限。冻结 USER_DECISIONS 中的 UNRESOLVED 文字保留其冻结时点意义；当前决议由本记录及 DEVELOPMENT_STATUS 记录。

## 批准的默认值

| Item | Decision |
| --- | --- |
| Ordinary market observations | `730 calendar days` |
| Raw evidence body | 独立 `180 calendar days` |
| Superseded unreferenced universe versions | 从 `superseded_at` 起保留 `365 calendar days` |
| Current / referenced / pinned universe versions | 不按时间删除；current 被新版本替代后仍检查所有引用和 pin |
| Historical replay inputs | immutable historical artifacts / published historical decisions 实际使用的精确 normalized records 长期 pin |
| Historical raw body pin | 仅在缺少 raw body 就无法证明或重现特定历史产物的解析语义时，同时长期 pin |
| Cleanup cadence | `WEEKLY`，可配置；具体低使用时段由 runtime configuration 指定 |

## Protection always overrides age

全部期限只适用于没有任何 current / history / replay pin / reference / in-flight generation / required-backup 保护的数据。

`current/history/pin/reference/in-flight/required-backup protection > retention cutoff`

Unknown ownership、unknown generation、unresolved reference、integrity uncertainty、incomplete migration：`DO NOT DELETE / FAIL CLOSED`。

保护关系仍存在时，不得因达到期限而删除。latest STALE fallback、活动窗口、冲突调查、source validation、必要 reference 与 backup lease 继续遵循冻结保护合同；期限不是 freshness，也不保证固定磁盘上限。

## Observation 与 body 独立资格

730 天适用于普通 fund NAV、index、gold reference、FX、public bond quote、purchase / execution constraint 及其他同类普通公开时间序列 observations。超过期限且无任何保护引用时才可进入 GC；不将 C 类合同/conventions 或 A 类个人历史盲套此期限。

Raw HTTP / HTML / JSON / response body 超过 180 天后，仅在解析结果已成功持久化，必要 provenance / source / fetched-at / parser-version / content-hash 元数据完整，没有 history / replay / investigation / reference pin 且不属于 integrity investigation 时才可删除。明确 pin 的 body 不受期限限制。删除 body 不得删除规范化 observation 或 provenance metadata。

## Universe versions

保留 current version；被 historical artifact、replay pin、published calculation、audit/reference 使用的旧 version 长期保护。只有 superseded 且完全无引用、无 pin 的旧 version 自 superseded_at 起超过 365 天后才可 GC。删除前重新检查 FK/reference/generation；未知状态一律拒删，不删除仍可影响历史解释的 membership/version。

## 长期精确 replay pin 类别

对以下历史产物/决定实际使用的精确版本与记录 pin 全部必要依赖，不对整个市场序列永久 pin：

1. Monthly Snapshot 实际使用的市场 observations。
2. Semiannual Rebalance Report 实际使用的市场 observations。
3. Annual Report 实际使用的市场 observations。
4. 历史 valuation / allocation / risk calculation 实际使用的 fund NAV、index、gold、FX observations。
5. Bond historical metrics 使用的 quote、contract/convention revision 及必要 calculation inputs。
6. 历史 QDII / execution-constraint 状态使用的 constraint observation。
7. 历史计算实际使用的 universe version。
8. Correction / amendment 引用的 original inputs 与 corrected inputs。
9. 历史 artifact 明确记录为 replay dependency 的其他 normalized source record。

长期默认 pin 对象是精确 normalized input records 及 provenance/version/hash；仅在特定历史解析语义确实需要原始 body 时 pin body。长期重放机制为 `compact historical artifact + exact normalized input pins + provenance`，不默认永久保存所有历史 raw responses。

## Cleanup 执行边界

每周独立 retention job，可配置；collector 不直接删除。backup / restore / collector / publication 并发遵守既定 lease / fencing / generation 保护。普通 cleanup failure 仅产生 maintenance warning；integrity failure 停止受影响 GC。retention job 不执行自动 VACUUM；独立 VACUUM 维护不属于本决议授权范围。

上述值将由所属 WU 实现为明确、可版本化的 operational configuration，并按冻结 A–T 测试与 Gate 条件验证。本决议本身不表示 retention 已实现或任何 Gate 已通过。
