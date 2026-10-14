# ACR-007 — SOURCE-05 最小生产报价 POST / 原件合同

Type: `ARCHITECTURE CHANGE / DOCS ONLY / EXACT TRANSPORT AND EVIDENCE BOUNDARY`。Authority: [UDR-007](../../decisions/UDR-007-source05-minimum-production-transport.md)、Product V2 / Frontend V2、published Architecture V7 / ACR-006；starting main `7993b0200fa370f21c0888f52a3d88c131744711`。候选形成 Architecture V8，须精确 Work SHA fresh independent review、零实质问题、单独 manifest publication/main 集成才生效。本文不预先声明审查、SOURCE或实现PASS。

## 原合同与最小修正

V7 MD-03只允许默认匿名GET，以及ACR-002/003/004的两个端点手工六券assessment-only POST/hash+closed projection例外。ACR-006仅改来源角色，明确没有把该例外提升为production。用户现批准另设以下唯一生产read-query角色；旧ACR及其六券/投影/预算/原失败证据保持历史原义，不把旧投影重新登记为原始body。

## 固定请求合同

唯一URL：`https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`，HTTPS、匿名POST、无query string。请求JSON恰有以下七个key；除严格有效公历日期字符串外，其余value全部固定：

```json
{
  "quotationDate": "YYYY-MM-DD",
  "traderCode": "0002",
  "bondFeature": "",
  "bondNameAbbr": "",
  "remTerm": "",
  "sortInfoForFirstTab": "",
  "sortInfoForSecondTab": ""
}
```

一次请求只有一个显式日期，无日期区间或批量历史。该日期只是Shanghai业务日期意图，不是返回行日期证明。URL/host/path/method、headers、机构selector、请求key/value合同由封存实现生成，不接受调用者覆盖或extra parameters。不提供通用POST接口。固定请求只用于当前农行候选范围，接受前逐行证明quote institution、同券身份及BOND-002五类；未知类别入队/缺证，不猜名称、代码前缀或直接接受。六券是验证向量，新合法代码无需用户动作即可进入通用准入/富集路径，不是永久名单。

`/cbiw/GetBase/queryBondByCode`生产POST、其他机构selector、整市场爬取、批量历史、账户/金融登录、paid/auth channels均不批准。SOURCE-06继续独立已准入公开GET与逐字段同券组合，不引入该detail POST或新增DAG前置。

## 不变的安全和资源边界

所有DNS解析地址须公网并执行SSRF验证；默认TLS验证，无redirect、auth、金融Cookie/Token、持久cookies或ambient proxy。使用既有PublicHTTP连接/读取超时；响应最多2 MiB，host共享最小5秒间隔，每个已授权机会最多一次网络尝试；失败不burst/retry storm、不按代码/worker拆分预算。429/backoff和更严格来源限制继续有效；不因网络失败改变DNS/TLS/重定向安全策略。

现有PublicHTTP是DNS预检后HTTPX transport再次解析，不能声称已绑定socket实际连接IP。未来精确transport实现审查必须证明实际连接仍符合公网约束，覆盖预检→连接的DNS变化/重绑定边界；未证明则受影响运输不得生产准入，不能以增加本ACR范围或忽略检查解决。

[UDR-006](../../decisions/UDR-006-initial-collection-cadence.md)的08:00–19:00/每小时最多一次/每日最多12机会是以后scheduler的上限，本ACR不启用scheduler、不为证明周期制造额外高频机会。manual assessment仍须对应受审查预算，不把本合同当成无限手工请求许可。

## 完整原件与闭合schema准入

响应处理先在有界内存完成：仅严格 `application/json` MIME（允许显式UTF-8 charset），完整JSON语法、无重复key/非有限数、精确source/schema版本及每层字段/type/长度/取值约束，以及显式no-sensitive-field验证。只允许实际官方公开quote schema中被逐一证明、封存且独立审查的字段，不能用通配extra-field/任意对象/字符串redaction替代。当前完整响应schema尚未获准；本ACR不凭旧closed projection发明一个response schema。

实施具体响应验证器前必须提交真实schema证据、无敏感内容说明、正反例与精确validator给独立Reviewer；零实质问题后才允许通过该版本的完整body留存。未知字段/新嵌套结构/账户或Cookie/Token/认证内容/未知error schema/错误MIME/超限/非法JSON一律fail closed：不写BodyStore，不登记accepted quote，不把任意响应文本/headers写日志。只记录受审查的最小安全失败metadata；未知字段名及内容也不能未经验证作为日志文本泄出。

只有实际完整接收的原始字节才可称完整response SHA256；超限/中断只记录明确prefix hash/截断失败，不能称完整原件。任何投影、过滤、脱敏、重序列化结果均是派生资料，不得冒称raw/original或用其hash冒充原字节hash。完整原件通过上述准入后存入WU-012 private内容寻址BodyStore；immutable RawMarketEvidence metadata、body availability/dedup、SOURCE_VALIDATION/current/history/conflict/backup/read protections与唯一retention删除边界继续有效，不扩大collector删除权。

若实际schema不能证明完整body可安全保全，继续使用安全失败/不可用状态；不得偷偷回退“projection即raw”，另提精确evidence修正。原件schema准入与来源业务语义准入是不同审查，不把前者当SOURCE-05 PASS。

## 保持不变的SOURCE与实现门槛

provider=ChinaBond不等于quote institution=农行官网或bank-reported official YTM；每行机构与投资者双侧仍须证明。必须继续闭合价格分母/per100、币种、requested quotationDate→每返回行业务日期绑定、curTimeStr/timezone、no-quote/suspended、多个真正正常publication cycles及holiday/non-trading。不得使用中国债市“通常惯例”、合同100元面值、HTTP Date/fetched_at或UI筛选作为缺证替代。`TIME_ONLY_UNZONED`不造date/zone/lag/FRESH；已接受旧值/已知facts保留，缺口对应NOT_EVALUATED。

[UDR-005](../../decisions/UDR-005-chinabond-bounded-use.md)保持 `USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY`，仅个人私有非商业，无转售/公开分发/feed/API。不是source-granted permission；明确权威禁止拟议用途时停受影响路径，不重开一般许可争论。

发布仅改变运输/证据的有条件准入边界，SOURCE-05仍NOT_PASS。只有精确SOURCE PASS+新独立审查零实质问题后实施WU-017；targeted→普通候选→独立code review/补充修复→fresh complete backend→普通集成。既有SOURCE01/03/06和完成WU保持原scope；产品11字段、BOND-002五类、44WU/DAG/73primary mappings不改。无scheduler/cleanup/Release/Deployment/Gate8/Gate9/server approval。

## 正文与发布纪律

仅改architecture README、MD-03（及MD-05准入引用）、ADR-009、testing strategy，新增本ACR；UDR-007是该批准的最小独立决策记录。V7原29份正文与manifest保留于starting main的immutable Git引用；V8预计30正文（4 changed、1 new、25 inherited）。Work不改manifest/DEVELOPMENT_STATUS；fresh exact review PASS后publication只写manifest/状态元数据，不改reviewed bodies。对应最小IPCR另对齐WU-017，不混入runtime/依赖/测试代码。
