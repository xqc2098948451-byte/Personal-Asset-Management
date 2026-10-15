# 债券业务闭合包 — 2026-10-15

作者候选，等待 fresh independent exact-SHA review。起点 `86b34227271d217252a3f3ec87839359a4297e39`；本包只新增文档、JSON 和 CSV，不改变 frozen/status/runtime 或历史 STOP 记录。

**BOND_BUSINESS = PARTIAL**。九项中，`0 CLOSED_BY_OFFICIAL_DOCUMENT / 1 OBSERVATION_REQUIRED_FOR_FINAL_CONFIRMATION / 8 UNRESOLVED_BUT_DOCUMENT_PATH_REMAINS`；新增 closed **0**；剩余 REQUIRED_BLOCKING **9**；qualified normal cycles **0**。业务分类已明确，但分类本身不等于业务缺口已闭合。SOURCE-05 继续 NOT_PASS。

本结论严格采用用户 §39/49：还没有证据证明其余八项只能通过真实观察闭合，也没有取得精确官方 API/字段合同。不能为了得到 READY，把所有项目改成 observation-required。有限搜索未命中、PDF/网页打开失败及精确文档尚未取得，都不证明官方合同不存在。

## 已完成的静态审计边界

复用 SOURCE05-stateless-static-business、SOURCE05-linux-unified-business 和受审 accepted facts，不重新搜索 provider/ABC/CNY/买卖方向/全价/每百面值/curTimeStr 事件含义。

本次5次成功的直接静态 GET 保存于 `D:/Asset Manage/business-first-evidence-20261015/bond/`：

| 原件 | 字节 | SHA-256 | 结论 |
| --- | ---: | --- | --- |
| exact现券报价HTML | 36666 | `45067cf0a994918662e315c5ec894e396a7b02cfe0f45ae6b3d87af9b402d2f6` | 与既有原件一致；全页/inline cash逻辑已读 |
| ChinaBond网站声明 | 32463 | `4c22de60967043f5597641667c6417ac8fe65d65988e3aa0856b6634bd7bb7df` | 与既有原件一致；第三方再使用/非商业下载条件继续适用性审计 |
| 官方柜台市场目录 | 88913 | `ff19204b78acae06863287c07127ef78ff02522a35fff4abf4291cc200a9bfbf` | 同一1页4条主列表：储蓄国债2条、FAQ、结算规则 |
| DateFormat.js | 909 | `4e2ec3d8253a2d80d6651f682a657baeabead240dbab33f9dc478bb41449dd58` | 浏览器Date格式化；没有源curTimeStr时区转换 |
| common.js | 7658 | `e0fe22e40db5c8493ec9de0890da983ff753966c6fc1b5b3247fca022f111d85` | 站点通用逻辑/浏览器当前日期；没有cash返回字段合同 |

另核验了既有官方 FAQ、结算规则 DOC 和 ABC 法律文本可复核摘录。2条 ABC 直接静态路径解析到非公网地址 `198.18.0.38`，在 HTTP 前拒绝，未改 DNS/TLS 或绕过保护；随后继续官方 web 文本和已保全摘录。6批 web 工具返回按原返回序列化单独保存，搜索片段仅作 discovery，不作为最终条款事实。ABC PDF 新打开失败；合同使用的是标明来源/页行/摘录 hash 的既有官方工具文本，不冒充已取得 PDF 原始字节。

精确 URL、来源身份、规则/网页日期、抓取时间、原件/工具文本 hash、行号/字节范围和限制在 [证据目录](BOND-EVIDENCE-CATALOG-20261015.json)。来源日期、规则生效日、202307迁移路径、抓取时间和工具文件保存时间分别记录。当前柜台目录把 FAQ 标为2008-10-14、结算规则目录项标为2002-04-04；不把迁移 URL 或抓取日当作规则版本。

## 九项文档可闭合性审计

机器主件：[逐项JSON](BOND-BUSINESS-20261015.json)；[九行CSV](BOND-SEMANTIC-AUDIT-20261015.csv)。下表 D 表示 `UNRESOLVED_BUT_DOCUMENT_PATH_REMAINS`，O 表示 `OBSERVATION_REQUIRED_FOR_FINAL_CONFIRMATION`；两者均未 closed。

| # / ID | 分类 | 精确结论及证据边界 |
| --- | --- | --- |
| 1 / S05-R05A 行业务日 | D | 结构摘要中 quotationDate/quotationDateStr 为 NULL；UI日期标题在请求成功前由筛选框写入。没有逐行日期或跨日前值例外合同。证据 UI-DATE-TITLE / SCHEMA-NULL-DATES。 |
| 2 / S05-R05B 请求日绑定 | D | quotationDate 作为请求字段发送，不证明每个返回行属于该日；历史查询、缺资料、最近值fallback均未定义。证据 UI-REQUEST。 |
| 3 / S05-R06B 时区 | D | 保持 TIME_ONLY_UNZONED。ABC规则“文内日期时间默认北京时间”与本字段序列化未精确桥接；页面直接拼接curTimeStr，浏览器日期函数不能代替源时区。证据 ABC-RULE-TIMEZONE / UI-CASH-RENDER / BROWSER-DATE-FORMAT。 |
| 4 / S05-R07A 空/无报价 | D | 已确认的子事实仅是零行显示“暂无符合条件的数据”。空表不能区分无匹配、未发布、暂停、休市、故障；不产生逐券NO_CURRENT_QUOTE。证据 UI-EMPTY / UI-ERROR。 |
| 5 / S05-R07B 单边 | D | 银行双边制度和独立RFQ制度不定义此接口合法单边/缺失侧编码；renderer无判空/零/sentinel分支。两个字段为STRING的旧观察也不是永不单边保证。证据 ABC-CASH-VS-RFQ / SCHEMA-STRING-SIDES。 |
| 6 / S05-R07C 暂停/不可用 | D | 协议允许暂停全部/部分业务，现券付息/兑付禁止期明确；但未绑定到API省略行、空侧、旧值、status或恢复规则。证据 ABC-PERSONAL-PAUSE / ABC-CASH-BLACKOUT。 |
| 7 / S05-R07D 旧报价 | D | AJAX错误分支只关闭loading，旧表可能保留。这是浏览器行为，不是服务端retention/expiry/fallback合同。不能搬用RFQ45分钟期限。证据 UI-ERROR / ABC-CASH-VS-RFQ。 |
| 8 / S05-R08 正常发布周期 | O | 真实正常发布事件的实际发生与本项目已观察事实不能由静态规则生成。文档可以定义事件，但不能让0次真实观察变成2次。存在独立经验性缺口；先明确事件标识/date/timezone再未来最小观察。 |
| 9 / S05-R09 假日/非交易 | D | 官方2026银行日历区分休市/调休营业日；不是dbiw返回空/旧/错/不可用规则。市场日历、银行服务状态与API行为分开。证据 ABC-HOLIDAY-2026 / ABC-RULE-WINDOW。 |

八项共同的精确文档缺口为：**当前适用的public dbiw字段/请求/异常/保留合同，或具有明确public dbiw适用性的现行《债券柜台交易报价系统数据发送内容与格式规范》**。2002结算规则第6条确实列名后者，但不证明旧规范仍有效、对公众开放或自动适用于当前接口。本次当前目录主列表、既有规则附件及精确字段/标题检索仍未取得正文。保留 `DOC-PATH-EXACT-API`，不声称穷尽全站静态路径。

若后续发现新的官方公开文档链接，可继续按缺口核验；已有 [官方问题草稿](SOURCE05-business-official-questions-20261015.md) 可直接定位所需答复。本包未联系来源、未发送消息，草稿不等于官方回应。

## 条款适用性

最终状态 **RESIDUAL_TERMS_UNCERTAINTY**。完整的 party/signing/product/quote/private/redistribution 对照见 [Terms Applicability Matrix](BOND-TERMS-APPLICABILITY-20261015.json)。

- ABC个人协议3.2.7明确约束甲方对债市宝报价/成交价等信息的使用，列举复制、加工、分发、再发布，文本没有私人/非商业豁免。8.1/8.2则将生效与新签约确认或既有签约客户的协议变更联系起来。匿名访问ChinaBond本身不能证明签约，也不能证明用户从未签约；已被协议约束者切换匿名渠道，不当然脱离信息使用约束。
- 本轮没有用户签约状态或报价使用书面授权事实。条款也未明确限定为“只约束从农行认证渠道取得的信息”。因此不能推导所有匿名用户一律受该银行客户条款约束，也不能推导本用户必然豁免。
- ChinaBond声明第4段对第三方提供内容的再使用要求联系权利人并获授权，第5段附条件允许非商业浏览/下载，并限制未经许可的营利再使用。第5段受声明其他段落约束，不能默默消除第4段；另一方面，不能把第4段扩张成禁止一切非商业阅读。报价作为来源银行事实数据、重复采集与本地规范化留存是否落入该“再使用”及授权范围，尚无精确澄清。
- 既有UDR005有界私人非商业风险接受不重开，不是来源授权，不能覆盖已证明适用的明示限制。

本轮和下一波在适用性/授权未明确前继续 **withhold新的ChinaBond ABC报价请求、反复采集、为运行目的规范化/持久化报价、报价snapshot发布、历史扫取及再分发**。静态业务研究可继续。该条款不构成对独立基金工作或未来通用基础设施编码的全局禁令，但当前债券业务门槛本身仍PARTIAL，不能据此宣告整体基础设施READY；本轮无论结果均禁止基础设施实现。

## 规范化合同与后续观察

[BondQuote domain合同](BOND-DOMAIN-CONTRACT-20261015.json) 明确字段、带原因与证据的显式未确立表示，以及 side/quote/freshness 枚举。没有任何 UNKNOWN 默认值。requested_date、row_business_date、publication_time、publication_timezone、fetched_at独立；日期/时区不足时不拼datetime，不计算lag或FRESH。

价格原值可作为数值“已观察”事实表达，不能靠数值存在推导侧报价当前可用。AVAILABLE/NO_CURRENT_QUOTE/SUSPENDED/UNAVAILABLE/STALE等状态的raw mapping全部需要精确证据；目前仅能对相关语义显式记录 UNDETERMINED / NOT_EVALUABLE 及其原因。空结果属于query envelope，不合成逐券零价或无报价行。

已存在的 `S05-REAL-OBSERVED-STRICT-v1` **结构**准入仍为 `ADMITTED_EXACT_V1_STRUCTURE_ONLY`，以 [后续独立结构准入记录](SOURCE05-exact-schema-security-admission-20261014.md) 为准；旧schema候选JSON的NOT_ADMITTED作者元数据不改。该immutable验证只暴露无业务值结果，并不授权网络、消费raw、业务规范化或BodyStore。新domain合同是未来业务输入，不把既有结构准入扩张为业务/transport/BodyStore准入，也不扩大五空筛选器或未来null/type变体。

[最小观察矩阵](BOND-OBSERVATION-MATRIX-20261015.json) 只把S05-R08列为必须真实观察的项目：未来经确认的正常营业D_open内，同一持有/获准债券、同一ABC机构，最多2次获取机会，需证明两个不同真实发布事件。必须有源事件标识或独立绑定的日期/时间/时区，不能只看fetched_at、hash、价格差；两次机会不足则INCONCLUSIVE，不能自动加轮询。

该矩阵另给其余八项**条件性**日期边界、空/单侧/暂停/节假日场景，以便未来合同仍需经验性印证时复用；不把条件性计划误记为“只能observation”。每行有最大必要范围，联合机会必须去重、重新给出有限总cap、服从更严格的既有合同。当前五空筛选器下不得为了制造no-match擅改参数；新结构先独立审查。**本包没有执行任何观察或私有raw重放。**

## 验证与评审边界

源原件/摘录hash、字节locators、9行数量与ID唯一性、JSON/CSV一致性、合同引用、frozen66项和backend tree由外部静态验证脚本检查；运行结果随exact SHA提交给独立审查者。未运行backend tests/full regression，不将历史1946 PASS描述为新测试。

独立审查应重点检查：是否遗漏可得精确文档路径、八项D与一项O分类是否成立、ABC签约范围与ChinaBond第三方条款是否双向严谨、时间字段未补值、状态raw mapping未猜测，以及观察计划未越过当前strict profile。所有成功声明仅限已验证的文档/证据一致性；不宣称业务完成或SOURCE PASS。

SOURCE-05=NOT_PASS；Transport/BodyStore=NOT_ADMITTED；WU014/016/017/020保持既有NOT_IMPLEMENTED；scheduler/cleanup=DISABLED；release/deployment/Gate8/Gate9/server授权保持原状。没有quote POST、business API、私有raw读取/重放、旧STOP编辑/重跑或runtime变更。本包到业务材料和review交付即停止。
