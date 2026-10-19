# BCR-004 — SOURCE02 CSRC EID 统一正式来源

Type: `BASELINE CHANGE REQUEST / DOCS ONLY`。Candidate: `PRODUCT_BASELINE_V5 / NOT PUBLISHED`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。Starting Work: `5f208c4e0b0378fa6bf72f52b783c8dab241803b`；用户指定 main `f8755c497314995171a86ea1c009ebcef819b83c`。生效及 exact Work / review 绑定由 [BASELINE_MANIFEST](../BASELINE_MANIFEST.md) 决定。

Authority：Owner 2026-10-18 `SOURCE02 CSRC EID UNIFIED FORMAL SOURCE CONSOLIDATION`，原指令字节 SHA256 `4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a`。这是既有 WU-014 的来源角色对齐，不新建 WU。该指令明确允许最小 BCR / ACR / IPCR、三类 fresh 独立审查全部 PASS / 0 material findings 后仅发布治理变更；本记录不代表已完成审查、发布或 source admission。

## 实际冲突与替代范围

已发布 Product V4 的 Business §3.2 / BCR-003 将 EID 限于法律/身份候选，当前精确份额直销资格/状态/限制仍交给管理人官网；Architecture MD-02 / MD-09 同样排除 EID 替代当前直销证明，ACR-014 / IPCR-011 规划强制 ManagerDirectStatusAdapter。Owner 新决策与这些来源承载平台要求存在实质冲突。只前瞻替代 SOURCE02 的该角色要求；BCR-001/002/003、旧 ACR/IPCR、旧 manifests、旧 evidence/hash/provenance 均原样保留，以 Git immutable 引用追溯。

## 新来源合同

`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`；`MANAGER_PRODUCTION_DEPENDENCY=NO`。CSRC EID 电子披露系统中由基金管理人依法披露的 exact-share 法律文件、公告、状态/限制信息，在字段语义、时点及 exact scope 可以验证时，可作为正式基金数据来源。`source platform=CSRC EID` 与 `disclosure_issuer=fund manager` 分开；管理人是披露主体，不意味着必须从其网站采集。Manager website 不再是该字段的强制生产依赖，不要求每家管理人独立生产 adapter。

本方向不是 EID 能力或许可事实声明。每个字段须证明 exact share / class / currency、管理人自身直销语义及适用时点。法律文件只说“销售机构可办理”不足以证明 manager-own-direct；状态须核对有效日期及最新公告时间链，限额须保留金额/币种/scope/effective date。只有当前有界用途和实际来源验证通过的 EID 字段可计入 `FORMAL_V1`。访问失败、找不到字段、版本/时点或语义不明均为明确缺口，不能当成无当前限制；不借 parent、旧 manager 值、推测或静默继承补齐。

Manager website 历史材料保留为 `HISTORICAL_EVIDENCE_ONLY`、`CORROBORATION_ONLY` 或 `MANUAL_REVIEW_REFERENCE`（输出表可用 `MANUAL_REFERENCE` 这一等价标签），不参与 `EID_ONLY_FIELD_COVERAGE`，也不自动恢复为生产 fallback。若 EID 不足，报告 `EID_FIELD_NOT_AVAILABLE` / 具体 missing reason；已知业务事实与未来 EID 自动来源可用性分开。

## 未变业务与门槛

EQ-003 的管理人自身直销业务范围、固定官方快照发现方法、两指数、五分类/双 evidence_basis、成功当前官方检查条件、UI/API 业务语义、策略/风险/无交易/无金融登录不变。最终业务 freeze `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8` 的 23 parents / 79 exact shares / 29 可购 / 48 暂排 / 2 不合格 / 0 未决不重分类。业务证据保持已知，不等于 EID 正式覆盖完整。

本 WU014 gate 单独验证 79×9=711 格：LEGAL_IDENTITY、TARGET_INDEX、TARGET_ETF_RELATION、SHARE_CLASS、CURRENCY、MANAGER_IDENTITY、DIRECT_SALES_ELIGIBILITY、PURCHASE_STATUS、PURCHASE_LIMIT；合法 non-feeder 的已证明 NOT_APPLICABLE 可按语义计入，缺值不得充作 N/A。NAV 不在这 711 格中，仍属 WU013/source scope；现有已准入 dated NAV 合同不被本治理变更重路由或自动降级。

只有 EID 711/711、79/79 exact shares 完整、当前用途适用条件及 fresh source accuracy review 全 PASS，才允许声明 `CURRENT_SOURCE_USE_ADMITTED_FOR_V1=PASS` / `SOURCE02_STATUS=PASS_FOR_WU014_V1_SCOPE`；本 BCR 不授予该 PASS。未齐为 `SOURCE02_EID_UNIFIED_SOURCE_INCOMPLETE` / `NOT_PASS`，列出 EID 缺格并停止，不以旧业务 freeze 掩盖缺口。

## 影响、审查、发布与停止

Product V5 共9正文：BUSINESS_BASELINE、REQUIREMENTS_TRACEABILITY 两份 changed；本 BCR 一份 new；其余六份 exact inherited，79 需求 ID 不增删。Architecture V16/[ACR-015](../architecture/changes/ACR-015-source02-eid-unified-formal-source.md) 与 Plan V13/[IPCR-012](../implementation/changes/IPCR-012-source02-eid-unified-formal-source.md) 分别对齐，44 WU / 100 DAG 边不变。

候选 exact diff / links / 79 IDs及primary / DAG / frozen inheritance / runtime与旧证据不变验证 → fresh Product、Architecture/security/maintainability、Implementation/DAG 三类独立审查均 PASS / 0 material findings → 固定 exact reviewed Work / receipt hashes → metadata-only 三份 manifest 发布。不得将候选或待审记录描述为已发布。只在全部治理发布后进行 EID-only 来源核验；本轮即使覆盖齐全仍不实现 WU014 runtime、不开始 WU016/WU020，不改 scheduler/cleanup、其他来源、其他 WU、Gate 或 `.gpt-codex/**`。不 push / merge。
