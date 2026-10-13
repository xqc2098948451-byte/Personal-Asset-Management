# IPCR-002 — EQ-003 官方直销场外基金池实施计划对齐

Type: `IMPLEMENTATION PLAN CHANGE REQUEST / DOCS ONLY`。Authority: 已发布 [BCR-001](../../changes/BCR-001-direct-sales-fund-universe.md)、`PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` 及 [ACR-005](../../architecture/changes/ACR-005-direct-sales-fund-universe.md)、`ARCHITECTURE_BASELINE_V6`。独立复审与生效状态以 [IMPLEMENTATION_MANIFEST](../IMPLEMENTATION_MANIFEST.md) 为准。

## 旧规则与新责任

Plan V2 的 EQ-003 映射、WU-014、SOURCE-02、SOURCE-04、WU-032 和 Gate3 写“全市场场外池”，旧义包含第三方代销。新责任仅针对 S&P 500 与 Nasdaq 100 各自的中国大陆个人投资者可通过基金管理人官方直销渠道当前申购的场外精确份额池。CSRC 产品目录是候选骨架；份额/币种、目标 benchmark 或 ETF 联接、场外资格由现行官方资料核对，直销渠道及当前申购状态必须有管理人自身明确证据。管理人运营且明确称直销的网页、app 或其他电子系统可计入；银行、券商、支付宝、天天基金等代销、跳转代销链接及历史可购记录不计入。核验无需金融账户登录。

SOURCE-02 逐份额分类为 `VERIFIED_CURRENT_ELIGIBLE`、`TEMPORARY_CURRENT_EXCLUSION`、`NO_MANAGER_DIRECT_SALES_EVIDENCE`、`EXCLUDED_ETF_EXCHANGE_ONLY`、`EXCLUDED_BENCHMARK_MISMATCH`、`HISTORICAL_ONLY`、`SHARE_CLASS_UNRESOLVED`。`VERIFIED_CURRENT_ELIGIBLE` 必须正面证明中国大陆个人可经管理人直销当前申购；`TEMPORARY_CURRENT_EXCLUSION` 必须先证明该个人直销份额的其他资格，再证明当前完全暂停新增申购。已知仅机构/境外个人可购或个人直销资格未知的份额，按 `NO_MANAGER_DIRECT_SALES_EVIDENCE` 记录具体不符合/缺证维度，不得称 verified 或 temporary。可新增申购但限额低的份额仍可入池，限额作为 QDII 执行约束；完全暂停新增申购才暂时排除。保留旧 evidence 与逐字段 provenance，不把旧宽口径的 eligible 自动迁移为新口径；当前持仓和定投独立跟踪。完整性检查目录后新基金/份额、改名、名称不含指数的联接产品，但无需证明第三方代销覆盖。

## 精确影响与不变量

仅修改现有 WU-014 目标/范围/验证及依赖图展示名、WU-016 SOURCE-04 的池覆盖、WU-032 股票池目标、EQ-003 主映射文字、SOURCE-02/04 与 Gate3 的验收文字，以及计划 README 当前版本说明；新增本 IPCR。WU-014 仍是 EQ-003 唯一 primary；44 个 WU、73 个唯一需求主映射、100 条 direct DAG edges、Gate1→9 顺序不变。SOURCE-01 NAV 准入（单位/语义、法律文件版本、披露周期、许可、真实正常发布周期）独立不变。既有 current/history/reference/validation pin、retention/GC、PublicHTTP/SSRF/TLS、安全、账户与交易边界不变。

本 IPCR 不实现生产适配器、不发布任何 SOURCE/Gate PASS，不启用 production cleanup。SOURCE-02 旧 40 candidate / 61 share/ETF 行只在本 IPCR 独立审查并发布集成后依据保留证据重分类；无证据不得猜测直销资格。Plan V2 原冻结正文及历史意义保留于 Git；Plan V3 以独立 Work/Publication 提交固定。
