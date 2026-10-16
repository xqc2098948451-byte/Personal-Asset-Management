# Fund Exclusion Wave 5 — Exchange-only（2026-10-16）

RESULT = FUND_EXCLUSION_WAVE5_EXCHANGE_ONLY_COMPLETE
INDEPENDENT_ACCURACY_REVIEW = PASS

固定父输入为 Wave4 `88548124074e036e3425358dd45603a180aa5486` 的 remaining.csv，1,715 行/唯一 primary_code、36个继承字段。main `a949d88ca81d8994a033aa795a80c85876ac7181` 已核对；本轮只追加研究产物，不改 Wave1～Wave4 与指数分类历史。

诊断：`{"EXPLICIT_ETF_NAME":226,"ETF_FEEDER_NAME":130,"LOF_NAME":44,"FOF_NAME":358,"PLAIN_INDEX_FUND":20,"SSE_SZSE_EXACT_MATCH":51,"OTC_EVIDENCE_PRESENT":0,"DUAL_EVIDENCE_PRESENT":0,"CHANNEL_NO_EVIDENCE":1664}`。ETF 诊断在联接/LOF/FOF 优先解析后计数，原始 ETF/交易型开放式词命中 371 码；名称桶可重叠，四渠道状态互斥：`{"PROVEN_EXCHANGE_ONLY":50,"PROVEN_OTC_ACCESSIBLE":0,"PROVEN_DUAL_CHANNEL":0,"CHANNEL_STILL_UNKNOWN":1665}`。未发现自身渠道字段的 1664 码保留；未知不当作场外证明或场内证明。

本轮按场内独占身份排除 50，剩余 1665，ambiguous=1665（覆盖全部保留行的研究路由，不宣称其均为场外可买）。保留原因：`{"PROVEN_OTC_ACCESSIBLE":0,"PROVEN_DUAL_CHANNEL":0,"ETF_IDENTITY_INSUFFICIENT":175,"LOF_CHANNEL_NOT_FULLY_PROVEN":42,"FOF_OR_WRAPPER":345,"INDEX_FUND_CHANNEL_UNKNOWN":20,"STOCK_FUND_CHANNEL_UNKNOWN":361,"CUTOFF_CHANNEL_CONFLICT":1,"OFFICIAL_NAME_CONFLICT":0,"NO_CHANNEL_EVIDENCE":592,"OTHER":129}`。继承旧 channel_class 字符串仅为来源历史，新分类写在 wave5_research_class 与 evidence.csv。

## 自身身份、时间与保护

排除需合取：截止日自有代码的 ETF 身份＋该同一代码的官方交易所 ETF 产品行及上市日期不晚于2026-06-30，或自有官方中期报告的 ETF 运作方式＋同代码上市事实。ETF 申赎篮子不等于场外普通开放式申购。SSE fundType00 还包括交易型货币基金，故另外校验官方 JavaScript 的 subclass33 跨境 ETF 语义与每行结构；不把所有00或挂牌产品泛化为ETF。已有 SZSE 清单仅第一页20行，不能声称深圳全量覆盖。

先保护 ETF联接/发起式联接，再检查 LOF、FOF/wrapper；目标 ETF、持仓和前缀不能替代当前主代码。名称中的 ETF 单独不排；LOF 名称或上市事实单独不证明双渠道。本轮普通场外和双渠道阳性仅来自自身中期报告明确普通开放式/上市开放式运作方式与上市字段，表示法律申赎结构，不是当日申购开放、额度或销售机构可用性承诺。

当前 SSE/SZSE 记录独立保留 current_record 标记；历史上市日也不能单独把当前ETF类型回填截止日。输入的51个exact命中中，50个有截止日ETF名称合证；520890截止日名称只有“港红利”，虽当前目录/交易所为ETF且历史上市日期较早，缺少截止日ETF身份字段，保留 ETF_IDENTITY_INSUFFICIENT。本轮未读取新官网，没有新增官方请求。先前指数名称冲突保留在继承字段；它们不自动等同渠道变化，本轮不修改指数判断。

## 控制范围与 Known39

从已接受官方 relation graph 的16个 ETF_TRACKS_INDEX 自身节点重建 expected_exchange，Known39减去它们为23个预期场外/双渠道；预期集合不进入分类函数。实际结果重新核对官方原件SHA256/bytes，解析 OWN introduction 第一组基金名称/主代码/运作方式/上市字段，隔离目标ETF介绍和下属份额。控制16/16正确场内排除、23/23场外目标保留，非预期场外误排为空。Known39均不在1715输入中，以上是控制分类器结果，不是本轮输入新增16个排除。

独立LOF/dual控制 28 码、联接控制 47 码，误排均0。160140不在输入，decision_scope=NOT_APPLICABLE_NOT_IN_INPUT，input_decision同值；只验证其分类器保护逻辑，不报告input-level KEEP。Wave4历史artifact未改。

## 守恒、来源与独立审查

五CSV落盘重读：50+1665=1715；交集、丢码、额外、重复、控制泄漏均0；36个继承字段逐字符串保持，remaining顺序等于输入减排除集合，ambiguous⊆remaining。上游逐码实际集合两两互斥：13822−3993−2377−533−5204−50=1665，累计排除 12157。没有把历史rejected revision1加入累计链。

Git来源SHA、blobOID、SHA256、bytes见JSON source_input_bindings；现有官方原件的路径/哈希/字节数见 retained_local_official_evidence_bindings；各行同时保存名称来源、exact交易所行或自有法律字段及定位。依赖的旧分类器仅调用只读load_inputs作绑定验证，本轮cohort只取固定Wave4 remaining。

复跑 `python docs/work-units/FUND-EXCLUSION-WAVE5-EXCHANGE-ONLY-20261016-classifier.py --self-test` 验证边界；`--diagnose`只写输入诊断，默认写本轮包。独立review须绑定作者commit及7个稳定产物，任何变化令回执失效。最终状态 PASS，作者提交 `669e7a1a09b406b2028d2c87b4277377d04dde3f`。本地提交，无push/merge，停止并交owner最终剩余集合分类。
