# FUND EID-FIRST Wave 3 业务证据

Base `ec3131048d2a7626c53ae630e570a26f58e62ad9`；branch `fund-eid-closure-3-20261016`。本包仅新增业务文档与证据索引，`FUND_BUSINESS=PARTIAL`，`SOURCE-02=NOT_PASS`。完整 S&P500、Nasdaq100、合计 target 和 required OTC share 数均为 `UNKNOWN`。已审 lower bound 仍为 10+29=39，known OTC union 仍为78。

机器入口：[主包](FUND-EID-WAVE3-20261016.json)、[公开查询/字段契约](FUND-EID-WAVE3-20261016-query-contract.json)、[全码 JSON 矩阵](FUND-EID-WAVE3-20261016-code-document-relation.json)、[全码 CSV 矩阵](FUND-EID-WAVE3-20261016-code-document-relation.csv)、[74控制 CSV](FUND-EID-WAVE3-20261016-controls.csv)、[39逐项关系证据及35负控](FUND-EID-WAVE3-20261016-control-relations.json)、[bulk要求](FUND-EID-WAVE3-20261016-bulk-enumeration.json)。上一轮名称查询只保留原分层，不计本轮 code-driven 召回。

## 本轮实际新增

1. 无名称条件的 `advanced_search_xbrl.do` / 2026中期索引实测返回13,999报告行，`iDisplayStart=0/20`取得两页各20行。响应含精确 `fundCode/fundId/uploadInfoId`。单次 `iDisplayLength=100` 试验仍只返回20行，原件hash与第0页相同；未继续试1000或其他放大参数。UI禁止改变页长，公开服务未承诺batch/export。
2. 已知39全部由exact-code索引进入对应cutoff HTML：38只是本轮新网络证据，019736复用上一轮实测code→XBRL原件。身份/文档控制39/39；不使用名称查询补入控制。
3. 自身法律目标及结构化ETF代码边可独立处理38/39；13条feeder中，目标ETF代码块实读12/13。016055是实际反例：其HTML没有513390或target基本块。正文关联方条款却明确给出目标ETF完整法律名称；该名称与另由exact-code513390取得的同cutoff法律身份逐字相同，在已捕获控制语料中唯一。通用严格全法律名连接后，增补法律文本fallback控制为39/39。此唯一性仅针对捕获控制语料，不是全国名称唯一性或全量完整性证明。
4. 新取一般XBRL技术指引V2.7（文档修订表2026-04-15）和官方 `ElementList20260309.zip`，明确空值/省略、分级/转型context、字段QName/父元素和report-type分类差异。没有把模板编号存在升级为所有基金实际字段覆盖。
5. 新读CSRC现站《公开募集证券投资基金信息披露管理办法》合并文本，页面自述2019年第158号令、2020年第166号令修订。所审第3条列EID为规定网站；第19条存在合同生效不足两个月可不编当期定期报告的豁免；第27条明确管理人/托管人报送EID。单个缺报告代码是否适用豁免仍为UNKNOWN。2026年新定期报告格式准则的两条搜索lead原页均timeout，停止该路径，仅保存discovery，不将摘要中的生效日作为已审规则事实。

## 查询模型与能力边界

公开代码验证为 `POST validate_fund.do`，参数 `cFundCode=六位代码`，返回fundId。详情 `fund_detail_search.do?cFundCode=<fundId>` 的参数名并不代表此处接受主代码。继承样本017028与017030均对应11945，详情主码017028；159612对应11143。该样本不证明全部份额/历史代码映射。

普通披露catalog使用 `advanced_search_report.do` / `reportType`；XBRL catalog使用 `advanced_search_xbrl.do` / `reportTypeCode`。两者使用 `aoData`、20行页、代码、年度、报告类型、管理人、简称及上传日期筛选。已观察metadata只有报告/身份信息，没有target index、targetETF外键、投资策略全文或历史法律身份集合。`indexXbrlData.json`只是首页近期披露缓存，没有固定全集或完整游标契约。

查询返回的uploadInfoId进入 `instance_html_view.do`，实测302至同host官方HTML路径后单独取原件。没有猜XML文件名、提交平台、内部service或未知隐藏端点。原件HTML提供具名锚点及中文标签表格；未取得这些实例的raw XBRL QName payload，也未建立跨文档字段检索接口。

普通catalog已公开招募说明书FA010010、更新FA010030、合同FA020010/020020、概要FA010070/010080、年度FB010、中期FB020、季度FB030、临时FC及转型/合并FC050等类型；XBRL类型目录是其中子集，不假定同一覆盖。metadata的 `classificationCode` 为空不代表没有法律QDII/target/feeder关系。全部精确类型字典、查询参数、响应字段、原件定位见查询契约。

本轮13,999为XBRL报告行，上轮14,004为普通PDF catalog报告行，文档库/格式和capture时间均不同。均未证明唯一fixed身份数，不能差算“缺171/166只基金”，也不合并为同一页集。

## 字段适用性、缺失和cutoff

| 字段 | 已审文档位置/适用边界 | 缺失与法律分类限制 |
| --- | --- | --- |
|0035 / 0041 / 0062|年/中报2.2自身目标、策略、比较基准；概要也有相应字段|基准在模板标若有；策略可概述。必须结合跟踪目标/策略与指定指数，不能只凭benchmark提及。|
|0039|概要投资范围；所审年/中报2.2没有该编号|年/中报缺0039是schema差异；概要版本须证明cutoff适用。指数产品概要要求说明标的指数，不代表每个fixed身份已取得概要。|
|2607 / 2608|年/中报2.1.1目标基金全名/主码，脚注主要适用于ETF联接|直接ETF/指数/FOF可能没有该块；缺字段不排除target；016055实证缺代码块。|
|2616–2619|年/中报2.2.1目标产品目标/策略/基准/风险，主要用于ETF联接|泛化/缺失时需要法律全文或独立exactETF文件。不能以持仓或基金名称替代法律边。|

官方元素清单10个选定字段均为 `stringItemType`、`cfid-fgi`。派生记录给出“元素列表”精确行号、QName、标签、父元素、法规引用。下载文件名为20260309，但内部“说明!A1”仍为20180102，引用名称也保留历史表述；不以旧表头推导当前法律效力或完整适用期。

一般指引明确数值0须填0；报表横线/省略时实例元素可不出现，空元素也不要求发出。QDII不适用附注可省略。分级份额和转型前后须区分context，部分普通/合并context反映共享数据；前后端交易代码0014/0015与普通/分级代码0012不同。故空字段不等于non-target、合并context不等于全份额、当前基金类型也不等于cutoff legalQDII全集。报告期内新生效或转型的起止日期须取实际日期；`reportYear=2026`本身不能证明cutoff连续性。

## 全码矩阵与分层对账

矩阵按fixed XLSX精确六位主码连接，共14,170唯一行，含用户指定全部字段；布尔语义使用TRUE/FALSE/UNKNOWN。没有观测不赋FALSE，snapshot名称与当前EID名称分开。`eid_identity_resolved`只计无名称catalog/精确验证的code↔fundId绑定；已审法律PDF的cutoff身份另列，不用autocomplete名称响应补身份数。

| 指标 | 本包实际值 |
| --- | ---: |
|code-driven EID身份绑定|81 / 14,170|
|EID身份未闭合|14,089|
|已审cutoff target-sensitive法律语料|74 / 14,170，继承39target+35negative|
|code驱动HTML控制字段已读|39，38fresh+1 inherited|
|原Group A|2,908；本轮4个code身份metadata可见，新增法律分类0|
|原Group B|11,188；本轮36个code身份metadata可见，新增法律分类0|
|remaining possible target unknown|14,096|

coverage partition为：`RELATION_PROVEN_TARGET=39`、`RELATION_PROVEN_NON_TARGET=35`、`NO_TARGET_SENSITIVE_DOCUMENT_COVERAGE=40`、`IDENTITY_UNRESOLVED=14,056`，合计14,170。该partition以已审关系优先；其中“IDENTITY_UNRESOLVED”不是全矩阵identity字段UNKNOWN总数，后者还包括部分已审法律non-target但未取得EID fundId的身份。原74/2908/11188分层不变。

35个负控保留原件hash、cutoff法律条款和排除规则，离线检查分类未变。本轮没有把它们写成35次fresh code机制网络验证。39每只记录实际机制、取得时点、代码/target代码、正文位置及独立ETF控制；无仅靠名称召回或硬编码ETF边的控制补数。016055的严格全法律名fallback单列，可审查两份原件、完整名称及明确目标ETF法律标签。

body-only、ETF-code-only、字段缺失/泛化、名称不含指数、历史改名/转型、报告豁免/未读/不可访问、跨类型法律QDII等隐藏target类别仍未在fixed全集关闭。控制39/39仅说明有限机制控制成功，不能把未执行全量发现的输入known39当成完整候选生成。

## Bulk execution停止与最小后续输入

20行页长下，13,999报告行完整metadata至少700次请求；当前只有2个不同页，100参数重复第0页不算新增页，尚需698次。仅699个5.1秒页间间隔已需3,564.9秒（59.4分钟），另加响应时间。该路径超出本轮120研究上限，未执行剩余页。

正文额外请求必须另算。若13,999行全部为不同文档且均采用已观察的302+HTML双请求路径，则还需27,998次文档请求；实际distinct document数、直接200情形、历史/豁免/冲突fallback及失败量尚UNKNOWN。700页metadata永远不自动闭合正文关系。逐14,170 code验证亦未执行。详细条件、用途、terms状态、节流成本和更好官方批量输入见bulk要求。

最小优选输入仍是官方可下载的code-bound身份/完整关系/XBRL corpus及历史/豁免覆盖说明；若官方只提供分页，则需要后续明确有界bulk方案和source-use条件，不能自动扩cap。本轮公开免费披露规则不等于recurring automation/retention生产授权；没有新增明确source prohibition，也没有生产SOURCE准入。

## QDII、份额与当前状态

Plan V12 fixed→official legalQDII exact intersection硬前置原文保留，`QDII precursor=NOT_CLOSED`。基金类型字典随report type不同，FOF等跨类法律QDII及继承11份法律QDII事实只证明相应身份，不能给全14,170 membership。target全局覆盖也未完成，因此不是 `PLAN_V12_QDII_PRECURSOR_ONLY_BLOCKER`。

known78精确份额/class/currency/form和历史受审11USD继续继承。新code驱动HTML的自身身份/份额附注交叉核对覆盖78：65代码在本轮fresh正文显式重列，另2在继承019736 HTML重列，11旧USD未重列仍UNKNOWN；无新增未对账份额代码候选。报告局部附注确有“仅列示人民币交易代码”或零余额美元现钞未列统计的说明，机器包逐parent保存原文定位。它们不能证明11USD终止，也不能证明全部历史/币种/现钞现汇份额向量完整。required share exact count仍UNKNOWN，known78不升级为最终全集。

当前25positive/0absence/27temporary/2ineligible/24unresolved及每行原检查时点全部原样继承。南方016452/016453/021000未重查，也未把旧日期写成2026-10-16；本轮没有manager官网或known78泛查current请求。

EID法律/身份优先research在frozen MD09下已允许。root source-role memo的精确Git blob及行号纳入机器包。BCR002允许法律文件提供明确current positive事实，但MD05表/MD09继续要求manager自身直销/当前渠道证据。候选只建议未来在明确等价证据后，窄化允许EID manager-authored current公告优先、缺口走manager fallback；本轮未证明current完整等价，建议暂不改frozen，候选NOT_APPROVED/NOT_APPLIED。

## 证据、验证与治理边界

外部原件、网络收据、离线工具及派生文本位于 `D:\Asset Manage\business-closure-wave3-evidence-20261016\fund`，raw、tooltext、derivatives分开。新官方register分别记录URL/owner/document/date/capture/hash/locator/classification/limits；发布日期未知保持UNKNOWN，修订日期/filename不替代publication。

EID恰120次串行匿名请求，end→start最小5.100035秒，捕获29,632,948字节；82个200、38个已披露302。额外CSRC法律声明一次301停止、管理办法一次HTTPS200；两个新规则lead的web timeout停止。无重试、自动重定向、认证/EKey/cookie/session绕过、WAF/TLS绕过、NAV、manager、current重查或ABC quote动作。

本机及捆绑Python均无jsonschema库，未安装依赖；本包按声明schema实际使用的全部关键字做离线检查，拒绝未支持关键字，不声称执行完整第三方JSON-Schema标准验证器。最初模块缺失尝试及修正记录另存verification-attempts.json。

author离线验证检查新/继承raw哈希、XLSX独立解析14,170唯一主码、CSV/JSON/schema/partition一致、39控制及严格名称fallback、35负控、78/11USD/南方旧时间、文件链接、66冻结正文、组件tree及git diff。回执在外部 `author-final-verification.json`；它是author验证，不替代fresh独立review。backend仍`ccccfc77c8c7a7dc78e59707830e12bdd15d677d`，未跑full regression；历史1946 PASS只属该unchanged tree。

普通commit后交exact Work fresh独立审查，main集成由root执行。起点gitfetch的初次403/API seal保留；root后来以既有gh凭据做单命令credential helper的gitfetch成功，local/origin/FETCH_HEAD仍Base，机器包绑定该新增不可变收据。author不执行Git网络。

冻结66、旧证据包、status、accepted manifest、backend/frontend/ops和`.gpt-codex`不改。SOURCE-02/05 NOT_PASS；Transport/BodyStore NOT_ADMITTED；WU014/016/017未实现、WU020未实现且不具备条件；scheduler/cleanup DISABLED；Figma WU031..038 HOLD；Release/Deployment NOT_PASSED；Gate8/9 UNCLAIMED；server NOT_AUTHORIZED。基金合同仍未ready，基础设施阶段仍NOT_READY，本轮不实现基础设施。
