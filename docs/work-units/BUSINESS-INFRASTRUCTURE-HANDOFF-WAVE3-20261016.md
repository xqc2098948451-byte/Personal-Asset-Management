# BUSINESS CLOSURE WAVE3 — EID-first业务交接

Base `ec3131048d2a7626c53ae630e570a26f58e62ad9`。本版前瞻补充[Wave2交接](BUSINESS-INFRASTRUCTURE-HANDOFF-20261016.md)，保留旧正文与其历史时点。只更新业务证据、输入/输出和未决边界，不建立transport设计或实现root。作者正文待fresh exact-Work独立准确性审查；后续review index绑定回执，作者时点pending措辞不改。

**FUND_BUSINESS=PARTIAL；BOND_BUSINESS=PARTIAL；SEMANTICS_READY=NO；IMPLEMENTABLE_SOURCE_PATH=NO；INFRASTRUCTURE_PHASE=NOT_READY。** 本轮完成A–P、审查、普通docs集成和final seal后STOP。

## 基金：EID-first与代码驱动发现

CSRC固定索引只作14,170主码anchor；cutoff2026-06-30、official issue2026-07-19、web generated/PubDate2026-08-22 19:47:19分别保留，不补网页时区。EID优先承担实际已支持的法律身份、合同、招募、概要、target/ETF/feeder、份额、币种和变更披露研究。管理人官网仅作特定缺口fallback，但不删除冻结规则仍强制的manager-own-direct/current渠道证据。

[基金主包](FUND-EID-WAVE3-20261016.json)和[查询契约](FUND-EID-WAVE3-20261016-query-contract.json)证明了exact-code→身份/披露索引→实例HTML路径；fundId、主码、display/share code分开，代码验证与详情参数的含义不能混同。当前catalog有分页及报告类型过滤，不是已获得跨文档target关系数据集或全文检索接口。

本轮无名称XBRL中期catalog实测13,999报告行；两个不同20行页，单次100页长试验被服务端夹为20，未继续放大。旧14,004为另一普通PDF catalog和捕获时点，不能差算缺失基金或合并为同一集合。39个控制均由代码路径取得文档，38本轮新取、019736继承原件。结构化关系38/39、feeder代码边12/13；016055须以正文明确标作目标ETF的完整法律名，与独立exact-code513390同cutoff法律身份精确连接。此fallback在控制语料内唯一，不推全国名称唯一，也不靠旧硬编码edge或名称搜索补回。

[全码矩阵](FUND-EID-WAVE3-20261016-code-document-relation.csv)保留14,170唯一主码及用户指定字段，FALSE/UNKNOWN不混同。EID代码身份81/14,170；已审cutoff法律关系语料74/14,170。原2,908类新增4个身份metadata、原11,188类新增36个，均未新增法律分类；14,096仍可能隐藏target。identity未知总数与按已审关系优先的coverage partition分开，不能把已审法律身份等同于已得到EID fundId。

全量target completeness必须证明固定代码身份覆盖、cutoff适用的target-sensitive corpus、known39全部正确召回及法律分类、历史改名/转型/主份额关系与报告缺失处理，且剩余可能隐藏target的未覆盖类为0。模板字段存在、39控制成功、名称库存或一份报告缺字段均不能替代该证明。

官方技术指引允许特定空值/横线元素省略，并区分分级/转型context；所审管理办法存在新生效基金可不编当期定期报告的条款。缺字段、缺中报和缺目标代码不能直接NON_TARGET，单只缺报告是否适用法定豁免也未自动确定。元素清单文件名与内部历史表头、所审规则版本和未读2026新准则lead分别记录，不把搜索摘要当正文。

[BULK_ENUMERATION_REQUIREMENT](FUND-EID-WAVE3-20261016-bulk-enumeration.json)记录20行分页至少700次metadata请求、已2个不同页及剩698页；正文、历史/豁免和冲突fallback另算。按已观察双请求文档路径展开13,999份报告的27,998次正文请求只是条件估计，distinct文档数和完整工作量仍未知。预设120是本轮研究执行上限，不是用户原文硬阈值或官方许可。不得自动开展逐14,170代码/全部正文bulk；优先请求可证明等价覆盖的官方代码级关系导出或另行审查有限批量范围、terms和负载。

## 基金合同与冻结source-role边界

完整SP500/Nasdaq100/total target和required OTC count仍UNKNOWN；39目标和78份额是已证明子集。[known78向量](FUND-BUSINESS-20261015-known-otc-shares.csv)保留parent/share/class/currency/form/manager/target/cutoff和原证据。11旧USD未在本轮报告重列不作终止，creation/addition/conversion/rename及cutoff连续性缺口仍明确；513110只为listed ETF，不造OTC sibling。

本轮current检查0；known78的25positive/0absence/27temporary/2ineligible/24unresolved及原offset/as-of继承。南方016452/016453/021000不重查；官方时点仍2026-10-15T10:58:32.612Z，A/C10CNY自7/9、I200CNY自7/21。机制研究日期不得成为新current证明。

EID中的管理人正式法律披露可证明其中实际写明的份额、限制、有效期和适用渠道；同一正式披露不重复向管理人下载。它不自动证明管理人自身直销运营、完整当前公告覆盖或后来无冲突。冻结MD05/MD09及BCR002的自身直销/当前检查前提仍保留；任何EID_SOURCE_ROLE_CHANGE_CANDIDATE只是未批准、未应用的最小候选，不是已改来源优先级。PlanV12 official-QDII exact precursor仍单独NOT_CLOSED；当前也不是仅剩该前置阻断。

未来规范化输入仍须exact share/class/currency、有限正Decimal NAV、真实nav_date、适用时published_at、独立fetched_at/source/version/calendar/provenance。report_date不是实时持仓日，重抓旧NAV不推进数据日期。完整target/share/current scope未验证前，不发布完整基金manifest或用partial替换最后接受版本。

## 债券：静态路径收束与受限链暂停

[新债券包](BOND-STATIC-WAVE3-20261016.json)前瞻取代旧8项未读图片lead。exact官方图本轮HEAD1/GET1成功、无redirect/retry，8,780,210bytes、3126×22536，SHA256 `ec825817d5261fa2de6ef61458b1988e4f6c9ea59a735a55d0507e345c141ee2`。母页发布时间、图内教育宣传日期、截至2025-08末机构数、示意UI日期2025-08-22、文件名和Last-Modified分开。完整视觉阅读只支持正规渠道、报价方式/查询、投资者买卖方向和余额核对等教育概念；未转录示意报价作运营数据，不据此给API日期/时区/异常保证。

9主项仍未闭合：8项`PUBLIC_DBIW_CONTRACT_NOT_ESTABLISHED_AFTER_BOUNDED_STATIC_AUDIT`，R08仍`OBSERVATION_REQUIRED_FOR_FINAL_CONFIRMATION`。[逐项表](BOND-STATIC-WAVE3-20261016-matrix.csv)和[八项日志](BOND-STATIC-WAVE3-20261016-exhaustion.json)分别记录classification_scope、document_existence=NOT_DETERMINED、静态穷尽范围、是否仍需观察及semantics_closed。static_exhausted YES仅表示当前有界known eligible路径已审，没有具体尚未读lead；不声称全网规范不存在，也不把访问失败当负面证明。

历史发送规范被命名不证明其现行public dbiw适用，成员专线/XML领取限制也不能桥接公众API。R05B普遍逐行日期保证及例外、R06B精确字段时区需来源保证或可独立核实的官方同事件佐证；仅增加报价样本不足。其他观察项仍是未来条件证据，不表示本轮获准执行。缺事件/date/zone/status佐证保持INCONCLUSIVE，hash/price/fetched_at变化不算正常周期。qualified cycles=0。

[领域/观察delta](BOND-STATIC-WAVE3-20261016-domain-observation-delta.json)继承requested_date、row_business_date、publication_time、publication_timezone、fetched_at五字段分离和TIME_ONLY_UNZONED/NOT_ESTABLISHED原因。Side/quote/freshness enum存在不表示raw mapping已证实；空envelope不合成逐券零价/暂停。strict-v1仅ADMITTED_EXACT_V1_STRUCTURE_ONLY，55keys/types/null/安全边界不扩张；issuerAcct不进入业务身份、计算、展示或provenance。结构准入不授予网络、存储或source准入。

## 条款与替代源：候选不等于合法实施路径

用户曾签约且未正式解约的事实继承，[条款执行矩阵](BOND-STATIC-WAVE3-20261016-terms-enforcement.json)继续APPLICABLE_RESTRICTION_FOUND。现有Project材料未确立银行书面授权，核查范围不含账户、私信和外部合同档案，也不声称全世界不存在授权。UDR005原残余风险接受保留，不能override适用的ABC3.2.7限制；不重复问风险接受，不代联系银行。

ABC报价获取/复制/加工/normalization/运营snapshot/raw BodyStore/轮询/历史扫描/私有raw读取重放/发布分发继续WITHHELD，执行均0。普通官方规则、法律文本、获准教育图和不调用业务action的HTML/JS研究可继续；这不把限制推广成ChinaBond所有匿名静态阅读禁令。

[四个替代源候选](BOND-STATIC-WAVE3-20261016-alternative-candidates.json)逐项记录owner/official/scope/五类/价格与买卖方向/terms/automation/auth/cost/date/freshness/coverage/migration。CFETS机构许可、上交所许可行情、中债曲线指数辅助参考及工行受阻lead均未同时证明冻结需求覆盖和本项目自动化权利。0可立即实施、0采纳，正式PROTECTED_SOURCE_CHANGE_CANDIDATE条件未满足；研究影响材料不等于获批换源。五类仍为国债/地方债/国开/农发/进出口，核心ABC零售柜台价格不能由其他场所成交价或参考指标默换。

## 共同发布语义与停止边界

只继承V15/V12的共同合同：transport success、source semantic success、snapshot publication success分开；完整验证/发布链成功才推进规定source业务成功，真实source date才推进数据日期。失败保留last-good完整snapshot与原日期，missing不当0，partial/conflict/unknown不覆盖旧接受版本；历史只追加revision/amendment，retention/pin/backup/BodyStore独立准入不放宽。

Refresh初值仅继承Asia/Shanghai08:00:00–19:00:00 inclusive、min3600s、同local date/hour最多一次、max12/day、enabled=false；fund/bond独立config/state/budget/Retry-After/metrics，分页每实际请求消费机会。该未来runtime输入不等于本轮研究预算或业务freshness，新算法/实现/设计root均未创建。

Fund contract ready NO；Bond semantics ready NO；legally implementable selected bond path NO；稳定表示未知不等于业务READY。SOURCE02/05 NOT_PASS、Transport/BodyStore NOT_ADMITTED、WU014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；scheduler/cleanup DISABLED、Figma PENDING/WU031..038 HOLD、Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED、Server NOT_AUTHORIZED。最终main/remote/clean/frozen由外部final seal绑定，完整返回见[A–P](BUSINESS-CLOSURE-WAVE3-RETURN-20261016.md)。本轮普通受审文档集成后STOP。
