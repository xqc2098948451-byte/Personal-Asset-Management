# 来源字段验收转换（2026-10-13）

本记录承接主线 `68182790e58a4c4e519d58c07299eba2ce632945`，仅在已冻结的来源角色和 `PublicHTTP` 安全边界内，将可直接核对的**有日期官方字段事实与展示语义**转为逐字段 `ACCEPTED`。五个 SOURCE checkpoint 仍全部 `NOT_VALIDATED`；业务 NAV/报价 observation 接受数为 0，生产 adapter、cleanup 和所有发布/部署 Gate 均未开启。以前中断的全后端回归仍为 `INTERRUPTED / NOT PASS`。

## SOURCE-01：六只基金

逐字段原件及 locator 见 `D:\Asset Manage\Personal-Asset-Management-wu-013\.venv\source-acceptance-20261013\SOURCE01-field-acceptance-v1.json`，SHA256 `a3b6301c568510d8ce5ecbd5977ea9b786a968028c4ad5a8dce62734e8c766cb`。它核对上一版六基金矩阵 SHA256 `cb2d17775e24f196e99803ff47e3c327c1c265159ccb2e84e39123061ec2feb3` 和引用的官方原文哈希。`ACCEPTED` 只表示被引用的确切历史文件/页面可证明该字段，不表示当前法律文件是最新版、来源可进入自动采集或业务 observation 已准入。

| 基金代码 | ACCEPTED | CORROBORATED | PARTIAL | UNKNOWN | 仍未闭合的重点 |
| --- | ---: | ---: | ---: | ---: | --- |
| 016452 南方纳指 A | 7 | 1 | 4 | 2 | 当前法律版本、披露周期/日历、自动采集许可；XLS 单位须与当前规则绑定 |
| 000307 易方达黄金联接 A | 8 | 1 | 5 | 0 | 当前法律版本、披露周期/日历、自动采集许可 |
| 020602 易方达红利低波联接 A | 8 | 1 | 5 | 0 | 同上 |
| 021707 富国红利低波联接 A | 7 | 1 | 6 | 0 | NAV 单位与发布时间、当前法律版本、许可 |
| 019172 摩根纳指人民币 A | 6 | 1 | 6 | 1 | XML 单位/币种与发布时间、当前法律版本、许可 |
| 017641 摩根标普人民币 A | 6 | 1 | 6 | 1 | 同上 |
| **合计** | **42** | **6** | **32** | **4** | **已接受业务 NAV：0** |

接受项主要是确切代码、份额类别、交易币种、基金类型、有日期的基准/目标 ETF 名称以及已直接标明的净值字段展示语义；每项均保留来源 URL、抓取 UTC、正文 SHA256 和页码/字段 locator。人民币份额不等于 FX 无条件不适用。南方历史 XLS 的 908 行仍是一份采集响应，不是 908 个采集周期。

本轮另作一次受限真实 GET，对五个已审过的精确官方 NAV 目标各请求一次。请求记录 `second-moments.json` SHA256 `40c917f646252dc0410b9b83e27e3adb43d3ab4e94ac1f285bb13395321c153f`；离线比对 `second-moments-comparison.json` SHA256 `a78d729024b449096099cf2b87ed10eb0a6ae08818329bf0036d075e1dab7679`。南方新响应哈希不同，但 908 条规范化行完全相同，最新业务日仍为 2026-10-09；两只易方达正文完全相同；富国正文变化，但 2026-10-12 的净值面板业务字段不变（比对 SHA256 `0c157d278503946ec1e72fa7f81ffd39a6842e109031e7337e26248b93d37b31`）；摩根两个代码的 XML 各五行保持相同且最新业务日仍为 2026-10-09。**五个新的 HTTP 读取时点并未证明任何新的正常披露周期**，不满足 SOURCE-01 的重复实际发布要求。

## SOURCE-02：40 个指数名称候选

CSRC 2026-06-30 产品目录继续只作 40 个代码的候选骨架（11 标普、29 纳指），其原文 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。保留原 [v2 清单](SOURCE02-index-name-candidates-20261013-v2.csv)，新增 [v3 清单](SOURCE02-index-name-candidates-20261013-v3.csv)，SHA256 `924dd54e18de8a3d15303f96c5381afbc2428cb308700504bece2a5b33f50109`；逐字段核对 `source02-field-evidence-v3.json` SHA256 `75d9a37b1ac089a3a77dd1f08e288ba494d54de70dbd935846047eb0adfa0a32`。这不是完整现行两池的证明。

| 家族 | 总数 | VERIFIED_CURRENT_ELIGIBLE | EXCLUDED_WITH_EVIDENCE | HISTORICAL_ONLY | SHARE_CLASS_UNRESOLVED | OTC_ELIGIBILITY_UNRESOLVED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| S&P 500 | 11 | 0 | 1 | 0 | 9 | 1 |
| Nasdaq-100 | 29 | 0 | 1 | 0 | 25 | 3 |

易方达 [161125 官网产品页](https://www.efunds.com.cn/fund/161125_org.shtml) 和 [161130 官网产品页](https://www.efunds.com.cn/fund/161130_org.shtml) 的同一代码绑定区域，分别明确 A 人民币份额、其 C 人民币与 A/C 美元现汇同胞代码、产品类型和对应标普500/纳指100基准；页面在本次 2026-10-13 抓取时同时显示“暂停申购提醒”及“本基金暂停申购、定投等业务”。两只代码按**当前不能新增申购**归入 `EXCLUDED_WITH_EVIDENCE`，仅代表该抓取时点，复开后需重评；页面的“购买”导航按钮不能覆盖该暂停提示。相应正文 SHA256 分别为 `ee57193cff98efec81917df3cc076bb78554ae80ced3426aee4ec2d111ed1893`、`10a9392b5eb35c3de353bff9b1587ed1c0783ad5158ded35dced5cdcd99a5a26`。

[159696 官网产品页](https://www.efunds.com.cn/fund/159696_org.shtml) 证实确切 ETF 代码、深圳上市及申购赎回清单，正文 SHA256 `b563138c1eaf20c1a584498cd36ba52ff875bf5c09df92ebb1e9da80e9370dcc`。这**不能单独证明**没有任何大陆场外渠道，故仅从份额身份未解转至 `OTC_ELIGIBILITY_UNRESOLVED`。南方 016452 的 2026-06-17 [限额公告](https://www.nffund.com/main/files/2026/06/17/679367897008.pdf) 验证 A/C/I 的历史代码和次日限额（正文 SHA256 `8ce684e1466c3baf49f28d5c0f1278b22fe0afe988fe2c240674314b557a46ad`）；其后还有调整公告，因此不将旧限额冒充当前可申购证明。官网当前产品 HTML 的静态响应未直接包含 JS 加载后的产品交易状态，仍列 `OTC_ELIGIBILITY_UNRESOLVED`。

按缺字段精确尝试的 `www.wjasset.com`、`f.chinaamc.com`、`www.chinaamc.com` 四个目标均被原 `PublicHTTP` 在传输前以 `Source DNS is not wholly public` 拒绝，请求记录 `source02-targeted-requests.json` SHA256 `aa565295898e035e6a46b61dbca799f1e037fdfe9effc578e9afcafa3223f140`。2026-10-13T10:25:53Z 只读 DNS 复核分别为 `198.18.0.22`、`198.18.0.23`、`198.18.0.24`，记录 SHA256 `c1321ed90b9de231c88e5c88fe24327fc972393ebacf552a1286723773485499`。未修改 DNS、Clash 或 SSRF，未重试这些受影响主机。EID 既有 `TLS_COMPATIBILITY_BLOCKED` 未重复请求。

## SOURCE-06：同券合同字段

从既有冻结的 228 行六券矩阵（SHA256 `83a7a1b16049e814f3b67b689d434d4b38c8ca0f327efbaf885acef67403e32f`）离线导出 22 个合同/惯例字段逐券表，`SOURCE06-contract-acceptance-v1.json` SHA256 `db7dd148f9887ad14298d2d99ba35635784edf57c0001b6ee14703214ef70e67`。此步新增网络请求为 0。

| 债券代码 | 合同字段 ACCEPTED/总数 | 待验证候选 | 缺失 |
| --- | ---: | ---: | ---: |
| 250420 | 0/22 | 1 | 21 |
| 230407 | 0/22 | 1 | 21 |
| 250220 | 0/22 | 1 | 21 |
| 269953 | 0/22 | 8 | 14 |
| 2604103 | 0/22 | 1 | 21 |
| 260016 | 0/22 | 9 | 13 |

字段集合含确切身份所依赖的发行/起息/到期日期、单位面额、币种、票息类型/利率/频率、偿还和现金流日程、具名日计数变体、结算与支付日历、复利、除息、不规则期及修订链。中国货币网 `2604103` 上市公告仍只作候选；其允许来源角色及同券版本绑定未获准入。农发 503、国开 412 和财政部降级重定向/404 的保全负证据原样保留，不推断发行人不公布条款。用户六券仅覆盖三种类别，冻结的五类覆盖也未完成。SOURCE-06 继续 `NOT_VALIDATED`。

## SOURCE-05 权限与 SOURCE-03

仅离线复核已保全的 [ChinaBond 网站声明](https://www.chinabond.com.cn/xxwsy/wzsm/202306/t20230613_852964577.html)，原文 SHA256 `4c22de60967043f5597641667c6417ac8fe65d65988e3aa0856b6634bd7bb7df`；本轮没有新 ChinaBond 请求。最终分类记录 `CHINABOND-permission-final.json` SHA256 `49308518add3d48f9ebec56a9eb7c28e93991944ba649f1815d4075821e459ec`：A 匿名交互浏览 `PERMITTED`（附条件）；B 非商业人工下载 `PERMITTED`（附条件）；C 周期性自动获取 `UNRESOLVED`；D 本地长期保留衍生报价 `UNRESOLVED`；E 一般再分发/复用 `UNRESOLVED`，其中未经许可的特定营利性复用受明文限制。技术可访问不构成 C/D 许可，故 SOURCE-05 `NOT_VALIDATED`，正式替换主报价源的 ACR 尚不成立，也不实施生产轮询。

SOURCE-03 保持 `NOT_VALIDATED`；T2 依冻结合同可标 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`，条件 FX 为 `UNKNOWN`，绝不填 1。它不阻塞基金身份、NAV 或场外宇宙的独立核查。

## 本轮请求清单与验证边界

下表列出本报告初版阶段的 10 次成功受限 `PublicHTTP` GET 和 4 次在 HTTP 前拒绝；随后另有 [八次官方产品/法律文件续查](SOURCE01-current-legal-followup-20261013.md)，本轮累计 **18 次成功、4 次 HTTP 前拒绝**。没有 POST、EID 重试或其他生产采集。每个成功响应的 exact fetched UTC、MIME、字节数和本地原文路径均在各请求 JSON 中。`PublicHTTP` 继续使用原 DNS/SSRF、TLS、HTTPS 与重定向边界，单次尝试且没有伪造会话/指纹。

| 目标 URL | 结果 | 正文 SHA256 |
| --- | --- | --- |
| `https://www.nffund.com/nfwebApi/fund/historyNewValue?startDate=&endDate=&fundCode=016452` | 受限 GET 成功，仅评估 | `310c052dc08ef041bef1910d4fd210c318e6749f988cb50800deb4dd149eb51d` |
| `https://www.efunds.com.cn/fund/000307_org.shtml` | 受限 GET 成功，仅评估 | `b08edf2bc30cdef1d10f3402786453371a6fe1288d7b9fd987dcdd8a86a507f2` |
| `https://www.efunds.com.cn/fund/020602_org.shtml` | 受限 GET 成功，仅评估 | `65dc2bf1247f4e8d67f8cd0c1b48e41be71cff3ae5ccf6f0cd7b85f6d92c4571` |
| `https://www.fullgoal.com.cn/fundDetail/021707/index.html` | 受限 GET 成功，仅评估 | `659c7f05d74dc3af69bee391fb419fab061488faf3a52b3d448d88d0ec879658` |
| `https://www.cifm.com/images/week/net_value_week.xml` | 受限 GET 成功，仅评估，涵盖 019172/017641 | `55aa5d4837051fcca44276daa6b32495efe19ea1f886aa2b1ce0587328d0616d` |
| `https://www.nffund.com/new/personal-financing/detail.html?fundCode=016452` | 受限 GET 成功，静态壳 | `b24b3ab65b448019c63201b1160cf0004e5e3f138881786c0b02ea7c6eb490c3` |
| `https://www.nffund.com/main/files/2026/06/17/679367897008.pdf` | 受限 GET 成功，历史公告 | `8ce684e1466c3baf49f28d5c0f1278b22fe0afe988fe2c240674314b557a46ad` |
| `https://www.efunds.com.cn/fund/161125_org.shtml` | 受限 GET 成功，现行页面提示暂停申购 | `ee57193cff98efec81917df3cc076bb78554ae80ced3426aee4ec2d111ed1893` |
| `https://www.efunds.com.cn/fund/161130_org.shtml` | 受限 GET 成功，现行页面提示暂停申购 | `10a9392b5eb35c3de353bff9b1587ed1c0783ad5158ded35dced5cdcd99a5a26` |
| `https://www.efunds.com.cn/fund/159696_org.shtml` | 受限 GET 成功，ETF 身份 | `b563138c1eaf20c1a584498cd36ba52ff875bf5c09df92ebb1e9da80e9370dcc` |
| `https://www.wjasset.com/products/qdii/019441/` | 非公网 DNS，HTTP 前拒绝 | 无正文 |
| `https://f.chinaamc.com/fund/018064/` | 非公网 DNS，HTTP 前拒绝 | 无正文 |
| `https://www.chinaamc.com/upload/resources/file/2025/11/14/440929.pdf` | 非公网 DNS，HTTP 前拒绝 | 无正文 |
| `https://www.chinaamc.com/upload/resources/file/2026/01/14/e348e56c01644153a9322e7ae210951f.pdf` | 非公网 DNS，HTTP 前拒绝 | 无正文 |

本轮只需文档/哈希/矩阵结构验证；没有运行代码或测试 Blob 变更，不重跑全后端回归。SOURCE-01/02/03/05/06 均尚无 PASS。可继续的下一步是 WU-013 确认当前法律文件/许可并等到不同正常披露周期，WU-014 对未解代码做精确官方证据补漏并处理候选遗漏风险，WU-015 独立核查可用 T1/T2 与条件 FX，WU-018 在既定权威来源角色内补同券合同；WU-017 只保留跨源核对评估，待 C/D 许可和价格语义明确后再考虑独立来源 ACR。任何生产 adapter 集成前仍须按冻结要求运行定向测试及完整后端回归。
