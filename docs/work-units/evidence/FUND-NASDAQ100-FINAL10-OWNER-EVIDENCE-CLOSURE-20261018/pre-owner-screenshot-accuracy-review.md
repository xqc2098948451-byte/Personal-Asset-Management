# Fresh Independent Accuracy Review

**verdict = BLOCKED**。这是未完成全部必做输入的研究检查点，不能报告 final10 closure COMPLETE。候选数据完整性核验通过；未发现需要额外更改终态分类的问题。

本审查离线执行，未联网、未修改研究或实现数据，未复用上一轮 Reviewer 结论。独立核对官方原件保全图像、当前精确页面/API、Owner provenance，以及上游与派生结果。

- SOURCE：`eaa6eb77ea1526378fb75a60c9558530eff564fc`
- 冻结候选：`FUND-NASDAQ100-FINAL10-OWNER-EVIDENCE-CLOSURE-20261018-review-candidate.json`
- 候选 SHA256：`e77a908c7bef4198647fb33899e4f7ea10734f8286e3efa2b289519e78924871`
- 清单全部100文件已独立实算 SHA256，一致。核心输入、上游 git blob、SOURCE01 工作树及额外读取材料的哈希绑定见同名前缀 `accuracy-review.json`。

| 项 | 检查 | 结论与必要理由 |
|---|---|---|
| 1 | 广发五个代码 | PASS；10/14原件五列明确绑定代码、类别、币种。 |
| 2 | 广发人民币暂停 | PASS；三条自10/15暂停申购、转入、定期及不定额投资。 |
| 3 | 美元独立范围 | PASS；人民币公告美元列为“-”，不推导美元恢复或暂停。 |
| 4 | 美元当前申购 | PASS；两条精确官方API均明确暂停，五个申购/定投开关为N，故裁决TEMPORARY。预期可购方向未被强行采用。 |
| 5 | 广发管理人直销 | PASS；招募说明书个人网上直销、类别币种申购规则与五代码表相连。 |
| 6 | 华泰三个代码 | PASS；9/22原件明确A019524/C019525/I022664。 |
| 7 | 华泰5元语义 | PASS；单基金账户单笔或单日累计超过5元可拒绝，含5元、含定投、A/C/I合并，未明示直销豁免。 |
| 8 | 华泰10元字段 | PASS；确为直销最低起购，非最高限额；首次/追加及当前例外未明确。 |
| 9 | 华泰正数区间 | 保留真实未决；当前直销可执行正数范围未证明，direct仍PROVEN，三条UNRESOLVED合理。 |
| 10 | 最低与最高区分 | PASS；没有无依据假定覆盖，也没有仅凭10≠5断言实际所有金额不可执行。 |
| 11 | 宝盈019736 | PASS；精确A人民币页正常交易、1元起购、精确购买链接及网上直销均明示。 |
| 12 | 宝盈019737 | PASS；独立C人民币精确页面支持当前状态与直销，未从A自动继承。 |
| 13 | 宝盈9/24原件 | **BLOCKED**；86ef…pdf正文未读。金额、生效、渠道、A/C聚合及定投范围不能裁定；用户§16及Review第13项尚未完成。 |
| 14 | TLS与业务区分 | PASS；工具失败仅作transport记录，未当作业务不存在；DCA未因链接而升级为已证明。 |
| 15 | Owner provenance | PASS；仅019736文字页面观察按OWNER_EVIDENCE_ADMISSION纳入，明确无截图附件，未伪装成Codex直接抓取。 |
| 16 | 只改目标10条 | PASS；10行字段修订、7行终态变化，无范围外代码变动。 |
| 17 | 69行继承 | PASS；每个原字段逐项比较无差异；SOURCE01仅有工作树CRLF差异，内容与源blob一致。 |
| 18 | 时间链 | 有限制通过；人民币恢复原件送出/生效均10/13，后被10/15暂停覆盖。美元9/10、9/11日期只保留研究者官方工具观察转录，离线Reviewer未独立重读该PDF原件；当前暂停另有精确API独立支持。目录日期、观察时间与生效日期已分开。 |
| 19 | 第三方业务来源 | PASS；39条本轮业务证据仅使用三家基金管理人官方主机。 |
| 20 | 79行守恒 | PASS；79行、唯一79、重复/缺失/额外均0。 |
| 21 | eligible重建 | PASS；恰为79行中CURRENTLY_AVAILABLE的26行完整过滤结果。 |
| 22 | NAV精确join | PASS；26行按代码/类别/币种连接6个SOURCE01合同，覆盖3、待来源23，无adapter或生产准入。 |
| 23 | SOURCE02门禁 | PASS；仍NOT_PASS。矩阵保留1474历史行、增加30条目标业务覆盖层；非目标和受保护gap字段继承，NAV/fees/index/FX/adapter/refresh/fail-safe/terms/admission缺口保留。 |

独立实算：全79行为 **26 AVAILABLE / 48 TEMPORARY / 2 INELIGIBLE / 3 UNRESOLVED**；Nasdaq100为 **21 / 32 / 2 / 3**，未决代码为019524、019525、022664；S&P500未决0。eligible与NAV input均26行，SOURCE01覆盖016452/A/CNY、017641/A/CNY、019172/A/CNY，共3条，需新NAV来源23条。

宝盈两条AVAILABLE/OPEN仅代表已证实的当前正面研究分类，限额仍LIMIT_SCOPE_PARTIAL、定投未证明，不代表必读公告已闭合、下单保证或生产准入。应取得9/24官方原件正文并保留真实provenance，完成限额重审；华泰另需最低金额当前适用性或有效例外证据。之后重建派生物并重新审查。当前仅可封存为 **INCOMPLETE_BLOCKED_RESEARCH_CHECKPOINT**。
