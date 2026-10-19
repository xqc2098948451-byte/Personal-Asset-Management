# IPCR-012 — SOURCE02 EID-only 来源核验顺序

Type: `IMPLEMENTATION PLAN CHANGE / DOCS ONLY`。Candidate `IMPLEMENTATION_PLAN_V13 / NOT PUBLISHED`；prior published V12。Starting Work `5f208c4e0b0378fa6bf72f52b783c8dab241803b`；Owner 2026-10-18 `SOURCE02 CSRC EID UNIFIED FORMAL SOURCE CONSOLIDATION` 指令 SHA256 `4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a`。对齐 [BCR-004](../../changes/BCR-004-source02-eid-unified-formal-source.md) / ProductV5、[ACR-015](../../architecture/changes/ACR-015-source02-eid-unified-formal-source.md) / ArchitectureV16，FrontendV3继承。

## 精确范围与顺序

本任务属于既有 WU014，不创建新正式 WU。前瞻替代 IPCR011 task5 与当前 SOURCE02 计划中必需 ManagerDirectStatusAdapter / manager 网站生产状态路径的部分；旧 change records 不改。新政策 `PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`；EID 内由管理人依法披露且 exact scope、语义、时点可验证的文档/公告/状态/限制可作正式源，披露主体与平台分开。不能据政策宣称能力存在。

1. 完成本最小 BCR/ACR/IPCR 候选、影响分析、79需求/唯一primary、44 WU/100边/无环、链接及66旧冻结正文继承核验；fresh Product、Architecture/security/maintainability、Implementation/DAG 三类独立审查全 PASS / 0 material findings 后固定 exact reviewed Work / receipt hashes，仅 metadata-only 发布三个 manifests。本 publication 不授予 SOURCE02 PASS。
2. 对已冻结79份额建立 share_code→EID fundId→detail/disclosures/NAV locator，fundId+exact share稳定 identity，canonical URL删除rnd。只有EXACT可证明该份额字段；AMBIGUOUS/PARENT_ONLY/NOT_FOUND必须显式。NAV locator只用于映射，不把NAV计入WU014 gate。
3. 仅从EID可复用raw和内部公开路径逐格核验9组711格，合法文档/公告保留日期/有效版本；direct sales须manager-own binding；status须最新有效时间链；limit须amount/currency/scope/effective date。无证据不得填值；合法非feeder等已证明N/A不造关系。同一raw复用，不重复下载；串行start-to-start≥5.1秒，无第三方/金融登录/安全绕过。
4. 输出canonical identity map、EID-only field registry/coverage/disclosures/gaps/request manifest及sha256，逐缺格给出share_code/field_group/fundId/searched_eid_paths/latest_result/missing_reason。manager历史材料只记historical/corroboration/manual reference，原artifact/hash/provenance保留，不参与EID覆盖，不启manager fallback。
5. 完全覆盖711/711、79/79 exact-share完整、当前用途适用条件及fresh独立source accuracy review全PASS，才声明CURRENT_SOURCE_USE_ADMITTED_FOR_V1=PASS及SOURCE02_STATUS=PASS_FOR_WU014_V1_SCOPE；不足则SOURCE02_EID_UNIFIED_SOURCE_INCOMPLETE/NOT_PASS，返回精确EID缺口。区分BUSINESS_FACT_KNOWN与PRODUCTION_EID_SOURCE_AVAILABLE。
6. 无论完整与否，本轮在source结论后STOP。Owner明确禁止本轮实现FundUniverseSnapshot、migration、runtime adapter，且不开始WU016/WU020、不开scheduler/cleanup。旧IPCR011自动继续runtime的授权不覆盖本次收窄指令；后续正式WU014 runtime由Owner下一轮决定。不push/merge。

## 未变约束与验证

最终业务freeze `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8`：23 parents /79 exact shares /29 CURRENTLY_AVAILABLE /48 TEMPORARY_CURRENT_EXCLUSION /2 INELIGIBLE /0 UNRESOLVED，不重新研究或重分类。业务范围、BCR002五分类/双basis及成功当前官方检查前提、StrategyVersion/策略/风险/UI/其他WU、SOURCE01 NAV及其他来源准入、Linux通用运输安全/HTTP production授权边界/BodyStore/pins/history全部继承。EID-source缺口不改历史业务分类。

仅修改Plan README、WORK_UNITS中的当前authority/WU014来源合同、LOCAL_ACCEPTANCE_PLAN中的当前authority/SOURCE02，新增本IPCR。PlanV13共20正文（3 changed/1 new/16 inherited）。43个其他WU段落、DEPENDENCY_GRAPH、REQUIREMENT_MAPPING字节不变；44节点/100直接边与table/Mermaid集合、79唯一primary保持，WU020前置和Gate1..9顺序不变。

候选验证为docs-only精确diff、link/anchor、机器JSON/YAML结构、冻结blob继承、DAG及未改runtime/历史evidence；不运行无关backend full，不把旧1946历史结果称fresh。本record未发布、不预先标source PASS；三类review与metadata-only publication须绑定同一最终候选，修订后重审受影响scope。
