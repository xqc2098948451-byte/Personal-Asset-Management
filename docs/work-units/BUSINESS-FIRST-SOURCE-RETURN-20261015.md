# BUSINESS-FIRST SOURCE CLOSURE — A–N 返回

本轮只完成业务证据、领域合同、fresh独立准确性审查及普通文档集成后STOP。作者版review状态/最后main绑定以随后发布索引和外部seal为准；本文不自指一个尚未产生的最终commit。完整结构记录：[A–N JSON](BUSINESS-FIRST-SOURCE-RETURN-20261015.json)。

**FUND_BUSINESS = PARTIAL；BOND_BUSINESS = PARTIAL；INFRASTRUCTURE_PHASE = NOT_READY。** 未建立新transport实现或设计root，未修复/重跑历史STOP根，未发真实ChinaBond quote POST，未实现WU014/016/017/020或激活scheduler/cleanup/部署。

## A. MAIN

起点 `86b34227271d217252a3f3ec87839359a4297e39` 已fetch并核实local/origin/live remote相等、clean。最终ordinary集成后的exact main、live remote equality及clean由外部 `D:/Asset Manage/business-first-evidence-20261015/final-main-seal.json` 绑定，并在最终用户答复报告。冻结正文66/mismatch0；backend `ccccfc77c8c7a7dc78e59707830e12bdd15d677d` 未变；frontend/ops/.gpt-codex未变。1946 PASS是同一未变树的历史结果，本轮不重跑完整backend。

## B. FUND SOURCE SCOPE

固定CSRC索引仅锚定14,170主码与2026-06-30范围；官方发文字段2026-07-19、网页generated/PubDate2026-08-22 19:47:19分别保存。EID负责法律身份/类型/目标/ETF关系、份额/币种/变更/披露/NAV；管理人官方来源补法律事实、个人自身直销及当前状态。fundType6020–6050不等于全部法律QDII；本轮不为抽象全国QDII统计无限扩张。冻结V12的SOURCE02官方QDII exact precursor不改。

## C. FUND TARGET COVERAGE

官方EID全fundType中报目录按九种目标同义词及标普/纳斯达克/纳指扩展检索，保存条件、全分页/unique IDs及exact固定代码join；另用官方display/fullname autocomplete与法律文档ETF/feeder/指数关系作交叉控制。34行query coverage仅证明这些检索的覆盖，未证明全文法律corpus完整。70个名称候选全审§2，另4个历史negative controls审cutoff中报，共74：39target、35non-target。

与旧307合并308：both69、new-only `515450` 1、old-only238。515450法律标的是标普中国A股红利低波50，不是SP500，已按法律证据排除；没有因旧矩阵缺它而忽略。308中39target/35non-target/234旧未决；其余13,862 fixed rows为NOT_REVIEWED_OUTSIDE_CANDIDATE_SCOPE，绝不充当NON_TARGET_PROVEN。13已知feeder关系和五个历史缺失向量已对账。

唯一target覆盖阻断 `FUND-TARGET-CORPUS-GAP-001`：剩余14,096=234旧候选+13,862范围外主码，尚无具有完整cutoff覆盖语义的法律正文/代码—指数/ETF关系检索或导出，名称不含全部别名的合法target/feeder仍可能漏检。不是声称这些遗漏一定存在，也不是声称公开路径不存在。最小补证为完整官方关系导出，或含改名/转型/报告豁免覆盖的target-sensitive正文corpus精确join。

[完整14,170覆盖矩阵](FUND-BUSINESS-20261015-target-coverage.csv)；[308对账](FUND-BUSINESS-20261015-reconciliation.csv)；[查询覆盖](FUND-BUSINESS-20261015-query-coverage.csv)；[法律证据/原件hash及locators](FUND-BUSINESS-20261015.json)。

## D. FUND EXACT UNIVERSE

完整SP500/Nasdaq100/total target counts均 **UNKNOWN**。已依法验证子集SP50010、NASDAQ29、合计39；其中16只listed ETF，23只基金有已知OTC侧。这是下界子集，不能把39写成完整总数。

SP500 exact10：`007721, 017028, 017641, 018064, 050025, 159612, 159655, 161125, 513500, 513650`。

NASDAQ100 exact29：`000834, 015299, 016055, 016452, 016532, 018043, 018966, 019172, 019441, 019524, 019547, 019736, 040046, 159501, 159513, 159632, 159659, 159660, 159696, 159941, 160213, 161130, 270042, 513100, 513110, 513300, 513390, 513870, 539001`。

## E. FUND SHARE UNIVERSE

完整required OTC count **UNKNOWN**；已知法律代码union **78**，exact class/currency/form/cutoff/evidence逐条在 [known OTC CSV](FUND-BUSINESS-20261015-known-otc-shares.csv)。新发现国泰 `017030` C/CNY：017028中报§2.1物理P5列exact code及期末35,890,126.46份，target ETF159612，cutoff已存在；不能继承A的直销/当前grant。

下表仅known vector，不是完整manifest；本轮自身cutoff报告未重列的11个旧USD代码继续保留旧受审法律class/currency事实，不能因中报零余额省略删除，也不据此撤销既有身份。中报重列情况不是完整class增设/转换历史证明。CNY/RMB、USD/SPOT、USD/CASH及原有未决form按原证据表达，报告记账币种不代替share币种。post-cutoff新增进入未来revision。

| parent | 已知class/code/currency/form | cutoff边界 |
| --- | --- | --- |
| 000834 | A 000834 CNY/RMB；C 008971 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 007721 | A 007721 CNY/RMB；C 007722 CNY/RMB；D 022523 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 015299 | A 015299 CNY/RMB；C 015300 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 016055 | A 016055 CNY/UNRESOLVED；A 016056 USD_SPOT/UNRESOLVED；C 016057 CNY/UNRESOLVED；C 016058 USD_SPOT/UNRESOLVED；I 024237 CNY/UNRESOLVED | 本轮自身cutoff报告未重列: 016056,016058；保留旧受审法律事实 |
| 016452 | A 016452 CNY/RMB；C 016453 CNY/RMB；I 021000 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 016532 | A 016532 CNY/RMB；C 016533 CNY/RMB；A 016534 USD/SPOT；C 016535 USD/SPOT；I 021838 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 017028 | A 017028 CNY/RMB；C 017030 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 017641 | A 017641 CNY/CNY；UNLETTERED_USD_CASH 017642 USD/CASH；UNLETTERED_USD_SPOT 017643 USD/SPOT；C 019305 CNY/CNY | 本轮自身cutoff报告未重列: 017642,017643；保留旧受审法律事实 |
| 018043 | A 018043 CNY/RMB；C 018044 CNY/RMB；D 022525 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 018064 | A 018064 CNY/RMB；C 018065 CNY/RMB；A 018066 USD/SPOT | 本轮自身cutoff报告未重列: 018066；保留旧受审法律事实 |
| 018966 | A 018966 CNY/RMB；C 018967 CNY/RMB；美元现汇 018968 USD/SPOT；美元现钞 018969 USD/CASH；E 021773 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 019172 | A 019172 CNY/CNY；C 019173 CNY/CNY；A 019174 USD/SPOT；C 019175 USD/SPOT | 已列cutoff中报exact code；不宣称vector完整 |
| 019441 | A 019441 CNY/RMB；C 019442 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 019524 | A 019524 CNY/RMB；C 019525 CNY/RMB；I 022664 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 019547 | A 019547 CNY/UNRESOLVED；C 019548 CNY/UNRESOLVED | 已列cutoff中报exact code；不宣称vector完整 |
| 019736 | A 019736 CNY/RMB；C 019737 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 040046 | C 014978 CNY/RMB；A 040046 CNY/RMB；A 040047 USD/CASH；A 040048 USD/SPOT | 本轮自身cutoff报告未重列: 040047,040048；保留旧受审法律事实 |
| 050025 | C 006075 CNY/UNRESOLVED；A 013425 USD_SPOT/UNRESOLVED；C 013499 USD_SPOT/UNRESOLVED；E 018738 CNY/UNRESOLVED；A 050025 CNY/UNRESOLVED | 本轮自身cutoff报告未重列: 013425,013499；保留旧受审法律事实 |
| 160213 | UNLABELLED_IN_DATED_SUMMARY 160213 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 161125 | A 003718 USD/SPOT；C 012860 CNY/RMB；C 012861 USD/SPOT；A 161125 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 161130 | A 003722 USD/SPOT；C 012870 CNY/RMB；C 012871 USD/SPOT；A 161130 CNY/RMB | 已列cutoff中报exact code；不宣称vector完整 |
| 270042 | A 000055 USD/SPOT；C 006479 CNY/CNY；C 006480 USD/SPOT；F 021778 CNY/CNY；A 270042 CNY/CNY | 已列cutoff中报exact code；不宣称vector完整 |
| 539001 | A 012751 USD/SPOT；C 012752 CNY/CNY；C 012753 USD/SPOT；D 023422 CNY/CNY；A 539001 CNY/CNY | 本轮自身cutoff报告未重列: 012751,012753；保留旧受审法律事实 |

已知007721 A/C/D、018043 A/C/D、019524 A/C/I、019736 A/C继续复用；513110只为listed target ETF，无OTC sibling。剩余share完整性缺口为全target覆盖和精确class增设/转换/币种form的cutoff连续性，中报/auto-complete不保证完整法律class history。

## F. FUND CURRENT STATUS

新做成功current check仅3条南方required known shares：016452 A/CNY、016453 C/CNY、021000 I/CNY，官方状态表2026-10-15T10:58:32.612Z均开放申购。A/C正限额10元自7/9，I当前200元自7/21；7/8原PDF的I1000是历史状态。前置个人/自身直销资格已逐条复核继承；低正限额不排除入池，不承诺实际交易接受。

旧82 assessment更新为25positive/0absence/27temporary/18ineligible/12unresolved；该历史集合包含non-target，不能当最终required pool。旧12：`003718, 003722, 012860, 012861, 012870, 012871, 017028, 017642, 019175, 160213, 161125, 161130`。

known78对应25positive/0absence/27temporary/2ineligible/24unresolved；其中63条继承原检查时点、3条本轮成功检查、12条新known vector尚未建立个人自身直销/当前状态。没有把所有78伪称本轮fresh检查，也没有把中报合法份额当可购证明。known required unresolved exact24：`003718, 003722, 007721, 007722, 012860, 012861, 012870, 012871, 017028, 017030, 017642, 018043, 018044, 019175, 019524, 019525, 019736, 019737, 022523, 022525, 022664, 160213, 161125, 161130`。完整required全集仍未知。

## G. FUND BUSINESS GATE

**PARTIAL**。精确阻断：target corpus coverage gap001；完整required share/class/currency/cutoff连续性仍缺；known78还有24条current unresolved及完整required全集未知。SOURCE02继续NOT_PASS；不以业务研究替代自动adapter/refresh/snapshot准入。

## H. BOND STATIC SEMANTICS

0 closed、1 observation-required、8 document-path-remains；9 required blocker和qualified cycles0保持。O=`OBSERVATION_REQUIRED_FOR_FINAL_CONFIRMATION`，D=`UNRESOLVED_BUT_DOCUMENT_PATH_REMAINS`。每项完整gap/来源定位见 [九项JSON](BOND-BUSINESS-20261015.json)、[审计CSV](BOND-SEMANTIC-AUDIT-20261015.csv)、[31证据locators](BOND-EVIDENCE-CATALOG-20261015.json)。

| 项目 | 分类 | 精确结论 | 证据IDs |
| --- | --- | --- | --- |
| 1 / S05-R05A | D | quotationDate/quotationDateStr are NULL in the reviewed structural observation; row_business_date is NOT_ESTABLISHED. A requested date or UI title is not a row date. | UI-DATE-TITLE, UI-REQUEST, SCHEMA-NULL-DATES, RULE-QUOTE-SPEC |
| 2 / S05-R05B | D | The page sends the selected quotationDate and renders the selected date before success. No observed per-row date or current/historical/fallback guarantee is provided. | UI-DATE-TITLE, UI-REQUEST, SCHEMA-NULL-DATES |
| 3 / S05-R06B | D | TIME_ONLY_UNZONED retained. ABC2026-1 time convention covers the bank rule's dates/times, while the page concatenates curTimeStr unchanged. The precise serialization/field bridge remains absent. | UI-CASH-RENDER, ABC-RULE-TIMEZONE, ABC-RULE-WINDOW |
| 4 / S05-R07A | D | Only the UI's zero-length display text is closed as a subsidiary fact. Empty cashBondList is an undifferentiated empty result; no-match, no-publication, suspension, non-trading and source failure cannot be mapped from it. | UI-EMPTY, UI-ERROR, ABC-PERSONAL-PAUSE |
| 5 / S05-R07B | D | Bank rules describe two-sided quotes and a separate RFQ workflow. UI renders both raw sides without conditional sentinel logic. A no-one-sided guarantee or missing-side encoding has not been obtained. | UI-CASH-RENDER, ABC-CASH-VS-RFQ, SCHEMA-STRING-SIDES |
| 6 / S05-R07C | D | The bank may pause all/part of business; interest-payment/redemption blackout periods exist. None specifies whether dbiw omits a row, clears a side, retains a quote or emits a status. | ABC-PERSONAL-PAUSE, ABC-CASH-BLACKOUT, UI-CASH-RENDER |
| 7 / S05-R07D | D | UI request errors leave existing table content untouched, proving only browser display retention. No public-cash server TTL, cross-day fallback, withdrawal or expiry rule has been obtained. RFQ 45-minute rules are excluded. | UI-ERROR, UI-CASH-RENDER, ABC-CASH-VS-RFQ, CB-TERMS-SERVICE |
| 8 / S05-R08 | O | Qualified cycles remain 0. Static documents can define an event and its identifiers, but cannot prove that this project has observed distinct real normal publication events. Only future admitted actual observations or newly supplied independently auditable actual source-event evidence can satisfy the empirical requirement. | ACCEPTED-CYCLES-ZERO, USER-SECTION-32 |
| 9 / S05-R09 | D | The reviewed 2026 bank notice identifies closure and adjusted-business dates, not endpoint output. Market holiday, bank service state and API result remain separate. | ABC-HOLIDAY-2026, ABC-RULE-WINDOW, UI-REQUEST |

共同静态缺口是当前适用public dbiw字段/请求/异常/retention合同，或明确适用于该接口的现行《债券柜台交易报价系统数据发送内容与格式规范》。2002结算规则列名不证明现行适用，当前目录/静态JS未给出桥接；访问失败/有限检索不能证明不存在。故不能将八D改O获取READY。

## I. BOND TERMS

**RESIDUAL_TERMS_UNCERTAINTY**，详见 [适用性矩阵](BOND-TERMS-APPLICABILITY-20261015.json)。ABC3.2.7报价信息复制/加工等限制针对甲方，需结合1.1/8.1/8.2签约/变更生效；用户是否受约束及独立ChinaBond匿名取得事实数据是否在该范围内未确立。匿名不证明签约，也不证明豁免；私人非商业不是文本中的明确例外。

ChinaBond声明第4段第三方再使用授权与第5段附条件非商业浏览/下载共读；周期取得并规范化留存的精确reuse边界未澄清。既有UDR005有界风险接受不重开，不能冒充权利人许可。继续withhold新ABC报价请求、重复采集、运行用规范化/留存、snapshot发布、历史扫取和再分发；静态研究和独立基金工作可继续。没有宣称匿名访问一律禁止，亦没有宣称本用途已获许可。

## J. BOND DOMAIN CONTRACT

[规范化合同](BOND-DOMAIN-CONTRACT-20261015.json)已列所有BondQuote字段、显式enum、reason/evidence与mapping registry。provider/ABC0002、CNY限当前exact cash/full-price scope、买sellDirtyPrice/卖buyDirtyPrice、FULL_PRICE/PER_100_FACE_VALUE及curTimeStr发布事件含义继承接受。

requested_date/row_business_date/publication_time/publication_timezone/fetched_at分开。row date NOT_ESTABLISHED、TIME_ONLY_UNZONED不填造datetime；数字价格只说明数值被观察，不证明AVAILABLE。side/quote的UNDETERMINED、freshness的NOT_EVALUABLE必须显式原因，不能默认UNKNOWN掩盖漏字段。empty query envelope不合成逐券无报价。日期/状态/sentinel/freshness raw mapping仍withheld；issuerAcct不进入业务身份/provenance。

strict-v1已ADMITTED_EXACT_V1_STRUCTURE_ONLY，旧candidate JSON的NOT_ADMITTED是历史元数据；该结构准入从未授权transport、BodyStore、业务规范化或source/snapshot。

## K. BOND OBSERVATION MATRIX — 不执行

[最小矩阵](BOND-OBSERVATION-MATRIX-20261015.json)中仅S05-R08是已证明必须真实观察的项。未来经独立验证D_open/银行服务窗口，限定一个ABC机构、一个持有/获准债券业务目标，最多两次已准入获取机会，需两次可独立识别的source发布事件及至少一个真实E1→E2转移；同价可为新事件，但hash/抓取时刻/价格变化本身都不够。明确分开请求日、源行日期、源发布时刻/时区与captureUTC；两次不足即INCONCLUSIVE，不自动增加polling。

前置为terms、事件/date/timezone可识别语义和transport/adapter/schema/security/storage及未来exact scope授权。endpoint可能附带整张ABC列表，不伪称网络只收一券；未来投影与响应范围需单独授权/最小化。其余八项只有条件性D/相邻交易日/holiday/单侧/空/暂停场景，不把计划当静态路径穷尽；合并场景先去重并给出有限总cap。当前五空筛选器不得为制造no-match改参数。**本轮执行次数0。**

## L. BOND BUSINESS GATE

**PARTIAL**。八项仍有可研究的精确官方文档路径，terms跨站事实reuse/party范围未明确；不能满足“所有静态可闭合问题已闭合，余项仅需观测”。SOURCE05仍NOT_PASS，qualified cycles0。

## M. INFRASTRUCTURE HANDOFF

[声明式handoff](BUSINESS-INFRASTRUCTURE-HANDOFF-20261015.md) / [机器合同](BUSINESS-INFRASTRUCTURE-HANDOFF-20261015.json)分别定义Fund universe/share/current/NAV/snapshot和Bond request/normalized/date/status/observation边界，继承common refresh语义。transport成功只证明访问，source校验只产生candidate，完整验证及原子snapshot发布才可推进规定的业务成功标记；旧NAV不推进source data date。失败保留旧完整版本/原日期，partial/empty/conflict不覆盖，历史只追加更正。

**INFRASTRUCTURE_PHASE = NOT_READY**；本轮不写runtime，不新建transport设计或实现root。V15/V12基金/债券独立policy共同初值08:00:00–19:00:00、3600秒、12/day、disabled；每个实际请求/分页独立消费，仅为继承合同不算已实现。

## N. SYSTEM / STOP

| 项目 | 状态 |
| --- | --- |
| SOURCE-02 | NOT_PASS |
| SOURCE-05 | NOT_PASS |
| Transport | NOT_ADMITTED |
| BodyStore | NOT_ADMITTED |
| WU014 | NOT_IMPLEMENTED |
| WU016 | NOT_IMPLEMENTED |
| WU017 | NOT_IMPLEMENTED |
| WU020 | NOT_IMPLEMENTED / NOT_ELIGIBLE |
| Scheduler | DISABLED |
| Cleanup | DISABLED |
| Figma | PENDING |
| WU031..038 | HOLD |
| Release | NOT_PASSED |
| Deployment | NOT_PASSED |
| Gate8 | UNCLAIMED |
| Gate9 | UNCLAIMED |
| Server | NOT_AUTHORIZED |

历史所有transport STOP roots保持原HEAD、只读、不修复/不retry/不rerun/不cherry-pick。静态检查覆盖原件hash/locator、14170/308/78矩阵及count/ID、links、JSON、frozen66/component树与diff-check，fresh独立准确性审查分别绑定基金、债券、handoff/本A–N的exact Work。各作者pending措辞保留创作时点，后续review结果由publication index绑定，不改受审正文。

**本轮完成业务材料、审查和普通文档集成后STOP；这些PARTIAL/NOT_READY结论不授权下一实现波。**
