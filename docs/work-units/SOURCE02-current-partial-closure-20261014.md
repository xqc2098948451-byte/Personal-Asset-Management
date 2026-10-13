# SOURCE-02 当前精确份额补充（整体 NOT_PASS）

只追加实际已识别管理人的匿名官方 evidence，未调查代销渠道。v6 的61行、所有旧列逐值保留于 v7；新增 closure_* 列是本轮判断，followup_* 仍为旧判断。新增三个真实份额019442、040047、040048，共64行。JSON为原件/provenance/locator/实际HTTP200的逐份额绑定。本局部补充已通过精确独立 review 并集成（见文末），整体 SOURCE-02 仍 NOT_PASS，WU-014 未实施。

| 当前分类 | 精确份额 / 状态 |
| --- | --- |
| VERIFIED_CURRENT_ELIGIBLE，6 | 既有招商019547 A/CNY、019548 C/CNY；新增华安040046 A/CNY、014978 C/CNY；万家019441 A/CNY、019442 C/CNY |
| TEMPORARY_CURRENT_EXCLUSION，10 | 博时016055、016056、016057、016058、024237、050025、006075、013425、013499、018738；旧证据与币种保留 |
| 未解决，32 | 31 NO_MANAGER_DIRECT_SALES_EVIDENCE、1 SHARE_CLASS_UNRESOLVED；精确代码见 JSON 的 unresolved_codes，不使用第三方渠道补资格 |
| 范围外，16 | 15 EXCLUDED_ETF_EXCHANGE_ONLY、1 EXCLUDED_BENCHMARK_MISMATCH；不混入 OTC eligible pool |

华安最新2026年第1号招募说明书（2026-09-18，219物理页）p11个人投资者、p62管理人电子直销人民币最低1元、p106管理人电子直销渠道；p10目标ETF全名、p36精确Nasdaq100 benchmark。2026-09-23公告p1/p2明确四份额代码/币种，自09-24人民币 A/C 单日每账户每份额“申购+定投”累计 **≤5元**；这是有限额但仍可新增申购，不能记作完全暂停。当前精确A/C产品页面与公告联合证明 snapshot 状态，不能无限期继承。美元现钞040047/现汇040048虽然真实存在，最新法律原件明确直销机构不开通个人外币申购及美元现钞申购；没有 otherwise mainland-personal direct 资格，故保留 NO_MANAGER_DIRECT_SALES_EVIDENCE 并注明明确限制，不冒称 temporary eligible suspension，也不推定用户有USD持仓。

万家官方当前目录/产品明确实际A019441和此前遗漏的C019442；自身链接的静态 metadata 用 JSONDecoder 读取确切对象，不执行 JS。两对象 full legal name/class、status=1/statusStr=正常开放、benchmark一致。2026年第1号招募说明书（07-08，148物理页）p9个人投资者、p11元=人民币元、p12 A/C、p13直销=管理人、p32 direct index/benchmark、p51/p53/p100管理人电子直销；电子最低1元。09-28公告只取消24亿元总规模上限，直销单日每账户 A+C“申购+定投”合计仍 **<100元（不含100）**。柜台最低100元与该上限不可共同满足，但电子直销最低1元能够满足，不能据此把整个直销份额排除或误写≤100/每类各100。

法律/限额四原件 SHA256：华安legal `320c438faf30ed55921981ee4350f88f59ee644b42a0b354adb3d91d31b982dc`、notice `142e02573ebbd0d8c037818f20636825c436b17bb69fce8a6b3e289c5230aa7e`；万家legal `d0b513eaf1728b14b65c50205c2a389780a06970169e49f3ee47ecd8ae5b044d`、notice `404abe6fb50626ea231069ae88dcf5803606c99fc2b1cc3fcba2aedef6dd8e8a`。精确URL、body paths、UTC fetched_at、各 observed status200与另外五个当前页面/static原件在 JSON。旧2025文件/错误公告目录采样全部保留不称当前文件。PDF已在 bundled runtime提取并渲染读取限额原页及两最新法律直销最低额/外币限制原页，原始字节未修改。

## REQUIRED 完整性缺口

整体 coverage仍 NOT_PASS。剩余32份额（含160213类别/币种未闭合）、五个无精确份额向量候选007721/018043/513110/019524/019736、CSRC目录后新基金/新份额/更名/名称不含指数的联接风险未完整闭合。发现遗漏C019442本身证明不能将旧61行称complete。当前有4个新增eligible证据不使这些必需项可选，也不能缩到已持仓。

天弘/华泰柏瑞 Fake-IP、宝盈PDF TLS、嘉实详情redirect、EID已封闭失败不重试，不改DNS/TLS/SSRF。易方达自身公开页面链接的trade-status日期API本轮首次精确尝试在公网DNS检查失败，HTTP0；不继续试其他同host代码。万家公开fundState带`!`/callback query不符合既有SourceSpec literal规则，HTTP前失败，不编码绕过/放宽registry；当前资格由独立官方公告/法律/静态对象证据建立，不依赖该API。生产source admission、observations、账户/持仓、active FX、scheduler/cleanup均无改变。

新增离线 helper `D:/Asset Manage/continuation-evidence/source02-closure-20261014/build_share_v7.py` 实际exit0：9原件真实hash与status200、4法律的精确原文、2静态JSON同码对象、61旧行/所有旧列保真、64 unique code及各分类计数。该构建验证不是独立审查或SOURCE PASS；新独立回执另行封存。由于 backend/test blobs 未变，无新增full backend运行。

独立 c3c8f2a 审查FAIL/1 P2（回执 SHA256 `4ffb418a4c8523c3702cbb34e7468e2d58fbdee686e0e158dc61a579cee4f39e`）：美元两行误用了人民币限额的09-24生效日。本普通补充仅把040047/040048的closure_effective_date改为UNKNOWN；法律版本日期09-18与规则起始日期分开，不改变有支持的四个人民币eligible或分类计数。旧候选、helper与回执保留；新精确SHA复审后才集成。

Final partial-evidence publication: 普通补充候选 `72f9be9b62775c28bf23e7cc939ffcd14afb55b6` 经fresh独立复审 PASS/0 material；回执 `D:/Asset Manage/continuation-evidence/independent-source02-72f9be9-review-20261014.json` SHA256 `7722ace5d8a45e3ddfec12ca0fe8156c147233b8b82374edf643350f444c6b3b`。2501旧单元格、9原件hash/真实200、35原文locators及46冻结blob重新核验；main已普通集成该局部证据。整体SOURCE-02仍NOT_PASS，完整性缺口与生产准入不因局部review变更。
