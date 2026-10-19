# BCR-005 — SOURCE02 直销资格的 Owner 默认依据

Type: `BASELINE CHANGE REQUEST / DOCS ONLY`。Candidate: `PRODUCT_BASELINE_V6 / NOT PUBLISHED`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。起点 `2604d623a891ff062008b7572c6c2a6f05c8cca3`，main参考 `f8755c497314995171a86ea1c009ebcef819b83c`；仅本地候选，不 push/merge。生效以 [BASELINE_MANIFEST](../BASELINE_MANIFEST.md) 的 exact Work / 三类 fresh review / metadata-only publication 为准。

Authority：Owner 2026-10-19 `CLOSE WU-014 SOURCE02 WITH OWNER DEFAULT DIRECT-SALES POLICY + COMPLETE FORMAL WU-014 RUNTIME CANDIDATE`；完整指令原字节 SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。这是既有 WU014，不新增节点。

## 实际冲突与精确替代

BCR004/ProductV5、ACR015/ArchitectureV16、IPCR012/PlanV13 要求全部711格由EID正式支持并在source结论后STOP。已受审起点实际为690 EID格；21个缺格全为 DIRECT_SALES_ELIGIBILITY。Owner现明确停止补官方直销来源，允许仅该21格有标识的Owner默认，并授权source closure PASS后继续WU014候选。因此仅前瞻替代该字段必须official证明、711格全EID门槛及本轮STOP；其他八字段的official要求与BCR002业务范围/状态规则保留。旧BCR/ACR/IPCR、manifest、review/FAIL/STOP及旧artifact/hash/provenance不改，Git保留历史。

## 精确政策

`DIRECT_SALES_ELIGIBILITY=SOURCE_PREFERRED / OWNER_DEFAULT_ALLOWED`。优先采用当前官方证据；当CSRC EID未提供足以判定manager-own direct-sales渠道语义，且无明确当前官方反证时，以下21个exact code允许 `DIRECT_SALES_ELIGIBILITY=YES` / `OWNER_POLICY_DEFAULT_DIRECT_SALES_ELIGIBLE=TRUE`：

`003718,003722,012860,012861,012871,016452,016453,017028,017030,018966,018967,018968,018969,019736,019737,021000,021773,040047,040048,160213,161125`。

`policy_id=OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1`，version `V1`，`policy_effective_date=2026-10-19`。该默认只覆盖此清单的该字段，不自动扩大至新份额、其他字段或未知/失败请求。它是显式Owner政策，不是官方事实或EID来源覆盖。58个EID explicit direct-sales格继续保留官方证据，不降级为默认；其余八组仍 `OFFICIAL_SOURCE_REQUIRED`。

字段取值优先级：`explicit current official negative > explicit current official positive > OWNER_POLICY_DEFAULT=YES`。官方positive覆盖默认依据，官方negative阻止默认；同一effective current范围有明确反证时不能以默认绕过。未来出现正式反证可用新snapshot revision表达，本轮不为未来可能变化重新搜索manager网站/PDF/API或第三方源。

Owner格保留 `evidence_basis=OWNER_POLICY_DEFAULT`、policy id/version/date、`owner_policy_provenance=TRUE`、`official_source_claim=FALSE`、`source_id=NULL/NOT_APPLICABLE`、`source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT`；无official URL/document locator/raw-body声明，不复制EID或manager URL冒证。通用EID exact identity可另存，不作为该默认字段的官方依据。该字段可命名 `direct_sales_evidence_basis` 以区别既有availability的 `evidence_basis`：Owner默认不得写成OFFICIAL_CURRENT_POSITIVE/EID_CONFIRMED/MANAGER_CONFIRMED，也不改已有availability的双basis、五分类。

## 透明门槛与不变项

九业务字段继续711格；source-required为其他八组632格。新closure须程序计算并分别报告：`BUSINESS_FIELD_COVERAGE=711/711`、`OFFICIAL_EID_FIELD_CELLS=690`、`OWNER_POLICY_DEFAULT_CELLS=21`、`SOURCE_REQUIRED_COVERAGE=632/632`、`DIRECT_SALES_EID_EXPLICIT=58/79`、`DIRECT_SALES_OWNER_DEFAULT=21/79`，不得声称official/EID coverage=711/711。八组为LEGAL_IDENTITY、TARGET_INDEX、TARGET_ETF_RELATION、SHARE_CLASS、CURRENCY、MANAGER_IDENTITY、PURCHASE_STATUS、PURCHASE_LIMIT；NAV不在711内，WU013/SOURCE01及NAV Owner范围不变。

只有79/79 exact mapping、632/632 official-required、79/79 direct-sales业务值、711/711业务格、business freeze守恒、当前用途适用条件和fresh独立source closure review全通过，才可CURRENT_SOURCE_USE_ADMITTED_FOR_V1=PASS / SOURCE02_STATUS=PASS_FOR_WU014_V1_SCOPE；治理review或本记录不自授source PASS。

最终业务freeze `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8` 的23 parents/79 shares/29可购48暂排2不合0未决不重分类；INELIGIBLE照旧。direct-sales默认不覆盖purchase status/limit、其他资格失败或现有eligibility；第三方代销仍排除。PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID、MANAGER_PRODUCTION_DEPENDENCY=NO；manager历史仅historical/corroboration/manual reference。策略/风险/UI/其他WU、44节点/100边、无金融登录/无交易与安全边界不变。

## 审查、发布与本轮边界

Product V6共10正文：BUSINESS_BASELINE、REQUIREMENTS_TRACEABILITY两changed，本BCR一new，其余七inherited，79需求ID不增删。对齐 [ACR-016](../architecture/changes/ACR-016-source02-owner-default-direct-sales.md)/ArchitectureV17、[IPCR-013](../implementation/changes/IPCR-013-source02-owner-default-direct-sales.md)/PlanV14；三类fresh独立治理review均PASS/0 material后仅metadata发布，本候选不自评PASS。

治理发布 → fresh SOURCE02 closure review PASS → 本轮直接实施WU014候选（accepted artifact输入、不可变完整snapshot/member、provenance/precedence/partial保护、targeted tests、fresh独立code review、最终exact tree fresh full backend）→ STOP并返回Owner申请集成。无需再确认；不得开始WU016/WU020/下一WU，不启scheduler/cleanup，不push/merge，不修改`.gpt-codex/**`。本治理Work只docs，runtime另成受审候选。
