# 测试与本地验收设计

Baseline: `ARCHITECTURE_BASELINE_V1`

Status: `READY_FOR_REVIEW`（候选设计，尚未冻结或实施）

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1`，产品发布 commit `15f1875d262234c2c550d40d114c54c40b546dd8`。

<a id="test-01"></a>
## TEST-01 证据状态与测试金字塔

Requirement IDs: SYS-004、SYS-006、SYS-007、SYS-008、SYS-009、SYS-010、OPS-DEPLOY-001。

本文件是未来测试设计，本轮未创建/运行系统测试，也未宣称任何部署Gate PASS。未来测试按release commit/依赖lock、数据schema/规则version、OS/runtime、来源日期和原始证据记录结果。只允许文档一致性验证支持本架构提交，不能替代系统验收。

| 层 | 核心用例与证据 | 边界 |
| --- | --- | --- |
| Unit | 事实分类、日期/单位、区间端点、容忍带、纯域函数、输入校验 | 无网络/DB，可靠数值expected不是复制实现 |
| Calculation | 已知cashflows/手算benchmark、YTM反推、duration/DV01/贡献、r=0目标、缺失/负收益率/零成本 | QuantLib不能自己当唯一oracle；跨精度/平台一致 |
| Integration | 确认→revision/audit→run→risk→snapshot；源发布→generation→失效 | 不绕过实际事务/策略绑定 |
| API | session/匿名login CSRF、permissions、typed DTO、quote side、409/幂等/高影响challenge | 客户端mock不是后端permission证据 |
| Database | immutable版本/snapshot、外键保护、同事务审计、短写冲突/磁盘失败、restart persistence | 使用真实SQLite模式，不只内存DB |
| Data Collector Contract | 已归档原始官方fixture、schema/date/unit/share class、HTTP/parse/conflict/holiday/QDII | fixture PASS不等于live source可用 |
| Frontend Component | 状态独立、date、null、NOT_EVALUATED、fields/sections、摘要/二次确认、route顺序 | 不用颜色或0代未知 |
| E2E | Playwright真browser、真实后端/DB的九页、确认/策略/历史/amendment/归档/登录 | 自动E2E不等于USER_ACCEPTANCE_PASS |
| Production-like Local Acceptance | 完整原生运行、真实公开数据、磁盘DB、jobs、backup/restore和用户实际操作 | 记录人工结论，不能凭自动脚本代签 |

Python选择pytest+pytest-django，前端Vitest/Vue Test Utils，API测试DRF客户端+真实HTTP，E2E Playwright；它们为后续实施依赖候选，不在本轮安装或生成test files。替代Django unittest、Jest/Cypress都可满足要求；所选工具统一纯函数与真实集成测试，代价为双工具链，迁移难度低到中（fixture/selector/runner改造，验收标准不改变）。

<a id="test-02"></a>
## TEST-02 冻结需求回归矩阵

Requirement IDs: PORT-001、PORT-002、PORT-003、PORT-004、EQ-009、BOND-004、BOND-006、RISK-001、RISK-002、RISK-003、GOAL-003、GOAL-004、HIST-003、HIST-004。

必须用不同类别正反例证明：
Emergency含personal_total而默认排除战略分母；pending只物理计一次，intended不增加实际target holding，执行归因不豁免实际偏离；
目标初始值来自配置、修改生成版本，L/U容忍端点和无参数不可评估；
QDII受限不改目标/DCA战略分离/无自动替代或订单；
农行用户buy/sell侧不反转，净全价和应计息不重复、quantity面额/份数单位明确；跨币种金额不能直接相加，FX rate/每单位及日期缺失不能假设1；
部分债券数据缺失不重归一伪装完整组合；
GREEN+STALE仅在适用关键规则可可靠评估时成立；总体按 [RC-02](06-risk-calculation-engine.md#rc-02) 有序决策，可靠RED不被关键未知遮蔽、已知严重度不平均；
INFO及goal路径不能成投资风险；
目标缺假设/r=0/日期边界，BEHIND不产生增加风险建议；
新策略不能重算覆盖snapshot，amendment不覆写原件，resolved历史区分策略变更；
UI全部固定字段、九导航且无数据记录/导入/金融账户/交易/通知入口。

RISK-001 / RISK-002 / RISK-003 的总体状态回归至少覆盖以下矩阵，并在域聚合、API、前端组件和 E2E 层验证同一结果；以下是后续测试设计，本轮没有创建或运行业务测试：

| 输入 | 预期 overall Investment Risk | 必须同时检查 |
| --- | --- | --- |
| RED + critical unknown | RED | Data Status 独立；coverage 不完整；unknown_rules 与可靠 RED known_findings 均保留 |
| YELLOW + critical unknown（无可靠 RED） | NOT_EVALUATED | YELLOW known_findings 仍可见；未知不是严重度 |
| YELLOW + no critical unknown（无可靠 RED） | YELLOW | 所有适用关键规则可可靠评估；不平均为 GREEN |
| all GREEN/evaluable | GREEN | 适用关键规则全部可靠，unknown_rules 无关键未知 |
| unknown data must never fabricate GREEN | NOT_EVALUATED（适用关键未知且无可靠 RED） | 不把 null/MISSING/CONFLICT 当0或成功，不用空结果推断 GREEN |
| RED + YELLOW + no critical unknown | RED | 当前有效可靠 RED 为最严重已知风险；resolved/历史 RED 不参与当前聚合 |
| GREEN + STALE（输入仍可靠） | GREEN | Data Status=STALE，日期真实；若关键输入不再可靠且无 RED，则 NOT_EVALUATED |

每个用例还核对 evaluation_coverage、unknown_rules、known_findings 的计数/ID/原因/证据；不可评估的单项规则不因总体 RED 被伪造为可评估，optional missing 或明确 not applicable 不冒充 critical unknown。

跨系统“禁用能力”通过无路由/无依赖/权限、contract review及negative tests验证，不为被禁止能力写实现。

<a id="test-03"></a>
## TEST-03 九级部署门槛与证据

Requirement IDs: OPS-DEPLOY-001、OPS-007、OPS-001、OPS-002。

Gate顺序不可跳过，任何失败停在该Gate，改变release/关键配置后使受影响证据失效重新验证：

| Gate | 最小实际证据 |
| --- | --- |
| 1 AUTOMATED_TESTS_PASS | 全金字塔适用自动测试报告，明确release/dependency/schema/rule versions |
| 2 LOCAL_PRODUCTION_LIKE_ENVIRONMENT_PASS | 原生完整Frontend/Backend/DB/scheduler/collectors启动，进程重启、Codex关闭独立运行，production settings |
| 3 REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS | T1实际公开来源、多个披露周期、全市场基金池、NAV/QDII/ABC/合同，官网人工核对/来源使用许可与真实失败数据 |
| 4 LOCAL_DATABASE_PERSISTENCE_PASS | 保存后重启，账户/策略/审计/历史保持，外键与immutable约束有效 |
| 5 BACKUP_RESTORE_PASS | 新目录真实restore，完整性/hash/业务重现，原始证据与配置，损坏/缺密钥失败测试 |
| 6 FULL_UI_WORKFLOW_ACCEPTANCE_PASS | 冻结九页及共享确认、策略摘要、归档、高影响、历史更正、健康全流程记录 |
| 7 FAILURE_AND_DEGRADED_DATA_BEHAVIOR_PASS | 离线/429/parse/partial/conflict/stale/DB/job故障，日期不伪造；单项关键缺失不可评估，总体遵循 RC-02，可靠 RED 优先且未知/coverage 继续披露 |
| 8 USER_ACCEPTANCE_PASS | 用户本人实际使用本地系统后明确确认，记录release和用户结论 |
| 9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION | 用户针对该release、主机/入口/费用/部署范围独立明确授权 |

Automated tests alone must never authorize server deployment.

FULL_UI_WORKFLOW_ACCEPTANCE_PASS 可以由技术验收与自动E2E辅助，但不能替代第8项用户实际使用。Codex/GPT/自动测试不能签USER_ACCEPTANCE_PASS，也不能把架构review当作部署授权。

<a id="test-04"></a>
## TEST-04 故障、源稳定性与恢复验收

Requirement IDs: OPS-001、OPS-002、RISK-003、HIST-003、OPS-DEPLOY-001。

contract fixtures覆盖旧NAV重复抓取、源改版、份额币种误匹配、日期未来/缺失、报价单侧、净/全价未知、calendar不可用与官方源冲突。真实public validation独立于fixtures，并保存source dates/body hash/adapter version；农行匿名字段不全或基金池覆盖不全必须报告未通过。

job restart、lease丢失、双scheduler、重复slot/请求、写锁、disk full、进程中断、snapshot错过cutoff与backup部分包验证“不伪造新日期、不覆盖历史、不重复提交”。local真实DB中保存并重启，不用tests内in-memory DB冒充persistence Gate。

restore使用真实用户形状的脱敏/私有数据包、隔离运行，核对strategy hashes、snapshot originals/amendment链、风险重现、missing证据与schema版本。按保管设计真实演练，不只检查备份文件存在。

<a id="test-05"></a>
## TEST-05 性能与发布范围

Requirement IDs: OPS-007、OPS-DEPLOY-001。

性能目标先在本地实际用户规模测量：页面时延、基金池增量/全量、SQLite lock wait、原始证据/备份增长、scheduler资源和restore耗时；不在设计阶段宣称容量达标。安全/功能/可靠性先于展示数量。

架构candidate只做文档链接、Requirement IDs、覆盖、来源/公式/单位、Git scope和冻结blob检查。真实test scripts、collector fixtures、运行配置、service definitions和实施计划均等待独立review及后续明确授权。
