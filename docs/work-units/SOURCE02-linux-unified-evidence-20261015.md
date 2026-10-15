# SOURCE-02 Linux unified wave：官方覆盖语义与精确反例

本包是证据作者候选，base `d6a31d4a48b361e633db50468322e0d957af1370`，隔离分支 `linux-source02-evidence-20261015`。**SOURCE-02 NOT_PASS；完整官方 QDII、固定快照 QDII 交集、S&P500/Nasdaq100/合计目标及 required OTC share 数全部 UNKNOWN。** 后续须独立 exact-SHA 审查。本包没有修改 runtime、adapter、baseline、manifest、DEVELOPMENT_STATUS 或历史 STOP 根，没有生产 quote 或 scheduler 操作。

固定范围继续是证监会《公募基金产品索引（截至20260630）》的14,170个主码。重新校验 XLSX 原件 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`，不改 cutoff `2026-06-30`、issue field `2026-07-19`、web PubDate/generated `2026-08-22 19:47:19`，不推时区。

## 新取得的官方规则

正常校验 TLS 取得[证监会 QDII 实施通知](https://www.csrc.gov.cn/shanghai/c105564/c1270195/content.shtml)，完整 HTML 69,839 bytes，SHA256 `6746078f63d1a1269bcd7041514f107c6428fc21b446c7f954fea9059613a922`。六（二）（三）说明 QDII 净值至少按周计算披露，投资衍生品的按工作日计算披露，并规定估值后两个工作日的披露期限。故单一估值日返回集合本身不提供全集保证；这不是某一缺码实际采用周度净值的证明。

同样取得[《公开募集证券投资基金信息披露管理办法》](https://www.csrc.gov.cn/csrc/c106256/c1653985/content.shtml)，74,812 bytes，SHA256 `25351982dc9153f9788182201fe68bc15331ae876a58751805a3396d4a382456`。第十四条保留特殊品种规则，第十九条允许合同生效不足两个月的基金不编制当期定期报告，第二十条规定终止后的清算报告。允许省略不等于证明某一管理人的具体缺报原因；没有以法规上的义务反推 EID 查询实现完整。

## Q2 与 NAV / 中报的精确差集

复用已经取得的公开 UI 查询形状，只将报告类别改成官方元数据中的第二季度报告 `FB030020`，仍是 QDII filter `6020-6050`、2026年、每页20。17页完整返回324条，报告 id / fund id / 显式主代码各324个唯一值，fixed 主码 exact join 为323。[Q2 目录 CSV](SOURCE02-linux-unified-evidence-20261015-q2-catalog.csv)保留每页 hash、定位、日期及原件链接；这是该 query 的完整分页，不是法律 QDII 全集。

| 集合差 | 精确代码 |
| --- | --- |
| 既有327个 NAV 母行主码 − 本次Q2 | 026492、027205、027379 |
| Q2 − 既有 NAV 母行主码 | 空 |
| Q2 − 既有中报 | 018336 |
| 既有中报 − Q2 | 027379 |
| 既有 NAV 母行主码 −（Q2 ∪ 中报） | 026492、027205 |

完整法律原件补成以下事实，均有 paired JSON 的准确 URL、raw hash、PDF物理页和提取页 hash：

- **018336**：[Q2](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1533180)物理P2–3覆盖截至6月30日的报告与主码/目标ETF159850；[终止公告](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1530780)P1及[清算报告](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1551488)P1/P3说明最后运作日2026-07-20、2026-07-21进入清算、清算报告公告日2026-08-14。不能按后来终止把它从6月30日集合排除，也没有取得“为何未编中报”的官方具体归因。
- **026492**：[生效公告](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1496187)P1将精确代码与2026-05-27生效日绑定；**027205**：[生效公告](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1511230)P1将主码与2026-06-24绑定。两者在cutoff时不足两个月，满足可豁免条件，不是快照后产品；未冒称已证明其真实缺报原因。
- **027379**：沿用既有成功详情中的2026-06-02生效日。中报有而Q2无，与“可以省略、不是必须省略”的规则相容；不重新访问已取页面，不按代码大小推新旧。
- **025587**：[新取完整2026中报](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1566830)70页，P5明确主码/交易码025587、2025-11-26生效，以及A025587/C025589均为人民币。它仍不在fixed exact code set，遗漏原因 UNKNOWN；没有把相似名称或前身代码模糊映射进固定快照。

另一次相邻估值日2026-06-26的首20行查询总量同为806，但未继续分页；不把相同总量当相同成员集合，更不据此作完整性结论。

## 单一类型过滤不能承担法律 QDII 完整性证明

仅在原307发现队列与旧326交集中做离线差集，选取七个已有精确主码继续核对。名称只选调查线索；法律身份来自完整法定中报、生效公告或实际详情链接的招募说明书，与主码/合同/注册或跨境投资条款组合核对。

| 固定主码 | EID 当前详情类别 | 法律原件及物理页 | 证明范围 |
| --- | --- | --- | --- |
| 018475 | 基金中基金（FOF） | [中报1566863](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1566863)，P5/P22 | QDII合同及境外额度机制；018475→159202，既有其他指数事实保留 |
| 021044 | 股票型 | [中报1562774](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1562774)，P5/P19–20 | QDII注册合同及境外额度机制；主码/目标ETF159519 |
| 520590 | 股票型 | [中报1561255](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1561255)，P5/P35 | 精确主码及明确“QDII基金”法律披露；场内ETF不造OTC兄弟份额 |
| 025852 | 混合型 | [中报1571886](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1571886)，P5/P17–18 | 精确身份、QDII合同及境外额度机制 |
| 026259 | 混合型 | [中报1565384](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1565384)，P5/P17–18 | QDII注册批复、合同、生效日与境外额度机制 |
| 027765 | 股票型 | [生效公告1506105](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1506105)，P1 | 主码、QDII合同、注册号及2026-06-12生效日 |
| 027164 | 股票型 | [招募1593324](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1593324)，P3 | 详情主码及实际文书链接绑定；原QDII合同2026-06-02生效，新联接合同到2026-10-16才生效，不能倒推为cutoff联接 |

七码都在fixed、不在旧完整分页的QDII NAV及中报集合。以公开UI的精确代码和 `fundType=all` 查询同一2026-06-30估值日，取得全部13条结果（各query≤20条），均与验证返回的fund id一致。[七例 CSV](SOURCE02-linux-unified-evidence-20261015-cross-type-cases.csv)绑定详情/净值/法律原件。它们证实旧观察集合不能覆盖全部法律QDII；未执行同刻成对过滤实验，不把两次捕获差异全部归因于某个内部实现。

这13条结果的 `$.aaData[].fund.fundType.code` 均是请求中的字面值 **`all`**，而非上述FOF/股票/混合类别。因此这个字段单独不能作为独立行级法律分类标签。只记录实际值与请求关联，不推测后端赋值代码或所有其他值都会回显。旧 `6020-6050 = QDII` 官方filter标签、806/327/326的实际观察、所有原件和已证法律事实均保留；没有改写历史受审包。旧326加这七码的观察并集为333，**333同样不是完整QDII数或完整交集数**；也不能用中基协342汇总做减法闭合。

本轮未建立全部 S&P500/Nasdaq100 target/share vector，不把这些额外法律向量并入既有82行，不从NAV或报表人民币计价单位推交易币种。已读到的其他指数/主动策略只是精确文书内事实，不扩展为全市场排除规则。

## 当前状态、采集边界与验证

既有82行 taxonomy 继续 **22 / 0 / 27 / 18 / 15**，13/13已知关系、40/40已知管理人不变。15未决仍是 `003718,003722,012860,012861,012870,012871,016452,016453,017028,017642,019175,021000,160213,161125,161130`。本轮manager-current成功检查数为0，不使用absence rule；完整required universe未定，不重试关闭的manager host或重证已成立历史grant。

本波58次本地单次请求：51 GET、7个精确代码公开UI只读POST，58个完整HTTP200，0网络失败。独立脚本严格串行，保存跨脚本同host end→start账，最小5.100037秒、低于5秒的0次。网页工具另3次调用（2 search query、2 open目标、2 find目标），其内部请求/重试/peer/间隔不可观察，不计入本地5秒合格声明；首轮搜索仅保留作者摘要，后两轮工具原文已归档，不能称完整工具审计。

027164生效公告精确目录成功返回0条，脚本原先预期1条的断言失败并停止该路径；未重试该query，未把0解释为基金不存在。随后只取此前详情实际已链接的一份更新招募；其原合同日期与未来变更生效日清楚分开。网络请求成功与离线断言失败分别记录，不改任何生产root失败计数。

全部EID内容仍经公开HTTP取得，raw/hash证明保存了观察内容，不是HTTPS认证来源证明；未关闭TLS校验、改代理/DNS、跟随降级redirect、认证或绕限制，未授予生产HTTP例外。CSRC两份规则使用默认CA验证TLS。外部目录 `D:\Asset Manage\linux-unified-evidence-20261015\source02` 在写入前已设置当前SID专属protected DACL。只保存公开证据与离线派生，不接入DB/BodyStore/业务预算。

[机器包](SOURCE02-linux-unified-evidence-20261015.json)及外部 `build-package.py` 可重跑原件58个hash/size、固定原件hash、17页分页、代码/id唯一性、精确差集、七例与实际法律链接、13条NAV字段值、64冻结正文逐blob和backend tree。19个关键页已渲染目视核对，12页有Poppler字体替代提示；中文、代码、日期及表格列映射可读，不声称读图复核了全部PDF页。JSON保留准确原始URL/时间/大小/MIME/hash及页定位；WEB_TOOL_TEXT_ONLY hash不冒充官方原始字节hash。

作者校验64 frozen / mismatch0；backend tree仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。提交前执行JSON/CSV重读、Git文件范围核验和 `git diff --check`。Docs-only不运行full backend，不继承历史1946为fresh结果。本包不自签独立review或SOURCE PASS；scheduler/cleanup DISABLED、Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED、server NOT_AUTHORIZED。

下一具体工作首先是独立审查本精确commit，再取得跨EID类别的官方代码级法律QDII覆盖/导出或有权威覆盖说明的分类方法，明确历史适用期、清盘、无NAV和报告豁免处理。继续补满 `6020-6050` 的日期或分页不能单独解决这个缺口。完整required universe确定后，再补全目标/份额/币种，并只刷新实际必需份额的manager-own-direct当前状态。
