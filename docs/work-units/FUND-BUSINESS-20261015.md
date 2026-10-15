# 基金业务：EID target-first 法律证据与固定范围覆盖

作者包，base `86b34227271d217252a3f3ec87839359a4297e39`，分支 `fund-business-closure-20261015`。**FUND_BUSINESS = PARTIAL；SOURCE-02 = NOT_PASS。** 本包实际取得并核对74份EID完整2026中报，完成14,170行逐主码矩阵、308行历史对账、78条已知OTC法律份额的范围投影，并关闭3条南方当前状态缺口。完整S&P500、Nasdaq100、合计target及required OTC share总数继续为`UNKNOWN`。39和78均为已证明子集，不能发布为完整业务manifest。fresh exact-commit独立准确性审查待主控安排。

## 来源角色与可重复候选生成

证监会《公募基金产品索引（截至20260630）》仅承担固定universe anchor：14,170个六位主码。原XLSX SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`已重验并独立ZIP/XML解码。cutoff `2026-06-30`、official issue `2026-07-19`、web PubDate/generated `2026-08-22 19:47:19`分开保存；不要求索引自身提供QDII、target、share、NAV或current sales字段。

EID承担法律主体、目标指数、ETF/feeder及截止日报告事实；manager官网承担精确份额个人自身直销及当前状态。继续复用旧307、13条法律边、旧40管理人、39 target候选、五missing向量和82行taxonomy。单一`6020-6050` filter不再承担target completeness，也不重做全国抽象QDII总库。Plan V12/WU014中**fixed 14,170内official QDII exact intersection**的SOURCE-02 PASS门槛仍保留，未由本包删除。

本轮按已经公开暴露的EID UI查询形状，`fundType=''`跨全部类型、`reportType=FB020`、`reportYear=2026`、每页20，通过`fundShortName`依次查询九种指定同义词：`S&P 500`、`S&P500`、`标普500`、`标普 500`、`Nasdaq 100`、`NASDAQ-100`、`NASDAQ100`、`纳斯达克100`、`纳斯达克 100`。另外查宽词`标普`、`纳斯达克`及简称`纳指`，避免只凭“100/500”精确名称漏别名。

| 实际目录条件 | 完整返回量 | 证据意义 |
| --- | ---: | --- |
| 标普500 | 11 | 包含096001等权负对照，不直接判target |
| 纳斯达克100 | 27，2页 | 未含简称为“纳指”的两个主码 |
| 标普 | 36，2页 | 覆盖sector、等权、港股、A股等非目标候选 |
| 纳斯达克 | 32，2页 | 包含科技、生物科技、主动精选负对照 |
| 纳指 | 2 | 恢复159941、270042 |
| 其余七个同义词 | 各0 | 仅该名称query无命中，不是法律正文不存在证明 |

上述目录exact union为70个fixed主码，全部精确连接原XLSX，不按名称/代码大小映射或推快照后新增。各query分页总量、显示量、实际行数、页边界和唯一`uploadInfoId`已重算；[query coverage](FUND-BUSINESS-20261015-query-coverage.csv)保存完整条件、URL和raw hash。

另按公开autocomplete（UI `minLength=4`）查询同义词及`目标ETF`、`ETF联接`、`联接基金`、`指数证券投资基金`、`QDII`，保全current fullname/share-display身份语料；`ETF`和`指数型`小于该控件4字符门槛，未绕过控件调用短输入，两词在法律正文中审查。所有用户列出的关系词均纳入法律section检查。宽关系库存不被整体冒充target候选，也不以名字不同排除其中产品。autocomplete无总量/分页/历史有效期承诺，且实际省略已知D/I等份额；不能据此证明完整share或历史target universe。

## 法律筛定及历史对账

从实际目录`uploadInfoId`公开链接取得70份完整中报。再按精确代码取得旧四个negative controls `007896/012535/018475/159202`的2026中报，消除仅靠后来的官网字段判断cutoff关系的不足，共74份。逐份核对自身`§2.1`身份/主码/管理人、`§2.2`投资目标/策略/指定标的，feeder还核`§2.1.1`目标ETF代码；不能只用标题或benchmark百分比。

[机器包](FUND-BUSINESS-20261015.json)的`legal_facts`保存每份原始URL、catalog上传/送出日期、capture时间、raw SHA/size、PDF页数、物理页、精确归一化excerpt及完整section的派生hash/locator。完整PDF及逐页文本在外部私有证据目录。归一化文本hash、web工具文本hash和DOM捕获hash都不冒充官方原始字节hash。

| 固定主码筛定投影 | 数量 |
| --- | ---: |
| TARGET_S&P500，已证明子集 | 10 |
| TARGET_NASDAQ100，已证明子集 | 29 |
| NON_TARGET_PROVEN，cutoff法律正面排除 | 35 |
| UNRESOLVED_TARGET_RELATION，旧发现行尚未法律审查 | 234 |
| NOT_REVIEWED_OUTSIDE_CANDIDATE_SCOPE | 13,862 |
| 合计 | 14,170 |

35个non-target来自明确另一指数或主动投资目标。096001为S&P500等权；159529为S&P500消费精选；161126/161128是医疗保健等权/信息科技指数，不混作原S&P500。017436法律目标为纳斯达克上市股票主动精选，即使benchmark为90% Nasdaq100仍排除；007896的30% S&P500和012535的10% Nasdaq100也不升级为target。018475/159202明确为恒生互联网科技业指数。017436物理P5和新017030物理P5已渲染目核；Poppler对017436有Symbol/ArialUnicode替代字体提示，关键中文、代码、百分比和表格列可读。未声称目视核对全部PDF页。

旧307与新70：`both=69`、`old_candidate_only=238`、`new_candidate_only=1`，新码是**515450**。其新中报物理P5明确标的为标普中国A股大盘红利低波50；已按法律事实排除，未因旧307没有它而忽略。并集308：`resolved_target=39`、`resolved_non_target=35`、`still_unresolved=234`。见[逐码对账](FUND-BUSINESS-20261015-reconciliation.csv)。旧13条feeder边均在新中报重验精确ETF码；五missing均有cutoff法律原件衔接，513110仍仅为场内target ETF。

已证明S&P500主码：`007721,017028,017641,018064,050025,159612,159655,161125,513500,513650`。

已证明Nasdaq100主码：`000834,015299,016055,016452,016532,018043,018966,019172,019441,019524,019547,019736,040046,159501,159513,159632,159659,159660,159696,159941,160213,161130,270042,513100,513110,513300,513390,513870,539001`。

## 唯一剩余target覆盖缺口

**FUND-TARGET-CORPUS-GAP-001**：14,096个未读法律target关系的fixed身份（`234 + 13,862 = 14,170 − 74`）尚无具有完整覆盖语义、适用2026-06-30的官方法律正文搜索或主码→target index/ETF/feeder关系导出。已取得的report query按**简称**筛选，autocomplete按**当前全名/份额显示名**检索；均未证明能够命中法律正文中存在、名称不含上述别名的目标/隐名feeder，以及历史改名/转换/豁免报告身份。全部70目录分页完整，不能弥补这一正文关系覆盖缺口。

因此目前不能证明固定快照其余产品不会漏；也没有证明那里实际存在更多target，或公开方法不存在。[14,170行矩阵](FUND-BUSINESS-20261015-target-coverage.csv)保留用户§12全部列及原XLSX定位，13,862行明确为`NOT_REVIEWED_OUTSIDE_CANDIDATE_SCOPE`，不冒充non-target。旧11条跨类型等legal-QDII事实按原受审引用保留；target未审不撤销这些法律QDII确认。

最小关闭输入是**官方、cutoff适用且覆盖完整的主码目标关系清单**，或具历史身份与报告豁免覆盖语义的**target-sensitive法律正文corpus/search**，再做fixed精确连接及法律验证；不是再抓一次单日NAV或抽象全国QDII统计。网页命名规则检索只作discovery，未取得足以把名称搜索升级成全量法律关系保证的依据。

## 已知份额与当前状态

39个已证明target中，16个为场内ETF，23个有OTC份额/LOF场外侧。已知法律代码并集为**78条OTC**：旧82中剔除15个场内ETF记录及096001后剩66条，加入旧五missing的11条法律份额，再加入本轮新发现`017030 C/CNY`一条。16个ETF产品绝不制造A/C/USD sibling；513110仅作为target ETF。完整required OTC总数仍`UNKNOWN`。

新017030来自[国泰2026中报](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1562640)物理P5：A017028人民币/C017030人民币，C于6/30有35,890,126.46份；raw SHA256 `3dacdd3a6a5c5106e50bb09619968a149d2ab27f002d05a15ae81ab854fc96f9`。其个人自身直销/current资格未从A类转借，保持UNRESOLVED。

四向量保留：007721=A007721/C007722/D022523；018043=A018043/C018044/D022525；019524=A019524/C019525/I022664；019736=A019736/C019737，均保留既有精确CNY法律依据及新cutoff报告身份。未从财报记账币种推交易币种。

[已知OTC投影](FUND-BUSINESS-20261015-known-otc-shares.csv)逐条保存fund/share/class/currency/form/OTC/cutoff/manager/relation及current来源。中报自身身份/注释实际重列67个已知代码；11个既有法律USD代码未在本轮各自报告表重列：`012751,012753,013425,013499,016056,016058,017642,017643,018066,040047,040048`。**其既有法律身份/class/currency证据继续有效；报告未列不构成注销。** 本包未全面重审这11条的cutoff历史变更有效期，不把报告表或autocomplete当完整legal class history，不凭后续新增回写cutoff。

南方三条已知required target份额的新成功当前检查来自[管理人当前状态表](https://www.nffund.com/new/transaction-guide/product-status-and-limits.html)，捕获`2026-10-15T10:58:32.612Z`：A016452/C016453/I021000均明确“开放申购”。结合保留的精确class/CNY、个人及自身直销grant前置事实，建议三条`UNRESOLVED→CURRENTLY_AVAILABLE/OFFICIAL_CURRENT_POSITIVE`，客户标签“可申购 · 官网当前已确认”。正限额A/C为10元（7/9起），I为200元（7/21起）；限额不排除可申购。7/8原PDF中I1000仅为历史事实，未覆盖更晚当前I200。

南方完整DOM header/cells/HTML/exact URL/time、公开工具原记录及原PDF/hash/物理P2见机器包`current_status`外部绑定；其DOM/tool-record hash不是HTTP raw hash。没有空模板、失败或未找到公告推absence，没有金融登录或交易。

| 评估范围 | 正面 | absence | 临时排除 | 不适格 | 未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 旧82，同一分母仅本轮3条delta | 25 | 0 | 27 | 18 | 12 |
| 78条已知OTC子集 | 25 | 0 | 27 | 2 | 24 |

其余状态继承原观察时间，不是本轮78次fresh current check。旧15条均对应已证明target父基金，未因universe研究丢弃。南方三条已闭；旧82尚余12：`003718,003722,012860,012861,012870,012871,017028,017642,019175,160213,161125,161130`。另旧missing11条和新017030的个人自身直销/current前置未闭，共24条已知OTC未决，精确列表在JSON。两个不适格条目保留各自原理由，不外推所有USD份额不适格。

## 验证与下一波输入边界

外部证据在`D:\Asset Manage\business-first-evidence-20261015\fund`及同级`fund-south`，均仅保存公开证据与派生审计。EID本轮本地104个单次公开请求，89 GET/15 UI只读POST，104个完整HTTP200，0失败；单进程串行，同host end→start最小5.100126秒。原始HTTP观察不具TLS认证，不能授予production HTTP/source/adapter权限。未关闭TLS验证、改DNS/代理、认证或绕WAF；没有quote POST。网页工具/浏览器内部网络细节不可审计，不混入本地间隔声明。

间隔适用性：既有[wave6 exact评估](SOURCE02-wave6-exact-assessment-20261014.md)“一般host5秒/摩根30秒”，以及`SOURCE02-wave3-evidence-20261014.json`的`www.cifm.com`专属30秒下界均保留；本地104请求全部为`eid.csrc.gov.cn`，不把摩根更严格下界改成5秒，也没有把EID说成已注册生产source。ACR-014 §37“≥5秒或更严格registered source limit”不变。本次EID静态取证与已审EID证据使用相同5秒host边界，不据此宣称生产cadence/source budget合格。

`build_fund_package.py`可离线复验全部新增raw/hash/size、74 PDF页数与文本hash、原XLSX 14,170行、全部query分页、307/70/308集合、13边、78唯一share、精确current3条delta、南方前置Git blob以及66 frozen正文blob。生成器、capture脚本及输入/输出hash均绑定机器包；最终receipt为外部`author-final-verification.json`，另做CSV/JSON重读、链接/定位和`git diff --check`。

只新增本包MD/JSON/四个CSV；不改旧证据、frozen、accepted manifest、status或runtime。backend tree仍`ccccfc77c8c7a7dc78e59707830e12bdd15d677d`，未跑candidate/backend/full regression，也不把历史1946称fresh。普通commit后交独立review，不push/merge。

下一波fund合同必须保留：target完整性`UNKNOWN` gate；每个required share的class/currency/cutoff与个人自身直销/current证据；场内ETF仅为关系target；同一失败不发布部分完整manifest；NAV查询结果与法律target/current资格分离。这里没有新transport设计root或实现。

SOURCE-02/05仍NOT_PASS，Transport/BodyStore NOT_ADMITTED；WU014/016/017 NOT_IMPLEMENTED，WU020 NOT_IMPLEMENTED/NOT_ELIGIBLE；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。完成业务证据包后STOP。
