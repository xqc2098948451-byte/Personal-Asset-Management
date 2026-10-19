# IPCR-013 — Owner默认直销政策闭合SOURCE02并完成WU014候选

Type: `IMPLEMENTATION PLAN CHANGE / DOCS ONLY`。Candidate `IMPLEMENTATION_PLAN_V14 / NOT PUBLISHED`；prior local published V13。起点 `2604d623a891ff062008b7572c6c2a6f05c8cca3`。Owner 2026-10-19指令SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。对齐[BCR-005](../../changes/BCR-005-source02-owner-default-direct-sales.md)/ProductV6、[ACR-016](../../architecture/changes/ACR-016-source02-owner-default-direct-sales.md)/ArchitectureV17，FrontendV3继承；正式生效取决于独立review及manifest。

## 最小变更与顺序

仅前瞻覆盖IPCR012中direct-sales全official、EID711/711以及本轮source结论后STOP。既有WU014不新增/拆并节点；旧IPCR010/012等历史正文不改。direct-sales=SOURCE_PREFERRED/OWNER_DEFAULT_ALLOWED，只给BCR005精确21code / policy_id OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19默认YES；其他八字段632/632仍official required。当前明确official negative > official positive > Owner default，manager非生产不变。

1. 最小BCR005/ACR016/IPCR013候选、影响/inventory/seal/离线机械检查 → exact Work固定 → fresh Product、Architecture/security/maintainability、Implementation/DAG三独立review均PASS/0 material → metadata-only本地branch publication；不冒称main已生效、不push/merge。本record及作者机械检查不自授review/source PASS。
2. 以起点690 EID格和精确21 Owner格程序构建closure matrix。保留58个EID direct-sales原证据；其余八组632格不得Owner填充。每Owner格保存YES、OWNER_POLICY_DEFAULT、policy id/version/date、official_source_claim=false、owner_policy_provenance=true、source_id=NULL/NOT_APPLICABLE、source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT；无官方URL/document locator，不借EID身份页充字段来源。
3. 透明分别报告business711/711=690EID+21Owner、source-required8组632/632、direct-sales58official+21Owner=79/79、mapping79/79、23parents/79shares和29/48/2/0。fresh独立SOURCE02 closure review零实质才CURRENT_SOURCE_USE_ADMITTED_FOR_V1=PASS / SOURCE02_STATUS=PASS_FOR_WU014_V1_SCOPE；不称official coverage711，不重新找manager/第三方、不改旧accepted证据。
4. closure PASS后无需再询问Owner，直接按WU014实施source-independent/versioned FundUniverseSnapshot/member等正式等价模型、必要schema/migration/storage、accepted artifacts importer/normalized validator。业务代码不手填79行；domain不依赖EID HTML/selector/XHR/URL拼接。fundId+exact share稳定identity排除rnd；source与Owner provenance分别保留。支持official-positive、Owner-default-positive和未来explicit current negative优先合同；availability旧evidence_basis独立、业务29/48/2/0守恒。
5. targeted tests必须验证23parents/79share守恒、全部字段/精确identity/class/currency/target、632official/58direct官方/21Owner、A官方positive优先/B精确允许缺值走default/C官方negative压default/Ddefault无official声明、manifest hash/date向量/provenance/history immutable、原子完整发布、incoming78拒绝替换79、source失败保last-valid且unknown不变available、canonical fundId/rnd排除。未来变更追加new revision，不原地修改accepted snapshot；retention/pins/BodyStore合同继承。
6. 实现后的exact candidate → fresh独立code/security/maintainability review PASS/0 material → 最终exact tree fresh完整backend exit0并报告真实count（不得继承历史1946）→ WU014_IMPLEMENTATION_COMPLETE_CANDIDATE → STOP返回Owner作集成决定。本轮不实现WU016 purchase execution、不开始WU020或任何下一WU，不启timer/cron/scheduler/cleanup，不push/merge；旧自动前进016授权不覆盖本轮限制。

## 保持项、影响与验证

business freeze `50a77fb7d42ba7a32cf25a04785de28b6cdc26d8` 原始CSV不改；INELIGIBLE份额即使direct-sales字段default YES仍保原分类。Owner direct_sales_evidence_basis不覆盖availability的OFFICIAL_CURRENT_POSITIVE/NO_CURRENT_RESTRICTION_PUBLISHED等字段。PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID / MANAGER_PRODUCTION_DEPENDENCY=NO，manager历史仅historical/corroboration/manual reference。SOURCE01/NAV与WU013不重开，NAV不计711；策略/UI/风险/其他sources/安全/部署Gate不改。

仅改Plan README、WORK_UNITS当前authority及WU014、LOCAL_ACCEPTANCE_PLAN当前authority/SOURCE02，新增本IPCR；PlanV14共21正文（3changed/1new/17inherited）。43个其他WU正文、DEPENDENCY_GRAPH、REQUIREMENT_MAPPING精确继承，44节点/100table=Mermaid边无环、79需求唯一primary保持。全部旧记录/reviews/artifacts原字节不改，`.gpt-codex/**`只读。

本治理Work只docs；作者运行links/79ID-primary/DAG/旧69frozen继承/72candidate blobs/机器JSON schema及实际inventory不变/git diff-check等机械检查，不把其称独立review PASS，不运行无关backend full。后续runtime对齐机器图的实际code/model/path/test映射另绑定exact实现及review证据。本治理、source closure、runtime code/full均是独立门槛，不互相代签。
