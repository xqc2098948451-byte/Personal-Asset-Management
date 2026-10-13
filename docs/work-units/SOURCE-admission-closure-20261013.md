# SOURCE 准入收尾评估（2026-10-13）

状态：`ASSESSMENT_ONLY`。起点 main `41200a6be96317d13ce230e3257f267bde4a01b8`；本候选只追加评估文档和 CSRC 目录名称候选 CSV，不改变冻结合同、来源注册、运行代码、业务数据或旧证据。此前全后端回归为 `INTERRUPTED / NOT PASS`。`SOURCE-01/02/03/05/06` 均维持 `NOT_VALIDATED`。

## ChinaBond：六券与准入缺口

原受限 POST 的 8 份 metadata/安全投影和 [原报告](SOURCE-chinabond-post-assessment-20261013.md) 保持原样。报价 `POST https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` 两次采集于 `2026-10-13T08:18:58.189974Z`、`08:19:59.002490Z`，相隔 60.812516 秒，完整响应 SHA-256 均为 `b3b4c1f44eba6415a29203dcc8e0f0e517f5414b66a0790923f1cfbf2608df49`。这是同一 payload 的两次网络获取，**0 个已证明不同的正常报价周期**。原 body 按 ACR-003 不留存；安全投影对 `curTimeStr` 仅记 `PRESENT_UNPROJECTED`。

[官方报价页面](https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/) 的保全 HTML SHA-256 `45067cf0a994918662e315c5ec894e396a7b02cfe0f45ae6b3d87af9b402d2f6`：第 298/299 行将 `sellDirtyPrice`/`buyDirtyPrice` 按投资者买入/卖出方向渲染，第 662/664 行表头明确称双侧“全价”；字段名还含 `DirtyPrice`。这支持页面展示方向及全价标签，但没有给出这组柜台报价的每百面值分母或币种。不能把另一张中债估值表的“元/百元”单位移植给本报价接口。第 300/666 行有 `curTimeStr`/“报价时间”字段，对五只匹配券的原 JSON 路径分别为 `$.cashBondList[178].curTimeStr`（250420）、`[88]`（230407）、`[174]`（250220）、`[215]`（269953）、`[194]`（260016）；批准的投影没有留下可验证原值、报价日期或时区。第 138/174 行的 `quotationDate` 是 UI 查询参数。故逐券源时间记 `SOURCE_QUOTE_TIME_NOT_PROVIDED`（特指**当前安全投影没有可验证完整时间戳**，并不声称接口不存在时间字段），实际延迟 `NOT_EVALUATED`；不得用 fetched_at、HTTP Date 或 UI 日期补值。若要投影 time-only 原值及其日期/时区语义，须先走 ACR-003 的独立变更和安全复审。

用户已明确更正为 **`2604103 / 26农发贴现03`**。[农行发行公告](https://www.abchina.com/CN/personalservices/SvcBulletin/202609/t20260921_2677789.htm) 和 [中国货币网上市流通公告](https://www.chinamoney.com.cn/chinese/ltss1/20260924/3424390.html) 都将该名称绑定 `2604103`。原 `2604106` 查询 HTTP 200、详情空列表、农行报价无匹配，是**对错误 selector 的负结果**，不能推断 `2604103` 无报价。历史 `2604106` 响应及 228 行原矩阵不得改写；更正后的第六券未执行 ChinaBond POST。ACR-002/003 的固定六代码仍列 `2604106`，扩大到 `2604103` 是受影响查询范围的冻结合同变更，须另行审查后方可采集。

| 已确认用户代码 | 旧 ChinaBond 农行行 | 用户买入/卖出全价原值候选 | 报价时间及单位 | 合同证据状态 |
| --- | --- | --- | --- | --- |
| 250420 | `ABC_MATCH` | 101.49 / 101.23 | 完整源时刻、分母、币种均未验证 | 22 合同字段均未接受 |
| 230407 | `ABC_MATCH` | 102.93 / 102.87 | 同上 | 22 合同字段均未接受 |
| 250220 | `ABC_MATCH` | 101.52 / 101.26 | 同上 | 22 合同字段均未接受 |
| 269953 | `ABC_MATCH` | 99.59 / 99.53 | 同上 | MOF 同名公告有 8 个合同候选，code/revision 绑定未闭合 |
| 2604103 | **未查询**；旧 `2604106` 无匹配 | 未评估 | 未评估 | 中国货币网上市公告可核对身份及部分条款；来源角色/完整合同未验收 |
| 260016 | `ABC_MATCH` | 100.42 / 100.14 | 完整源时刻、分母、币种均未验证 | MOF 同名公告有 9 个合同候选，code/revision 绑定未闭合 |

旧原矩阵共 `51 AVAILABLE_NOT_YET_VALIDATED / 177 MISSING / 0 accepted`（包含已废止 selector `2604106` 的 38 个 MISSING）。上表是用户更正后的**六券身份视图**，不冒充重新执行过的 228 行 POST 矩阵，也不将旧 `2604106` 观察迁移给 `2604103`。五只券的报价方向与机构来自保留的逐行 `$.cashBondList[*]` 安全投影；source provider 仍是 ChinaBond，`ABC_MATCH` 仅是机构字段匹配，不等于农行官方渠道或报价许可。

### 使用许可与替换决定

[ChinaBond 网站声明](https://www.chinabond.com.cn/xxwsy/wzsm/202306/t20230613_852964577.html) 保全原文 SHA-256 `4c22de60967043f5597641667c6417ac8fe65d65988e3aa0856b6634bd7bb7df`，对应字节段经 SHA 复核：第 5 段（9829–10167）允许遵守声明和法律前提下的非商业浏览、下载；第 4 段（8824–9647）要求第三方内容再使用联系权利人；随后第 5 段（10167–10855）限制未经许可的营利目的再使用，包括抓取。分类仅针对已审文本：匿名交互浏览 `PERMITTED`（附条件）；有限非商业下载 `PERMITTED`（附条件）；反复自动采集 `UNRESOLVED`；本地长期留存派生报价事实 `UNRESOLVED`；第三方内容再使用 `PROHIBITED`（未取得相应授权时）；营利目的再分发/再使用 `PROHIBITED`（未取得书面或法律许可时）。非商业浏览条款不能自动变成周期 collector 许可。

SOURCE-05 的 ChinaBond 主源替换 ACR **证据仍不足，不提交**：自动采集/保留边界、每百面值单位和币种、可解释源时间、两个不同正常报价周期、以及更正第六券的真实覆盖均未闭合。ChinaBond 的 `PROFESSIONAL_MARKET_AGGREGATOR` 仍只是候选角色；ABC 官方页维持现有冻结位置。无生产 WU-017 adapter。

## WU-013 / SOURCE-01

[南方 XLS 离线补充](SOURCE01-south-xls-offline-20261013.md) 从单次官方响应 SHA-256 `ba43f551199d85be04379b295f0ab9cffc1ac166b234326a6be9244d3a06e5f9` 解析 908 条互异历史业务日期，最新 `2026-10-09`。隔离 `xlrd 2.0.2` wheel SHA-256 `ea762c3d29f4cca48d82df517b6d89fbce4db3107f9d78713e48cd321d5c9aa9`；未执行宏/公式/外链。六基金 v3 矩阵 SHA-256 `f781b296b98cc5ee0c66e5cbb29454979a74673a19f8b184c0e40f0022029f8d` 仍为 **35 CORROBORATED / 34 PARTIAL / 3 UNKNOWN / 0 accepted**。本候选未增加新的真实基金业务采集周期或修改矩阵。

| 基金 | 主要未闭合项 |
| --- | --- |
| 016452 南方纳斯达克100 A | 当前法律文件、精确交易币种/基准、披露周期/日历、自动采集许可、不同真实采集周期 |
| 000307 易方达黄金联接 A | 披露周期/日历的版本化、许可、不同真实采集周期 |
| 020602 易方达红利低波联接 A | 同上 |
| 021707 富国红利低波联接 A | 同上 |
| 019172 摩根纳斯达克100 人民币 A | NAV/累计 NAV 语义及单位、许可、不同真实采集周期 |
| 017641 摩根标普500 人民币 A | 同上 |

基金名称、A 类、人民币和 dated benchmark 只能按各自原文角色保留；不能把一次 XLS 的 908 行算作 908 次采集。新发现的南方官网产品页显示有 2025-10-22 法律文件索引，但尚无经 PublicHTTP 保存的该版本完整 PDF/hash，故不升级任何字段状态。来源和当前文档身份、匿名自动使用边界、实际周期没有闭合，SOURCE-01 不通过。

## WU-014 / SOURCE-02 两池候选

已保全的 CSRC 2026-06-30 产品索引 SHA-256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0` 含 14,170 产品行，只有代码、简称、设立日期等基础列；简称是原发布缓存的外部 VLOOKUP 结果，本轮以 `data_only` 只读，不重算外链。按标题文字做**发现集**，得到 [40 行候选清单](SOURCE02-index-name-candidates-20261013.csv)（CSV SHA-256 `fae3b7dedc04d24af654e7f6c6bb306e6020ba3f9f5e6e692a131f10cd2125c8`）：标普500 **11**、纳斯达克100 **29**。每行保留 `Sheet1!B行:D行`、索引日期与原 hash。ETF 名称项仍是候选，未仅凭名称判定场内/场外或排除。

两池 `VERIFIED_CURRENT_ELIGIBLE=0`、`HISTORICAL_ONLY=0`、`EXCLUDED_WITH_EVIDENCE=0`；其余为 `SHARE_CLASS_UNRESOLVED` 或（现有 dated 法律资料已明确 A/人民币/基准的 `019172`、`017641`）`OTC_ELIGIBILITY_UNRESOLVED`。`016452` 的 A 类仅有搜索/产品页线索，未取得现行法律版本，保持 share/benchmark 不确定。各行当前资格和最新完整覆盖均 `UNRESOLVED`。这 40 行只覆盖该份目录的**名称命中**，既未证明漏收为零，也不是当前大陆场外可买池。EID 仍 `TLS_COMPATIBILITY_BLOCKED`，本轮不重试原外部 TLS 故障。官方产品概要/招募书只按逐字段缺口补充，不拿 EID 空响应证明字段不存在。

## WU-015 / SOURCE-03

现有官方资料可作为基金**注明的 benchmark**，不能当指数提供方的实际 PR/TR/NTR 序列、数值、日期、时区或许可。S&P/Nasdaq 的值/变体/稳定端点仍未验收；T2 维持 `NOT_EVALUATED / UNAVAILABLE_AS_ALLOWED`，不新增强制成功 Gate。条件 FX 适用性 `UNKNOWN`，绝不填汇率 1。此候选没有新增 SOURCE-03 请求或接受值。

## WU-018 / SOURCE-06

用户更正后，`2604103` 的 [中国货币网上市流通公告](https://www.chinamoney.com.cn/chinese/ltss1/20260924/3424390.html) 经原 PublicHTTP 单次匿名 HTTPS GET 成功取得 `text/html`，原 body SHA-256 `3873202c91b40cfc7d5dcf063f993768369e02f13b100ce5afe2e0d59054f920`、48,109 字节，fetched `2026-10-13T08:58:07.693809Z`，位于 WU-017 ignored `.venv/source-admission-closure-20261013/`。原文第 214/221 行绑定名称/代码，表格还列面值 100 元、发行价 99.3400 元/百元、计息方式“贴现”、付息频率栏“到期”、计息基准“实际/实际”、发行日 2026-09-21、起息日 2026-09-24、兑付日 2027-03-25。它是交易场所上市公告，**不自动取得冻结的发行人/财政/合法托管合同角色**；这些条款仅为逐字段待审候选，未写入 accepted revision、旧 228 行矩阵或业务库。农行精确 HTTPS 公告 GET 因 `www.abchina.com` 仍被原 PublicHTTP 的非公网 DNS guard 拒绝，0 HTTP 传输；`abc-2604103.json` 保留该新负证据，未修改 DNS/SSRF。

其余五券沿用旧矩阵：250420/230407/250220 尚无可接受同券合同；269953/260016 的 MOF 同名公告保留原候选但 code binding 与 revision 未闭合。所需完整 cashflow schedule、具名 day-count variant、settlement、payment calendar、compounding、ex-coupon、irregular period、revision lineage 不从市场惯例猜填。六券只覆盖农发/国开/国债三个用户类别，不能证明冻结的五类 SOURCE-06 覆盖。原 ADBC 503、CDB 412、MOF downgrade/404 不重试；SOURCE-06 仍 `NOT_VALIDATED`，WU-018 依赖部分未完成。

## 证据与下一步

本候选的新增网络请求只有两份精确官方文件 GET：ChinaMoney 成功，ABC 在 HTTP 前拒绝；没有 ChinaBond POST、EID 重试、基金或指数新业务采集。原 POST phase、原 228 行矩阵、原六基金 v3、CSRC XLSX 和历史测试报告保持原样。评估候选须普通提交、独立 Reviewer PASS 后才合并。优先在批准的安全投影/代码范围之外**先审查** `2604103` selector 与 quote-time 值投影合同；继续逐基金当前法律版本/许可/正常周期，逐候选份额及场外资格，并独立补 WU-018 同券权威合同。生产 cleanup 继续禁用；SOURCE、release、deployment、Gate8、Gate9 均不由本次访问或文档验证晋级。
