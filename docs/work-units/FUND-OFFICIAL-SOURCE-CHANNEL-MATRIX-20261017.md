# Official source channel contract candidates

本轮是官方渠道职责和候选合同冻结，不是生产准入。Phase A独立审查PASS之后才开始本阶段。SOURCE-02保持NOT_PASS；没有修改runtime、source registry、adapter、scheduler或既有6个SOURCE-01合同。

## 份额与日期边界

最终23个父基金（SP500 6 / Nasdaq100 17）与R2完全一致。已接受证据的已知78个精确场外代码全部保留，跨17个管理人；完整当前份额数未知，所有父基金SHARE_VECTOR_STATUS=UNRESOLVED。报告表缺少的美元/零余额份额不能删除。无新增猜测份额，未把上市ETF制造为A/C sibling。

精确份额名称仅抄录官方同列代码/简称、经理官网精确代码title/结构化产品名或摩根公开XML的FundName；尚无精确label者留空并入gaps。继承的USD_SPOT标准化为currency=USD，但currency_form仍原样保留，不能借此擅自解决原有不确定性；无字母美元类别保留原标签。class/currency的事实来源与Manager-primary渠道是否固定是两回事。

当前直销资格、申购状态和限额没有在本轮重新检查，current字段统一UNRESOLVED；既有正面/暂停/不合资格等事实单列原时点和引用。旧状态不能用于宣称2026-10-17可申购。FIXED_WITH_EXISTING_EVIDENCE_NOT_LIVE_RECHECKED只表示既有精确渠道证据保留，不等于当日可买或生产准入。

已接受的南方2026-10-15公开状态表按016452/016453/021000分别继承开放申购及10/10/200 CNY历史限额，生效日分别为2026-07-09/07-09/07-21；原始浏览器tool records哈希与精确行一起绑定，明确是DOM/序列化记录而非HTTP raw。不会复用更早I1000或A/C50限额。006480的“查无信息”响应与南方无精确身份的空动态模板保留为拒绝记录，不能固定来源；006480同代码有效BaseInfo仅列候选。

## 固定来源职责

EID负责法律身份、目标指数和ETF法律关系；Manager法律文件为fallback。精确class/currency以Manager官方法律文件为primary、EID交叉检查。官方直销资格仅可来自Manager自身直销；当前状态/限额由Manager当前页主责、正式公告fallback。正限额不排除；完全暂停暂时退出当前直销池但不删除目标身份。

UNIT_NAV逐份额代码/class/currency/nav_date绑定，累计净值独立。来源合同仅继承016452、019172、017641三个目标合同；其余75个已知份额均没有既有精确NAV合同。共享XML即使含同代码，也只列候选，不扩展运行时allowlist。所有来源禁止caller任意URL或任意code。

NAV cadence按每基金自身法律周期；freshness还必须匹配基金自己的估值日/工作日/开放日、境内外日历和法律例外。继承SOURCE-01三只规则保持差异（包括摩根标普500半年/年末估值日），不统一硬编码T+1/T+2。日历仍未准入。

费率使用Manager当前概要/招募；当前直销优惠单独证明。规模/持仓使用带report_period/as_of_date的官方定期报告，不冒充实时。EID report源是已存的2026中期报告，最新版本发现/定期更新能力另列缺口。

[S&P DJI S&P500官方页](https://www.spglobal.com/spdji/en/indices/equity/sp-500/)与[Nasdaq NDX官方页](https://indexes.nasdaq.com/Index/Overview/NDX)仅作T2指数参考，分别强制区分Price/Total/Net Total Return和NDX/Composite。本轮Nasdaq页面可直连，S&P直接HTTP403；未绕过。两者日期/return variant数值adapter尚未验证，均为候选。

[中国货币网官方人民币汇率中间价](https://www.chinamoney.com.cn/chinese/bkccpr/)仅在实际非CNY估值/汇总需要时使用；人民币份额不因底层外币资产而自动加FX。USD/CNY、CENTRAL_PARITY、报价单位和日期须精确绑定，不默认为1。CFETS页面说明可读，但数据locator和PBOC同口径fallback精确URL未固定。

## 验证与缺口

6次串行直接HTTP请求记录与body哈希见network.json；3次web open与3次find仅访问上述3个官方URL，底层HTTP/缓存次数不可见，未伪造精确总数。无第三方来源、账户登录、OTP、账户Cookie/token、CAPTCHA绕过、私有App或付费数据。请求工具不跟随redirect、不重试；无provider rate limit结论。

已识别的公开API/XML/结构化JS见API-CANDIDATES.json，逐family记录method/host/path/parameters/content type/response shape/rate behavior。旧证据未保留HTTP方法/MIME者明确未知、待验证；不根据URL补造。所有候选均无新生产准入。

每个share×field_group都明确状态。FIXED、CANDIDATE、UNRESOLVED和NOT_APPLICABLE分别统计；固定历史渠道仍可能带下游refresh/最新版本等gap。gaps逐项列出，不以一个PASS词替代字段状态。完整性、当前资格、法律版本、费率locator、指数/FX数值parser、adapter/refresh/fail-safe、recurring-use条款和独立准入仍未齐备。

以下数字均以已知78份额为分母，不能当作完整当前份额全集。

| field_group | FIXED | CANDIDATE | UNRESOLVED | N/A |
| --- | ---: | ---: | ---: | ---: |
| LEGAL_IDENTITY | 78 | 0 | 0 | 0 |
| TARGET_INDEX | 78 | 0 | 0 | 0 |
| TARGET_ETF_RELATION | 47 | 0 | 0 | 31 |
| SHARE_CLASS_CURRENCY | 3 | 50 | 25 | 0 |
| DIRECT_SALES_ELIGIBILITY | 46 | 5 | 27 | 0 |
| PURCHASE_STATUS | 46 | 5 | 27 | 0 |
| PURCHASE_LIMIT | 46 | 5 | 27 | 0 |
| UNIT_NAV | 3 | 44 | 31 | 0 |
| CUMULATIVE_NAV | 3 | 44 | 31 | 0 |
| NAV_DISCLOSURE_RULE | 3 | 50 | 25 | 0 |
| SUBSCRIPTION_FEE | 0 | 53 | 25 | 0 |
| PURCHASE_FEE | 0 | 53 | 25 | 0 |
| REDEMPTION_FEE | 0 | 53 | 25 | 0 |
| SALES_SERVICE_FEE | 0 | 53 | 25 | 0 |
| FUND_SCALE | 78 | 0 | 0 | 0 |
| PORTFOLIO_HOLDINGS | 78 | 0 | 0 | 0 |
| INDEX_REFERENCE | 0 | 78 | 0 | 0 |
| FX_REFERENCE | 0 | 23 | 0 | 55 |

完整机器统计见同名JSON及SUMMARY。Manager source families与逐份额bindings分别提供所有实际观察URL、原始证据路径/hash/locator；未定位的source family显式留空。
