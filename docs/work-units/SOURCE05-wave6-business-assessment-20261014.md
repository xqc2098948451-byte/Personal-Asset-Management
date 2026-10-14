# SOURCE-05 第六波业务语义官方静态核对

结论：**新增闭合必需业务语义0；SOURCE05 NOT_PASS；WU017未实施。** 本 docs-only 作者记录尚待 fresh exact-SHA 独立复核，不改冻结/运行时/准入。

本波 13 个真实链接的官方 static/navigation/document GET 全部200完整取得，quote/detail/其他业务 API 0、private quote raw 读取0。官方源原字节 hash/URL/path/MIME/采集时刻和网络控制见 [安全角色记录](SOURCE05-wave6-official-role-assessment-20261014.json)引用的 inventory；本业务包单独提供 [精确机器矩阵](SOURCE05-wave6-business-assessment-20261014.json)及外部 line/byte/range-SHA locators。既有 provider/机构0002/投资者双侧映射/full-price标签保留。

| 必需项 | 当前状态 | 分类 |
| --- | --- | --- |
| S05-R03 / price denominator / per100 | UNKNOWN | REQUIRED_BLOCKING |
| S05-R04 / quote currency | UNKNOWN | REQUIRED_BLOCKING |
| S05-R05A / every row business date | UNKNOWN_NULL_ONLY_OBSERVED | REQUIRED_BLOCKING |
| S05-R05B / requested quotationDate binding | NOT_PROVEN | REQUIRED_BLOCKING |
| S05-R06A / curTimeStr exact event | LABEL_ONLY_QUOTE_TIME_EVENT_UNKNOWN | REQUIRED_BLOCKING |
| S05-R06B / source timezone / date-time combination | TIME_ONLY_UNZONED | REQUIRED_BLOCKING |
| S05-R07A / empty cashBondList meaning | UNKNOWN | REQUIRED_BLOCKING |
| S05-R07B / one-sided quote representation | UNKNOWN | REQUIRED_BLOCKING |
| S05-R07C / suspension / unavailable state | UNKNOWN | REQUIRED_BLOCKING |
| S05-R07D / stale / previous quote behavior | UNKNOWN | REQUIRED_BLOCKING |
| S05-R08 / sufficient real normal publication cycles | QUALIFIED_CYCLES_0 | REQUIRED_BLOCKING |
| S05-R09 / holiday / non-trading-day response behavior | UNKNOWN | REQUIRED_BLOCKING |

旧 quote HTML（2026-10-13保全 SHA256 `45067cf0a994918662e315c5ec894e396a7b02cfe0f45ae6b3d87af9b402d2f6`）本轮只离线重核，未冒称新抓页面。第128–138行先将 UI selected date 写入标题，第170–190行只证明请求到渲染链，第192–195行错误回调只隐藏 loading；第268–309/649–671行双侧价格与 curTimeStr 直接显示。标题和保留旧表不能组成每行业务日期。现有完整 private inventory 中218行的 quotationDate/quotationDateStr/quotationTime/quotationTimeStr/curTime 均 NULL；8字符 curTimeStr 仍是 TIME_ONLY_UNZONED，精确事件/date/zone未证明。不得拼请求日、HTTP Date、fetched_at，lag NOT_EVALUATED，无FRESH。

新 `DateFormat.js`（909B / SHA256 `4e2ec3d8253a2d80d6651f682a657baeabead240dbab33f9dc478bb41449dd58`，第1–22行）和 `common.js` 的 getFormatNow（见机器 byte locator）使用浏览器 Date accessors，没有源时区声明。`WdatePicker.js` 是通用日历组件，不能据此推断交易日或节假日 server response。父页真实导航发现的业务规则原件（SHA256 `dfd84b962540950f9a38b8fcd06d6a5c0550a6b56508697b57388235d004d337`，第383–417行）仅列储蓄国债（电子式）两文件，产品不同，不拿其规则绑定流通式现券 quote；FAQ原件（SHA256 `8a7203b6f6de3a43151ea35418c8580896adfbc7d85e272d394f23bf204c91ec`，第374–387行）没有相关可见正文。有限读取没有找到定义，不证明相关官方合同全球不存在。

空 cash 的“未找到匹配数据”只是 UI 分支，不能替代 no-quote/holiday/suspension合同；唯一 private body 的 empty newIssue 不是 empty cash 证据。已观察双侧STRING不能证明单侧/null/empty/0/sentinel含义；AJAX错误保留表是 UI 行为，不能证明 server stale回传规则。没有新quote请求或实时空/休市/周期观察；既有完整body hash变化也不计合格正常周期，当前 qualified normal cycles **0**。

所有用户要求的业务缺口保持 REQUIRED_BLOCKING。仅无关通用UI/CSS库内部逆向细节是 OPTIONAL_NON_BLOCKING，不影响准入要求。根lane另行记录的农行公开规则/休市表/产品页 lead 不在此包冒充本地保全原件或 exact ChinaBond接口契约；银行层面单位/币种/日历/0值展示仍需 endpoint适用性证明。

Strict schema NOT_ADMITTED、BodyStore NO/本波写入0、accepted quotes0、new calculation inputs0，UDR005仍有界非商业用户风险接受/remaining terms uncertainty而非来源明示许可。未授权017、scheduler/cleanup均DISABLED、Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED。本包不跑 full backend；53冻结正文和backend/frontend/.gpt-codex保持。
