# SOURCE-05 Wave8：剩余业务语义的有限官方静态查证

**本作者候选新增闭合建议0；10项 REQUIRED_BLOCKING 全部保留；SOURCE05 NOT_PASS，WU017 NOT_IMPLEMENTED。** 本轮取得1份此前未读的同产品规则原件，补充4项有范围限制的规则事实，未制造币种、日期、异常状态或真实发布周期。fresh exact-SHA 独立审查及独立接受裁定仍待完成。

Authoring base：`663c5573d46590820a18e5e341cb747aef434af9`；分支 `source05-wave8-business-20261014`。按用户完整 Wave8 指令、已发布 Product/Frontend V3、Architecture V11 / ACR010、Plan V8 / IPCR007 及 [Wave7 exact acceptance](SOURCE05-wave7-accepted-business-criteria-20261014.json) 执行。保留 provider=ChinaBond、institution=ABC/0002、投资者买入=sellDirtyPrice、卖出=buyDirtyPrice、全价展示，以及已接受的默认百元面值分母、银行报价发布事件；不重开这些准则。Option B 精确残余角色风险与 strict v1 结构已受限接受；issuerAcct 正式角色仍 UNKNOWN，排除业务使用。生产 transport、BodyStore 是独立 root lane，本波起点均 NOT_ADMITTED。

先离线重核6份既有公开静态原件，未重发 Wave7 的4个 GET。组合来源链保持同产品语境：官方当前导航 → 柜台市场服务目录 → 同目录的柜台 FAQ /《债券柜台交易结算业务规则》主文章 → 该主文章唯一 `.doc` 附件；既有现券报价 HTML 继续提供固定 `/dbiw/getCashAndNewIssueBondQuotation` 与 cashBondList 字段/表头的映射。FAQ 的 accepted per100 和发布事件范围不变；本轮只对未闭合事项定位。隐藏推荐文章、储蓄国债及成员专网直连服务均未作为主文证据。

| 本轮新增原件 | 原字节与获取结果 | 精确主文定位 |
| --- | --- | --- |
| [债券柜台交易结算业务规则.doc](https://www.chinabond.com.cn/sczy/sczy_ywzy/ywzy_gtscfw_ath/202307/P020230716044629091995.doc) | HTTP200 / application/msword；70144 bytes；SHA256 `4636884d3c8ac38c581ec5c575caa6d3bcf5ca2a96bdbf8c292b871127e35aea`；UTC 2026-10-14 15:26:25.604715 至 15:26:26.636056 | 原件于2002-04-04公布；当前目录第1214行 / 主文章第342–346行真实附件入口；离线 Word 主文段23、24、54、57，对应第6、7、24、27条 |

只执行上述1次匿名公开静态 GET：继承已审 numeric socket / 全部 DNS 公网 / 实际 peer 校验，TLS 验证，connect5/read10/wall30 秒，2MiB，禁止 proxy/auth/cookies/redirect/retry；该次请求前后分别等待5.100315/5.100388秒。quote POST、detail POST、其他业务 API、search tool、private quote raw 读取、quarantine 拷贝、BodyStore 写入均为0。原始 `.doc` 原字节保全在仓库外；CFB/FAT/Word FIB/Clx piece table 的主文提取全程离线，未执行 Word、宏或链接。提取文本是派生物，不冒称原件。选用段落另从原 `.doc` 的物理 byte ranges 直接重建 UTF-16LE 并核对文本与每段 SHA。

该规则明确提供的4项新事实及其边界如下：

- 第6条列名《债券柜台交易报价系统数据发送内容与格式规范》。这是尚未取得正文的精确文档线索；本主文无公开下载链接，未猜测地址或发明字段规范。
- 第7条规定业务处理时间周期由中央结算公司与承办银行协商制定/调整并报人民银行核准；本文件未提供实际时间周期、时区或节假日日历。
- 第24条规定营业日开市前及日中改价时向网点发送当日各券种双边报价，并传至中国债券信息网。它支持规则中的同日双边报价发布流程，不能变成该 API 的每行日期、历史请求绑定、替换/留存保证或已观察正常周期。
- 第27条直接规定净价报价和应计利息的单位为“元/百元面值”。这比仅引用债券面值更接近报价单位，但未直接说明人民币/CNY，亦未明确绑定本 API 全价字段的币种；本轮不据此补币种。已接受分母不重开。

| 仍需闭合的准则 | 状态 | 本轮查证结果与精确缺口 |
| --- | --- | --- |
| S05-R04 / quote currency | UNKNOWN | 第27条给出净价/利息单位，未完成币种与 cash 全价字段适用性证明；不把中国或面值元推为 CNY |
| S05-R05A / every row business date | UNKNOWN_NULL_ONLY_OBSERVED | 第24条“当日”是银行发布义务；UI 标题先于响应使用筛选日，不能证明返回行日期。继承已接受结构摘要的日期 NULL 观察，本波不读取私有 body |
| S05-R05B / requested quotationDate binding | NOT_PROVEN | FAQ 当日查询说明和第24条不保证历史请求日与每行相同，也不定义跨日 fallback；需官方 query/row binding 语义 |
| S05-R06B / curTimeStr timezone | TIME_ONLY_UNZONED | 规则处理周期与浏览器 Date accessors 均无源时区；不拼完整 datetime、lag 或 FRESH |
| S05-R07A / empty/no quote | UNKNOWN | “暂无符合条件的数据”仅是空列表 UI 分支；规则双边发布义务不解释服务端为空原因，无获准 empty cash 实例 |
| S05-R07B / one-sided | UNKNOWN | 双边报价规范与直接显示两侧不能定义单侧 null/空串/零/sentinel；需准确表示、availability 与未来结构处理规则 |
| S05-R07C / suspension/unavailable | UNKNOWN | 未取得该现券报价响应的暂停/不可用语义；托管冻结、停止过户或转托管停办条文不能移植为报价暂停 |
| S05-R07D / stale/previous | UNKNOWN | 发布义务和网点价差说明未定义 server 留存、替换、expiry 或 fallback；AJAX error 保留旧表只是前端行为 |
| S05-R08 / normal cycles | QUALIFIED_CYCLES_0 | 官方文字不等于实际事件；本波无 quote 请求/新报价原件，fetched_at 改变不计周期 |
| S05-R09 / holiday/non-trading | UNKNOWN | 第7条没有实际日历；datepicker 不能定义休市响应。第62条余额复核查询是另一服务，拒绝借用其历史日期/营业日时段 |

以上10项均为 REQUIRED_BLOCKING，`closed=false / recommend_closed=false`；没有降为 optional。`curTimeStr=TIME_ONLY_UNZONED`、timezone/currency UNKNOWN、lag NOT_EVALUATED、qualified cycles=0 保持。既有农行规则/日历/产品页只是另一来源的 text-only 线索，缺完整原件及 exact ChinaBond 字段绑定，本轮不重试此前失败路径，不跨源借币种或日历。有限查证未取得合同，不声称官方合同全球不存在。UDR005 有界用户风险接受不变，未将其改写为来源明示许可。

本轮在1次静态 GET 上限结束。机器矩阵见 [paired JSON](SOURCE05-wave8-business-assessment-20261014.json)；完整7份原始来源（新增1、复用6）、17个 line/byte 或 Word CP/physical-byte 定位、源拒绝、网络结果、派生物和工具 hash 在 `D:/Asset Manage/continuation-evidence/source05-wave8-business-20261014/official-static-business-inspection.json`，原字节 SHA256 `cf3e38fafa2227a6f5e7956a0d4020e832d87dd26dedc2254e696b7a9bda9eed`。旧证据原地保留；旧 Wave7 字段名虽为 UTC，实际时间有显式 +08:00 offset，本包保留该 offset，不重新标为 Z。

55份冻结正文均核对 manifest/HEAD/worktree blob，一致；只新增本轮业务 Markdown/JSON，不改 baseline、runtime、ops、frontend 或 `.gpt-codex`。本 docs-only 波不运行 full backend；1946 PASS 是当前运行树的既有权威证据，非本波新回归。SOURCE05 NOT_PASS、WU017未实施；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。
