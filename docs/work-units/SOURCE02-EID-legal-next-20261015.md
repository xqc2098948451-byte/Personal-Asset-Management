# SOURCE-02 EID：下一轮有界语料入口检查

本包是 docs-only 作者评估，起点 `31a50569c70233d7d88fd3fdc775677ae5c768e0`。SOURCE-02 仍 **NOT_PASS**；未得到可读 EID 页面或新官方法律原件，不能把访问失败当分类/份额/资格不存在。官方 QDII 全集及固定快照交集由独立 QDII lane 判断，本包没有替代完整性证明。

用户入口为 `http://eid.csrc.gov.cn/fund/disclose/index.html`。先有界访问该入口和 HTTPS 对应页，网页工具两者均报 HTTPS fetch timeout；没有返回可验证的HTTP重定向链或Location，因此不伪称独立确认HTTP→HTTPS升级。之后只做一次本地既有 PublicHTTP protected HTTPS GET，max_attempts=1、default verified TLS、no environment proxy/auth/cookie/redirect、2MiB上限。DNS实际10个地址均公网，但 transport 抛 ConnectError，未取得 HTTP status、MIME、body 或 fetched_at。错误仅保留封闭category，不能进一步声称已证具体TLS根因。未改DNS/TLS/Clash或降级HTTP，也不反复重试该入口。

本地精确捕获时间、地址、异常类别及脚本/hash位于 paired JSON 与 `D:/Asset Manage/next-wave-evidence-20261015/source02-eid/eid-bounded-access-20261015.json`。脚本只复用main既有PublicHTTP/SourceSpec进行公开静态assessment；它不是新Option-A production transport，也不登记source或执行业务API。

| 语料能力 | 本轮观察 |
| --- | --- |
| 精确基金代码搜索 | UNKNOWN，未取得页面 |
| 法律全名搜索 | UNKNOWN |
| 披露类别及文书metadata | UNKNOWN |
| publication date语义与fund-code字段 | UNKNOWN |
| ETF/feeder文书检索 | UNKNOWN |
| 直接QDII类型filter/逐码全集 | UNKNOWN |
| 固定2026-06-30历史as-of能力 | UNKNOWN |
| 公开query API | UNKNOWN，未猜hidden endpoint |

已接受的 [CSRC集中披露评估](SOURCE-csrc-central-assessment-20261013.md)保留2020启动公告及原hash，足以继承EID官方集中披露/免费投资者查询角色；不证明当前UI、字段、自动采集或留存/再分发许可。本轮没有重取该原件，也不将旧事实冒充新EID访问成功。

## 019736法律向量

遵循本轮次序，先尝试EID，失败后仅作精确官方域法律定位。搜索仍指向管理人C人民币概要的既有精确URL：`https://www.byfunds.com/2026/wsnotice/20260320/f20c91341c8a4649a9671a0b2c98ddc4.pdf`；本轮一次有界open仍timeout，未取得可读原件。工具搜索文本中的母码019736、C019737人民币/日期等仅保留lead，**不升级为验证法律向量**，不从C借A资格，不以银行/代销机构公告补管理人自身直销。

因此019736仍 `UNRESOLVED_EXACT_LEGAL_VECTOR`，完整份额向量/target关系/current仍未闭合；不无限换路径重试。已接受13/13关系、40/40管理人和82行22正面/0absence/26临时/18不适格/16未决均不变；五missing中其他既有partial事实不重证或倒退。

## 证据与执行边界

作者操作摘要为3次search工具/9条查询、2次open工具/3个目标及1次本地guarded GET。第一批工具返回与第三批搜索只保留作者摘要，第二批搜索有完整序列化返回；这不是独立完整工具audit，工具内部HTTP/peer/TLS/retry不可观察。正文中的0成功本地body来自本地受保护attempt结果；零SOURCE05报价/私有quote/quarantine读取或production预算/BodyStore写入是作者声明，不能提升为完整absence证明。未使用含token的第三方下载链接。

未修改旧受审证据、冻结正文、runtime、DEVELOPMENT_STATUS、accepted manifest或.gpt-codex。docs-only不跑full backend；历史1946只适用未变main树。SOURCE02/05 NOT_PASS、014/016/017/020未实施，031..038 formalFigma HOLD；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED、server NOT_AUTHORIZED。独立exact-SHA准确性复核另行完成。
