# IPCR-004 — WU-017 / SOURCE-05 最小运输与原件合同对齐

Type: `IMPLEMENTATION PLAN CHANGE / DOCS ONLY`。Authority: [UDR-007](../../decisions/UDR-007-source05-minimum-production-transport.md)、Product V2 / Frontend V2、已发布Architecture V8 / [ACR-007](../../architecture/changes/ACR-007-source05-minimum-production-transport.md)。本work起点为其main集成 `01e86d6486eaf90e9fd0fbf947fc1c08e27bd3c5`。候选Plan V5须精确Work SHA fresh independent review零实质问题、单独manifest publication与main集成后生效；本文不预先宣称review或SOURCE/WU实现PASS。

## 最小责任变化

Plan V4仅允许既有ACR-002/003/004手工六券assessment-only POST；V5按ACR-007另设固定农行0002报价read-query POST与完整原件的有条件准入边界，不重释旧assessment预算、六券或closed projection。只有固定 `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`、一个严格日期、固定七字段；无caller URL/host/path/header/selector/extra parameter/range，detail POST、其他机构、whole-market/bulk history、金融登录、paid/auth、security weakening不在scope。六券仅bootstrap/validation，通用新代码准入路径不设永久名单，未知类别缺证/已明确五类范围外分别安全处理。

具体transport遵守公网DNS/SSRF、默认TLS、无redirect/auth/金融CookieToken/持久cookies/ambient proxy、既有PublicHTTP timeout、2MiB、host最小5秒与每机会一次attempt/no storm；必须独立验证真实公网连接和预检后DNS变化边界，不能将现有预检说成socket绑定。

完整response body只有严格JSON MIME、精确闭合schema/每层字段类型长度与无敏感字段验证、具体validator独立review后才可准入WU-012 private BodyStore。未知字段/结构/error schema、敏感内容、超限/错误MIME等fail closed，不保留任意body/log文本或发布accepted quote。只有完整原字节可称完整SHA，truncated只prefix hash，projection不是raw。现有observation/evidence不可变、availability、SOURCE_VALIDATION/current/conflict/history/backup/read保护及唯一retention删除边界不变，不授予collector删除权限。

## SOURCE-05与WU-017执行顺序

本IPCR发布不使SOURCE-05 PASS，也不开始WU-017。发布后继续必需语义：per100/价格分母、币种、requested quotationDate→每行真实业务日期绑定、curTimeStr/timezone、no-quote/suspended、多个真正正常publication cycles、holiday/non-trading。日期参数只是Shanghai日期意图，TIME_ONLY_UNZONED不造date/zone/lag/FRESH；不从市场惯例/合同100元/HTTP Date/fetched_at推定。provider、逐行农行机构、投资者双侧、full-price、官方/供应者/计算YTM继续分开。明确SOURCE必需项不得因运输合同通过而降为可选。

只有新的精确SOURCE-05 PASS + fresh independent review零实质问题后，才可实施WU-017：targeted tests → 普通候选 → 独立code review及普通补充修复/受影响测试 → fresh complete backend regression → 普通集成。任一runtime变化不继承旧1740 PASS，失败/中断记录保留；docs-only Work/Publication的backend tree相同则仅作适用文档检查，不重复无变化full。

WU-017需覆盖固定请求拒绝自由输入、安全/资源/预算、unknown schema/secret不落盘、raw/prefix/projection区别、完整原件与WU-012保护、同券机构/买卖侧/单位/日期/单侧/无报价/暂停/holiday/真实cycles；失败保留旧accepted数据、原日期、来源/冲突及stale fallback，不用另一侧补齐。返回E0、exact SOURCE matrix与独立source/code receipts、targeted/full命令/exit/XML/log/hash及真实原件或明确无原件状态。

## 不变量与发布

只改计划README、WORK_UNITS的authority与WU-017合同/测试/security/evidence字段、LOCAL_ACCEPTANCE_PLAN的authority与SOURCE-05检查说明，新增本IPCR；V5为12正文（3 changed、1 new、8 inherited），V4旧11正文/manifest由 `01e86d6486eaf90e9fd0fbf947fc1c08e27bd3c5:docs/implementation/IMPLEMENTATION_MANIFEST.md` 及历史链保留。Work不改manifest/DEVELOPMENT_STATUS，review PASS后publication只写metadata，不改reviewed bodies。

44WU、73唯一primary mappings、100direct DAG edges、Gate1→9以及Product/FrontendV2完全不变，DEPENDENCY_GRAPH/REQUIREMENT_MAPPING不改。SOURCE-06/WU-018保持独立字段组合及五类范围，无新SOURCE05前置；其他已闭合SOURCE/已完成WU、基金直销规则及GOLD-004不变。UDR-005仍风险接受/剩余terms不确定，非明确来源许可，权威明确禁止时停受影响路径。

无runtime/model/migration/dependency/collector/source registry实现或真实source admission；scheduler activation、destructive cleanup、Release/Deployment/Gate8/Gate9/server authorization均未批准。UDR-006只保留将来获准后的初始上限，不自动激活或加频。
