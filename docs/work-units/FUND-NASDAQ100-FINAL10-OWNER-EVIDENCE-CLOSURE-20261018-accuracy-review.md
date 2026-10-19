# Fresh Independent Accuracy Review

**verdict = PASS**，范围为本轮有边界的研究裁决与真实残余披露。**不代表10条全部闭合**：华泰3条仍UNRESOLVED，Nasdaq100直销范围仍PARTIAL，SOURCE02仍NOT_PASS。

Owner后续提供两张完整官方公告渲染截图，已解除此前宝盈必读原文缺项。两图地址栏均为指定官方PDF，在第1页表尾与脚注重叠，合起来覆盖两页正文至管理人签署。Reviewer逐图目视，另核对A精确产品页销售截图；三图原附件与保全副本逐字节相同。按OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE / OWNER_EVIDENCE_ADMISSION准入，明确不是Codex直接下载，也没有原PDF二进制SHA。

- SOURCE：eaa6eb77ea1526378fb75a60c9558530eff564fc
- 新冻结候选SHA256：84d2c2cab18fdbfabf8c575b12dc891aca6d6b319a030ea22f691a855d6e5d69
- 109个候选文件已独立实算SHA，一致；核心输入、上游git blob及原附件哈希见同名前缀accuracy-review.json。
- 审查全程离线，仅写两份review；历史审查已被新证据修订，不作为本次结论依据。

| 项 | 检查 | 结论与必要理由 |
|---|---|---|
| 1 | 广发五代码 | PASS；10/14原件精确绑定代码、类别、币种。 |
| 2 | 人民币暂停 | PASS；三条10/15起暂停申购、转入、定期及不定额投资。 |
| 3 | 美元独立范围 | PASS；人民币公告美元列“-”不代表美元恢复或暂停。 |
| 4 | 美元当前状态 | PASS；两条精确官方API明确暂停且五个购买/定投开关N，TEMPORARY合理，未采用预期可购答案。 |
| 5 | 广发直销资格 | PASS；个人网上直销、类别币种申购规则与精确代码表相连，暂停期间direct仍PROVEN。 |
| 6 | 华泰三代码 | PASS；9/22原件明确A019524/C019525/I022664。 |
| 7 | 华泰5元上限 | PASS；单基金账户单笔/单日累计，含5元、含定投、A/C/I合并；未述直销豁免。 |
| 8 | 华泰10元字段 | PASS；是最低起购，不是最高限额；首次/追加及当前适用性未明确。 |
| 9 | 华泰正数范围 | 保留真实未决；正数可执行直销范围未证明，direct为PROVEN、三条UNRESOLVED合理；未断言所有金额确实不可执行。 |
| 10 | 最低与最高区分 | PASS；没有无依据假定覆盖，也没有只凭10≠5自动认定冲突。 |
| 11 | 宝盈019736 | PASS；精确A页面正常交易、1元、购买链接及网上直销，Owner销售截图另行佐证；结合公告判LIMITED_OPEN。 |
| 12 | 宝盈019737 | PASS；独立C页面及公告精确代码共同绑定，没有从A自动继承。 |
| 13 | 宝盈9/24原公告 | PASS；完整渲染本已读：9/24送出，9/28起（9/24 15:00后），每类/基金账户/单日累计申购含定投≤10元，超过10元管理人有权拒绝；赎回正常，取消调整另告，遵循对应销售机构规定。 |
| 14 | TLS与业务区分 | PASS；旧失败保留为历史transport事实，已由正面官方原文与精确页面完成裁决，非业务负面依据。 |
| 15 | Owner provenance | PASS；两张公告图及仅A销售图分别保全哈希与范围，明确非DIRECT_FETCH、非PDF二进制哈希；此前文字观察独立保留。 |
| 16 | 只改目标10条 | PASS；10行原字段修订，7行终态变化，身份字段继承。 |
| 17 | 69行继承 | PASS；每个原字段独立比对无差异；SOURCE01内容未变，工作树仅CRLF差别。 |
| 18 | 时间链 | 有限制通过；人民币恢复原件送出/生效均10/13，10/15暂停覆盖。美元9/10、9/11日期为研究者官方工具观察转录，Reviewer未重读该PDF；当前暂停有精确API独立支持。API实际观察时间、Owner阅读时点及生效日期分列。 |
| 19 | 第三方业务来源 | PASS；41条当前业务证据仅三家管理人官方主机；截图代销机构名称未作为业务来源。 |
| 20 | 79行守恒 | PASS；79行、唯一79、重复/缺失/额外均0；CSV、JSON与79行一致。 |
| 21 | eligible重建 | PASS；恰为79行中CURRENTLY_AVAILABLE的26条完整过滤结果。 |
| 22 | NAV精确join | PASS；26行按代码/类别/币种连接6个SOURCE01合同，覆盖3、待来源23，无adapter或生产准入。 |
| 23 | SOURCE02与范围门禁 | PASS；仍NOT_PASS，矩阵保留1474历史行并增加30目标业务覆盖层；保护字段和非目标gaps继承，下游缺口保留。COMPLETE仅指有边界研究及残余披露，非全部10条闭合。 |

独立实算：全79行为 **26 AVAILABLE / 48 TEMPORARY / 2 INELIGIBLE / 3 UNRESOLVED**；Nasdaq100为 **21 / 32 / 2 / 3**。华泰未决019524、019525、022664；S&P500未决0。eligible/NAV input均26行，SOURCE01覆盖016452/A/CNY、017641/A/CNY、019172/A/CNY，共3条，需新来源23条。

宝盈两条为CURRENTLY_AVAILABLE / LIMITED_OPEN，申购与定投公告上限10CNY；LIMIT_SCOPE_PARTIAL仅保留未明示的跨销售渠道聚合及额外渠道执行细则，未推断跨渠道合并或直销豁免，也不保证下单接受。下一步只返回华泰3条真实业务残余：证明最低金额当前渠道、首次/追加适用性或有效例外，使正数可执行范围成立。当前尚不能进入“全部业务分类结束”的结论。

Schema-only review rebinding at 2026-10-18T09:35:13.774116+00:00: verify.py now reads candidate_manifest.sha256; all other108 frozen inputs are unchanged. The23 findings and PASS verdict remain unchanged.
