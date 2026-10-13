# ChinaBond / EID 网络恢复后的来源评估

日期：2026-10-13（Asia/Shanghai）。起始 main / assessment parent：
`69bb20197c49f1e7e931dc7b0869c7c564126cda`。执行分支
`source-chinabond-assessment-20261013`；EID 在独立 WU-014 tree 同一 parent 上只写 ignored 证据。
这是 docs-only 新 phase，以下当前结论覆盖此前等待 DNS 的状态；
[旧 ChinaBond 报告](SOURCE-chinabond-assessment-20261013.md)和
[旧 CSRC 报告](SOURCE-csrc-central-assessment-20261013.md)及原失败、原矩阵、raw/log 均保留。
用户明确两 exact hosts 已追加并重载；agent 未修改 Clash、DNS、路由或项目安全代码。

## Fresh DNS 与访问

`Resolve-DnsName` 结果原件为 WU-017 ignored
`.venv/source-chinabond-assessment-20261013/network-resumed/fresh-dns-results.json`。
UTC `2026-10-13T05:09:58.1476034Z` 的 `www.chinabond.com.cn` 为 `219.142.227.202`。
UTC `2026-10-13T05:09:58.7816603Z` 的 `eid.csrc.gov.cn` CNAME 为
`eid.csrc.gov.cn.w.kunlunar.com`，实际 A records 为
`120.220.81.173 / .181 / .172 / .177 / .175 / .178 / .174 / .180 / .176 / .182`。
这两个独立解析均为公网。各实际 PublicHTTP 请求仍重新解析并执行 wholly-public guard；
请求时 DNS 答案有变化，均原样记录，未固定 IP 或扩大 allowlist。
旧四个债券 issuer hosts 的 DNS RESOLVED 决议不改变，未重试其旧失败路径。

ChinaBond 本 phase 共11个成功匿名 HTTPS GET / 11个实际 HTTP200响应，只有5份 unique HTML。
TLS使用原验证，auth/cookie为空，默认 HTTPX UA、trust_env=False、redirect拒绝，bounded2MiB、
单attempt、请求间隔至少5秒。没有执行JS、登录widget、查询POST、下载API或收藏/账户接口。

| Actual exact HTTPS target | Result / raw SHA256 / bytes |
| --- | --- |
| `https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/`（两个时间点） | HTTP200；`45067cf0a994918662e315c5ec894e396a7b02cfe0f45ae6b3d87af9b402d2f6`；36666B |
| `https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=250420` | HTTP200；`51fae21a0fb3370edde1b183a10f3bdc71ae98e1a6efedfee8ec04cd31f8d1fe`；37831B |
| `https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=230407` | HTTP200；同一37831B空模板与hash |
| `https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=250220` | HTTP200；同一37831B空模板与hash |
| `https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=269953` | HTTP200；同一37831B空模板与hash |
| `https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=2604106` | HTTP200；同一37831B空模板与hash |
| `https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=260016` | HTTP200；同一37831B空模板与hash |
| `https://www.chinabond.com.cn/common/common_footer/` | HTTP200；`e1f4195fcda125dd5f72c27868f6947539f43adbee3fafb2170876b901ec9450`；32852B |
| `https://www.chinabond.com.cn/xxwsy/wzsm/` | HTTP200；`b6ddca4f43bac5c3516ae45e98ce405a72387e7c6ae416225282dc1c31e27b62`；436B JS指向下一个exact HTTPS文档 |
| `https://www.chinabond.com.cn/xxwsy/wzsm/202306/t20230613_852964577.html` | HTTP200；`4c22de60967043f5597641667c6417ac8fe65d65988e3aa0856b6634bd7bb7df`；32463B |
| `https://eid.csrc.gov.cn/` | 原guard DNS全部公网，默认TLS ConnectError `TLSV1_ALERT_INTERNAL_ERROR`；无HTTP status/Location/body/hash |

资料页 GET 入口来自给定 quote HTML 的真实相对 hyperlink template，按六个用户 selector逐一审核，
不意味着六券存在于返回资料记录。网站声明入口来自实际 footer；声明shell的同host HTTPS
literal JS目标单独审核后GET，未自动执行redirect或跟随HTTP降级。原quote及资料inlineJS足以
发现下列机制，不下载无关library，不把源码注释/模板当业务数据。

## 页面实际机制与冻结边界

给定 quote HTML 第583–584行静态radio显示 `traderCode=0002` / `农业银行`。
实际报价行尚未取得，所以只能确认机构筛选模板，不能确认农行向六券实际报价。
renderer第298/299行与表头662/664对应：`sellDirtyPrice` → **投资者买入全价**，
`buyDirtyPrice` → **投资者卖出全价**；不能照英文buy/sell直接当用户侧向。
`curTimeStr` 为第300行显示字段；`quotationDate` 是查询参数，不是已取得的真实quote date。
HTML本身的date选框来自浏览器当日初始化，不能补填任何observation的时间。
全价标签是schema证据，per100面额单位、currency及逐券值仍未验证。
renderer未显示官方YTM列；未取到接口payload，不能断言接口没有YTM或将calculated当official。

| Official HTML-disclosed mechanism | What is established / execution |
| --- | --- |
| `POST https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` | quote HTML170–188：JSON query参数与cashBondList/newIssueBondList；未执行POST，无任何response row |
| `POST https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode` | detail HTML119–126：bondCode查询；未执行POST，所有td为空 |
| `POST /cbiw/GetBase/BjcxServlet` | quote机构列表动态请求；未执行，不能把静态0002替代当前返回机构列表 |
| `GET /dbiw/downloadCounterQuotation?...` | quote HTML386–389下载拼装包含中文traderNameAbbr/fileName；完整UI URL会有percent-encoded query，当前SourceSpec明确拒绝百分号；未改参数、猜GET替POST或执行下载 |

冻结 [MD-03](../architecture/05-market-data-architecture.md#md-03) 第55行规定匿名公开GET，
PublicHTTP也只有get；当前用户指令要求original unchanged PublicHTTP。
实际POST是**material architecture boundary**，已停止该受影响查询。
不添加临时POST客户端，不改GET为POST，不猜GET版本，不修改HTTP/registry/SSRF/TLS。
资料renderer会把null变空，并可将未知coupon渲染0、枚举分支渲染365/360/N/A；
这些前端默认不得成为coupon、day-count或NOT_APPLICABLE事实。

**ChinaBond SOURCE-05主源/替代源 ACR目前尚无充分适用性证据。**
已有模板线索支持继续调查，不支持正式晋升。字段组合决议没有批准来源替换。
下一步具体冻结变更议题是先独立审议assessment-only、精确endpoint/body的有界匿名只读POST；
批准和必要freeze/publication前不得执行。需要仅限定getCashAndNewIssueBondQuotation与queryBondByCode两个查询、body/bytes/MIME/单attempt/host预算、
相同public-DNS/TLS/无auth-cookie/redirect拒绝，不开放收藏、账户、批量写接口或任意caller参数。
该议题的提出不改冻结正文，也不是ACR ACCEPTED、来源已适用或生产adapter授权。
取得真实数据后仍须独立source替换ACR、必要计划变更、许可/日期/单位/多周期准入，
不能把一次transport批准合并为SOURCE-05 PASS。

## 时间点、延迟与许可

| Page access sample | Actual fetched_at UTC | Body | Real quote timestamp / lag |
| --- | --- | --- | --- |
| A | `2026-10-13T05:10:28.527138+00:00` | 36666B，SHA45067cf0… | 未取得 / NOT_EVALUATED |
| B | `2026-10-13T05:14:05.317680+00:00` | 同一HTML/hash | 未取得 / NOT_EVALUATED |

两个成功页面时间点相隔216.790542秒，只有页面访问的初步证据，**0个真实报价payload/周期**。
不能把HTTP Date、UI query date或fetched_at写入quote date/time，不能计算虚假的小时或跨交易日延迟。
calendars/timezone/disclosure仍未知；不判FRESH，不因缺失/延迟直接判投资风险RED。

实际网站声明正文第153行：签署日2021-01-26，页面显示日2023-06-13。
条款5给非商业浏览/下载依据；条款4要求第三方内容再使用取得权利人授权；
条款10不保证内容准确/完整。这支持本轮受限非商业浏览证据留存的评估，
并非农行报价全部权利、自动周期采集、本地业务归档或再分发许可已闭合。
footer的copyright文本也单独保留。robots未评估，rate/calendar、具体数据权利及更新版本仍需核。

## EID字段与CSRC backbone

EID `/` attempt UTC `2026-10-13T05:12:53.384225+00:00`；原guard
`05:12:53.468813+00:00` 返回10个public A records；transport-entry
`05:12:53.469269+00:00` 后TLS失败，无HTTP响应。entry不证明服务器收到GET，exit0只是失败留证完成。
未重试/降低TLS/换UA或fingerprint/认证cookie/换代理；没有HTML/JS可发现后续path，
未请求fund/robots/JS/alternate hostname。此前Fake-IP失败原件不改。

既有CSRC product index继续作为候选universe backbone（2026-06-30，14170rows，
code/简称/设立日期4列缓存），不能推为2026-10-13完整current pool。
EID作为central enrichment候选，但本轮六基金的share/currency/benchmark/fundtype/targetETF/
mainland OTC eligibility/disclosure identity-version均无新的集中证据，标NOT_OBTAINED_TLS_CONNECT_ERROR。
既有manager原件补证与EID分开；未因入口失败扩展N家scraper或猜central能力不存在。

| Fund | Existing dated currency / type / benchmark | Named target ETF | New EID fields / current OTC |
| --- | --- | --- | --- |
| 016452 | UNKNOWN；A仅既有search/目录线索 | UNKNOWN | 7类均未取得 / OTC UNKNOWN |
| 000307 | CNY / FOF / Au99.99 closing return95%+税后活期5% | 易方达黄金ETF | 同上 |
| 020602 | CNY / FOF / 中证红利低波动return95%+税后活期5% | 易方达中证红利低波动ETF | 同上 |
| 021707 | CNY / FOF / 中证红利低波动return95%+税后活期5% | 富国具名低波ETF | 同上 |
| 019172 | CNY / 股票型 / Nasdaq100汇率调整return95%+税后活期5% | UNKNOWN，不能假N/A | 同上 |
| 017641 | CNY / 股票型 / S&P500汇率调整return95%+税后活期5% | UNKNOWN，不能假N/A | 同上 |

身份/文档version/hash/页或字段locator仍见最终72-field EID matrix对原v2的引用；
DATED metadata不证明今日申赎、场外资格、完整S&P500/Nasdaq100两池或全部share去重。
WU-015旧map保持：T2可NE，实际条件FX适用UNKNOWN，不假rate1；PR/TR/NTR/provider code仍待核。

## 当前状态与可执行工作

SOURCE-01/02/03/05/06全部NOT_VALIDATED。WU-013/014/015/017/018各自仍独立eligible，
但没有任何业务adapter/registry、accepted quote/contract revision、DB、pin/window或计算新增。
WU-030完成状态不变。其余非source WU仍按冻结44-WU/100-edge DAG真实前置阻塞。
production cleanup DISABLED；release/Gate8/Gate9与其他SOURCE/Gates均unclaimed。

直接可执行范围是逐字段旧原件/provenance/原始资料完整性整理、CSRC目录候选身份/缺口审计、
已授权且新发现的官方匿名HTTPS GET资料。不会重试旧503/412/HTTP downgrade或当前EID TLS失败。
ChinaBond实际数据查询须先解决上述GET-only冻结边界，再取得正确bank/side/date/unit记录；
主源替换ACR、完整conventions/code绑定、两个真实成功报价样本和多个正常周期随后分别审查。
EID需安全可访问的官方入口或外部状态变化后再评估，入口不可达不证明其没有相关数据。

## 最终留存证据

每字段provider/role/原日期/单位未知状态/hash/parser-version/locator/validation/conflict均在新矩阵及schema证据中保留。

| Final artifact | SHA256 |
| --- | --- |
| ChinaBond complete matrix JSON | `170b8c6e244c966369515ad4127f4cb1443a99ad12e94d50513e1eae5f015053` |
| ChinaBond CSV | `b6535453d60c058e992f75b7db41b804faa796bccc10b1770e6778581bbdd553` |
| ChinaBond schema/permission + UTF8 locators | `bd479462f49ee23e7184726a1bdca0907afd4e53b4776c70e9bf0ff299df99ed` |
| ChinaBond final manifest | `595547ff5646831638e7d44104578ca9c68281ae6b645f5b7a939ee66a6e7738` |
| EID72-field matrix | `b68c5075679e6b512230a08d15332244af7b91db1fdbe49bd088c854bea76712` |
| EID actual failed request | `4203b60a7e1267d81ec4eab315701bdb25692e6e470ddc0d7a5f2f65acfedd30` |
| EID final seal | `96256e119f43489dd0746a438d0501c06527fd923900aa71a9105fd9a801d1ab` |

新ChinaBond证据位于WU-017 ignored `.venv/source-chinabond-assessment-20261013/offline-schema-coverage-phase02/`；
请求/config/log和content-addressed raw在其父目录，DNS在network-resumed。EID新phase位于
WU-014 ignored `.venv/source02-central-disclosure-20261013/network-resumed-20261013/`。
原018的55文件、原offline矩阵12文件、初始ChinaBond失败及基金90旧文件（含原82清单）hash未改。
ChinaBond离线helper首次将空table结构误当数据行而assert失败，保留attempt01脚本/trace，
只修该断言后验证成功；1次修复，不改变业务候选或源准入状态。
这些完整性检查exit0仅是证据核验，不代表SOURCE PASS。运行代码与测试blob未变，未重复全套运行测试。

## 六券逐字段矩阵

228行（6×16 quote +6×22 contract）。ChinaBond观察全部MISSING、accepted均null；23项旧MOF候选原值/证据完全保留、codebinding PENDING，其余205MISSING；Calculated全NOT_EVALUATED，无VERIFIED/NOT_APPLICABLE/CALCULATED_ONLY。SOURCE05/06 NOT_VALIDATED、五类coverage未验证。

| Bond | Role.Field | ChinaBond observation | Issuer/MOF | Other approved | Calculated | FinalStatus | Page schema metadata only |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 250420 | quote.bond_code | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_code, detail.bond_code |
| 250420 | quote.bond_name | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_name, detail.bond_name |
| 250420 | quote.bond_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_type, detail.bond_type |
| 250420 | quote.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.coupon_rate, detail.coupon_rate |
| 250420 | quote.original_term | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.original_term, detail.original_term |
| 250420 | quote.remaining_maturity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.remaining_maturity |
| 250420 | quote.investor_buy_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_buy_full_price |
| 250420 | quote.investor_sell_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_sell_full_price |
| 250420 | quote.quote_institution | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_institution |
| 250420 | quote.quote_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_date |
| 250420 | quote.quote_time | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_time |
| 250420 | quote.official_buy_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | quote.official_sell_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | quote.price_basis | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.price_basis |
| 250420 | quote.face_value_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | quote.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 250420 | contract.maturity_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.maturity_date |
| 250420 | contract.issue_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.issue_date |
| 250420 | contract.value_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.accrual_start_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.accrual_start_date |
| 250420 | contract.face_value_per_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 250420 | contract.coupon_rate_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.interest_method_label |
| 250420 | contract.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_rate |
| 250420 | contract.coupon_frequency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_frequency |
| 250420 | contract.redemption_structure | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.nominal_cashflow_dates | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.complete_cashflow_schedule | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.document_revision_and_effectivity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.day_count_variant | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.day_count_codes |
| 250420 | contract.settlement_evaluation_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.payment_calendar | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.business_day_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.compounding | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.ex_coupon_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.include_settlement_date_cashflows | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.irregular_period_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250420 | contract.change_revision_lineage | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | quote.bond_code | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_code, detail.bond_code |
| 230407 | quote.bond_name | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_name, detail.bond_name |
| 230407 | quote.bond_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_type, detail.bond_type |
| 230407 | quote.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.coupon_rate, detail.coupon_rate |
| 230407 | quote.original_term | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.original_term, detail.original_term |
| 230407 | quote.remaining_maturity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.remaining_maturity |
| 230407 | quote.investor_buy_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_buy_full_price |
| 230407 | quote.investor_sell_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_sell_full_price |
| 230407 | quote.quote_institution | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_institution |
| 230407 | quote.quote_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_date |
| 230407 | quote.quote_time | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_time |
| 230407 | quote.official_buy_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | quote.official_sell_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | quote.price_basis | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.price_basis |
| 230407 | quote.face_value_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | quote.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 230407 | contract.maturity_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.maturity_date |
| 230407 | contract.issue_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.issue_date |
| 230407 | contract.value_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.accrual_start_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.accrual_start_date |
| 230407 | contract.face_value_per_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 230407 | contract.coupon_rate_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.interest_method_label |
| 230407 | contract.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_rate |
| 230407 | contract.coupon_frequency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_frequency |
| 230407 | contract.redemption_structure | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.nominal_cashflow_dates | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.complete_cashflow_schedule | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.document_revision_and_effectivity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.day_count_variant | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.day_count_codes |
| 230407 | contract.settlement_evaluation_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.payment_calendar | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.business_day_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.compounding | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.ex_coupon_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.include_settlement_date_cashflows | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.irregular_period_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 230407 | contract.change_revision_lineage | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | quote.bond_code | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_code, detail.bond_code |
| 250220 | quote.bond_name | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_name, detail.bond_name |
| 250220 | quote.bond_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_type, detail.bond_type |
| 250220 | quote.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.coupon_rate, detail.coupon_rate |
| 250220 | quote.original_term | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.original_term, detail.original_term |
| 250220 | quote.remaining_maturity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.remaining_maturity |
| 250220 | quote.investor_buy_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_buy_full_price |
| 250220 | quote.investor_sell_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_sell_full_price |
| 250220 | quote.quote_institution | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_institution |
| 250220 | quote.quote_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_date |
| 250220 | quote.quote_time | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_time |
| 250220 | quote.official_buy_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | quote.official_sell_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | quote.price_basis | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.price_basis |
| 250220 | quote.face_value_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | quote.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 250220 | contract.maturity_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.maturity_date |
| 250220 | contract.issue_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.issue_date |
| 250220 | contract.value_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.accrual_start_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.accrual_start_date |
| 250220 | contract.face_value_per_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 250220 | contract.coupon_rate_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.interest_method_label |
| 250220 | contract.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_rate |
| 250220 | contract.coupon_frequency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_frequency |
| 250220 | contract.redemption_structure | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.nominal_cashflow_dates | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.complete_cashflow_schedule | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.document_revision_and_effectivity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.day_count_variant | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.day_count_codes |
| 250220 | contract.settlement_evaluation_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.payment_calendar | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.business_day_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.compounding | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.ex_coupon_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.include_settlement_date_cashflows | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.irregular_period_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 250220 | contract.change_revision_lineage | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | quote.bond_code | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_code, detail.bond_code |
| 269953 | quote.bond_name | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2026年记账式贴现（五十三期）国债" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.bond_name, detail.bond_name |
| 269953 | quote.bond_type | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "贴现债" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.bond_type, detail.bond_type |
| 269953 | quote.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.coupon_rate, detail.coupon_rate |
| 269953 | quote.original_term | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "182天" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.original_term, detail.original_term |
| 269953 | quote.remaining_maturity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.remaining_maturity |
| 269953 | quote.investor_buy_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_buy_full_price |
| 269953 | quote.investor_sell_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_sell_full_price |
| 269953 | quote.quote_institution | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_institution |
| 269953 | quote.quote_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_date |
| 269953 | quote.quote_time | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_time |
| 269953 | quote.official_buy_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | quote.official_sell_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | quote.price_basis | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.price_basis |
| 269953 | quote.face_value_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | quote.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 269953 | contract.maturity_date | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2027-02-25" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.maturity_date |
| 269953 | contract.issue_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.issue_date |
| 269953 | contract.value_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.accrual_start_date | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2026-08-27" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.accrual_start_date |
| 269953 | contract.face_value_per_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 269953 | contract.coupon_rate_type | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "贴现债" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.interest_method_label |
| 269953 | contract.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_rate |
| 269953 | contract.coupon_frequency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_frequency |
| 269953 | contract.redemption_structure | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "按面值偿还" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 269953 | contract.nominal_cashflow_dates | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: {"nominal_redemption_date":"2027-02-25","adjustment_literal":"节假日顺延"} | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 269953 | contract.complete_cashflow_schedule | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.document_revision_and_effectivity | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: {"document_number":"财办债〔2026〕181号","signed_date":"2026-08-18","publication_meta":"2026-08-19 17:08:00","effective_instrument_revision":null} | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 269953 | contract.day_count_variant | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.day_count_codes |
| 269953 | contract.settlement_evaluation_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.payment_calendar | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.business_day_convention | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "节假日顺延" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 269953 | contract.compounding | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.ex_coupon_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.include_settlement_date_cashflows | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.irregular_period_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 269953 | contract.change_revision_lineage | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | quote.bond_code | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_code, detail.bond_code |
| 2604106 | quote.bond_name | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_name, detail.bond_name |
| 2604106 | quote.bond_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_type, detail.bond_type |
| 2604106 | quote.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.coupon_rate, detail.coupon_rate |
| 2604106 | quote.original_term | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.original_term, detail.original_term |
| 2604106 | quote.remaining_maturity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.remaining_maturity |
| 2604106 | quote.investor_buy_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_buy_full_price |
| 2604106 | quote.investor_sell_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_sell_full_price |
| 2604106 | quote.quote_institution | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_institution |
| 2604106 | quote.quote_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_date |
| 2604106 | quote.quote_time | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_time |
| 2604106 | quote.official_buy_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | quote.official_sell_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | quote.price_basis | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.price_basis |
| 2604106 | quote.face_value_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | quote.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 2604106 | contract.maturity_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.maturity_date |
| 2604106 | contract.issue_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.issue_date |
| 2604106 | contract.value_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.accrual_start_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.accrual_start_date |
| 2604106 | contract.face_value_per_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 2604106 | contract.coupon_rate_type | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.interest_method_label |
| 2604106 | contract.coupon_rate | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_rate |
| 2604106 | contract.coupon_frequency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.coupon_frequency |
| 2604106 | contract.redemption_structure | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.nominal_cashflow_dates | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.complete_cashflow_schedule | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.document_revision_and_effectivity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.day_count_variant | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.day_count_codes |
| 2604106 | contract.settlement_evaluation_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.payment_calendar | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.business_day_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.compounding | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.ex_coupon_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.include_settlement_date_cashflows | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.irregular_period_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 2604106 | contract.change_revision_lineage | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | quote.bond_code | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.bond_code, detail.bond_code |
| 260016 | quote.bond_name | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2026年记账式附息（十六期）国债" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.bond_name, detail.bond_name |
| 260016 | quote.bond_type | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "固定利率附息债" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.bond_type, detail.bond_type |
| 260016 | quote.coupon_rate | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "1.66%" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.coupon_rate, detail.coupon_rate |
| 260016 | quote.original_term | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "10年" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | quote.original_term, detail.original_term |
| 260016 | quote.remaining_maturity | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.remaining_maturity |
| 260016 | quote.investor_buy_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_buy_full_price |
| 260016 | quote.investor_sell_full_price | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.investor_sell_full_price |
| 260016 | quote.quote_institution | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_institution |
| 260016 | quote.quote_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_date |
| 260016 | quote.quote_time | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.quote_time |
| 260016 | quote.official_buy_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | quote.official_sell_ytm | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | quote.price_basis | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | quote.price_basis |
| 260016 | quote.face_value_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | quote.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 260016 | contract.maturity_date | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2036-08-15" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.maturity_date |
| 260016 | contract.issue_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.issue_date |
| 260016 | contract.value_date | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.accrual_start_date | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2026-08-15" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.accrual_start_date |
| 260016 | contract.face_value_per_unit | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.currency | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.currency |
| 260016 | contract.coupon_rate_type | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "固定利率附息债" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.interest_method_label |
| 260016 | contract.coupon_rate | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "1.66%" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.coupon_rate |
| 260016 | contract.coupon_frequency | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "半年" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED | detail.coupon_frequency |
| 260016 | contract.redemption_structure | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "2036年8月15日偿还本金并支付最后一次利息" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 260016 | contract.nominal_cashflow_dates | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: {"recurring_coupon_days":["2月15日","8月15日"],"nominal_redemption_date":"2036-08-15","adjustment_literal":"节假日顺延"} | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 260016 | contract.complete_cashflow_schedule | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.document_revision_and_effectivity | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: {"plan_number":"财办债〔2026〕168号","plan_signed_date":"2026-08-03","plan_publication_meta":"2026-08-07 09:00:00","result_number":"国债业务公告2026年第134号","result_signed_date":"2026-08-14","result_publication_meta":"2026-08-14 16:15:00","effective_instrument_revision":null} | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 260016 | contract.day_count_variant | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING | detail.day_count_codes |
| 260016 | contract.settlement_evaluation_convention | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.payment_calendar | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.business_day_convention | MISSING / shell | AVAILABLE_NOT_YET_VALIDATED: "节假日顺延，下同" | MISSING | NOT_EVALUATED | AVAILABLE_NOT_YET_VALIDATED |  |
| 260016 | contract.compounding | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.ex_coupon_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.include_settlement_date_cashflows | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.irregular_period_applicability | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
| 260016 | contract.change_revision_lineage | MISSING / shell | MISSING: null | MISSING | NOT_EVALUATED | MISSING |  |
