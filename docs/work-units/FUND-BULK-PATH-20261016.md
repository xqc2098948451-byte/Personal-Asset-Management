# 基金官方批量与关系数据有界核查（2026-10-16）

起点 `b39cc7d4f6f092867465aadf72adfadc7b48b0ea`。本轮只查基金官方批量 XBRL、代码级指数/ETF 关系、法律 QDII 清单；债券和基础设施冻结。结论：取得两个完整的**限定范围元数据集**，尚未取得能证明固定14,170目标全集的完整历史法律关系输入。

| 已验证路径 | 实际结果 | 完整性边界 |
| --- | --- | --- |
| EID基金查询 QDII类别 | 19页、369行/369码/369 fundId；fixed精确326，外部43；末页9行，terminal空，首/中部ordered rows与total重验一致 | 仅捕获时段当前平台类别；无cutoff/history字段；不是法律QDII全集 |
| 上交所FUND_LIST/subClass33 | 128行/128码，total128；fixed精确124；代码级INDEX_CODE/INDEX_NAME真实有值 | 当前跨境ETF；不覆盖场外/联接全集和历史变更；跨境不等于法律QDII |
| EID实例/高级查询脚本 | 沿实际src取得6份新HTML/JS，验证report与fund查询合同；XBRL标准子页仅嵌入既有Overview | 所读脚本未披露rawXML/批量实填0036/ETF关系出口；不作全站不存在断言 |
| 官网业务办理指引ZIP | 5页2023-05 PDF + 3附件；含2025-12证书表，日期分开保存 | 报送平台要求绑定IP与CA/EKey；未访问报送平台。联系人“批量导入”模板不是XBRL实例批量下载 |
| AMAC/SZSE有界核查 | AMAC实际是指数要素字典（total82），无基金码；SZSE首面返回当前基金清单total1071 | 未见所需法律QDII/指数/联接字段；未扩展无关1071全量 |

EID类别能召回known39/39（通用过滤后精确code join，无手工补回），却只召回既有法律QDII阳性52/59。7个遗漏已逐码查询：018475被列FOF；021044、027164、027765、520590列股票型；025852、026259列混合型。这些是平台类别与已审法律性质不一致的反例，既有法律证据不被新标签覆盖。详见[反例表](FUND-BULK-PATH-20261016-qdii-counterexamples.csv)及[限定范围枚举seal](FUND-BULK-PATH-20261016-eid-qdii-registry-seal.json)。

上交所SPX/NDX关系共7码：513100、513110、513300、513390、513500、513650、513870；全部已在known39内，新增候选0。326与AMAC历史aggregate342不能做总量相减证明，43个outside-fixed也不统一判post-cutoff。[EID369](FUND-BULK-PATH-20261016-eid-qdii-registry.csv)、[SSE128](FUND-BULK-PATH-20261016-sse-index-relations.csv)分别保存逐码原件绑定；新观察不回填旧历史数据集。

根请求39次EID均200、失败0、重试0，最小start→start 5.470776秒、end→start 5.100098秒；QDII目录19页加3次验证共22次。另有20次非EID官方HTTP尝试、16份成功raw；该支线在收到间隔指令前未施加5.1秒最小间隔，不能宣称该20次满足EID节流纪律；收到指令后无后续请求。Web工具结果另存为工具输出，不冒充HTTP原字节。[请求及hash清单](FUND-BULK-PATH-20261016-raw-manifest.json)。

正文限制：新基金法律正文请求0；业务办理指引ZIP请求1；未开展批量正文扩张。当前QDII fixed集合中264个尚未分类，若仅逐一走现有view+HTML，条件场景528请求，尚不含版本/历史补缺；这个有限阳性研究子集**不能闭合全集**。原13743份未审现目录正文×2=27486仍只是条件场景，非不可降低的数学下界。超过2000前继续重评。[范围重评与精确后继条件](FUND-BULK-PATH-20261016-bounded-path-reassessment.json)。

最小剩余输入二选一：①官方按码实填的标的指数/目标ETF批量数据，覆盖fixed全集、2026-06-30及转型历史；②同cutoff完整法律QDII代码成员与历史映射，再逐码核算真正需补的法律正文。当前369标签、SSE128、taxonomy/元素字典、认证报送系统均不能替代这项输入。仍有仅schema/指南/展示辅助性质的已披露链接，具体处置与能力边界见[核查矩阵](FUND-BULK-PATH-20261016-capability-matrix.json)；不声称已证明所有可能官方路径耗尽。

基金状态继承：法律corpus84；目标下界39（SP500 10/Nasdaq100 29）、non-target45；remaining_possible_target_unknown14086；完整target及required OTC数量UNKNOWN；法律QDII阳性59、完整交集NOT_CLOSED。既有35负控和关系图Git blob未改；新法律分类/份额/current/边0。known78/current25/0/27/2/24及原as-of不刷新。FUND_BUSINESS=PARTIAL、SOURCE02=NOT_PASS。业务语料缺口独立于基础设施实现缺口。

债券SOURCE05 NOT_PASS继承；新债券请求/证据/terms/quote POST均0。66 frozen及backend/frontend/ops/.gpt-codex、六STOP refs保持；无backend full，1946仅历史同树。Transport/BodyStore NOT_ADMITTED；WU014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；Scheduler/Cleanup DISABLED；Figma PENDING/WU031..038 HOLD；Release/Deployment NOT_PASSED；Gate8/9 UNCLAIMED；Server NOT_AUTHORIZED。

作者时点：fresh exact-Work准确性审查待完成，之后仅增审查索引和状态前缀，再普通集成main/final seal。准确性审查不授予business/source/runtime gate。所有历史文件保持原Git blob，除DEVELOPMENT_STATUS前缀；最终main/remote/clean由external `fund-bulk-path-evidence-20261016/final-main-seal.json`绑定。

官方入口：[EID基金查询业务脚本](http://eid.csrc.gov.cn/fund/js/fund_query.js)、[EID业务办理指引](http://eid.csrc.gov.cn/fund/disclose/download_guide_file.do)、[上交所跨境ETF列表](https://www.sse.com.cn/assortment/fund/etf/list/)、[AMAC基准要素库](https://www.amac.org.cn/fwdt/wyc/jgcprycx/cpcx/gmjjyjbjjzyskcx/)。实际查询URL/参数、原始bytes/hash和抓取时间见结构化清单；入口标题不代替原始响应证据。
