# SOURCE02 Owner 默认直销策略闭合候选

状态：PASS。Fresh independent closure review PASS / 0 material findings；CURRENT_SOURCE_USE_ADMITTED_FOR_V1=PASS，SOURCE02_STATUS=PASS_FOR_WU014_V1_SCOPE。官方覆盖仍690/711，业务覆盖711/711，二者没有混同。

基于 `2604d623a891ff062008b7572c6c2a6f05c8cca3` 已独立审查的 690 格 EID 字段及 21 个 exact-share 缺口生成；本次未联网，未改旧 artifact、治理正文或 runtime。

业务字段覆盖 711/711：690 格保留 CSRC EID 正式输出和 provenance，21 格为 Owner 策略默认。**官方 EID 覆盖仍为 690/711，绝不表述为 711/711 官方覆盖。** 八个 source-required 字段组为 632/632；DIRECT 为 58 格 EID + 21 格 Owner default。

Owner default 仅作用于 DIRECT_SALES_ELIGIBILITY。`evidence_basis` 是 cell 级来源，`direct_sales_evidence_basis` 是 DIRECT 专用来源；`business_state` 和 `availability_evidence_basis` 来自冻结 79 行，分别保留最终业务分类和其原 `evidence_basis`，不以 Owner default 充当 29 个当前可购结论的证据。23 parents、79 shares、29/48/2/0 保持；040047/040048 仍为 INELIGIBLE。

策略 `OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1`，生效日 2026-10-19。仅以下 21 个代码的 DIRECT 值为 YES，basis=OWNER_POLICY_DEFAULT，official_source_claim=false，owner_policy_provenance=true：

003718, 003722, 012860, 012861, 012871, 016452, 016453, 017028, 017030, 018966, 018967, 018968, 018969, 019736, 019737, 021000, 021773, 040047, 040048, 160213, 161125

默认格 source_id 在 CSV 为 NOT_APPLICABLE、JSON 为 null；source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT；URL、document locator、source body hash、retrieved_at 均为空，官方 proof 数组为 []。Owner authority 只引用真实 `SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-owner-instruction.txt` 及 SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`，不复制 EID/manager URL。默认格 eid_fund_id 仅为 identity join，不是该字段的官方来源。

优先级：明确当前官方 negative > 明确当前官方 positive > Owner default positive。该规则限定 exact share 的整体 manager-own direct-sales 语义；003722/012871/040047/040048 既有子渠道/范围含混排除不提升为全渠道 negative。默认不覆盖任何明确当前官方反证，也不重分类现有业务状态。

统一输入为 `SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv`，711 行；`SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CELLS-20261019.csv` 是同 schema 的 21 行子集。`normalized_output` 为权威 JSON 值，690 EID 原字符串逐格不变；58 个 EID DIRECT 值保留 ELIGIBLE 等原枚举，21 个 Owner 值为 YES。所有旧 registry 独有 source 字段也逐列保留。完整列名和语义见 `SOURCE02-FINAL-SOURCE-POLICY-COVERAGE-20261019.json` 的 csv_contract。

source inputs 在构建数据前封存，candidate data 与脚本另由 `SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-seal.py` 封存至 review-inputs。报告、verification、review receipt、sha index 是独立的 review 展示元数据，不进入不可变 review 输入集合；后续只有父 agent 在独立 review PASS/0 material 后可更新 gate 元数据。构建器不会自行宣告 closure PASS。

验证：运行 `python -X utf8 docs/work-units/SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-verify.py`。重建：运行 build.py 后重新 seal；重建会回到 PENDING/NOT_PASS，不继承审查结论。

## Fresh closure review and admission

独立审查受审Work `a6e51183d1357eca73daae793da50b0df4c89b46`，243封存输入SHA256 `0925091c97021b3b0e759e5850856c6915cce7314a294090957e72e70c10b685`。12项检查PASS /0 material findings；回执 `SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019-independent-review.json` SHA256 `1cfae663956b206d8df405f206c29b7b6beda8f9e00e85c804de15a6a7182c76`。父执行者已逐件重验与不可变Work字节一致，只更新本展示状态与索引，不改变矩阵或source输入。按Owner授权直接继续WU014 runtime候选，仍不开始WU016/WU020，不启scheduler/cleanup，不push/merge。
