# SOURCE02 wave6 精确份额有界证据候选

本候选为独立证据作者产物，**不是独立审查、SOURCE02 PASS、生产 manifest 或 WU014/016 实施**。起点 `9556d92453e330ed4cf5832e73fbf70f4bd8b587`；分支 `source02-exact-wave6-20261014`。Product/Frontend V3、Architecture V10、Plan V7 和 `MANUAL_GIT_GOVERNANCE` 保持；归档 `.gpt-codex`、冻结正文、旧证据、后端和 accepted manifest/history 未修改。

[精确机器包](SOURCE02-wave6-exact-evidence-20261014.json)仅覆盖指定20个未决代码与5个 missing 向量。每行七前提逐项指向固定 base commit 的原作者包，保留原证明日期、原件哈希和 locator；新增事实另列。总体 metadata cutoff 不等于25个代码全量当前刷新。固定快照整体映射和 recurring terms 由另一证据 lane 处理，本候选不重做或宣称完整全集。

本轮业务分类变化为 **0**：指定20行仍全部 `UNRESOLVED`，5 missing 仍保留为独立缺失向量；无新增 exact share rows。继承82行统计仍为22 `OFFICIAL_CURRENT_POSITIVE`、0 `NO_CURRENT_RESTRICTION_PUBLISHED`、22临时排除、18不适格、20未决。本轮没有把五份额已知暂停误计为5个已闭合临时排除。

## 新确定事实与其限度

1. **嘉实五份额当前全面暂停已证。** 新保全[官方旗下基金申购上限一览表](https://www.jsfund.cn/main/a/20151216/191092.shtml)，原件 `782b239e72e7744a23633daa804b4a2bfcc367797091fbf795a2424ad3e28cc3`，131,509 bytes，HTTP200，实际 capture `2026-10-14T11:57:16.657638Z`。原表两行逐码覆盖 `016532/016533/021838` A/C/I人民币与 `016534/016535` A/C美元现汇：暂停申购、暂停定投，起始 `2026/2/3`。页面标题日期仍为 `2015-12-16`，不能冒充限制生效日或最近更新日；最近内容更新时间未知。页面要求与公告不一致时以官网公告为准；本轮未取得冲突的合格原件。两原始 `<tr>` 的 byte offset、length、fragment SHA 和列标题在机器包记录。

   五份额原有 exact code/class/currency/manager 事实保持；benchmark/法律 feeder-target 及大陆个人管理人自身直销资格仍缺。当前限制检查已有明确成功原件，剩余工作不再要求为这五行证明“未见限制”。底层资格闭合以后才能成为 `TEMPORARY_CURRENT_EXCLUSION`。

2. **国泰160213历史个人自身直销认购事实已提取。** 复用已审阅保全的[2010年份额发售公告](https://www.gtfund.com/upload/upfile/nasdaq100_fsgg_20100317.pdf)，原件 SHA `ce6e0d65b374c053d9bbc7eebbaba9b3c107fa03d7b64e9a95d3f70249322ee3`，391,221 bytes；本轮不重取。物理p2列本公司直销柜台/网上交易和个人投资者，p5明确160213，p9本公司上海/北京柜台和网上直销受理开户与认购，并列个人身份证明，p10个人认购程序，p32署名 `2010-03-17`。实际募集期为 `2010-03-22`至`2010-04-23`。

   该事实证明历史 exact code 的个人认购渠道，不能替代当前类别/完整份额向量的连续性证明或后续申购资格。保留原未标字母类别，不虚填A；当前充分限制检查仍未完成，不使用 absence rule。

3. **摩根017642历史美钞开通原件新增。** 新保全[2023年开放日常业务公告](https://www.cifm.com/fund/017641/announce/202304/P020230424637675771464.pdf)，SHA `d7832db525e56b7e85e1f1587d6d7759705cd68cee27eca0aefd2dcbfa105d45`，416,086 bytes，22页，HTTP200，capture `2026-10-14T12:02:19.244819Z`。物理p1列 `017642/美钞/是`，申购起始 `2023-04-26`；p6 §7.1.1列管理人电子交易与上海/北京/深圳自身直销中心；送出/署名日期均为 `2023-04-24`。

   机构清单属于基金级；p2 §3.1保留各销售机构具体规定，公告没有单独明确大陆个人CASH份额的自身渠道适用。原017642当前自身销售表为空。因此新原件缩小历史开通缺口，不把CNY/SPOT/代销渠道转移为cash类个人资格，不直接重分类。旧2026-07-27公告的精确1USD限制和日期保持，未称为本轮当前刷新。

新嘉实 `fundAnn.shtml` 与 `fundSaleOrg.shtml` 两URL返回同一原件 `f200b8777c497f6475e6377c32e2aa8998612ad67fd997ca6ec7e4ea99676919`，83,815 bytes；身份/benchmark/公告/自身销售业务字段仍为模板或空值，不能闭合其余资格或证明无限制。国泰已发现的历史列表page882真实返回108,650 bytes、SHA `df69e123545ff5260f58add6d15c55efc33536dfc55a6bab88f2674f84273333`，但该次实际行是2022-11-11/14，未含预期017028开放公告；不把错误页上的未命中当不存在或当前无限制。

## 精确剩余边界

| 精确代码 | 实际剩余 |
| --- | --- |
| 003718、003722、012860、012861、012870、012871、161125、161130 | 原身份/class/currency/benchmark保留；精确大陆个人自身直销和充分当前检查仍未闭合。已关闭易方达API及含百分号的法律literal不重试、不解码绕过。 |
| 016452、016453、021000 | 2025-01-13历史个人自身直销及前五前提保持；当前充分限制检查仍缺。新frontend literal此前已尝试，跳过；有界官网发现仍出现动态模板，且存在需读取的2026-07-08限制线索，不能以搜索未命中判定无后来禁止。 |
| 016532、016533、016534、016535、021838 | 当前全面暂停和2026-02-03起始日已证；benchmark/法律feeder-target及精确个人自身直销资格仍缺。 |
| 017028 | 既有A人民币、身份和S&P500基准保留；个人自身直销/充分当前检查仍缺。已发现法律PDF literal含百分号，原SourceSpec不接纳；本轮不转换目标规避规则。 |
| 160213 | 新提取历史个人自身直销初始认购；当前类别/完整向量连续性、精确当前otherwise-eligibility和充分当前限制检查仍缺。 |
| 017642 | 新美钞历史开放和基金级直销名单；精确大陆个人CASH自身渠道及充分当前限制检查仍缺。 |
| 019175 | 旧自身页面首次最低1CNY/追加1USD与USD份额的官方冲突保持，未用相邻份额或市场惯例修正。 |
| 007721、018043 | missing保留；新官方域限定检索未取得新可保全向量。旧天弘WAF/CDN非公网DNS边界保持。 |
| 513110、019524 | missing保留；华泰柏瑞管理人名称已建立，与019524快照A标签保持。真正缺的是管理人出具的精确基金/份额法律身份和必要实际向量。513110若为场内ETF，不要求其证明场外直销资格；该条件仅对实际相关且required的场外份额/联接向量适用。旧manager非公网DNS不重试，没有虚造siblings。 |
| 019736 | missing保留；重新发现的官方年报/C概要与旧线索相同，旧宝盈TLS阻断不重试；web文本不充当保全原件或用C类证明A类。 |

全部20未决代码为 `003718 003722 012860 012861 012870 012871 016452 016453 016532 016533 016534 016535 017028 017642 019175 021000 021838 160213 161125 161130`；五missing为 `007721 018043 513110 019524 019736`。

五missing的已受审管理人名称均已建立，本候选不重开这些名称事实。机器包的remaining只要求管理人出具的精确基金/份额法律身份和必要siblings向量，并将个人自身直销条件限定到实际适用的场外份额。该描述修正不改变任何已有facts、missing数量或分类。

## 访问与验证边界

有界guarded候选7个：5次DNS/5次HTTP200/2个已尝试literal跳过；4个唯一新原件合计740,060 bytes。嘉实两个产品URL是相同字节，不计为两个唯一原件。另有11次官方域限定web discovery调用（40条查询、3个open目标），内部HTTP次数不可观察；其结果只保存在外部发现记录，不当作官网原始response或精确资格证明。

原件与transport/发现记录在 `D:/Asset Manage/continuation-evidence/source02-exact-wave6-20261014/`。使用既有 `PublicHTTP`/`SourceSpec`，max_attempts1、TLS验证、公网DNS、匿名新空cookies、无ambient proxy/auth、拒绝redirect、2MiB、一般host5秒/摩根30秒；不修改源码或放宽百分号/query目标规则。旧失败、空模板、WAF、DNS/TLS和官方冲突均不能产生 absence 结论。本轮所有 `absence_rule_used=false`。

提交前[作者离线校验记录v2](<D:/Asset Manage/continuation-evidence/source02-exact-wave6-20261014/author-verification-v2.json>)实际完成190项scope/hash/locator/frozen检查：20+5精确集合一致、26份引用原件重新计算hash、53个冻结正文Git blob与manifest及base一致，新文档范围与 `git diff --check`通过；五missing已证manager与真正缺口分离、513110场外资格适用范围均核验。原183项首版作者记录保留。PDF相关页已渲染检查表格对应关系。该作者自检不是独立review或SOURCE PASS。此为docs-only，未跑full backend；历史1740 PASS不被称为fresh regression。独立review仍PENDING，SOURCE02仍NOT_PASS；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。
