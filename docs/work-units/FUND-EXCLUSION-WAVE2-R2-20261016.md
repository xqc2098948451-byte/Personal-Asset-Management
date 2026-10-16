# 基金全集排除 Wave 2 Revision 2（2026-10-16）

STATUS = AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW
INDEPENDENT_ACCURACY_REVIEW = PENDING

Wave1固定输入9,829码，本轮有证排除2,377码，剩余7,452码。商品5、大陆具体指数2372，类别和2377，重叠0（`[]`），唯一并集2377。R1 `36d7ecc230d47851b7fcace8df7161a0015da8c7` 仅保留为用户拒绝的诊断，不作为输入或业务权威，不覆盖、不改其历史。

## 来源与修订依据

已按授权fetch origin，main=`a949d88ca81d8994a033aa795a80c85876ac7181`，无drift。独立分支`fund-exclusion-wave2-r2-official-name-evidence-20261016`从Wave1 `c3e6e75887e987e9228bcc4b27f16d12bb84bebf`建立。唯一研究输入是Wave1 remaining.csv的固定Git blob，SHA256 `cad7d1c868264bff4dcbfcdcc93ed527bff73c047a0ec4de25e2d79e9dae5b9f`；9829行/唯一代码，重复0。没有从R1 remaining、13822或14170重建输入。

证据等级A为官方exact-code正式产品名称直接编码的互斥具体指数、商品或期货产品；B为已有官方结构化标的字段；C为已有官方法律材料；D仅为普通关键词hint。A/B/C可排除，**本修订不再要求完整目标ETF法律递归作为唯一门槛**。中证500/沪深300/上证50/创业板ETF联接以及具体指数增强可直接按已验证正式名称排除。

全部名称来自已保存的官方字段：snapshot_name、snapshot_official_name、metadata_names、observed_catalog_short_names、normalized EID fundShortName、legal_name_at_cutoff等。每个使用的名称引用均回查不可变Git源行/JSON字段，校验主体primary_code和名称精确相等；既有法律身份表名称回查已绑定原文页。已核验90843个名称引用；原始CSRC cutoff快照hash亦核验。没有第三方名称、fundId替代、同名或相邻份额推断。

## 先诊断，再应用门槛

独立`-diagnostic.json`在硬排除前输出：大陆强名称命中2454码，商品强名称命中5码，含两类前100条示例及全部原始命中。诊断命中不直接等于最终排除；随后逐码应用源权威、exact-code、截止日冲突与目标保护。

优先截止日法律名，其次2026-06-30官方快照，再次无实质冲突的官方exact-code名称。具体指数身份变动、主动/指数类型不一致、ETF联接与直接指数产品不一致、明确地域冲突一律保留，记录CUTOFF_NAME_OR_PRODUCT_CONFLICT并路由相应冲突桶。`001074`出现量化驱动混合与沪深300增强名称，`023668`出现中证500与中证A500名称，均未排除。`159716`的深创100/深证100、`159721`的深创龙头/深证100名称无现有等价证明，保留；深创名称仅作冲突提示，不新增硬排除规则。简称差异、发行人品牌和指数供应商品牌本身不等于地域冲突；仍无法证明等价的具体指数别名保守保留。

TARGET_PROTECTION先于排除：任何正式名称或自有结构化字段出现标普500/标准普尔500/S&P500、纳斯达克100/纳指100/NASDAQ100等目标表达即KEEP。本轮输入目标保护命中0码。未用代码前缀、SSE/SZSE上市地点推底层。

商品集合只按原油、明确商品/价格、豆粕/白银/有色金属等期货产品，不把黄金产业股票、石油产业股票、资源主题或国证石油天然气ETF机械当商品。明确中证/上证/深证等具体指数产品可以依大陆指数规则排除；泛称中国/中华/A股/国证/中证本身不触发。港股/境外/沪深港、AH/A-H/A/H/A+H、A股上限等混合地域不判纯大陆；其他境外指数和普通主动基金不在本轮排除。`017038`、`019505`的中证1000优选股票名称缺少指数/ETF/增强语义，按主动产品保留；明确指数增强仍可排除。

## Sentinel与控制

`-sentinels.csv`逐码记录9个指定sentinel的输入存在性、官方名称、冲突、决定与理由。000008/000051/000656/001051/001592/007937/161226在输入且正式名称明确，均按新规则排除。160216、160723不在固定输入，记录为NOT_IN_WAVE1_REMAINING；未为了命中控制而加入集合。其他商品测试代码的存在性见JSON `commodity_control_presence`。

同一分类器运行10只S&P500和29只Nasdaq100，误排0、回归PASS；159个既有NON_TARGET命中5码，代码`["008163","159188","501029","515450","562060"]`。控制共198行在evidence.csv以row_role单独标明，不进入本轮输入/排除/剩余集合。既有法律classification、channel_class、index_class、生产数据和目标总数均未改。

## 剩余与守恒

全部7452个剩余代码在ambiguous.csv获得一个互斥的主原因桶，而非继续使用R1的4077大桶。原因计数：`{"NAME_THEME_ONLY":157,"INDEX_NAME_NOT_SPECIFIC_ENOUGH":177,"TARGET_ETF_UNRESOLVED":231,"CUTOFF_CONFLICT":81,"OFFICIAL_NAME_CONFLICT":22,"BENCHMARK_ONLY":0,"STRUCTURED_FIELD_CONFLICT":0,"OTHER_INDEX_DEFERRED_TO_WAVE3":395,"ACTIVE_FUND_DEFERRED":5821,"NO_RELEVANT_EVIDENCE":568}`；其他原因`{}`。ACTIVE_FUND_DEFERRED、OTHER_INDEX_DEFERRED_TO_WAVE3是研究路由，不是新的法律分类。旧Wave1的254个模糊项只有满足本轮独立强证的55码被排，其余保留。

写出后重新读取验证：排除+剩余=9829，交集0、无丢码/新增码/重复；ambiguous是remaining子集（本包为逐码路由，二者代码集合相同）。remaining全部27个继承字段逐字符串保持且顺序严格为输入减去有证并集。excluded每行具备正式名称、所有官方名、源字段/定位/hash、冲突和保护标志、具体互斥token/对象及A/B/C证据等级。

## 独立审查与持久化

独立accuracy review状态为`PENDING`，须由独立reviewer核验exact-code、官方来源、截止日冲突、正式名称强证、主题边界、Known39、sentinels与集合守恒。Worker自证不代替审查。若已通过，`-accuracy-review.json`保存独立回执和所审作者commit；分类器重跑会核对其7个稳定产物hash，变化即拒绝复用旧审查。

产物为excluded/remaining/ambiguous/evidence/sentinels五CSV、diagnostic JSON、汇总JSON、本报告、离线classifier、SHA256 manifest以及通过后的独立review回执。manifest覆盖其余全部产物，自身最终hash在返回包单列以避免循环。CSV为UTF-8 BOM/LF，代码六位文本。

重跑：`python docs/work-units/FUND-EXCLUSION-WAVE2-R2-20261016-classifier.py`；先诊断加`--diagnose`。仅Python标准库，固定Git对象及已绑定既有本地材料，无外部基金数据HTTP请求；明确授权的Git fetch仅作lineage检查，单列记账。没有官网查询、生产修改、R1覆盖、push、merge或Wave3自动执行。下一步`RETURN_TO_OWNER_FOR_WAVE3_DECISION`。
