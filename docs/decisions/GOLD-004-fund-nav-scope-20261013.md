# GOLD-004 — 实际黄金基金 NAV 与可选参考行情解释

Date: `2026-10-13`（Asia/Shanghai）。Authority: Product V2 / Frontend V2 / Architecture V6 / Plan V3 以及本轮用户 Phase 6。Starting main: `cdc64ac1d720b7e97e8fac09a89f42f64ad8ec26`。Interpretation: `EXISTING_FROZEN_SCOPE_ALLOWS_OPTIONAL_GOLD_REFERENCE / NO_BCR_REQUIRED`，须本批独立复核。

Product [§5](../BUSINESS_BASELINE.md#5-黄金模块)、Frontend [FE-05](../FRONTEND_BASELINE.md#fe-05-黄金) 和 GOLD-004 均限定当前实际投资基金的官方净值，以及“必要且稳定可获取”的参考行情。[MD-02](../architecture/05-market-data-architecture.md#md-02) 明确 `current gold fund NAV / T1`，并规定“黄金参考价为 T2”；[WU-015](../implementation/WORK_UNITS.md#wu-015) 仅可靠时提供参考，T2 无可靠源可明确不可用，不能改变 NAV 估值口径。因此冻结文件允许按实际必要性选择黄金参考；没有强制独立金价序列作为核心估值前置。

用户投资的是特定黄金基金（当前代码 `000307` / A）；核心资产估值使用该精确份额的官方单位 NAV，保留 NAV date/status/source/unit、当前持仓市值、黄金配置/风险行为及定投/人工确认。无需为了核心估值建设独立现货/黄金参考行情 collector。辅助参考仍可在以后确有必要且可靠时按原规则审核，缺失按 T2 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED` 表示，不阻止基于可靠基金 NAV 的估值。

本解释没有删除 GOLD-004 或其他产品能力，不改策略阈值、73 条需求、WU 编号/DAG；不创建 BCR/ACR/IPCR，不改任何冻结正文。SOURCE-01 的官方黄金基金 NAV 准入仍独立，未因本解释 PASS。没有创建持仓或推定现有持有份额/成本。
