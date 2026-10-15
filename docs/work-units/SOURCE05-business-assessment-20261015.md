# SOURCE-05：2026-10-15 有界业务查证与最小闭合路径

本作者本轮新增闭合 **0**；10 项 REQUIRED_BLOCKING 全部保留。SOURCE05=NOT_PASS，WU017=NOT_IMPLEMENTED。本包是 docs/evidence 作者候选，须对精确 Work SHA 做 fresh independent review；不宣称已获得独立接受。

起点：81c7ea4a27189bfc3681ff63246d365ef3682160，独立分支 source05-business-20261015。按用户本轮 consolidated instruction，仅补业务缺口；Product/Frontend V3、Architecture V11、Plan V8、冻结正文、runtime、DEVELOPMENT_STATUS 均未修改。ChinaBond/ABC0002、投资者两侧映射、全价、已审 per100 和 curTimeStr 的承办银行报价发布事件均继承已接受范围；issuerAcct Option B 残余角色治理不重开，继续排除业务使用。新 transport / BodyStore 的状态由独立 lane 决定，本包不授予准入。

## 本轮取得的证据及限制

离线重新校验 8 份既有公开原件，包括 Wave8 的 7 份公开来源及已保全的 ChinaBond 官方页脚；全部原字节 SHA256/大小匹配。作者声明未读取私有报价 body 或 quarantine；本 lane 没有独立生成的完整工具审计日志，不能把这一零次声明提升为完整 absence 的独立证明。各来源原获取时间、原 URL、hash、页脚 line/byte locator 和 55 份冻结正文的逐项 blob 验证，见仓库外 inventory：

D:/Asset Manage/continuation-evidence/source05-business-20261015/business-evidence-inventory.json

原字节 SHA256 68d8422da202fc4a5fbec36d71921471f558714db30807d05be9be0d999da374，27443 bytes。机器状态矩阵见 [paired JSON](SOURCE05-business-assessment-20261015.json)。

作者操作声明：执行 4 次 Web search 工具调用、共 14 条有界检索；直接 static HTTP GET、quote/detail POST 或其他业务 API 为 0。没有独立完整事件流可单独核验这些总数或零次操作的 absence；旧 inventory 的作者计数也不是完整 audit。第一批 4 条精确官方域搜索返回空；后续获得 PBC 通用规则和农行官方规则文本，未取得《债券柜台交易报价系统数据发送内容与格式规范》正文或固定 endpoint 的语义合同。搜索未命中不证明官方合同全球不存在。工具内部 HTTP 次数、peer/TLS/proxy/retry 不可观察，不能记为生产 transport 验证。

新增支持事实来自[农行《债市宝业务规则》2026-1](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/W020260202599391741745.pdf)的官方搜索正文，第 7/17 页“（五）现券买卖”第 1、3 项：该银行产品的现券交易使用人民币，银行向客户提供现券买卖报价。它强化了银行产品层面的币种证据；仍未证明 ChinaBond 固定接口的全部 cashBondList 行均属于该产品及该版本规则，也未把币种绑定到两个 full-price JSON 字段，因此 R04 不闭合。未将另一银行页面的报价日期、零值、45 分钟请求报价失效等语义移植到 ChinaBond endpoint。

最后一批精确搜索获取时间为 UTC 2026-10-15 04:19:08 至 04:19:11（用户时区 2026-10-15 12:19:08–12:19:11 +08:00）。完整工具返回文本单独保全为 final-official-search-tool-response.json，SHA256 56cde10d768babf8d9c33bfa5af3686163651cffaeb9083837b52105c3ec833f，15452 bytes；这是序列化工具返回文本的 hash，**不是官方 PDF 原始字节 hash**。前 3 次搜索未逐次记录精确获取秒数，未补造。此前 Wave6 PDF timeout / 本地 ABC DNS/TLS 失败保留为历史限制，本轮未复试这些直接访问路径。

最小人工操作摘要位于 D:/Asset Manage/continuation-evidence/source05-business-20261015/author-operation-summary-20261015.json；精确 hash/大小由 paired JSON 的 operation_count_evidence_basis 固定。它只列操作类型、URL/查询范围摘要、可用时间和结果，不含 private prompt/transcript/hidden reasoning。其记录来源是作者整理，**不是独立完整审计日志**；最终搜索返回文件仅支持已保全内容的可重核性，不能证明不存在其他调用。Git/tree/frozen/文件 hash 检查可以重跑；验证脚本对数字 0 的断言只校验作者 JSON 声明，没有核验完整工具事件流。

## 十项裁定

| 准则 | 本轮状态 | 仍缺的精确证明 |
| --- | --- | --- |
| S05-R04 / currency | UNKNOWN | ChinaBond cash full-price 字段与明确币种的同产品/版本适用性 |
| S05-R05A / row business date | UNKNOWN_NULL_ONLY_OBSERVED | 每行所属业务日期的官方可验证定义；请求输入不能填充 NULL |
| S05-R05B / request-date binding | NOT_PROVEN | quotationDate 的精确筛选/返回约束和跨日 fallback |
| S05-R06B / timezone | TIME_ONLY_UNZONED | curTimeStr 源时区；即使时区闭合，日期仍须独立证明 |
| S05-R07A / empty/no quote | UNKNOWN | 空 cash 的服务端含义和状态区分；UI 无匹配分支不够 |
| S05-R07B / one-sided | UNKNOWN | 买单侧/卖单侧的准确编码与可用性；零/null/空串不可猜 |
| S05-R07C / suspension/unavailable | UNKNOWN | 暂停/不可用的响应形状、作用域及恢复规则 |
| S05-R07D / stale/previous | UNKNOWN | 留存、替换、过期、前日回传及单侧独立更新规则 |
| S05-R08 / normal cycles | QUALIFIED_CYCLES_0 | 多个真正发布事件及其日期/时间/正常交易关系 |
| S05-R09 / holiday/non-trading | UNKNOWN | 本 endpoint 的周末、节假日、调休/非交易响应合同或最少获准观察 |

无字段补值、无 optional 降级、无 synthetic 上游语义证据。currency/timezone UNKNOWN，curTimeStr=TIME_ONLY_UNZONED，qualified cycles=0，lag=NOT_EVALUATED，未声称 FRESH。

## 已形成的具体后续包

[官方问题草稿](SOURCE05-business-official-questions-20261015.md)把 10 个缺口逐一绑定固定 endpoint、字段及可接受回函范围，并给出已保全官网客服路由；仅草拟，未发送。[最小观察准入提案](SOURCE05-business-observation-decision-20261015.md)给出 transport/BodyStore 准入后的有界机会候选和 stop rule；未执行、未排期、未创建 automation，不以观察次数代替语义证明。

这两项是本轮有界公开检索之后的具体闭合路径。继续重复相同目录/FAQ 或反复探测报价不会补上缺失的正式语义，不作为后续默认动作。官方回函、足够的原件或新获准真实发布事件到达前，10 项保持阻断。

## 验证与系统边界

55 份冻结正文的 manifest/HEAD/worktree blob 全部一致；8 份公开原件的 hash/大小全部匹配。验证中一次猜测不存在的两个 manifest 文件名，随后依据 rg 发现正确路径并完成全部核对；未隐藏此本地读取错误，不计作新 transport 实现根因失败。两次 functions JavaScript 文档/脚本构建调用因模板分隔符语法错误未执行，修正后实际包构建 exit 0；无网络或 runtime 副作用。首次 staged diff check 检出三份 Markdown 的末尾空行，已移除并重新验证。

docs-only 不运行 full backend，也不把历史 1946 PASS 记作本轮新回归。quote_POST/private_raw_reads/BodyStore_writes 均为作者声明 0，无独立完整 absence 证明。scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。
