# 华泰柏瑞最后3条 Fresh Independent Accuracy Review

**Verdict: PASS**。本次独立审查只接受下述精确候选；审查者未参与候选业务artifact生成、未联网、未重新研究其他76条，仅写本Review的JSON/MD。审查依据为原官方PDF、全部3页PNG、精确产品页及目录保留原文，并独立从SOURCE Git blob重算守恒、字段继承和SOURCE01 join，未用构建者校验结果替代独立判断。

- SOURCE：`093a7ddd13914f15b86154771f6e23223d139495`
- current main：`f8755c497314995171a86ea1c009ebcef819b83c`
- 候选：`FUND-HUATAI-PB-FINAL3-CLOSURE-20261018-review-candidate.json`
- 候选SHA256：`b209841654e4cb49c0cc9a0fbca43253c93273b22d6da47942b93fd9f2ef3ae6`
- 51个候选文件均独立验算哈希一致；reviewed at `2026-10-18T09:56:57Z`。

官方原件是《华泰柏瑞纳斯达克100交易型开放式指数证券投资基金发起式联接基金（QDII）调整大额申购（含定期定额投资）业务的公告》，来源为[华泰柏瑞官方PDF](https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf)，SHA256为`ede9632ecde50e640e2bb1a459ef91c284d69b0ae29e9a6da9e46936247c19a6`。p1送出日期及p2生效日期均为2026-09-22。p2精确表格绑定A019524、C019525、I022664。p2节2明确单基金账户单日单笔或累计超过5元（不含5元）的申购含定投可拒绝，ACI合并；p3延续超额拒绝规则、赎回等正常办理及恢复正常申购另告。

产品页10元确为“直销起购金额”的展示字段；公告节2另有“原大额上限10元调整为5元”。两种10元不相同，公告没有规定10元最低起购。最低和最高字段可能共同约束订单，但现有证据未证明它们在同份额、同一直销渠道、同种申购、同一时点且无例外地同时适用。因此不能仅凭10大于5判无可执行区间。三个精确产品当前正常开放、既有直销PROVEN、专项正数限额及本轮有界时间链共同支持LIMITED_OPEN/CURRENTLY_AVAILABLE。首次/追加、最低实际适用及跨渠道等scope仍PARTIAL；未推定最低改成1或5、页面旧/默认、豁免，亦不保证任意(0,5]订单获受理。ACI合并意味着不允许将三个5元解释为独立合计15元额度。

| 用户审查项 | 结论 | 独立证据及判断 |
|---|---|---|
| 1. 原件5元 | PASS | p2表格、节2和p3延续；5是超额拒绝阈值内的边界，非订单受理保证。 |
| 2. exact-share | PASS | p2分别列A019524/C019525/I022664及5.00元。 |
| 3. 页10元语义 | PASS | 三个exact AX页面明确直销起购金额；首次/追加及生效日期未明确，保存时间与fetch缺口透明。 |
| 4. 不混写两种10 | PASS | 页面最低展示与公告旧最高10→5分列，未称公告完全无10或10是公告最低。 |
| 5. 真实冲突 | PASS | 未证同订单场景无例外同时约束，当前conflict=False；潜在执行适用疑点仍保留。 |
| 6. latest-specific | PASS | 当前目录中最新有日期的专项交易规则结合正常开放及直销PROVEN支持分类；不推定最低覆盖。 |
| 7. 资格不回退 | PASS | 三条PROVEN保持；最新CURRENT_PURCHASE_STATUS_NOT_PROVEN与历史OFFICIAL_SOURCE_CONFLICT分层。 |
| 8. scope分离 | PASS | 账户、单日、单笔/累计、ACI合并、定投及生效已存；最低执行等PARTIAL，不阻塞分类。 |
| 9. 时间链 | PASS | 9/22送出/生效，10/18采集仅是本地保存；三临时目录首条9/22，A/C后续10/14为新增代销标题。10/10法律原文未读，未称9/22更晚。 |
| 10. 仅目标3变化 | PASS | 从SOURCE blob逐原字段比较，变化代码恰为目标3，各42原字段；全79身份字段一致。 |
| 11. 其他76保持 | PASS | 全部原字段零差异，无其他基金重新研究。 |
| 12. 79守恒 | PASS | 79行/79唯一码，重复、缺失、额外均0；三条CSV与完整79子集、主JSON一致。 |
| 13. eligible重建 | PASS | 29行恰等于最终79中CURRENTLY_AVAILABLE完整行过滤。 |
| 14. NAV重新join | PASS | 29行exact code/class/currency匹配；6份SOURCE01合同中交集3、新需26；URL一致且未生产准入。 |
| 15. 业务gap清零 | PASS | 最终UNRES筛选0；1504旧矩阵行完整保持、仅增9层；2531源gap原missing_requirement全保持。27行原字段说明调整限目标3业务组，保护组零差异。 |
| 16. SOURCE02与冻结 | PASS | SOURCE02仍NOT_PASS；后置freeze先验证本PASS、候选哈希绑定及零UNRES，再生成绑定review/core hashes的冻结artifact，不改候选。 |

独立实算结果如下，顺序为当前可购、临时排除、结构不合格、未决。

| 范围 | CURRENTLY_AVAILABLE | TEMPORARY_CURRENT_EXCLUSION | INELIGIBLE | UNRESOLVED |
|---|---:|---:|---:|---:|
| SP500 | 5 | 16 | 0 | 0 |
| NASDAQ100 | 24 | 32 | 2 | 0 |
| 全部79 | 29 | 48 | 2 | 0 |

SOURCE01覆盖精确代码为016452、017641、019172，共3；需NAV source为26，NAV next-input总29。SOURCE01工作树与SOURCE Git内容归一化换行后相同，Git无该文件差异。业务gap独立文件仅表头；源gap中306条对应当前79业务字段组添加分类CLOSED标签，同时保留RETAINED_NOT_ADMITTED，未将源准入或执行精度问题虚假清除。

**无需要修改的实质发现。CANDIDATE_APPROVAL_STATUS = APPROVED_DIRECT_SALES_BUSINESS_FREEZE。** 本Review时正式冻结JSON/MD尚未生成，审查者没有执行冻结脚本。已审后置脚本可在此精确候选保持不变且本Review仍PASS时执行。其冻结定义区分正面业务证据、临时排除、结构不合格，绑定Review和核心artifact哈希，并保持SOURCE02_STATUS=NOT_PASS。

保留限制是三个精确产品有界目录而非全站穷尽、10/10法律文件正文未读、目标3订单最低及首次/追加等scope仍PARTIAL。上述限制已透明分离；本结论闭合直销业务分类，不认证真实订单受理、NAV合同/adapter、refresh、fail-safe、terms、费用、指数/FX或生产准入。下一步为`RETURN_TO_OWNER_FOR_EXACT_NAV_SOURCE_CLOSURE`。
