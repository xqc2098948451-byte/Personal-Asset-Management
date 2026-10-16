# Fund Exclusion Wave4 — Proven Active / Non-Index（2026-10-16）

STATUS = AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW
INDEPENDENT_ACCURACY_REVIEW = PENDING

唯一输入为Wave3 `0b18c77f5b9bdba0c12883cccb2d0d089dda08ae` 的remaining.csv固定Git blob，6919行/唯一primary_code。本轮重扫全部6919；历史5821只作参照，不参与减法或筛选。诊断正面主动候选5236码；诊断 `{"OFFICIAL_MIXED_TYPE":5323,"OFFICIAL_STOCK_TYPE":588,"ACTIVE_NAME_STRONG":2893,"ACTIVE_QDII":0,"ACTIVE_FOF":241,"PASSIVE_OR_INDEX_PROTECTED":403,"SP_NASDAQ_SIGNAL_PROTECTED":0,"TYPE_OR_NAME_CONFLICT":250}`。其中高风险名称997码均经过同一保护/冲突逻辑。

最终各类 `{"PROVEN_ACTIVE_MIXED":4977,"PROVEN_ACTIVE_STOCK":210,"PROVEN_ACTIVE_QDII":0,"PROVEN_ACTIVE_FOF":237,"PROVEN_ACTIVE_STRATEGY":0}`，类别和5424、重叠码220、去重并集5204；排除5204，剩余1715。剩余逐码互斥原因 `{"PASSIVE_OR_INDEX_PROTECTED":401,"SP_NASDAQ_SIGNAL_PROTECTED":0,"ACTIVE_AND_INDEX_CONFLICT":2,"STOCK_TYPE_NOT_SUFFICIENTLY_ACTIVE_PROVEN":359,"FOF_TARGET_RELATION_UNRESOLVED":330,"INDEX_CONTEXT_AMBIGUOUS":15,"THEME_ONLY_NOT_SUFFICIENT":31,"CUTOFF_ACTIVE_STATUS_CONFLICT":51,"OFFICIAL_NAME_CONFLICT":0,"NO_POSITIVE_ACTIVE_EVIDENCE":526,"OTHER":0}`。这些研究路由不重写既有法律classification。

## 正面证据与保护优先

A为官方exact-code正式法律/产品名称编码的混合/灵活配置类别、股票类别加明确主动选择语义、或养老目标/日期/风险/主动资产配置FOF。来自已接受官方snapshot、EID exact-code名称和既有法律名称；每个引用回查固定Git主体代码与字段。简称中的明确产品类别可作证据，未用普通主题词、名称缺少指数词作主动依据。

股票类别本身不排；量化、价值/成长主题单词、FOF、QDII均不能独立触发。普通混合FOF也不借“混合”绕过wrapper规则，须有明确养老/主动配置或法律策略正证。QDII只是已证主动性的附加类别。C为自有法律目标/策略/类型的正面证据。可用性审计 `{"metadata_input_rows":6776,"nonempty_classificationCode_input_rows":0,"legal_case_input_matches":0,"legal_history_input_matches":0,"own_legal_qdii_membership_input_matches":0}`；EID classificationCode空值和报告类型/fundSign未被冒充B级主动基金类型。

任何官方名称、自有非benchmark字段、index_name/index_code或目标ETF关系的指数、ETF、联接、指数增强、跟踪/复制/误差、被动、S&P/Nasdaq信号优先保护；不明指数语境也KEEP。明确label=业绩比较基准的法律字段独立保存，不当作tracking mandate。增强/量化字样只有经过保护逻辑后，仍须依赖独立正面法律/产品类别证据。保留先前物质冲突和新出现的法律/产品类型冲突及不能证明等价的名称核心；不以当前名称覆盖2026-06-30。

## 来源、控制与守恒

复用先前固定Git脚本仅作来源验证，本轮cohort仅取Wave3固定6919；额外读取Wave3 ambiguous/evidence、官方coverage/EID元数据、case264法律字段、历史补充、QDII正证附录与relation graph。实际使用名称引用65056个；自有法律原文按SHA256/bytes复核。没有fundId替代、模糊名称join、相邻份额推断、第三方名称或新官网资料。

Known39重建10个S&P500+29个Nasdaq100，误排0、被动保护39。既有159非目标主动正控制命中6。160140在输入=False，控制决定KEEP，被动保护=True，主动信号=False，原因=PASSIVE_OR_INDEX_PROTECTED；保存的正式名和投资策略明确指数化跟踪/完全复制，不因风险类型或精选词误排。198个已知控制和该sentinel单列controls.csv，未加入输入。

五CSV写出后重读：5204+1715=6919，交集0、丢码0、额外0、重复0，ambiguous代码集合等于remaining；全部33个继承字段逐字符串保持，顺序为输入减排除并集。每条排除均有正面A/B/C证据，passive/index/target ETF/SP-Nasdaq、未明指数语境及cutoff conflict均为FALSE。重叠类别明细见JSON，唯一并集按primary_code去重。

## 独立审查与复跑

`python docs/work-units/FUND-EXCLUSION-WAVE4-ACTIVE-NONINDEX-20261016-classifier.py --self-test` 运行正证与保护边界；默认固定数据复跑，`--diagnose`仅写逐码诊断。独立accuracy review必须检查固定输入、exact-code、正证/absence偷换、被动优先、Known39、160140、QDII/FOF、cutoff与守恒，作者自证不代替独立PASS。回执绑定作者commit和7个稳定产物（classifier、diagnostic及五CSV），变化即拒绝复用。

已授权git fetch仅核lineage，origin/main=`a949d88ca81d8994a033aa795a80c85876ac7181`；独立分支从指定Wave3建立。新增基金数据请求0，无官网补证、生产/历史变更、渠道处理、最终目标识别、push、merge或自动Wave5。SHA256清单覆盖其他全部本轮产物，清单自身hash单列返回。

NEXT_ACTION = RETURN_TO_OWNER_FOR_WAVE5_DECISION
