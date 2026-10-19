# Fund Final Reconciliation — Pre-final master partition（2026-10-16）

RESULT = FUND_FINAL_RECONCILIATION_COMPLETE
INDEPENDENT_ACCURACY_REVIEW = PASS

固定main `a949d88ca81d8994a033aa795a80c85876ac7181`，分支基于Wave5 `02d24b7125fc294bf04a5c945954f8075ec377d1`；全部要求的candidate对象已核验，R1仅验证存在，拒绝结果不作排除权威。只新增本轮研究文件，没有修改历史Wave、产品或指数分类，没有基金官网/CSRC/SSE/SZSE/第三方新请求。开始时git fetch origin为用户明确要求的lineage操作。

## 逐码重建与完整分区

14170固定主代码来自已有官方coverage，原始官方XLSX的所有主代码和名称由固定Wave1只读gather重新核验。已接受法律数据重建10个S&P500＋29个Nasdaq100和45＋114=159个非目标，集合互斥；14170减39减159实际得到13972，与原funnel逐码完全相等。不能将summary常数当输入。

原funnel CSV重算渠道 `{"CHANNEL_UNKNOWN":13822,"OTC_ONLY":123,"DUAL_CHANNEL":18,"EXCHANGE_ONLY":9}`；150旁支与13822未知分支互斥、并集13972；141个OTC/dual的旧指数分类重算 `{"NON_INDEX_ACTIVE":87,"INDEX_STATUS_UNKNOWN":50,"ETF_FEEDER":3,"STRICT_PASSIVE_INDEX":1}`。全部150重新读现有官方原件并核验hash/bytes、自有首组介绍主代码/名称、报告期和运作/上市字段，逐项比对旧funnel字段。当前渠道重验 `{"PROVEN_OTC_ACCESSIBLE":123,"PROVEN_DUAL_CHANNEL":16,"CHANNEL_STILL_UNKNOWN":2,"PROVEN_EXCHANGE_ONLY":9}`，不把旧channel label直接当结论。

五轮实际CSV依次验证 input=excluded∪remaining、交集0、唯一代码及跨Wave两两互斥：`[{"stage":"WAVE1","source_sha":"c3e6e75887e987e9228bcc4b27f16d12bb84bebf","input":13822,"excluded":3993,"remaining":9829,"partition_verified":true},{"stage":"WAVE2_R2","source_sha":"2791666ca2c0c268bd3d6a656e92f9f4b6e37b47","input":9829,"excluded":2377,"remaining":7452,"partition_verified":true},{"stage":"WAVE3","source_sha":"0b18c77f5b9bdba0c12883cccb2d0d089dda08ae","input":7452,"excluded":533,"remaining":6919,"partition_verified":true},{"stage":"WAVE4","source_sha":"88548124074e036e3425358dd45603a180aa5486","input":6919,"excluded":5204,"remaining":1715,"partition_verified":true},{"stage":"WAVE5","source_sha":"02d24b7125fc294bf04a5c945954f8075ec377d1","input":1715,"excluded":50,"remaining":1665,"partition_verified":true}]`。13822分支排除12157、剩余1665。这些已接受排除仅继承验证，不重新改判。

## 早期150复核

直接加载固定Git的Wave1/Wave2 R2/Wave3/Wave4/Wave5原分类函数，禁止调用其writer。重用原官方名称、case264自有法律字段和原SSE结构化关系，运作/上市字段使用固定Wave5原解析器。原分类器业务规则未修改；发行人/管理人名称正规化及accepted QDII_LEGAL_MEMBERSHIP附录阳性均按原Wave4准备逻辑注入。QDII仅修饰已有正面主动类别，不独立形成排除；master的QDII研究flag同时保留该自有法律阳性。

早期终态排除100，继续识别4，冲突46；终态按原policy阶段 `{"WAVE4":77,"WAVE1":20,"WAVE2_R2":3}`。旧分类交叉表 `{"ETF_FEEDER":{"EARLY_BRANCH_CONFLICT":3},"INDEX_STATUS_UNKNOWN":{"EARLY_BRANCH_TERMINAL_EXCLUDE":36,"EARLY_BRANCH_CONFLICT":10,"EARLY_BRANCH_FINAL_IDENTIFICATION_REQUIRED":4},"NON_INDEX_ACTIVE":{"EARLY_BRANCH_TERMINAL_EXCLUDE":64,"EARLY_BRANCH_CONFLICT":23},"PASSIVE_FOF_OR_TARGET_ETF_WRAPPER":{"EARLY_BRANCH_CONFLICT":8},"STRICT_PASSIVE_INDEX":{"EARLY_BRANCH_CONFLICT":2}}`。每一只的五个原policy结果、自有法律字段、正证、冲突和旧标签均保存在 early-branch-revalidation.csv。未知本身不构成排除：只有现行原policy正证且无任何冲突才可终态；早期UNKNOWN可由确切债券/资产或主动正证闭合，但未决结果、未闭合wrapper和冲突全部保留。旧主动未被当前正证重新证明、旧渠道未重验成立，按用户要求标CONFLICT。跨不同policy的任何未解决冲突也保留，不以另一项正证强排。

160140在本轮13972原未决全集中，属于早期150旁支；因此本轮input scope有效，不能误沿用Wave5的非输入control范围。它的实际早期结果为 `EARLY_BRANCH_CONFLICT`；旧Wave5控制文件和历史语义未改。

实际总排除12257，最终待识别=1665＋4＋46=1715；与1719的sanity比较为False。1719仅在所有集合与复核结果已计算后比较，不参与筛选、分支或目标数量约束。

偏离旧sanity的逐码原因：旧早期终态主张共96码，其中32码未能通过当前全部正证/冲突门，保留；另有旧INDEX_STATUS_UNKNOWN中的36码获得当前固定policy正证且无冲突，才形成新增终态。名单见diagnostic，不能把旧UNKNOWN直接当排除。最终1715虽与旧Wave4 remaining行数相同，集合实际为1665个Wave5余码＋50个早期旁支余码，与旧Wave4集合不同。

## 最终研究路由和关键词

唯一下一阶段输入 `FUND-FINAL-IDENTIFICATION-INPUT-20261016.csv` 由master逐码过滤 final_identification_required=TRUE产生；terminal总表为其互斥补集。最终route优先级 A→F→B→C→D→E→G：明确强目标名称优先，其余冲突先于结构候选；route不影响任何排除决定。统计 `{"A_EXPLICIT_SP500_OR_NDX100_SIGNAL":0,"B_ETF_FEEDER_OR_INDEX_FUND":42,"C_FOF_OR_TARGET_ETF_WRAPPER":353,"D_INDEX_OR_PASSIVE_RELATION_UNRESOLVED":157,"E_CHANNEL_UNRESOLVED":916,"F_NAME_OR_CUTOFF_CONFLICT":246,"G_NO_SUFFICIENT_CLASSIFICATION":1}`。非互斥结构flags `{"ETF_FEEDER":133,"PLAIN_INDEX":14,"INDEX_ENHANCED":17,"LOF":59,"FOF":364,"QDII":48,"TARGET_ETF_RELATION_PRESENT":142,"CHANNEL_UNKNOWN":1667,"CUTOFF_CONFLICT":246}`；PLAIN_INDEX排除联接/直接ETF/FOF/增强，LOF可重叠。TARGET_ETF_RELATION_PRESENT是自有联接/关系/目标字段信号，不声称标的ETF关系已闭合。渠道未知或冲突数量不等于实际场外可购数量。

对最终集合全部官方名称字段完整扫描并回查固定Git字段，共验证15679个名称引用，不扫描持仓或目标基金叙述冒充自身名字；写出后再次扫描CSV校验。SP500 strong=[]；Nasdaq100 strong=[]。采用用户给出的明确500/100词形并屏蔽1000等更长数字；仅路由A，不自动升级目标。

## 守恒与审查

39＋159＋12257＋1715=14170；12257＋1715=13972。全部表落盘重读，master=13972唯一码；terminal与final互斥、并集全覆盖；两子表逐行等于master过滤；重复/丢码/额外0；Known39和159泄漏均0。全部五轮集合、来源Git blob与现有本机原件hash/bytes绑定见JSON；早期150没有遗漏或control插入。

复跑：`python docs/work-units/FUND-FINAL-RECONCILIATION-20261016-reconciler.py --self-test` 检查重叠/遗漏/额外/重复排除与UNKNOWN/冲突边界；默认完全离线重建本轮数据。独立fresh accuracy review绑定作者提交和六个稳定产物，变化即拒绝旧回执。本轮独立状态PASS，作者候选 `d2c30721cd84c4abad6ee5e84af2be57d4426d64`。本地提交，不push、不merge，停止并交owner授权最终识别；仍未开始逐只目标识别和管理人官网补证。
