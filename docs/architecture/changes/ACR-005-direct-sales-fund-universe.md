# ACR-005 — EQ-003 官方直销场外基金池架构对齐

Authority: 已发布 `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2` 与 [BCR-001](../../changes/BCR-001-direct-sales-fund-universe.md)。Review/生效状态以 [ARCHITECTURE_MANIFEST](../ARCHITECTURE_MANIFEST.md) 为准。本变更仅为 docs-only 架构对齐，不授权来源、适配器或 Gate PASS。

## 旧规则与新规则

旧 Architecture V5 将 S&P 500 / Nasdaq 100 基金池表述为“中国大陆可投资场外全市场池”，并以全市场目录作 coverage 目标。新产品规则只包含中国大陆个人投资者可通过基金管理人官方直销渠道当前申购的场外精确份额。CSRC 目录继续作候选骨架；管理人现行法律文件和产品资料核对份额、币种、benchmark、ETF 联接关系；管理人自身明确标识的网页、移动应用或其他电子直销系统及当前申购状态，才可证明直销资格。银行、券商、支付宝、天天基金等第三方渠道、跳转代销链接和历史销售记录均不能证明纳入。

官方直销当前仍允许新增申购但存在限额时，份额可以入池，限额作为执行约束保存；完全暂停新增申购时暂时排除当前可申购池，保留暂停/恢复证据。当前持仓和定投计划独立，不能因池资格变化删除；QDII 约束不改可配置战略目标，不引入交易、账户登录或凭据。

Universe manifest/成员记录逐份额直销渠道、当前申购状态、来源日期、证据引用与 eligible/excluded 理由。完整性只针对该直销范围证明，仍需评估目录日期后新增基金/份额、改名及名称未显式含指数的联接基金遗漏风险。局部列表、只持仓、HTTP 成功或第三方代销覆盖均不能宣称 SOURCE-02 完整。SOURCE-01 NAV 的单位、文件版本、披露周期、许可与真实发布周期准入独立不变。

## 冻结边界

V6 仅对齐 AS-04、DM-02、DB-02、API-01/02、MD-02/05、FE-03、JOB-02、TEST Gate3 与 ADR-009 的基金池文字，其他来源/安全/保留合同继承 V5。历史 [ACR-001](ACR-001-market-data-rolling-retention.md) WU-014 行的“全市场 coverage”保留为原版本记录；在 V6 当前合同下只指本 BCR 批准的官方直销份额池完整性，不扩展回第三方代销。后续 Implementation Plan 单独 IPCR 对齐 WU-014/SOURCE-02 等既有责任；WU 编号、DAG、产品能力不变。两阶段 Work/Publication 提交并独立审查；本 ACR 不构成 SOURCE-02 或任何 release/deployment Gate PASS，生产清理仍 disabled。
