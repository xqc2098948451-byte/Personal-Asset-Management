# SOURCE-05 wave7：柜台报价产品规则的新增官方原件

本波找到**两项可能闭合的同产品官方语义证据**：默认百元面值报价基础，以及承办银行发布报价的时间事件。当前 API/字段适用性尚待 fresh 独立复核，**本作者提交正式闭合0、SOURCE05仍NOT_PASS、WU017未实施**。币种/date/zone/异常状态和真实周期未补值。

起点 `6b88f1ff3bbb6604c34fddec688e9db114ee7fe1`。用户新授权 B 是 exact issuerAcct 残余角色风险接受，其治理与安全实施由独立root lane处理；本包不重新搜索角色字典或修改K02/schema。Product/Frontend V3、authoring Architecture V10/Plan V7、冻结正文及运行时不改。

先离线复核既有wave6官方导航原件（SHA256 `d32871054fd68a3e0ffef101cc43868a0e629d6db78c5f9eda928eab83ad5de8`），第214/220行提供本轮未请求过的[柜台市场服务](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_gtscfw_ath/?level=3)/[接口服务](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_jkfw/?level=3)真实链接；前者current directory第1197/1214行列public-unlock的FAQ/规则文章。总计4个新匿名公开GET、4份HTTP200完整原始HTML；无search工具查询、quote/detail/其他业务API、private quote读取、unknown raw capture、ABC失败路径重试。TLS、公网DNS/numeric socket/peer、connect5/read10/wall30、2MiB、无redirect/proxy/auth/cookies/retry保持，host完成后最小间隔5.110260秒。没有执行HTML/JS登录或收藏代码。

| 新官方原件 | 原字节size / SHA256 | 本次内容 |
| --- | --- | --- |
| 柜台市场服务目录 | 88913 / `ff19204b78acae06863287c07127ef78ff02522a35fff4abf4291cc200a9bfbf` | 正式公开链接到柜台FAQ与规则 |
| 接口服务目录 | 86650 / `37559efa6229cba5193252a12e2289972a94e6fe950c35cd2b1b6119b1430a92` | 仅列市场成员系统直连指南；未跟进不同服务 |
| [柜台交易常见问题汇总](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_gtscfw_ath/202307/t20230716_852972564.html) | 26056 / `d0e596e3b014b1ece0dab378db1f0077a6ef59199a28dc1b57d97eee0e9b7265` | main body有柜台报价解释，页面发布日期2008-10-14 |
| [债券柜台交易结算业务规则](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_gtscfw_ath/202307/t20230716_852970896.html) | 23972 / `29cabb01727a4ae94f1f25e35b7195096d5244c697f904b1d06bb59c2393e1e6` | 发布日期2002-04-04，main body空，仅.doc附件入口；未读取附件 |

FAQ第308行明确给出“未特别注明”条件下的百元面值基础；第313–314行解释应计利息和全价，并将投资者买入/卖出默认为全价；第315行把报价时间定义为承办银行发布该债券买卖报价的时间。第318–322行描述按银行/券码/交易类型查看当日现券和新券报价，由承办银行实时发布/修改，差异以营业网点挂牌价为准。这是直接官方柜台报价产品规则，未借用其他估值/指数产品单位或一般市场惯例。

候选binding链是：本次公开导航/柜台服务目录 → FAQ明确描述现券买卖/新券发售同产品报价范围 → 既有exact quote HTML中 `sellDirtyPrice`/`buyDirtyPrice` 对应投资者全价列，`curTimeStr` 对应“报价时间”（旧原件 `45067cf0...` 第298–300/662–666行）；其第170–190行AJAX直接映射固定 `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` 及cashBondList/newIssueBondList。FAQ发表于2008年并未列camelCase字段，这两点本身不要求重新发布，也不否定当前官方导航继续提供的稳定产品定义。分母条款“未特别注明”前提已具体检查：完整36666字节 quote HTML/inline-JS及现金表头/渲染中，未见其他明确价格基础或特别单位说明；相关literal term counts见机器证据。**S05-R03_CLOSURE_CANDIDATE和S05-R06A_CLOSURE_CANDIDATE应由fresh独立复核裁定这一组合证明的exact applicability；本包不提前宣布closed。** URL中的202307迁移路径不是发布日期，抓取日也不是规则生效日。

| 准则 | 当前业务结论 | 分类 |
| --- | --- | --- |
| S05-R03 / price denominator / per100 | 新产品规则支持；exact applicability待独立复核 | REQUIRED_BLOCKING |
| S05-R04 / quote currency | UNKNOWN | REQUIRED_BLOCKING |
| S05-R05A / every row business date | UNKNOWN_NULL_ONLY_OBSERVED | REQUIRED_BLOCKING |
| S05-R05B / requested quotationDate binding | NOT_PROVEN | REQUIRED_BLOCKING |
| S05-R06A / curTimeStr exact event | 新产品规则支持；exact applicability待独立复核 | REQUIRED_BLOCKING |
| S05-R06B / source timezone / date-time combination | TIME_ONLY_UNZONED | REQUIRED_BLOCKING |
| S05-R07A / empty cashBondList meaning | UNKNOWN | REQUIRED_BLOCKING |
| S05-R07B / one-sided quote representation | UNKNOWN | REQUIRED_BLOCKING |
| S05-R07C / suspension / unavailable state | UNKNOWN | REQUIRED_BLOCKING |
| S05-R07D / stale / previous quote behavior | UNKNOWN | REQUIRED_BLOCKING |
| S05-R08 / sufficient real normal publication cycles | QUALIFIED_CYCLES_0 | REQUIRED_BLOCKING |
| S05-R09 / holiday / non-trading-day response behavior | UNKNOWN | REQUIRED_BLOCKING |

FAQ的“当日”产品描述不证明请求quotationDate与每个返回行绑定；“实时”描述不证明本次或多个真正正常周期，也不是数值更新频率/SLA或FRESH保证；营业网点差异声明不定义server旧报价/缓存/陈旧状态。218行quotationDate/quotationDateStr等NULL的既有结构观察保持。`curTimeStr` representation仍TIME_ONLY_UNZONED，未得到timezone/行date，不拼完整datetime，lag NOT_EVALUATED。CNY/单侧0/空cash/暂停/holiday均无新exact定义。

本波4 GET上限已到，明确新附件lead `P020230716044629091995.doc`只记录为未读，不继续递归或无限查询；相关文章推荐不作为本文章规则正文。没有提出live quote probe：本次首先需要文档适用性复核，随意新报价不能证明这些合同或制造正常周期。所有12必需项仍保留REQUIRED_BLOCKING，10项没有新的具体合同，2项只待候选binding评估。

完整URL/path/hash/capture UTC/line/byte/range-SHA及候选链见[机器矩阵](SOURCE05-wave7-business-assessment-20261014.json)引用的外部official-new-contract-inspection。53 frozen blobs核对，backend/frontend/.gpt-codex与manifest无改；本波docs-only不运行full backend。schema/BodyStore/source/017均不准入，accepted quotes/calculation inputs0，scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。
