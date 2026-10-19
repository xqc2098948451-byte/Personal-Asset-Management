# BCR-004 — Frontend Design Finalization

Status: `CANDIDATE / NOT PUBLISHED`

Date: 2026-10-19

Scope: frontend presentation / interaction baseline only

Target baseline: `FRONTEND_BASELINE_V4`

Product baseline dependency: `PRODUCT_BASELINE_V4`

## 1. User decision

用户明确确认前端设计已经完成，并确认 MagicPath「方案 C · 编辑式极简」作为当前正式设计方向。该决定授权固化前端展示与交互规则，并解除此前 WU-031..038 的 formal frontend design HOLD 条件。

该决定不授权任何 WU-031..038 runtime implementation，也不改变后端/API DAG 前置。

## 2. Reason for change

FRONTEND_BASELINE_V3 已冻结页面范围和业务语义，但在正式视觉定稿后仍存在以下需要固化的展示细节：

- 当前产品范围不需要页面搜索框；
- 客户可见文案应简体中文优先，避免无必要中英并列；
- 总览、现金、股票、风险、策略、历史、设置的信息结构已通过最终设计确认；
- WU-014 新 provenance 语义需要前端预留不误导的展示方式：OWNER_POLICY_DEFAULT 不能伪装成官方确认；
- 旧状态仍记录 WU-031..038 formal design HOLD，需要区分“设计前置已满足”和“技术前置仍未满足”。

## 3. Exact changes

1. 保留 desktop-first、固定左侧导航、浅色内容区、白色卡片、蓝色强调色的既有视觉方向。
2. 主导航顺序不变，客户显示标签采用“总览 / 股票 / 债券 / 黄金 / 现金 / 策略 / 风险 / 历史 / 设置”。
3. 删除当前范围全部搜索框、搜索输入和搜索图标按钮。
4. 客户可见文案简体中文优先，仅保留必要专业缩写。
5. 投资风险、数据状态、目标路径、执行状态独立显示。
6. 总览明确总现金与投资现金不同；应急现金计入总资产但默认不进入战略投资资产比例。
7. 股票页将直销资格、当前申购约束、最终执行状态分层；OWNER_POLICY_DEFAULT 显示为“V1规则默认”并明确非官方当前确认；official negative 优先。
8. 债券页保持客户买入/客户卖出方向严格分离。
9. 现金页使用“应急现金 / 投资现金 / 待分配现金”三类业务分类；账户存放形式下沉。
10. 策略页用目标区间和当前值位置表达，不将目标改成单点；技术详情下沉。
11. 风险页移除 0–100 单一评分/半圆评分仪表盘，首层展示状态与事项数量；分析指标下沉。
12. 历史页使用“总资产变化”，保留 amendment 链，不称精确投资收益。
13. 设置页使用“系统健康 / 数据源状态 / 人工确认状态 / 维护与备份”四区域。

## 4. Explicit non-changes

- 不修改 BUSINESS_BASELINE 的资产配置、风险阈值、交易禁令或账户数据边界。
- 不增加搜索、交易、自动调仓、自动申购、账户连接、导入或主动通知功能。
- 不修改 44-WU / 100-edge DAG。
- 不修改 WU-031..038 的技术 predecessor。
- 不启动 WU-031..038。
- 不修改 backend/frontend runtime code。
- 不改变 SOURCE-02 / SOURCE-05、scheduler、cleanup、release、deployment、Gate8/Gate9 状态。
- 不把 OWNER_POLICY_DEFAULT 变成官方来源事实；该展示只有在相应上游治理/实现正式集成后才消费。

## 5. WU-031..038 status interpretation

本 BCR 经独立 review、freeze/publication 后：

- `FORMAL_FRONTEND_DESIGN_HOLD = SATISFIED`
- `WU-031..038 = DESIGN_APPROVED / WAITING_FOR_TECHNICAL_PREDECESSORS / NOT_AUTHORIZED`

这不是 IMPLEMENTED、ELIGIBLE 或 AUTHORIZED 的同义词。各 WU 仍必须满足冻结 DAG：

- WU-031：WU-028 + WU-024 + WU-025 + WU-022
- WU-032：WU-028 + WU-024 + WU-030
- WU-033：WU-028 + WU-024 + WU-030
- WU-034：WU-028 + WU-024 + WU-030
- WU-035：WU-028 + WU-024 + WU-030
- WU-036：WU-028 + WU-025
- WU-037：WU-028 + WU-026
- WU-038：WU-028 + WU-027

## 6. Governance / publication

本文件与 FRONTEND_BASELINE_V4 / REQUIREMENTS_TRACEABILITY 对齐正文先形成独立 Work commit。按照 GOV-03 / GOV-04：

1. exact Work 必须 fresh independent review；
2. review PASS / zero material findings 后才可 freeze/publish；
3. publication commit 才更新 BASELINE_MANIFEST / DEVELOPMENT_STATUS；
4. publication 不启动任何 runtime WU。

当前候选本身不代表 publication 完成。
