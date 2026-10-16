# 基金业务 Wave 2：公开 EID 机制、独立召回与精确覆盖缺口

**FUND_BUSINESS = PARTIAL；SOURCE-02 = NOT_PASS；COMPLETE_TARGET_CANDIDATE_GENERATION_PROOF = NOT_ESTABLISHED。** 起点 `4cc99760f171072368fcfbf7fe246827939eff7e`。本包取得当前公开 EID 页面、脚本、查询元数据、精确代码身份与一个 XBRL 正文实例，独立重算已知 39 个目标的召回。完整 S&P500、Nasdaq100、合计 target 和 required OTC share 数量仍为 `UNKNOWN`；39/78 只表示继承的法律已证明子集。本包没有扩大下载 14,096 份合同，没有实现或设计运行时基础设施。fresh exact-Work-SHA 独立准确性审查由主控安排。

固定 anchor 仍是证监会《公募基金产品索引（截至20260630）》14,170 个唯一主码，原 XLSX SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。cutoff `2026-06-30`、official issue `2026-07-19`、web PubDate/generated `2026-08-22 19:47:19` 分开保存。索引只承担 universe anchor，名称不承担法律 target 分类。

## 当前公开机制取得了什么

原始 URL、UTC 起止时间、状态、字节数和 SHA256 均在[机器包](FUND-BUSINESS-WAVE2-20261016.json) `capture_receipts`；原始与派生证据在 `D:\Asset Manage\business-closure-wave2-evidence-20261016\fund`。`mechanism_audit` 保存逐入口结论、适用限制和八种 hidden 风险的具体测试。

| 公开机制 | 已取得的代码级能力 | 不能据此推出的结论 |
| --- | --- | --- |
| [基金首页](http://eid.csrc.gov.cn/fund/disclose/index.html)、当前 `index.js`、主体信息模板 | 首页导航和基金查询；主体信息实为管理人/托管人 | 不能将主体信息当作基金→指数 corpus。全站 `/fund` 仍用脚本转至该页面 |
| `fundCodeList.do`，公开 autocomplete POST `q` | 当前 fullName/share-display、code、fundId；名称可检索 | 没有总量、分页、cutoff、历史名、前身或转换覆盖承诺；关系词命中的是名称 |
| `validate_fund.do` → `fund_detail_search.do` | 精确代码→身份 ID→正式名称、主码、类别、管理人、合同日期和披露链接 | 没有暴露 target index/目标 ETF 外键；当前身份不等于历史完整关系 |
| `advanced_search_report.do` | fundType/reportType/year/manager/code/**fundShortName**/上传日期筛选，返回披露 ID、名称、日期 | 查询与响应没有公开 target/ETF/feeder/投资策略正文检索字段 |
| `advanced_search_xbrl.do` | 同类身份条件，报告类型参数为 `reportTypeCode`，可定位 XBRL 实例 | HTML 的 `name=keyWord` 控件仍由 JS 取 `id=fundShortName` 并提交 `fundShortName`；不是全文检索 |
| 实例→官方 XBRL HTML | `019736`/2026 中报返回实例 `23582670`，官方 302 Location 的独立请求取得 727,851 字节完整 HTML，含 `tabItem1_explain` 产品说明 | 单份正文可搜索，不等于所有 fixed codes 的可检索法律 corpus。原 scaffold 将非200记为通用非成功，302本身不表示访问失败或不存在；无自动跳转、重试 |
| [当前 XBRL 框架](http://eid.csrc.gov.cn/fund-xbrl/TaxonomyFrameworkOverview.htm)及20260309模板 | 年/中报目标基金名称/主码 `2607/2608`、目标产品 `2616–2619`；自身目标/策略/基准 `0035/0041/0062`；概要另有范围 `0039` | 模板定义了报告内字段，未提供已填充的全码关系数据、全文查询或历史完整性。DOC piece-table 文本 hash 是派生 hash |

无条件 2026 中报**首屏**报告总量为 14,004，返回20行。这是 report-row count，不是 fixed primary-code intersection；本包没有遍历该全目录，也不把 `14,170−14,004` 当作 missing identity 数。FOF 长度3，未绕过 autocomplete 的 `minLength=4`；通过允许短输入的 report-name UI 做一次首屏合同探测，20/580行，不冒充完整 FOF 集合。其余所有用户指定关系词均按允许的 fullname 控件查询。

代码小样本给出具体边界：`017030` 和 `017028` 均映射 `fundId=11945`，详情原始字节相同且显示主码017028；目标 ETF159612 则映射11143。`017028→159612` 的法律联接边继续依据既有 cutoff 法律文件，不能由两个名字/ID推导。`018475` 正式名称含QDII，但 EID 类别是“基金中基金（FOF）”，再次说明6020–6050不能代表全部法律QDII；没有扩大统计全国QDII。

本轮另外核对[证监会2021年第2号《指数基金指引》](https://www.csrc.gov.cn/csrc/c101877/c1415875/content.shtml)四页原件：所审规则要求法律文件的投资策略及招募说明书中的指数信息，未提供“每个基金名称必须出现指定指数 literal token”的保证。本结论只针对该已审规则，未声称所有其他命名规范都不存在。

## 新方法与 controls

候选生成先于 controls 比较，未手工加入任何已知目标代码：

1. 当前 report UI 跨全部 fundType、2026中报，分别查询13个指定同义词及3个宽别名，逐页20行核对全部实际结果；简称候选70。
2. 当前 fullname/share-display UI 查询全部符合4字符门槛的指定 target 同义词及关系词。**只有 target同义词 query 的 fixed码集合**进入目标候选；其 fullname候选40。宽关系词库存只表示发现了名称，不整体冒充target候选。
3. 两条独立名称方法精确连接 fixed主码，并集70，再以继承的74份cutoff法律事实分类和测试。关键词、当前类别和混合benchmark均不直接定target。

13个同义词：`S&P 500`、`S&P500`、`S&P-500`、`标普500`、`标普 500`、`Nasdaq 100`、`NASDAQ100`、`NASDAQ-100`、`Nasdaq-100`、`纳斯达克100`、`纳斯达克 100`、`纳指100`、`纳指 100`。宽别名为`标普/纳斯达克/纳指`。关系词为`标的指数/跟踪指数/目标指数/目标ETF/目标 ETF/ETF联接/ETF 联接/联接基金/指数基金/指数证券投资基金/FOF/QDII`。逐请求原始条件、分页、计数与hash见[query coverage](FUND-BUSINESS-WAVE2-20261016-query-coverage.csv)。

| 控制/对账 | 精确结果 |
| --- | ---: |
| 已知target，report方法独立召回 | 39/39 |
| 已知target，fullname方法独立召回 | 39/39 |
| 已知target，并集召回 | 39/39 |
| 已知35 non-target，被新候选召回 | 31/35 |
| 35个non-target法律排除仍保留 | 35/35 |
| fixed主码 | 14,170 |
| old308 / 新候选 | 308 / 70 |
| both / old-only / new-only | 70 / 238 / 0 |
| old unresolved recalled | 0 |
| resolved target / non-target / still unresolved | 39 / 35 / 234 |

四个未被新目标名称方法召回的negative是`007896/012535/018475/159202`，它们的法律排除未撤销。等权、行业变体、主动目标和混合比较基准等false positives继续由法律规则排除。见[74条controls](FUND-BUSINESS-WAVE2-20261016-controls.csv)和[308条逐码对账](FUND-BUSINESS-WAVE2-20261016-reconciliation.csv)。39/39只证明对已知controls的召回，不能证明未知hidden targets不存在。

## 唯一 target corpus blocker 的精确分层

`FUND-TARGET-CORPUS-GAP-001`仍未关闭。新[14,170行覆盖矩阵](FUND-BUSINESS-WAVE2-20261016-target-coverage.csv)将未审14,096个主码分成可复核类别：

| coverage class | 数量 | 其中old unresolved | 其中不在old308 |
| --- | ---: | ---: | ---: |
| `LEGAL_TARGET_RELATION_REVIEWED`，继承法律已审 | 74 | 0 | 0 |
| `UNREVIEWED_RELATION_CURRENT_NAME_OBSERVED` | 2,908 | 208 | 2,700 |
| `UNREVIEWED_RELATION_NO_MATCH_IN_CAPTURED_CURRENT_NAME_QUERIES` | 11,188 | 26 | 11,162 |
| 合计 | 14,170 | 234 | 13,862 |

当前fullname/关系词查询命中2,979个fixed码，其中71个有继承法律事实；其他3个法律已审negative没有命中这些名称库存。2,908与11,188仅按**本次名称库存是否观察到**分层，不是官方基金类型分类，也不是法律正文不存在的判断。

两类都可能在法律名称以外隐藏目标：正文投资关系、只出现目标ETF code、历史改名/转型、前身/主份额绑定、listed ETF与联接主码分离、报告豁免或省略。单份XBRL正文和模板字段存在，尚未解决**全码实例覆盖、公开跨文档关系检索和历史/省略报告处理**三个条件。无数据/错误/访问失败均不被当作NON_TARGET；本包也未断言不存在其他官方途径。

最小closing input明确为：官方cutoff适用的逐主码关系导出，或具有完整fixed-code覆盖证明的法律正文corpus；携带自身投资目标、范围、策略、基准及法律上下文，目标基金名称/代码、目标产品说明，明确不适用值与历史身份链/省略报告处理。模板字段可作为最小payload定位，**不是填充事实**。模糊/通用字段再按候选精确取合同/招募说明书，不依据benchmark词面直接分类。随后才有条件关闭所有可隐藏target的coverage class。

## 已证明子集、份额和当前状态

S&P500已证明下界10：`007721,017028,017641,018064,050025,159612,159655,161125,513500,513650`。

Nasdaq100已证明下界29：`000834,015299,016055,016452,016532,018043,018966,019172,019441,019524,019547,019736,040046,159501,159513,159632,159659,159660,159696,159941,160213,161130,270042,513100,513110,513300,513390,513870,539001`。

完整份额总数仍UNKNOWN；完整78条已知OTC向量逐parent/share/class/currency/form/cutoff/manager/target/legal evidence继承[已审CSV](FUND-BUSINESS-20261015-known-otc-shares.csv)，hash与精确代码保存在机器包。`007721 A/C/D`、`018043 A/C/D`、`019524 A/C/I`、`019736 A/C`、`017028 A/C`及13条feeder边不删。513110仅为listed target ETF，不造OTC siblings。

11个旧USD代码`012751,012753,013425,013499,016056,016058,017642,017643,018066,040047,040048`继续保留。中报未重列不能证明终止；其cutoff有效期、零余额省略、创建/增类/转换/改名及cash/spot连续性没有在本轮重新闭合。报告本位币不替代份额币种。

known78当前状态仍为：正面25、absence0、temporary27、ineligible2、unresolved24。机器包`known78_current.groups/rows`给出全量代码分组、原检查截止日期或明确未建立日期及证据定位；没有把旧检查时间改成2026-10-16。

unresolved24：`003718,003722,007721,007722,012860,012861,012870,012871,017028,017030,017642,018043,018044,019175,019524,019525,019736,019737,022523,022525,022664,160213,161125,161130`。它们是最新known-required子集的缺口，不宣称都是最终global required。未完成global target前，不无差别重查78份额。

南方`016452/016453/021000`未重查，继承官方as-of `2026-10-15T10:58:32.612Z`的“开放申购”；A/C限10CNY自2026-07-09起，I限200CNY自2026-07-21起。既有七前置和当前证据分别继承。

PlanV12/WU014的`fixed snapshot→official QDII exact intersection→legal target/ETF/feeder`硬前置原文保留，单列`PLAN_QDII_PRECURSOR_BLOCKER = NOT_CLOSED`。最小QDII补证是fixed码的cutoff法律QDII映射；当前类别和QDII名称库存不等于该映射。本轮未因target优先而删除frozen规则，也没有要求抽象全国QDII总数。

## 验证和后续边界

79个本地单次匿名请求：78个EID HTTP请求、1个CSRC HTTPS规则原件请求。EID为单进程串行，同host end→start最小`5.100136`秒；77个HTTP200和1个官方302，302目的地另有独立HTTP200。0个NAV查询、0份新增单基金PDF（仅1份XBRL HTML及规则PDF）、0个ChinaBond quote POST。无认证、付费、TLS关闭、代理/DNS修改、WAF绕过或失败重试。HTTP字节与公开脚本观察没有TLS来源认证，**不授予生产transport/source/adapter准入**。

外部生成器可离线重验新raw哈希/大小、继承74份法律原件及文本、fixed原件、全部目标简称分页/ID、39/35 controls、old308、新14096分层、78份额唯一性、CSV/JSON一致性及66 frozen正文。DOC派生文本与官方HTTP原件严格分开。最终验证回执在外部`author-final-verification.json`。本包仅新增MD/JSON/四CSV；不修改旧证据、frozen、accepted manifest或runtime，backend tree仍`ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。未跑backend回归；1946 PASS只是历史unchanged-tree证据。

本轮无complete universe证明，因此基金业务/合同仍阻断，不能把基础设施阶段标READY。SOURCE-02/05 NOT_PASS；Transport/BodyStore NOT_ADMITTED；WU014/016/017 NOT_IMPLEMENTED，WU020 NOT_IMPLEMENTED/NOT_ELIGIBLE；scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED；Gate8/9 UNCLAIMED；server NOT_AUTHORIZED。普通commit交fresh exact独立审查，main集成仅由主控执行；本包不会启动基础设施实现。
