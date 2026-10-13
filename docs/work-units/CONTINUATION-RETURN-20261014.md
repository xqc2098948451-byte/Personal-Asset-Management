# SOURCE closure → production implementation：本轮返回包

本轮运行代码集成 main：`06d4afd329d7417960e278f8a53348a85cc29896`；已验证 backend tree：`b98b44f2904151f0aee7996c995145a5fd7147e9`。本报告随后仅以 docs commit 发布；最终 publication main SHA 与远端一致性另封存于本地 `continuation-final-publication-20261014.json`，并在聊天最终答复返回。

Product V2 / Frontend V2 / Architecture V7 / Plan V4 的46个manifest正文blob已逐个对照原冻结值，46/46一致。未修改冻结正文、既有决策或 `.gpt-codex` 手工治理状态。

| SOURCE | 本轮最终状态 | 对应实现 |
| --- | --- | --- |
| 01 | PASS：六份额 official dated NAV 角色 | WU-013 已实现、审查、全量验证、集成 |
| 02 | NOT_PASS：份额证据有进展，完整性未闭合 | WU-014 未实施 |
| 03 | CLOSED_AS_ALLOWED：可选参考不可用、条件FX fail closed | WU-015 已实现、审查、全量验证、集成 |
| 05 | NOT_PASS：生产POST/evidence冻结边界与报价语义仍欠缺 | WU-017 未实施；最小变更提案已独立审查、待用户决定 |
| 06 | PASS：有限CFETS dated listing facts + generic safe degradation | WU-018 已实现、审查、全量验证、集成 |

## SOURCE-01 / WU-013

六份额均为准确 A/CNY，以实际净值业务日期存储 official unit NAV；累计净值为另一字段。下表为封存原件中的真实旧→新业务日期，并非实时拉取或已启用生产调度。离线真实原件 replay 已接受12个日期向量，生产 application DB 的观察数没有因此增加。

| 基金代码 | 旧业务日期 / unit NAV | 新业务日期 / unit NAV | 新 accumulated NAV |
| --- | --- | --- | --- |
| 016452 | 20261009 / 2.3765 | 20261012 / 2.3598 | 2.3598 |
| 000307 | 2026-10-12 / 2.9585 | 2026-10-13 / 2.9621 | 2.9621 |
| 020602 | 2026-10-12 / 1.1110 | 2026-10-13 / 1.1054 | 1.2044 |
| 021707 | 2026-10-12 / 1.0798 | 2026-10-13 / 1.0751 | 1.1038 |
| 019172 | 2026-10-09 / 1.8179 | 2026-10-12 / 1.8053 | 1.8053 |
| 017641 | 2026-10-09 / 1.7251 | 2026-10-12 / 1.7237 | 1.7237 |

必需的同份额/币种/单位/日期/法律identity与source-role证据已闭合。准确wall-clock publication time与完整交易日历仍未知，属于已审查允许降级项：CALENDAR_UNKNOWN / STALE，不用fetched_at冒充净值日期或造FRESH。更正与冲突分支、失败旧值、原子metadata/admission/observation publication及validation/current/history原件保护已实现。

[SOURCE-01精确矩阵](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE01-pass-candidate-20261014.json>)；[SOURCE-01晋升凭证](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE01-promotion-20261014.md>)；[WU-013集成凭证](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/WU-013-integration-20261014.md>)。

## SOURCE-02 / WU-014

当前64个真实份额行：6 eligible、10 temporary exclusion、32 unresolved（31 NO_MANAGER_DIRECT_SALES_EVIDENCE +1 SHARE_CLASS_UNRESOLVED）、15 ETF exchange-only、1 benchmark mismatch。原61行所有旧列均保留，新判断写入closure列。

| 当前 eligible 份额 | 精确类别/币种与状态 |
| --- | --- |
| 019547 / 019548 | 招商 A / C，CNY；保留原准确manager-direct证据 |
| 040046 / 014978 | 华安 A / C，CNY；电子直销最低1元，当前每日每账户每份额申购+定投 ≤5元 |
| 019441 / 019442 | 万家 A / C，CNY；电子直销最低1元，当前每日每账户A+C申购+定投合计 <100元，不含100 |

小额限购仍eligible；万家09-28公告取消的是24亿元总规模上限，不是个人限额。华安真实美元040047/040048尚无大陆个人管理人直销资格，最新法律明确不开通个人外币申购；不是otherwise eligible temporary suspension，规则生效日UNKNOWN，不借用人民币09-24生效日，也不视为用户USD持仓。

Temporary exclusions（博时 exact otherwise-personal-direct eligibility已证实、当前全暂停）：`006075 / 013425 / 013499 / 016055 / 016056 / 016057 / 016058 / 018738 / 024237 / 050025`。

Unresolved exact shares：`000834 / 003718 / 003722 / 008971 / 012752 / 012860 / 012861 / 012870 / 012871 / 015299 / 016452 / 016532 / 016533 / 016534 / 016535 / 017028 / 017641 / 018064 / 018966 / 018967 / 018968 / 018969 / 019172 / 021773 / 021838 / 040047 / 040048 / 160213 / 161125 / 161130 / 270042 / 539001`。

必需完整性缺口：这32份额、无精确份额向量的007721/018043/513110/019524/019736，以及CSRC目录后新基金/新份额/更名/名称未显指数的ETF feeder覆盖未闭合。新增遗漏兄弟份额019442说明旧61行不能称complete。未以持仓子集、第三方代销或AMAC汇总统计代替完整manager-direct universe。

天弘/华泰柏瑞非公网DNS、宝盈PDF TLS、嘉实redirect、EID TLS与易方达公开状态API非公网DNS均保留局部失败，不重试原失败路径，不降TLS/SSRF。万家fundState literal不满足当前registry，HTTP前失败，未编码绕过。其资格由已保全官方法律、公告、精确静态对象联合证明。

[64行份额表](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE02-direct-sales-share-class-pool-20261014-v7.csv>)；[逐份额原件/locator/分类](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE02-current-share-evidence-20261014.json>)；[局部闭合说明](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE02-current-partial-closure-20261014.md>)。新独立局部证据审查PASS/0 material不等于整体SOURCE-02 PASS，不实现WU-014。

## SOURCE-03 / WU-015

可选S&P500/Nasdaq100/黄金参考保持UNAVAILABLE_AS_ALLOWED；黄金核心使用实际持有基金official NAV。完整真实持仓currency inventory未知，不能声称全部CNY或将USD候选当持仓。实际非CNY估值缺FX时NOT_EVALUATED；相同币种转换只采用identity语义，不把缺失FX填成1。准确pair/unit/date/reference、不可变capture scope与日历content admission、floor/history边界已实现；live source/calendar准入为空。

[SOURCE-03闭合矩阵与publication](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE03-closure-20261014.md>)；[WU-015集成凭证](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/WU-015-integration-20261014.md>)。

## SOURCE-05 / WU-017

Provider=ChinaBond，机构=农业银行0002；投资者buy→sellDirtyPrice、sell→buyDirtyPrice，UI full-price标签有assessment证据。2604103投影样本：buy99.43、sell99.37，curTimeStr=15:20:35 / TIME_ONLY_UNZONED。原始response body未保留，闭合投影不是raw body，也不是accepted生产quote。

价格分母/per100、币种、requested quotationDate与每返回行业务日期绑定、curTimeStr时区/时间意义、无报价/暂停与不同真实正常周期/休市尚未闭合；业务date/time/freshness不拼造，bank official YTM、provider yield、calculated YTM保持分开。合同面值100元不证明quote每100。三个相同hash样本不是三个真实新周期。

ACR-006明确现有assessment-only POST不得直接提升production transport，当前hash+closed projection合同也不能静默变为完整raw retention。最小匿名quote POST/闭合schema无敏感原件合同提案已完成独立readiness PASS/0 material，仍DRAFT/NOT APPROVED；只涉及该固定端点/农行selector、2MiB、一机会一次尝试与原TLS/SSRF预算，不加入detail POST、账号、全市场历史或调度。用户批准后形成正式ACR/IPCR并精确审查，仍须SOURCE-05语义独立PASS才可实现WU-017。

UDR-005是有界私有非商业用户风险接受，非source-granted permission；未重开一般许可争论。安全失败的ABC规则附件/legacy渠道维持关闭。

[实际报价语义证据/缺口](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE05-semantics-batch-20261013.md>)；[待用户决定的最小变更提案](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE05-minimum-transport-change-proposal-20261014.md>)；[冻结边界ACR-006](<D:/Asset Manage/Personal-Asset-Management/docs/architecture/changes/ACR-006-chinabond-abc-source-role.md>)。

## SOURCE-06 / WU-018

六券是validation vectors，生产逻辑不使用六券永久白名单。generic accepted-ABC snapshot接口与protected代码并集、持久queue、同券/逐字段provenance、dated revision与未知effectivity处理已实现；未见过的合法代码无需改业务代码即可入队，暂无已审查同券原件则MISSING。只有reviewed literal GET registry可以外取；不接受任意URL或whole-market crawler。SOURCE-05尚未准入，accepted ABC producer binding为空，假quote-shaped observation被拒绝；这不是额外WU-018 DAG依赖。

| Bootstrap code | 七真原件 production-parser replay 中的C覆盖 | 类别 |
| --- | --- | --- |
| 250420 | 1 immutable C dated-fact revision；2025-11-07 | ADBC |
| 230407 | 0；无approved同券原件，MISSING/enqueued | UNKNOWN，未借用其他券identity |
| 250220 | 1 immutable C dated-fact revision；2026-03-04 | CDB |
| 269953 | 1 immutable C dated-fact revision；2026-08-28 | TREASURY |
| 2604103 | 1 immutable C dated-fact revision；2026-09-24 | ADBC |
| 260016 | 1 immutable C dated-fact revision；2026-08-18 | TREASURY |

补充验证代表2605682 LOCAL_GOVERNMENT、2603001 EXIMBANK；合计7真实原件、7C修订、7source admissions、7C parse-links，五类TREASURY/LOCAL_GOVERNMENT/CDB/ADBC/EXIMBANK均有真原件。信用债测试向量仅证明范围外排除，未创建真实信用债或用户持仓。

真实字段保留证券代码/全名/简称/issuer、明确面值/发行或续发行价格、coupon与频率、日期和literal计息基准。续发行日不冒充initial issue date，实际/实际不猜具名day-count，元不猜CNY，贴现coupon“/”不当数值。当前发行法律effectivity仍UNKNOWN/null。

完整输入仍欠current_contract_effectivity、complete_cashflow_schedule、currency、redemption与明确day-count/settlement/payment calendar/business-day convention/compounding/ex-coupon/irregular period/settlement-date cashflow等约定；续发行再欠initial_issue_date，贴现券当前计算类型不支持。准确逐券missing列表在replay。每券ytm/duration/dv01/cashflow NOT_EVALUATED，quote与已知facts保留；真实accepted ABC quotes=0、complete inputs=0、QuantLib calls=0、user holdings created=0。

C metadata不随报价TTL/缺列消失；latest/current、明确history及validation分别保护原件。旧同日未解决冲突有独立durable UNRESOLVED_CONFLICT pin，新日期不使旧冲突原件可剪除。原件PRUNED后metadata仍可读，需body的读取明确报不可用，不能伪造replay。DNS失败局部记录并继续batch，历史as_of恢复只接受查询日内的真实较晚success。

[SOURCE-06晋升凭证](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/SOURCE06-promotion-20261014.md>)；[最终7真原件C replay](<D:/Asset Manage/continuation-evidence/wu018-real-replay-v2-20261014.json>)；[WU-018集成凭证](<D:/Asset Manage/Personal-Asset-Management/docs/work-units/WU-018-integration-20261014.md>)。

## 实现、独立审查与实际测试

| WU | 最终runtime candidate | 聚焦/collector | 独立probes | 精确候选fresh full backend |
| --- | --- | --- | --- | --- |
| 013 | `8b157d9ab31af2b873a32ce25a3b86c105f0a425` | 499 collector/session | 18 | 1707 PASS / exit0 / 1420.92s |
| 015 | `30121e903ed1fafca813fe189600617ab74eca28` | 49 focused +428 collector | 17 | 1649 PASS / exit0 / 1313.67s |
| 018 | `f6ef1ee9373dba8d420062d500958461b8c7090a` | 46 focused +519 collector | 26 | 1740 PASS / exit0；耗时见实际log |

以上full各自JUnit均0 failures /0 errors /0 skipped，仅绑定对应candidate/tree，不继承1600历史PASS。最新main backend tree等于WU-018最终全量受测tree，包含已集成13/15。旧审查FAIL、正常补充commits、早期失败/中断log均保留，没有amend/rebase或skip/delete assertions制造PASS。

WU-018原30f8d0f独立FAIL3（DNS、future recovery、旧冲突原件退休）与最终f6ef1ee PASS0为不同精确回执；真实Git快照反例、修复后26新probes可重查。migration no-drift、Django check与pip check通过；默认未创建application DB的history-consistency warning如实保留，迁移与全部不可变guard在独立已迁移scratch DB实际验证。main本地补齐相同hash校验xlrd2.0.2 wheel，未新访问软件源。

Full logs SHA256：

- WU-013 `3568ef0904962c5a2d081746ffb1b87df1ca2084d73d438bcb903a8cfe5c71aa`
- WU-015 `4c998411e5e6e372a95b23dd50f27133e5367159195b723e205b0e952e3e14ee`
- WU-018 `99111ae27f5b1adfc7c301b2043b0400a5f624bbc4576c8f3d3325687e7efbcf`

独立审查回执（各自精确candidate，均本轮fresh；SOURCE-02和SOURCE-05提案的PASS仅限局部证据/readiness）：

| 范围 | 回执 | SHA256 |
| --- | --- | --- |
| SOURCE-01 | [independent-source01-0548ce8-final-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-source01-0548ce8-final-review-20261014.json>) | `30008cc7a5448d7d3c01ca109c52f7ba26b65fc504c8b99b58c60d12e80980df` |
| SOURCE-02 partial | [independent-source02-72f9be9-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-source02-72f9be9-review-20261014.json>) | `7722ace5d8a45e3ddfec12ca0fe8156c147233b8b82374edf643350f444c6b3b` |
| SOURCE-03 closure | [independent-source03-e3c2a7f-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-source03-e3c2a7f-review-20261014.json>) | `87277415e37ad845c91037f0c315c1e8cc0c4967cd4b5a79ff5f7a820d5389fa` |
| SOURCE-05 proposal readiness | [independent-source05-proposal-dd7be5d-readiness-20261014.json](<D:/Asset Manage/continuation-evidence/independent-source05-proposal-dd7be5d-readiness-20261014.json>) | `ba7b7ed9cea7501086927f9c5c5071a373ae994e428e9ce49801f217b6350f1c` |
| SOURCE-06 | [independent-source06-ac5cea5-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-source06-ac5cea5-review-20261014.json>) | `29196aafaef688dfb7d95dedc97bb832497ec080658c8201a438906e66c6b7ed` |
| WU-013 | [independent-wu013-8b157d9-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-wu013-8b157d9-review-20261014.json>) | `3f9d0c12e41d26dc872a03f10431f5879c3195fae463307ba857ea5244583583` |
| WU-015 | [independent-wu015-30121e9-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-wu015-30121e9-review-20261014.json>) | `58aea4752bd0aba19483807033003fca105edf1f9214560b000f196e0fce6ea1` |
| WU-018 final | [independent-wu018-f6ef1ee-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-wu018-f6ef1ee-review-20261014.json>) | `334d90554c585169b7767bdbd3b991b0a2c8b9fa220b4136440096cd3141337d` |
| WU-018 original FAIL3 | [independent-wu018-30f8d0f-review-20261014.json](<D:/Asset Manage/continuation-evidence/independent-wu018-30f8d0f-review-20261014.json>) | `6f630f89305cfe04b855676df54f2e649672c38d6339f54b5e6b95d212d7b067` |

全量最终seals：

[WU-013 seal](<D:/Asset Manage/continuation-evidence/wu013-final-regression-seal-20261014.json>) SHA256 `66dd80ca8df4ee98fe3984e9b1fb7eccbfbc2df57432192031b5816f946fc248`。

[WU-015 seal](<D:/Asset Manage/continuation-evidence/wu015-final-regression-seal-20261014.json>) SHA256 `04e9a33fb1705eb4921c15dfd67cb0646214ff7e3a9ce6d001a7d19b42c44820`。

[WU-018 seal](<D:/Asset Manage/continuation-evidence/wu018-final-regression-seal-20261014.json>) SHA256 `425464bc901b8492e6aa4bba471a9738b5d51256baa2fbdc02dd1e351034ea39`。

## DAG与本轮剩余边界

13/15/18已完成；14等待SOURCE-02真实完整性PASS，17等待最小transport/evidence冻结变更的用户决定及之后SOURCE-05语义PASS。16已满足13但仍欠14；20仍欠14/16/17，019既有完成状态未更改。没有新的可独立开工WU，也未提前启动16/20或造SOURCE06→SOURCE05金融依赖。

实际待用户决定的是SOURCE-05最小变更提案。SOURCE-02剩余原件与完整性是未完成的来源必需证据，不作为已闭合或用户必须补给资料。外部失败只冻结受影响访问，不扩散到已验证WU。

Scheduler collection与destructive cleanup均DISABLED。没有Release PASS、Deployment PASS、Gate8、Gate9或server authorization；SOURCE与foundation attempt健康记录、实现审查、测试证据及后续Gate保持不同状态。
