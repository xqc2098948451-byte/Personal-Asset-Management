# R5 Fresh Independent Accuracy Review

裁决：**PASS**。本审查批准冻结 CSV 作为当前运营范围的 Phase B 身份输入；不证明官方法律全集绝对完备，不执行 Phase B。

|最终裁决字段|值|
|---|---|
|CURRENT_SHARE_IDENTITY_COMPLETENESS|COMPLETE_FOR_OPERATIONAL_SCOPE|
|COMPLETE_CURRENT_SHARE_VECTOR|CLOSED_FOR_CURRENT_OPERATIONAL_SCOPE|
|PHASE_B_INPUT_IDENTITY_SUFFICIENT|YES|
|CANDIDATE_APPROVAL_STATUS|APPROVED_FOR_PHASE_B_INPUT|
|PHASE_B_STATUS|NOT_PERFORMED|

逐码复算：23 parent、79 个唯一当前精确代码；相对 R4 新增 0、删除 0。实际 parent 状态为 17 CLOSED_EXACT、5 CLOSED_CURRENT_BUT_HISTORY_PARTIAL、1 CLOSED_BY_OWNER_OPERATIONAL_POLICY、0 UNRESOLVED。79 行原始身份和日期字段全部不变；其余 22 parent 闭合事实原样继承。

017028 当前运营份额为 017028/017030。V0002 第12页的 USD_A/USD_C 法律配置继续保留；exact code 为空，activation/current_active/termination 均 NOT_PROVEN。排除字段为 FALSE_BY_OWNER_ACTIVATION_POLICY，权威为 OWNER_ADJUDICATION，official_complete_enumeration_proven=false。未将缺证转换为官方停用、终止或不存在。

019736 继续 CLOSED_EXACT，019736/019737 当前启用。019738/019739 保留 R0084 的 exact code；current_active=false 来自 R4 已接受的 V0001 第67页第九部分当前申赎人民币限定，不来自 Owner 政策。V0003/V0007 仅用于版本和连续性。两个 parent 的四条额外法律配置使用同一 schema，但排除权威不同，均不新增 termination。法律层还保留 79 个 active forms 与原有历史记录（当前已知 terminated 列表为零），不作历史法律全集声明。

八条日期缺口逐条复核如下；每条 exact date 仍为 UNKNOWN，且 current code/class/currency/active 身份独立成立，均不阻断当前直销核验。

|代码|身份|原样保留的上界|独立复核依据与非阻断原因|
|---|---|---|---|
|008971|C/CNY/RMB|2026-06-03|A0035 supplies the conservative 2026-06-03 existence bound. A0103 exact C/CNY identity and A0159 category evidence remain intact; no current conflict follows from the unknown earlier inception.|
|012751|A/USD/SPOT|2021-10-14|R0156 supplies an existence/operation bound only. A0157 and R0036 independently retain exact A/USD/SPOT current identity; legal creation precision is irrelevant to current direct-sales identity input.|
|012752|C/CNY/RMB|2021-10-14|R0156 supplies an existence/operation bound only. A0157 and R0036 independently retain exact C/CNY/RMB current identity; the unknown legal creation date does not change current inclusion.|
|012753|C/USD/SPOT|2021-10-14|R0156 supplies an existence/operation bound only. A0157 and R0036 independently retain exact C/USD/SPOT current identity; the unknown legal creation date does not change current inclusion.|
|014978|C/CNY/RMB|2026-09-18|A0087 dated classification remains an upper bound. R0011 independently identifies exact C/CNY 014978; the four-share parent enumeration is unchanged and no creation date is inferred from the later transformation.|
|018066|A/USD/SPOT|2023-05-20|A0023 dated 2023-05-20 remains the bound; neither parent inception 2023-05-10 nor business opening 2023-05-22 is substituted. A0189/A0168 and the exact-code table retain A/USD/SPOT identity.|
|539001|A/CNY/RMB|2021-09-22|R0157 documents transformation into the current Nasdaq identity by 2021-09-22, not original code inception. A0157/R0036 retain exact current A/CNY identity and accepted enumeration.|
|015518|A/USD/SPOT|2022-04-20|R0087 own USD-spot summary proves existence by 2022-04-20. R0086 business opening on April 21 is not substituted for legal creation. A0182/A0161 retain exact A/USD/SPOT identity.|

日期总计保持 71 exact / 8 upper-bound，HISTORICAL_EFFECTIVE_DATE_COMPLETENESS=PARTIAL；HISTORICAL_DATE_GAPS_BLOCK_PHASE_B=NO。

五项回归均 PASS：019736 当前两份额且 USD 不增终止；015518 为 A/USD/SPOT；040046 保留 014978/040046/040047/040048 四类；160213 CLOSED_EXACT；161130 的指定目标 ETF 为 159696，状态 RESOLVED。CURRENT_TARGET_IDENTITY_DRIFT=0。

批准对象：`FUND-CURRENT-SHARE-VECTOR-R5-20261017-phase-b-input.csv`，SHA256 `59cce712ce081ec05d696bd6f09e598f974c7e6bed238ea7b1ffb4ba3513baef`。79 行仅包含 exact active shares，八个必需身份字段齐全，无四条排除法律配置、未知代码或 terminated 行。manager 仅投影 SOURCE_FREEZE 的 parent_primary_code/manager_name；源 CSV 与冻结 Git blob 字节完全相同，未消费旧 NAV/直销字段。冻结候选仍保留 PENDING_FRESH_REVIEW、UNREVIEWED_CANDIDATE、identity sufficient=NO；最终 YES/APPROVED 由本审查追加裁决，后续只追加 admission 回执并返回 Owner。

完整性：冻结 manifest SHA256 `71e48ec7fd62a946b49e5e5d9e9c1d1a5bc913419a3bd1f9aa87b5c070dc6906`，954/954 文件匹配（936 上游 R4 + 18 新 R5 输入，manifest 不含自身）。候选 SHA256 `e61edf11ac646d9faba784f27402703ddc63d708829d55e4e860d7d305c09c88`；政策 SHA256 `bbf5500801626b70254a4f138e93a5b3ab564183bf423274a9f24f4af3c95b21`。R4 仍 CHANGES_REQUIRED/REJECTED。HEAD/R4 为 22b05e223fa395e9cd45fad004c828881494f9d2，origin/main 为 a949d88ca81d8994a033aa795a80c85876ac7181。

验证：只读 verifier --no-write 返回 0；另独立复算逐码集合、parent 统计、全部 CSV/JSON 投影、manager 冻结来源、政策 provenance 和八条日期身份材料。全部 256 个候选证据路径属于 R4 冻结绑定。审查只新增本 JSON/MD；19 个 staged additions 在审查前已存在，index SHA256 保持 `680a31fa378bb0d142b58fdb69a1dc77a64246c7368359a8f01ff2dbeb13b8e6`，未 stage/commit、修改 HEAD、运行 rebuild 或默认 verify。生产代码和旧 artifact 未变。

网络审计：NEW_EXTERNAL_REQUESTS=0；审查网络请求 0，R5 请求清单为空，脚本仅本地读取和投影。Worker 按 Owner 要求执行的 Git lineage fetch 单独计，不属于业务取源。审查依据为冻结材料、脚本和执行范围核验，不声称进行了独立网络抓包。所有 Phase B、直销、申购、限额、NAV、费率操作保持 NOT_PERFORMED。

Findings：无。Remaining blockers：无当前运营身份输入阻断。保留限制：017028 USD exact code/activation/termination 仍未证明；八条历史精确日期仍未知；后续 Phase B 必须返回 Owner 后另行开展。

本R5没有新增外部事实，而是按Owner批准的current-share activation policy，将仅存在于法律配置、但缺少current activation证据的份额类别与当前运营份额分层。017028当前运营份额仅采用已证实的017028/017030；美元A/C法律配置继续保留，但不进入当前Phase B输入，也不宣称已终止。历史生效日期精度缺口继续保留，但不阻塞当前直销状态核验。
