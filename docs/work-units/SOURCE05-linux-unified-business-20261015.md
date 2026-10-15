# SOURCE-05 Linux unified：业务语义证据增量（2026-10-15）

本轮新增闭合建议 **0**，剩余 **9 REQUIRED_BLOCKING**，合格真实正常发布周期 **0**；SOURCE-05 **NOT_PASS**。本包只记录官方业务证据与必要缺口，等待单独 fresh exact-SHA 独立审查，不授予 transport、adapter、BodyStore 或 WU-017 准入。

起点与隔离分支：d6a31d4a48b361e633db50468322e0d957af1370 / linux-source05-evidence-20261015。执行用户本波指令第42–53节及安全/Git限制；继承已发布 Product V4 / Frontend V3 / Architecture V14 / Plan V11。64份冻结正文逐项 manifest/HEAD/worktree blob 一致，mismatch=0；backend tree 仍为 ccccfc77c8c7a7dc78e59707830e12bdd15d677d。未改 runtime、manifest、DEVELOPMENT_STATUS 或旧 STOP 根。

[已接受业务版本](SOURCE05-postfreeze-business-accepted-20261015.json)及其[独立回执](reviews/POSTFREEZE-SOURCE05-business-review-20261015.json)保持：provider=ChinaBond，institution=ABC/0002，投资者买入=sellDirtyPrice、卖出=buyDirtyPrice，全价及默认每百元面值分母、curTimeStr 为承办银行报价发布时间。**CNY 已接受且不重开**，仅覆盖当前固定 POST、0002、cashBondList 两全价字段及 ABC2026-1 规则的受审范围。固定 profile 的七值为 quotationDate=有效 ASCII YYYY-MM-DD、traderCode="0002"，其余 bondFeature/bondNameAbbr/remTerm/sortInfoForFirstTab/sortInfoForSecondTab 均空字符串；schema 为 S05-REAL-OBSERVED-STRICT-v1。issuerAcct 正式角色仍 UNKNOWN，仅保留精确残余风险例外，禁止身份、关联、计算、展示、富集及归一化业务使用。

本轮补充三组具体官方证据：

| 定位 | 新取得的支持范围 | 不能传播为 |
| --- | --- | --- |
| 农行[2026-1规则](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/W020260202599391741745.pdf)，第17页第六条；工具 open-03 L605–608，定位 ABC_RULE_TIMEZONE | 规则本身所述日期和时间默认采用北京时间。规则第2–3页交易办理窗口为10:00–16:50，并依托指定登记托管机构节假日安排 | 本条的限定对象是“本规则中所述”，未给 ChinaBond curTimeStr 的序列化时区/offset或源日期。既有“同网点报价”联系没有额外证明时间格式、时区是否转换；TIME_ONLY_UNZONED 不变 |
| 同规则第7–8页现券买卖；open-04 L240–264、L290–299，定位 ABC_CASH_PUBLIC_VS_RFQ / ABC_CASH_NO_TRADE_PERIODS | 双边报价和回复客户请求报价分列；45分钟失效/可撤销条款属于请求报价。另有现券买卖付息禁止期和兑付禁止期 | 不能移植45分钟为公开 cash 报价TTL；禁交易期没有说明公开接口删行、空值、单侧、状态码或旧价留存。禁交易与网站报价存在/可用性仍需桥接 |
| 农行[2026休市通知官方繁体页](https://www.abchina.com/zt/PersonalServices/SvcBulletin/202512/t20251225_2525089.htm)，open-02 L169–220，定位 ABC_HOLIDAY_2026；简体页本轮 open 失败，search 返回正文 | 已读完整公告正文，弥补上轮后续 open 失败的证据层限制。2026-09-30至10-07休市，09-20及10-10正常办理，且可另行变更 | 银行日历不能定义 dbiw 非交易日返回值，也不是本包对生产日历的准入。周末不自动等于休市；其他银行或银行间交易平台响应不能迁移 |

银行 PDF 与休市网页本轮证据层均为**官方 web 工具文本**，未取得本地 PDF/HTML 原字节，未声称视觉验证或生产网络准入。中国货币网的通知入口取得68行元数据，后续正文 open 错误；本包不以未读正文补充任何行为。未从有限检索断言没有后续修订。

继续离线核验了5份既有公开静态原件（FAQ、报价HTML、2002结算规则主文与DOC附件、DateFormat.js），原始hash均匹配；未读私有报价body。报价HTML L123–138先写筛选日期标题，L170–198定义固定请求及回调，L267–311直接显示两侧/时间及通用空表；这些仍不足以定义服务端日期、空因和stale。2002规则第6条所列《债券柜台交易报价系统数据发送内容与格式规范》仍只是现存精确线索，本轮未取得其正文或本接口现行适用性；未猜测URL或访问成员专网。复用原件不计新捕获或新周期。

| 阻断项 | 本版状态 | 已知证据边界及闭合所需最小证据 |
| --- | --- | --- |
| S05-R05A 行业务日期 | UNKNOWN_NULL_ONLY_OBSERVED | 继承已受审日期字段NULL摘要。需官方每行日期定义、可核验字段或明确保证，并解释NULL及混合业务日；请求日期、页面标题和银行当日发布义务均不足 |
| S05-R05B quotationDate→行绑定 | NOT_PROVEN | 需本固定接口当前/历史请求日到全部返回行的约束，含未发价、无历史数据、跨日和前次回传路径；仅请求键注释“报价日期”不够 |
| S05-R06B curTimeStr 时区 | TIME_ONLY_UNZONED | 新银行条款限定规则文本。需源字段明确时区或offset及适用日期绑定，说明转发/转换；禁止用运行Asia/Shanghai、HTTP Date、fetched_at拼datetime/lag/FRESH |
| S05-R07A 空/无报价 | UNKNOWN | 需本接口空数组、无匹配、未收到报价、休市、暂停及上游故障的响应合同和区分能力；允许明确“不可区分”，但不能擅自分类为空报价/暂停 |
| S05-R07B 单侧报价 | UNKNOWN | 需两侧可用性、缺侧确切编码/null/空串/零/sentinel的含义，或永不单侧的保证及异常处理；双边制度、个人仅能卖出等资格限制不定义公开报价侧 |
| S05-R07C 暂停/不可用 | UNKNOWN | 新禁交易周期未绑定API。需单券/单侧/机构/服务层的表示、作用域和恢复规则；冻结/转托管限制、无行或价格不变均不替代 |
| S05-R07D stale/前次报价 | UNKNOWN | 需公开cash服务保留、跨日回传、撤回、替换/expiry合同及可判断边界；客户RFQ45分钟失效和AJAX错误保留旧表不能作为服务端TTL |
| S05-R08 真实正常发布周期 | QUALIFIED_CYCLES_0 | 需已准入路径下多个可辨识真实正常发布事件，保全实际来源日期/事件时间或编号与响应对应；不同fetched_at/hash、规则中的示例及官方文字本身均不计 |
| S05-R09 节假日/非交易日 | UNKNOWN | 现有银行明确日历只补日历线索；还需本接口非营业日空/旧/错误/不可用合同，及适用版本。必要的有界实际观察须先满足独立准入和精确机会合同，禁止历史扫探 |

这是证据缺口记录，不要求来源无限期可用，不要求市场通用规范点名所有JSON键；组合证明仍须建立实际产品/字段适用链。现有证据尚无上述桥接，不能降低九项等级。后续正常周期工作须等待 shared generic transport、ChinaBond adapter及所需schema/security/evidence/BodyStore合同分别准入并形成合格机会；本包不编排或执行新normal cycle。

外部证据在 D:/Asset Manage/linux-unified-evidence-20261015/source05-business/。evidence-manifest.json 为10215 bytes，SHA256 4a506099e3c3d99ecfca5adea9941aedae323942ed60a1763419dc7dd2582196；source-locators.json 的SHA256为 d68428f5e4dc229e6eaca7593738ca24d292360768e25a9d8445e1dc3d253066；offline-verification.json 的SHA256为 b88f957bd29b0d8261c02ffce85732b68a4736aac2d2957371f1abe3e31e237f。完整8次工具返回、逐调用UTC窗口和hash均保全；hash绑定工具字符串或复用静态原件的指定字节，不能混作新官方HTTP原件hash。

作者操作声明：4次search/16查询、4次open/12目标；本地static GET、quote/detail POST、其他业务API、原始报价JSON重放、私有body/quarantine读取、生产预算/BodyStore写入、对外联络、scheduler启用均为0；这些为作者有留痕声明，非独立完整事件absence审计。web服务内部HTTP次数、缓存、DNS/peer/TLS、代理和重试不可观察。未绕过TLS、认证或付费；未修补/重试任何旧STOP根。继承UDR-005有界使用与残余terms不确定性，未新增许可，明确适用禁止仍优先。

本docs-only提交不跑无关full backend，也不继承1946为新结果。transport/BodyStore在本包中均未获准入；curTimeStr仍TIME_ONLY_UNZONED，timezone UNKNOWN、lag NOT_EVALUATED，不声称FRESH。WU-017未实施；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。paired JSON与外部hash/逐项缺口一并交 fresh 独立准确性审查。
