# SOURCE-02 固定快照 closure 候选（2026-10-15）

本包基于 `81c7ea4a27189bfc3681ff63246d365ef3682160`，分支 `source02-closure-20261015`，角色为证据作者。**SOURCE-02 仍 NOT_PASS；本文所有新增闭合及计数均为 author candidate，待 fresh exact-SHA 独立复核。** WU-014/016 未实施，accepted manifest 未改变。本分支起点 Product/Frontend V3、Architecture V11、Plan V8 的55个冻结正文逐项核对；不从其他 lane 的新主干版本改写本轮起点证据。

固定范围仍是中国证监会《公募基金产品索引（截至2026-06-30）》，原件 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。完整 target universe 和完整 required shares 仍 UNKNOWN。307发现候选、40明确名称主码均不等于已接受完整范围。

| 项目 | 继承起点 | 本包作者候选 |
| --- | --- | --- |
| 既有13条关系 | 11/13 | **13/13**；只新增016532→159501、019524→513110 |
| 既有40主码管理人 | 39/40 | **40/40**；只新增159501精确管理人绑定 |
| 82既有份额：官方当前正面 / absence | 22 / 0 | **22 / 0** |
| 临时排除 / 不适格 / 未决 | 22 / 18 / 20 | **26 / 18 / 16**；只改嘉实四行 |
| 五个独立missing vectors | 5未闭合 | 3个精确已知法律向量候选、1个明确场内ETF无需OTC向量、1个官方打开失败；不并入82行 |

机器包为 [SOURCE02-closure-evidence-20261015.json](SOURCE02-closure-evidence-20261015.json)，保留每项准确URL、文档身份、时间语义、页面/section、精确短摘录及派生文本hash、输入Git blob及Git归一化SHA256。新增法律文本可证明精确历史事实的候选，不以缺原PDF字节自动否定；生产MD-03的raw hash约束不变。WEB_TEXT_ONLY的原始响应hash、上游获取时间均明确UNKNOWN；转录归档时间不冒充获取时间，派生text hash不冒充PDF hash，失败截图不声称视觉验证。直接guarded HTTP仅1次DNS、1次HTTP200；web工具内部HTTP数量不可观察。

| 新事实 | 精确官方依据及边界 |
| --- | --- |
| 016532→159501 | [嘉实2023年第4季度报告](https://www.jsfund.cn/plat_files/upload/product_ann/20240118/202401181705568859743/%E5%98%89%E5%AE%9E%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E5%8F%91%E8%B5%B7%E5%BC%8F%E8%81%94%E6%8E%A5%E5%9F%BA%E9%87%91%EF%BC%88QDII%EF%BC%892023%E5%B9%B4%E7%AC%AC4%E5%AD%A3%E5%BA%A6%E6%8A%A5%E5%91%8A.pdf)，正文P1明确旧指数基金变为ETF联接，P2 §2.1.1与P3目标基金表将法定名、159501、管理人嘉实基金管理有限公司及NASDAQ100基准绑定。该法律关系适用已识别同一基金份额，不从简称猜ETF码。 |
| 019524→513110 | [华泰柏瑞2025年第2季度报告](https://static.cninfo.com.cn/finalpage/2025-07-21/1224226574.PDF)，P1主码019524、P2联接策略、P3 §2.1.1目标基金513110及华泰柏瑞管理人；同页A019524/C019525/I022664。CNINFO是官方披露平台承载的发行人法律文件，不冒充管理人当前直销状态接口。 |
| 159501管理人 | [嘉实官方PCF](https://www.jsfund.cn/Services/cn/jsp/pcf/index.jsp?SiteID=1&fundcode=159501)，2024-08-23历史PCF，UTF8原始HTML LF522–535同表明列名称、基金管理公司名称、159501。原始响应74,145 bytes，SHA256 `dd4c21f597050063e0af3357bf9f5b93c0765ad9a309df4eb1e3133797adedc9`，capture `2026-10-15T04:20:25.414877+00:00`。只证明身份，不证明当前可申购。 |
| 嘉实原四份额个人自身直销 | [2022年开放公告](https://www.jsfund.cn/plat_files/upload/product_ann/20220919/202209191663570601383/%E5%85%B3%E4%BA%8E%E5%98%89%E5%AE%9E%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E6%8C%87%E6%95%B0%E5%9E%8B%E5%8F%91%E8%B5%B7%E5%BC%8F%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%EF%BC%88QDII%EF%BC%89%E5%BC%80%E6%94%BE%E6%97%A5%E5%B8%B8%E7%94%B3%E8%B4%AD%E3%80%81%E8%B5%8E%E5%9B%9E%E5%8F%8A%E5%AE%9A%E6%8A%95%E4%B8%9A%E5%8A%A1%E7%9A%84%E5%85%AC%E5%91%8A.pdf)P0明列个人投资者及016532/016533人民币A/C、016534/016535美元现汇A/C；P1申购条款分别明确人民币网上直销/柜台和美元柜台。不把美元柜台当网上直销。结合前述法律变更连续性及继承wave6已保全的2026-02-03起精确全面暂停，四行才转临时排除；没有重取或重证已成立暂停。 |
| 嘉实I021838 | [发行人2024-07-17增加I类公告](https://paper.cnstock.com/html/2024-07/17/content_1944256.htm)明确I仅人民币、2024-07-18开放及管理人直销中心/网上直销。该I实际开通范围已补；“投资者可自由选择”与旧基金个人定义能否构成精确个人I授权，留独立事实裁定。I仍未决，未以相邻A/C自动升级。 |

新增PCF原件外部保存目录为 `D:/Asset Manage/continuation-evidence/source02-closure-20261015/`。首次复用私有目录bootstrap在创建前因PowerShell模块冲突失败，后续patch意外创建继承ACL目录，PCF公开材料捕获后才将目录和文件收紧至当前SID；原内容hash未变。`privacy-bootstrap-failure-and-correction.json`记录具体失败、前后SDDL和纠正时点。本包不声称从创建起已原子私有保全，也不将已纠正ACL问题冒充原件内容失效。

| 五missing | 精确新增向量 / 仍缺 |
| --- | --- |
| 007721 | [管理人A/C概要](https://cdn-thweb.tianhongjijin.com.cn/fundnotice/c44da0a5844f6bb2e1145b7b5604d9c1.pdf)与[2026-03-31管理人公告](https://cdn-thweb.tianhongjijin.com.cn/fundnotice/5cdac8158d1b8ac199ae56edbc4ff329.pdf)、[2024-12-25法律公告](https://static.cninfo.com.cn/finalpage/2024-12-25/1222134470.PDF)共同明确A007721/C007722/D022523，三者人民币；D不能遗漏。该FOF以标普500指数基金/ETF跟踪，不虚构唯一境内target ETF。仍缺snapshot完整向量连续性、个人自身直销及当前状态。 |
| 018043 | [管理人A/C概要](https://cdn-thweb.tianhongjijin.com.cn/fundnotice/20230314%E5%A4%A9%E5%BC%98%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E6%8C%87%E6%95%B0%E5%9E%8B%E5%8F%91%E8%B5%B7%E5%BC%8F%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%EF%BC%88QDII%EF%BC%89%E4%BA%A7%E5%93%81%E8%B5%84%E6%96%99%E6%A6%82%E8%A6%81.pdf)、[2024-11-01管理人D开放公告](https://cdn-thweb.tianhongjijin.com.cn/fundnotice/b6bdf5e2f30c6292d5d958a86b391f2d.pdf)、[精确D产品概要](https://static.cninfo.com.cn/finalpage/2024-11-01/1221597714.PDF)共同明确A018043/C018044/D022525均人民币、NASDAQ100。D首次开放的自身直销条款已补；仍缺完整性连续性、精确个人范围及当前状态。失败的2026公告不充当证据。 |
| 513110 | [2026-03-18上交所官方产品概要](https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-03-18/513110_20260318_VEFR.pdf)P0明确513110、华泰柏瑞、人民币、上交所上市及交易型开放式；作为场内ETF目标身份闭合，不构造OTC A/C/USD兄弟份额。 |
| 019524 | [2025Q2报告](https://static.cninfo.com.cn/finalpage/2025-07-21/1224226574.PDF)明确A019524/C019525/I022664，[2025-06-19公告](https://static.cninfo.com.cn/finalpage/2025-06-19/1223912171.PDF)逐类代码列及人民币元单位交叉确认各币种，另有[精确A概要](https://static.cninfo.com.cn/finalpage/2024-06-18/1220381617.PDF)。仍缺完整性连续性、个人自身直销及当前状态。 |
| 019736 | 多个不同管理人官方prospectus、年度/中期报告、C类概要及CNINFO年度报告实际open均InternalError。准确链接在机器包failed checks，官方搜索摘录仅保留A019736/C019737人民币线索。未从C概要借A资格、未以搜索未命中作不存在证明。 |

完整307行投影在 [matrix CSV](SOURCE02-closure-matrix-20261015.csv)：**38 known target relation候选、1明确不属于目标（096001等权标普500）、268剩余法律关系歧义**。剩余含原267名称发现候选及宝盈019736，007896混合benchmark单独标明；每行保留CSRC locator、主码、目标关系、管理人、已知所需份额和剩余依据。没有按名称把267行排除；各行required-vector-complete仍UNKNOWN。因此这一确定性矩阵缩小并定位缺口，但不能构成完整target-universe证明。13条既有关系的全投影另存JSON `known_relation_projection`，不声称完整反向联接集合。

[82行CSV](SOURCE02-closure-rows-20261015.csv)及JSON逐行继承v10七前提引用，对新增四行明确delta与wave6当前精确暂停原件/时间；[40管理人CSV](SOURCE02-closure-managers-20261015.csv)只有159501新增身份事实。16未决代码均单独可定位，按缺口如下。

| 代码 | 实际补证及最小下一步 |
| --- | --- |
| 021838 | I开通及关系已补；精确个人I适用范围待独立事实裁定。 |
| 161130/012870/003722/012871 | [管理人2024招募说明书](https://cdn.efunds.com.cn/owch/data/bulletin/20240627/%E6%98%93%E6%96%B9%E8%BE%BE%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E8%81%94%E6%8E%A5%E5%9F%BA%E9%87%91%EF%BC%88LOF%EF%BC%89%E6%9B%B4%E6%96%B0%E7%9A%84%E6%8B%9B%E5%8B%9F%E8%AF%B4%E6%98%8E%E4%B9%A6.pdf?from=person)P57明确人民币A/C自身柜台/网上直销，而美元A/C仅机构可在直销中心申购，个人外币未开通；[2026-03-19公告](https://cdn.efunds.com.cn/owch/data/bulletin/20260318/%E6%98%93%E6%96%B9%E8%BE%BE%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E8%81%94%E6%8E%A5%E5%9F%BA%E9%87%91%EF%BC%88LOF%EF%BC%89%E6%9A%82%E5%81%9C%E7%94%B3%E8%B4%AD%E5%8F%8A%E5%AE%9A%E6%9C%9F%E5%AE%9A%E9%A2%9D%E6%8A%95%E8%B5%84%E4%B8%9A%E5%8A%A1%E7%9A%84%E5%85%AC%E5%91%8A.pdf?from=person)明确四类全面暂停、恢复另行公告。实际当前产品页先空模板再timeout，缺后续恢复/current充分检查，暂不把历史暂停当fresh October状态。 |
| 161125/012860/003718/012861 | [管理人2026-06-01招募说明书](https://cdn.efunds.com.cn/owch/data/bulletin/20260601/%E6%98%93%E6%96%B9%E8%BE%BE%E6%A0%87%E6%99%AE500%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%EF%BC%88LOF%EF%BC%89%E6%9B%B4%E6%96%B0%E7%9A%84%E6%8B%9B%E5%8B%9F%E8%AF%B4%E6%98%8E%E4%B9%A6.pdf)P51四类别/币种，P57明确同一人民币自身直销与个人外币不开放约束。人民币prior grant缩小，美元存在明确法律负面范围；仍缺当前状态及与后续渠道制度的连续性，不用代销迁移证明自身直销。 |
| 017028 | [国泰2025-01-07公告](https://st.gtfund.com/report/2025/01/%E5%85%B3%E4%BA%8E%E5%9B%BD%E6%B3%B0%E6%A0%87%E6%99%AE500%E4%BA%A4%E6%98%93%E5%9E%8B%E5%BC%80%E6%94%BE%E5%BC%8F%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E5%8F%91%E8%B5%B7%E5%BC%8F%E8%81%94%E6%8E%A5%E5%9F%BA%E9%87%91%EF%BC%88QDII%EF%BC%89%E6%9A%82%E5%81%9C%E9%9D%9E%E7%9B%B4%E9%94%80%E6%B8%A0%E9%81%93%E7%94%B3%E8%B4%AD%E5%8F%8A%E5%AE%9A%E6%9C%9F%E5%AE%9A%E9%A2%9D%E6%8A%95%E8%B5%84%E4%B8%9A%E5%8A%A1%E5%B9%B6%E8%B0%83%E6%95%B4%E7%9B%B4%E9%94%80%E6%B8%A0%E9%81%93%E4%BA%A4%E6%98%93%E9%99%90%E9%A2%9D%E7%9A%84%E5%85%AC%E5%91%8A.pdf)明确A017028/C017030人民币，直销1000、非直销暂停。仍缺精确个人适用与当前充分检查；关系017028→159612沿用wave8已闭合原件。 |
| 160213 | 原个人认购事实保留；仍缺精确类别/完整向量连续性、own-direct资格和current。2026节假日恢复保留“是否已开放以相关公告为准”，不把节假日恢复当普通申购开放。 |
| 016452/016453/021000 | 历史个人自身直销已成立，不重证；实际南方当前页是公告/产品字段为空的动态模板，2026-07-08或更新精确限额原件仍缺，保持未决。 |
| 017642 | USD CASH精确大陆个人自身直销与实际cash渠道仍缺；有限官方域检索未补新授权，不能以SPOT/CNY/银行渠道替代。 |
| 019175 | 当前首次1CNY/追加1USD与本份额美元法律语境冲突保留，等管理人权威更正，不静默改币种。 |

所有新行 `absence_rule_used=false`；没有把模板、失败、超时、脚注、非直销暂停或未命中搜索换成正面资格。recurring-use继续独立 `NOT_ADMITTED_NOT_IMPLEMENTED`，未扩大来源准入，未调网络设置或生产抓取实现。直接请求沿用PublicHTTP/SourceSpec，匿名、TLS、公网DNS、单次、限体积、拒redirect；未对已关闭direct host重试。不同官方文档的web可读性有界检查已逐项记录，工具内部传输不冒充本地guarded收据。

提交前外部 `author-verification.json`核验新raw、短摘录/转录hash、继承输入blob、82分类/4delta、40 manager/13relation、307矩阵、五missing集合、55起点冻结正文及Git范围、`git diff --check`。这是作者自检，不能替代独立review或SOURCE PASS；docs-only不运行不相关full backend，也不把用户既有1946PASS写成fresh测试。无main合并或push。Scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。

最终有界跟进：国泰7条官方域查询未取得160213的2026-09-28精确普通暂停原件，发现的节假日公告仍不能替代；但成功读取[管理人2025年第二号招募说明书](https://st.gtfund.com/report_root/2025/03/%E5%9B%BD%E6%B3%B0%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B100%E6%8C%87%E6%95%B0%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E6%9B%B4%E6%96%B0%E6%8B%9B%E5%8B%9F%E8%AF%B4%E6%98%8E%E4%B9%A6%EF%BC%882025%E5%B9%B4%E7%AC%AC%E4%BA%8C%E5%8F%B7%EF%BC%89.pdf)（84页，P6–P7投资者/直销定义、P34管理人销售、P35最低1元、P37人民币）。结合既有精确160213身份，该份额的历史个人自身直销补成候选；精确类别/完整向量连续性和当前充分检查仍缺，未决计数不变。法律候选总数18；未对失败的direct host重试，停止该查询路径。新增两条关系和个人直销关键行另外以原文逐行摘录及各行UTF8 hash保留在机器包。

CNINFO承载角色另核：[平台关于我们](https://www.cninfo.com.cn/new/index?lang=zh)实际成功打开的L241明确其为深交所信息披露官方网站，由深交所全资子公司深圳证券信息有限公司运营。该角色及短摘录hash独立记录，不把发行人法律披露平台当管理人自身直销接口，也不据此推断recurring-use许可。

独立复核后的元数据修正：嘉实2022开放公告PDF L2@P0送出日为2022-09-20，L16@P0申购起始为2022-09-22；URL目录20220919仅保留路径语义，不作为文书日期。307矩阵将本包40主码已证明的manager字段及证据引用完整投影，修补原14个空管理人字段；017028的已知向量补入同一法律公告明确的C017030人民币。required_vector_complete仍UNKNOWN，82分类、13关系、40管理人计数及原件hash均不改变。

关键原文定位再核：旧版跨文档拼接后按行号提取，导致华泰2025Q2的L96@P3误命中嘉实文档。现已对全部5个含关键逐行摘录的事实先按精确官方URL分段，再按完整line/page或page-range定位，重复窗口同一定位必须文本一致，缺行明确失败；各行保留document URL、来源分段ordinal与分段UTF8 hash。华泰L96@P3已修为华泰柏瑞管理人行，并补嘉实L60@P1-2的美元直销柜台2000美元首笔/1美元追加条款。旧错误commit保留；资格与计数不变。
