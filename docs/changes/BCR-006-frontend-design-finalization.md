# BCR-006 — Frontend Design Finalization

Status: `CANDIDATE / NOT PUBLISHED`

Date: 2026-10-19

Scope: frontend presentation / interaction baseline only

Target baseline: `FRONTEND_BASELINE_V4`

Product baseline dependency: `PRODUCT_BASELINE_V6`

## 1. User decision

用户明确确认前端设计已经完成，并确认 MagicPath「方案 C · 编辑式极简」作为当前正式设计方向。该决定授权固化前端展示与交互规则，并解除此前 WU-031..038 的 formal frontend design HOLD 条件。

该决定不授权任何 WU-031..038 runtime implementation，也不改变后端/API DAG 前置。

## 2. Reason for change

FRONTEND_BASELINE_V3 已冻结页面范围和业务语义，但在正式视觉定稿后仍存在以下需要固化的展示细节：

- 当前产品范围不需要页面搜索框；
- 客户可见文案应简体中文优先，避免无必要中英并列；
- 总览、现金、股票、风险、策略、历史、设置的信息结构已通过最终设计确认；
- 已集成并远端发布的 WU-014 provenance 语义需要前端准确展示：OWNER_POLICY_DEFAULT 不能伪装成官方确认；
- 旧状态仍记录 WU-031..038 formal design HOLD，需要区分“设计前置已满足”和“技术前置仍未满足”。

## 3. Exact changes

1. 正式视觉采用 desktop-first 的“编辑式极简”浅色金融工作台：固定浅色左侧导航、近白暖灰/中性主画布、白色卡片、蓝色主强调、细边框、小圆角、极轻阴影；该决定前瞻替代旧 FRONTEND_BASELINE_V3 的深色/深蓝侧栏描述。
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


## 3A. Visual style specification

正式风格名：**方案 C · 编辑式极简**

- **基调**：浅色、低饱和、低装饰、专业、理性；优先数字和状态可读性。
- **框架**：固定浅色侧栏 + 低权重顶部栏 + 近白暖灰主画布 + 白色卡片。当前项以浅蓝底/蓝色边线或图标强调。
- **排版**：现代无衬线中文字体；标题克制，核心金融数值最突出，单位/日期/说明降一级；数字列保持一致对齐。
- **卡片**：细边框、小圆角、极轻或无阴影；允许细窄强调线，不使用厚重阴影、玻璃拟态或大圆角糖果卡。
- **表格**：轻灰表头、细分隔线、稳定行高；文本/数字按列一致对齐，信息密度适中，不做盘口式压缩。
- **颜色**：蓝色为主强调；绿/黄/红用于既定状态；颜色必须与中文文字共同表达，不增加仅靠颜色才能理解的语义。
- **图标**：小尺寸线性/简化图标，统一笔画与视觉重量；不使用大面积装饰插画。
- **图表**：二维、扁平、清晰；可使用极低透明度面积填充，但不使用 3D、发光、风险评分仪表盘或过度动画。
- **动效**：仅保留短促的 hover/focus/selected 反馈；无弹跳、脉冲、连续闪烁或娱乐化转场。
- **禁用方向**：Bloomberg/券商黑底终端、高饱和消费金融、玻璃拟态、霓虹赛博、大面积渐变、强 3D、无业务意义的彩色分数。
- **实现边界**：MagicPath 的具体像素/示例数据不是业务常量；实现期从已确认设计提取 token，并通过前端 WU 的视觉/可访问性 review 固定代码级 token。

## 4. Explicit non-changes

- 不修改 BUSINESS_BASELINE 的资产配置、风险阈值、交易禁令或账户数据边界。
- 不增加搜索、交易、自动调仓、自动申购、账户连接、导入或主动通知功能。
- 不修改 44-WU / 100-edge DAG。
- 不修改 WU-031..038 的技术 predecessor。
- 不启动 WU-031..038。
- 不修改 backend/frontend runtime code。
- SOURCE02 继承下述已完成的 Owner-policy V1 scope closure；本候选不扩大该 scope，不改变 SOURCE-05、scheduler、cleanup、release、deployment、Gate8/Gate9 状态。
- 不把 OWNER_POLICY_DEFAULT 变成官方来源事实；该展示消费已正式集成并远端发布的 WU-014 V1 provenance，WU-016 申购约束仍未实现。
- 现有 `docs/architecture/07-frontend-architecture.md` 中“深色 / 深蓝 sidebar”属于旧架构视觉措辞；本 BCR 不直接修改冻结 Architecture。若本候选获批发布，必须在任何 WU-031..038 runtime 实施前通过单独 ACR 将 FE-01 视觉描述与 FRONTEND_BASELINE_V4 对齐。

## 4A. Current upstream status

2026-10-19 普通 merge 已发布的 metadata seal main `8decd251a431db2eb5e15d7a940a9a7624473c55`；WU-014 sanitized runtime publication anchor 仍为 `10039d10b0dc11f1b176f1d8b457ae9fe50d7acd`。以下是当前上游事实，不是 FRONTEND_BASELINE_V4 publication 或 independent review PASS 声明：

- `WU-014 = INTEGRATED / COMPLETED / REMOTE_PUBLISHED`；authoritative sanitized candidate 为 `72348814eeb66af88732eeab44007ea7476ef36d`，integrated main 为 `10039d10b0dc11f1b176f1d8b457ae9fe50d7acd`。
- `SOURCE02 = APPROVED_OWNER_POLICY_V1_SCOPE_CLOSED`；CSRC EID 继续为统一正式基金数据主源，8 个 source-required 字段保持 `632/632` 官方覆盖，最终业务字段 `711/711`。
- `DIRECT_SALES_ELIGIBILITY = 58 official + 21 OWNER_POLICY_DEFAULT`。21 条默认在客户界面显示“V1规则默认”，不是监管机构、EID 或基金管理人官网当前官方确认；provenance 保留 Owner policy 属性，explicit official negative 始终优先。
- 业务冻结状态保持 `23 parents / 79 shares / 29 可购 / 48 暂排 / 2 不合格 / 0 未决`；直销资格、申购约束、最终执行状态继续分离。
- `WU-016 = NOT_IMPLEMENTED`；不启动 SOURCE04 research、purchase constraint implementation、scheduler、cleanup 或任何后续 WU。
- `ARCHITECTURE_FE01_ALIGNMENT_REQUIRED=YES`；冻结 Architecture 保持原字节，单独 ACR 必须在 WU-031..038 runtime implementation 之前完成。
- `FRONTEND_BASELINE_V4 = CANDIDATE / NOT PUBLISHED`；Draft PR #1 仍需 fresh independent review / 0 material findings，未通过本次 main 对齐获得 publication。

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
