# SOURCE-06 六券合同字段组合续查（2026-10-13）

本批起点为 `main cdc64ac1d720b7e97e8fac09a89f42f64ad8ec26`，仅作 source assessment。实际券为 **250420 / 230407 / 250220 / 269953 / 2604103 / 260016**。沿用 [字段组合决议](../decisions/SOURCE-field-composition-20261013.md)、[访问续查决议](../decisions/SOURCE-06-access-continuation-20261013.md)、ARCHITECTURE_BASELINE_V6 和既有 SOURCE acceptance 边界；本报告不修改冻结文件、代码、依赖、`.gpt-codex` 或业务数据库。

结果是 **14 个有日期的显式官方字段事实 ACCEPTED、37 个 AVAILABLE_NOT_YET_VALIDATED、81 个 MISSING**，共六券 × 22 字段。ACCEPTED 的范围仅限所引用的确切历史发行人/财政部公告，不代表当前有效合同、周期采集许可、完整 convention 或 SOURCE checkpoint 已验收。**接受的当前 BondInstrumentRevision 为 0，业务报价 observation 为 0，构造的 BondCalculationInput 为 0，QuantLib 调用为 0**。SOURCE-05/06 仍 `NOT_VALIDATED`，所有其他 SOURCE、release/deployment、Gate8/Gate9 均未晋升；生产 adapter 和 cleanup 未开启。

## 既有证据与本批模型

按“农行/批准报价宇宙 → 精确 code → 当前相关六券 → ChinaBond 既有 basic/detail 安全投影 + ChinaMoney 公开披露/listing → 实際必需缺字段的发行人/财政部官方资料 → 候选 revision/input → QuantLib”的顺序处理。本批先离线保留旧候选，结合上市公告写出 `preliminary-candidate-input.json`，再按其列出的缺口请求发行人 PDF、财政部被明确引用的规则和同券续发公告。没有建立全市场合同库、惯例数据库，也没有扩展债券 selector 或广爬发行人。

[旧 SOURCE acceptance](SOURCE-acceptance-conversion-20261013.md) 的 22 字段集合完整保留：maturity、issue、value date、accrual、face、currency、coupon type/rate/frequency、redemption、nominal dates、complete schedule、document revision/effectivity、day-count variant、settlement/evaluation、payment calendar、business-day convention、compounding、ex-coupon、是否含结算日现金流、不规则期和修订链。身份与发行价另列，未暗中改变统计分母。

以下历史对象离线重算 SHA256 一致，均未覆盖：

| 历史对象 | SHA256 / 保留结论 |
| --- | --- |
| 更正后 228 行矩阵 | `83a7a1b16049e814f3b67b689d434d4b38c8ca0f327efbaf885acef67403e32f`；原 63 候选 / 165 缺失 / 0 接受保持原样 |
| SOURCE06-contract-acceptance-v1.json | `db7dd148f9887ad14298d2d99ba35635784edf57c0001b6ee14703214ef70e67`；原六券接受数均 0 保持原样 |
| 错误 selector `2604106` 原 POST | 响应 SHA256 `9dc58915aba9c592f0af94f62f9612c337fb17690336c7555c10efec260c6227`，投影 SHA256 `58ccc3effa8ea902d3abb360e8d4ca3a1a8698b441f13a834e475e37b390313e`；空结果只属于旧 selector |
| 原 SOURCE06 status-provenance correction | 对其列出的 10 个既有文件逐一校验通过；此前 helper 写死的 200 继续解释为 `2XX_ONLY / exact status NOT_RETAINED` |

原 ADBC 503、CDB 412、MOF HTTPS→HTTP downgrade/404 记录和原 POST phase 均未重试、删除或改写。旧失败不证明发行人没有资料。ChinaBond 完整 POST 响应仍按 ACR-003/004 不落盘，只引用已有 SHA256/安全投影；本批没有新 ChinaBond POST，也没有扩大 closed assessment contract。ChinaBond 风险接受由主代理独立记录，不由本报告推定生产准入。

## 精确身份、发行与单位候选

下表的 listing 是中国外汇交易中心署名的官方交易场所披露，支持确切历史身份/展示字段；它的整站合同来源角色、周期使用许可和当前 revision 未自动批准。发行人盖章公告、财政部原公告与它分别保留 provider/角色和各自日期。代码绑定采用同一原件里的 code/name，财政部未印代码的公告再以发行人、精确系列名称、起息日和到期日组合核对，不能仅凭简称或相近日期连接。

| 实际 code / 名称 | 同券证据 | 首发日候选 / 起息 / 名义到期 | 面额 / 发行价的字面口径 |
| --- | --- | --- | --- |
| 250420 / 25农发20 | E03 listing 与 E05 盖章农发行公告均绑定代码及全称 | 首发日缺失；2025-05-15 / 2035-05-15 候选 | E03 面值 100.00 元；**续发行**价 99.8000 元/百元、续发行日 2025-11-05，未覆盖首发价格/日期 |
| 230407 / 23农发07 | 既有 ChinaBond code/coupon 安全投影；本批未取得批准角色的 code/name 原始合同 | 首发、起息、到期均缺失 | 缺失；其他银行网页搜索线索没有准入，不用作替代合同 |
| 250220 / 25国开20 | E04 listing 精确 code/name；E06 国开行发行要素表第 3 行准确 code | 首发日缺失；2025-09-05 / 2035-09-05 候选 | E04 面值 100.00 元；**续发行**价 100.2400 元/百元、续发行日 2026-02-26；E06 的招标/缴款/上市日期单独保留 |
| 269953 / 26贴现国债53 | E01 同页 code/name/财政部；与 E11 精确系列名称、起息、到期相符 | 2026-08-26 候选；2026-08-27 / 2027-02-25 历史显式条款 | E01 面值 100.00 元、首发价 99.4260 元/百元，均为 listing 候选 |
| 2604103 / 26农发贴现03 | 既有 E10 原上市公告明确 code/name/农发行 | 2026-09-21 / 2026-09-24 / 2027-03-25 均为候选 | E10 面值 100.00 元、发行价 99.3400 元/百元；不把 ChinaBond `prcpl=99.34` 当兑付本金 |
| 260016 / 26附息国债16 | E02 同页 code/name/财政部；与 E12/E13 精确系列、起息、到期、1.66% 相符 | 2026-08-14 候选；2026-08-15 / 2036-08-15 历史显式条款 | E02 面值 100.00 元、首发价 100.0000 元/百元候选；E08 第三次续发价 100.15 元另记 |

首发、续发、auction/缴款、上市、起息和报价业务日期分开。`元`、`元/百元` 的 listing 字面单位没有自动变成 ISO 币种，也没有移植给 ChinaBond 柜台报价。250420 的 CNY 仅由 E05 同券明确“亿元人民币”正常化；本批没有捏造其他五券币种。两只贴现券 listing 的票面利率是 `/`、付息频率是“到期”；旧 ChinaBond `couponIntrstRate=0.0` 仍保留为未验候选，二者语义不同，未抹去原值或声明零息合同已接受。

## 22 字段统计与接受范围

追加 [132 行字段表](SOURCE06-contract-field-matrix-20261013-v2.csv)，本地证据 CSV 为 CRLF / 48,692 bytes，SHA256 `b840db10a53ee96ca005801f00aa1eac7ff3af7b00a3a11f74fbdf4a6966682a`；Git 存储同一132行内容为 LF / 48,559 bytes，Git blob `cd4f7bf26f628dc2e05bc2e37ef5841db0860256`、原始 blob 字节 SHA256 `1eed8db6a8ca785111ab17d9d7cd7278de99feacf0680c0a84b2b6e8f9d0d769`。两者仅行尾不同，旧 JSON 引用保留为本地证据哈希，不能把该哈希当作 Git blob 字节哈希。每行保留 code、字段、值/单位、状态、证据 ID/hash、原文行号或物理 PDF 页/条款、接受范围、current revision 和理由。完整 JSON 另保留旧来源的逐字段原候选及其 JSON path/hash，不以新值覆盖旧 provenance。

| 实际债券 | ACCEPTED | 候选 | MISSING | 接受的历史字段 |
| --- | ---: | ---: | ---: | --- |
| 250420 | 2 | 9 | 11 | E05 明确本计息期票息 1.78% 和人民币；接受范围为 2026-04-27 盖章公告所述 2026-05-15 付息期 |
| 230407 | 0 | 1 | 21 | 无；仅留旧票息 0.0263 候选 |
| 250220 | 0 | 8 | 14 | 无；E06 无署名日期/盖章，发行人题名和代码行作佐证，未自动完成作者、来源角色及有效版本准入 |
| 269953 | 5 | 6 | 11 | E11 明确贴现类型、起息、名义到期、按面值到期偿还结构、名义偿还日期；由 E01 精确身份连接 |
| 2604103 | 0 | 8 | 14 | 无；E10 listing 的同券事实仍为候选，发行人偿还条款/当前版本不足 |
| 260016 | 7 | 5 | 10 | E12/E13 明确固定利率、1.66%、半年付息、起息、名义到期、到期本金加末次利息结构、每年 2/15 与 8/15 名义日期规则；由 E02 身份连接 |
| **合计** | **14** | **37** | **81** | **当前有效 revision 接受数 0** |

接受项只证明所引用的历史条款及结构。例如 260016 的“本金加末次利息”不能自行补出本金面额、日计数、除息或调整后的完整金额表；269953 的“按面值偿还”也不能用未经准入的 face/currency 生成金额。未将“无证据”标为 NOT_APPLICABLE。

人工检查 260016 的明确名义付息规则，可列出 2027-02-15 起至 2036-08-15 止的 20 个未调整日期；最后一期为本金加末次利息。列表记录在离线 manifest，只核对日期边界/次数，未宣称已验证不规则首期、支付日历、应付金额、Actual/Actual reference period 或现行完整 schedule。250420 E05 仅证明一次 2026-05-15 付息事件，不能补出未来全部日期。

E08 第三次续发公告明示 260016 起息、票息、付息规则与原券一致，与 E12/E13 可并存；它不证明全部早期/后继修订已搜全。250420/250220 listing 各自的续发行合并声明只形成部分 lineage。所有 `document_revision_and_effectivity`、`change_revision_lineage` 的未闭合范围保留，未以最新抓取覆盖旧条款。

## 候选 input 与针对性规则结论

逐券候选输入仅是证据组合 manifest，没有写入 BondInstrumentRevision 或实例化业务输入。六券仍共同缺少 `complete_cashflow_schedule`、具名 `day_count_variant`、settlement/evaluation convention、payment calendar、compounding、ex-coupon applicability、是否含结算日现金流和 irregular-period applicability；缺项均为 MISSING，相关 YTM/duration/DV01/cashflow 为 `NOT_EVALUATED`。

| 实际范围 | 追加核对与剩余缺口 |
| --- | --- |
| 250420 | E05 的“法定节假日划付资金相应顺延”是资金划付文字，不能自动映射 `FOLLOWING + CHINA_IB`；仍缺首发日、完整 schedule、兑付结构、精确日历和当前 lineage |
| 230407 | 未取得允许角色的完整同券原文；coupon 候选不能独自组成合同，外部不可得保持缺失 |
| 250220 | E06 确认候选 fixed/按年/起息/到期的同代码行；未证明原发行日期、完整 nominal schedule、兑付结构、签署/当前版本及 conventions |
| 269953 / 2604103 | “贴现/到期”不能直接等同现有 `CouponType.FIXED`；旧零票息候选也不批准该适配。未将发行价、`prcpl` 或首发面额移为当前报价/兑付本金 |
| 260016 | E07 是 E13 明确引用的 2026 年第 1 号发行规则，未给出具名日计数、复利、结算日或完整支付日历；E08 同券续发只补部分 lineage |
| 六券共同 | E09 CFETS 手册物理第 14 页的 T+1 只用于实时曲线取样；第 19 页 Ti 仍依赖债券自己的计息基准；第 26 页给出估值收益率/修正久期定义，未把六券或农行柜台价格绑定到某一 compounding/day-count/calendar。该手册仅用于检查本批必需缺项，未建设通用惯例库或按公式推测合同 |

现有 `backend/pam/calculation/bonds/contracts.py` 要求显式 BondConventions、日期、position face amount 和有版本的 `bond_instrument_revision` 引用；其构造器默认 `redemption_per_100=100`、`ex_coupon_days=0` 并非来源证据，不在本批采用。`quantlib_adapter.py` 的 `_schedule` 对 `ACTUAL_ACTUAL_BOND` 还显式返回 `ACTUAL_ACTUAL_REFERENCE_PERIOD_MISSING`，因为只有日期向量不足以建立名义参考期间。故 listing 的“实际/实际”没有被映射为 ISDA/ISMA(Bond)/AFB 中任一变体；coupon 付息频率也没有被改称 yield compounding frequency。

候选 input 另缺经过准入的报价 unit/currency、确切 quote `as_of_date`、用户 position face amount、显式 settlement/evaluation dates 及接受的 revision ref。旧 `curTimeStr=15:20:35` 没有日期/时区，查询日期不能补作报价业务日。因而本批既没有“缺项默认补值后 smoke”，也没有价格反推或所谓计算成功。

## 五类别冻结矩阵

| 冻结类别 | 本批实际券 | 有日期字段 ACCEPTED | 当前合同 revision / 完整 input | SOURCE-06 |
| --- | --- | ---: | --- | --- |
| 国债 | 269953、260016 | 12 | 0 / 0 | NOT_VALIDATED |
| 地方政府债 | 当前六券无此 selector | 0 | 0 / 0 | NOT_EVALUATED；类别继续保留 |
| 国家开发银行债 | 250220 | 0 | 0 / 0 | NOT_VALIDATED |
| 中国农业发展银行债 | 250420、230407、2604103 | 2 | 0 / 0 | NOT_VALIDATED |
| 中国进出口银行债 | 当前六券无此 selector | 0 | 0 / 0 | NOT_EVALUATED；类别继续保留 |

六券只涉及三类，不是冻结五类别 checkpoint 的完整验收样本。本批不为了补类别而引入无实际 selector 的债或开展全市场合同搜索；五类别验收范围、所需边界向量和 predecessor/Gate 均不缩窄。

## 新增网络证据

全部请求由起点未修改的 `pam.market.http.PublicHTTP` 和 literal SourceRegistry 执行，单目标一次、无自动重试、default TLS、`trust_env=False`、空 cookie/auth、完整 exact HTTPS target、公网 DNS 检查、拒绝全部 redirect、5 秒同 host 间隔及明确 MIME/size 上限。每个成功响应只可断言 `2XX`，原 PublicResponse 没保留确切 HTTP status，未再次伪造 200。本批共 **11 次 GET 尝试：9 成功，2 在 HTTP 前被公网 DNS guard 拒绝；0 POST**。

以下 E01–E09 新原件、请求 JSON、helpers 和核对 manifest 位于 `D:/Asset Manage/Personal-Asset-Management-source06-contract-batch/.venv/source06-contract-followup-20261013/`。保全是本次有限人工 assessment，不是周期生产采集许可；官方匿名 HTTPS 成功不等于长期自动使用准入。

| ID / exact target | fetched UTC / MIME / bytes | 正文 SHA256 |
| --- | --- | --- |
| E01 [269953 原上市公告](https://www.chinamoney.com.cn/chinese/ltss1/20260828/3407296.html) | 2026-10-13T14:51:30.237533Z / text/html / 48071 | `979187b8ba88a42aa89e3258c4090c13d86b32898947836c34803f2d9f4d3212` |
| E02 [260016 原上市公告](https://www.chinamoney.com.cn/chinese/ltss1/20260818/3398613.html) | 2026-10-13T14:51:35.259181Z / text/html / 48079 | `d3f2ae4fcd574abe99324fce460a6ed9464602c557613bfa020e8d60e3366d09` |
| E03 [250420 续发上市公告](https://www.chinamoney.com.cn/chinese/ltss1/20251107/3227602.html?cp=ltss1) | 2026-10-13T14:54:34.888078Z / text/html / 48248 | `1f50a314879638f7717337dca6ce3eead3350c72b2ff5d4588a75a15304c89ba` |
| E04 [250220 续发上市公告](https://www.chinamoney.com.cn/chinese/ltss1/20260304/3290478.html?cp=ltss1) | 2026-10-13T14:54:39.652288Z / text/html / 48299 | `31e5cb8b4c487cf3299e33038af8a11d823648abb44fe50eb19860a38b69c2be` |
| E05 [农发行 250420 付息公告 PDF](https://www.chinamoney.com.cn/dqs/cm-s-notice-query/fileDownLoad.do?contentId=3324949&mode=save&priority=0) | 2026-10-13T14:54:44.979260Z / application/pdf / 249958 | `6ba924e2756bd93194f284dddc906ae3093f06e72f01662711b7053ba2ba879c` |
| E06 [国开行 250220 发行要素表 PDF](https://www.chinamoney.com.cn/dqs/cm-s-notice-query/fileDownLoad.do?contentId=3226168&mode=save&priority=0) | 2026-10-13T14:54:49.950581Z / application/pdf / 74449 | `ddc61808e485a19342ab687ffe8be969f2f615f514cd5eb8c1f6e82443aeab9f` |
| E07 [财政部 2026 年第 1 号](https://zwgls.mof.gov.cn/ywgg/202601/t20260106_3981390.htm) | 2026-10-13T14:58:39.125270Z / text/html / 14933 | `5ce033db05a1664b1ea8d0c2ec4512b8abd0b5025278915f71a937db65d0b8c1` |
| E08 [财政部 260016 第三次续发 164 号](https://zwgls.mof.gov.cn/ywgg/202609/t20260921_3997884.htm) | 2026-10-13T14:58:44.212428Z / text/html / 16632 | `86b4b4e6400e2aba0c9cf36a431844a3edf39253a222d0248026560aca9572e8` |
| E09 [CFETS 债券估值手册 V1.5](https://www.chinamoney.com.cn/dqs/cm-s-notice-query/fileDownLoad.do?contentId=3063307&mode=open&priority=0) | 2026-10-13T14:58:45.595616Z / application/pdf / 682999 | `7dbac571892cb7c780b9fd3df5ec187d4674402240417394183153aa4baaf401` |

被拒绝的两个 exact target 分别为 `https://www.chinamoney.org.cn/chinese/ltss1/20250620/3136680.html?cp=ltss1` 和 `https://www.chinamoney.org.cn/chinese/ltss1/20250908/3191761.html`，结果均为 `Source DNS is not wholly public`，正文无、HTTP 传输 0；未修改 DNS/Clash 或 SSRF，也未重试该 host。随后 E03/E04 是搜索独立发现的不同日期 `.com` 官方续发文档，不是替换 host 访问原 URL 的安全绕过；不能用它们补首发日期/价格。

沿用的官方原件另为：

| ID | Exact target / 原证据 | fetched UTC / SHA256 |
| --- | --- | --- |
| E10 | [2604103 上市公告](https://www.chinamoney.com.cn/chinese/ltss1/20260924/3424390.html)，WU-017 `.venv/source-admission-closure-20261013/` | 2026-10-13T08:58:07.693809Z / `3873202c91b40cfc7d5dcf063f993768369e02f13b100ce5afe2e0d59054f920` |
| E11 | [财政部贴现五十三期发行通知](https://zwgls.mof.gov.cn/ywgg/202608/t20260819_3995798.htm)，WU-018 `backend/.venv-current/source06-assessment/phase-04-new-official-documents/` | 2026-10-12T19:10:36.048063Z / `651d7756a306971b4df20282997c53adbab525e69e9e0a84c78858ea17b2768f` |
| E12 | [财政部附息十六期发行通知](https://zwgls.mof.gov.cn/ywgg/202608/t20260807_3995082.htm)，同目录 | 2026-10-12T19:11:26.171015Z / `8ead5dc5f86c2038899b9d969c9d90c9f9d5ef9823936f9597d405184d08d5a3` |
| E13 | [财政部附息十六期招标结果](https://zwgls.mof.gov.cn/ywgg/202608/t20260814_3995472.htm)，同目录 | 2026-10-12T19:11:34.397528Z / `17c9efbb6bbc91e0049384ae9f41b0c826ba806eb4918bbd574012a95bb5f995` |

## 来源角色与实际验证

| 来源/对象 | 本批可支持的范围 | 未关闭范围 |
| --- | --- | --- |
| 已有 ChinaBond POST 安全投影 | 固定 selector 的 code/coupon/报价/time-only 候选，完整原响应 hash 与 path | 合同语义、业务报价时间、price unit/currency、生产角色和周期许可均不由本批决定 |
| CFETS listing | 同原件精确 code/name/issuer、发行或续发事件与字面基础字段；为 MOF 原公告提供 dated identity bridge | 未自动接受合同供应角色、长期自动采集/保存许可或当前完整合同 |
| E05 农发行盖章付息公告 | 同 code 的本期票息、人民币、一次付息事件及署名日期 | 完整 current revision/schedule、精确 holiday/calendar/settlement/ex-coupon 未闭合 |
| E06 国开行要素表 | 精确 code 行的固息、频率、起息/兑付候选 | 作者/署名日期、有效合同角色和全部 conventions 待审 |
| MOF E11–E13 / E08 | 官方署名、有版本/日期的发行及偿付条款；不同原件各自保留 | 全 lineage/当前生效、face/currency 与精确 convention 输入仍不齐 |
| CFETS E09 方法手册 | 检查实际缺字段是否有足够具名定义，29 页保全，仅选相关页核对 | 未证明对农行柜台价格或各券合同的适用性，不提供全市场 convention 默认值 |

本批用原受锁 Python runtime 获取证据；pypdf 只在独立 bundle runtime 离线读取，Poppler 将 E05 全 2 页、E06 全 1 页和 E09 相关物理第 14/19/26 页渲染后逐页查看。E05 是扫描 PDF，文本提取为空，coupon/印章/日期来自实际像素核对；E09 公式文本提取有字体乱码，结论以完整相关页图像复核，未利用乱码推定公式。未安装或修改项目依赖，未执行 PDF 脚本、表单或外链。

离线验证检查：132 个唯一 `(code, field)`、六券各 22 字段、计数与 CSV/JSON 一致；全部 14 原件/矩阵 hash、字节数和引用 locator 可复核；两条 MOF identity bridge 同时匹配系列/起息/到期/发行人；八类共同必需缺项保持 MISSING；当前 revisions、business inputs、QuantLib 调用和 Gates 均未被提升；旧矩阵、旧 acceptance、错误 selector 投影和 correction 所列历史记录的 hash 一致。仅新增本报告和字段 CSV，未运行或声称本批后端测试 PASS；普通文档/证据验证不替代生产实现所需定向与完整回归。

可复核的离线输出为同一 ignored 目录的 `SOURCE06-contract-followup-v2.json`（SHA256 `e2eca88ced81f83f2582967c4556a2a934f6a72220e56e61ae722b9640eee035`）、`SOURCE06-candidate-input-v2.json`（`0b96ee48e021d28643c8dd5c7c5911559709c266d832c5d23a6037e528868588`）和 `SOURCE06-evidence-manifest-v2.json`（`106fb4f22ca4df1cc6b59e61f735079700a7de4c843de932b3593d22ec4e7085`）。本批候选须精确提交独立复核后由主代理决定集成；没有 push 或 merge main。
