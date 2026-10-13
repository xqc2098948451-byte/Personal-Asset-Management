# ACR-002 — ChinaBond assessment-only read-query POST

Baseline: `ARCHITECTURE_BASELINE_V3`

Status: `FIXED WORK CANDIDATE / PENDING EXACT-SHA INDEPENDENT REVIEW AND PUBLICATION`

Governance: `MANUAL_GIT_GOVERNANCE`; starting main: `c78c0823d9ab8151bc43bd4f6a82870c8527702d`.

## 原因、授权与影响

MD-03 原规则仅允许匿名公开 GET。用户本轮明确授权两个精确端点的最小查询 POST 合同、独立审查、冻结发布和集成后隔离评估；本记录只扩展 assessment transport。受影响 IDs：OPS-001、OPS-002、BOND-003、BOND-005、BOND-006。原73条需求主映射、产品/前端基线、Implementation Plan V2 的44节点/100边及WU责任不变；无需产品BCR或实施计划修订。

新规则：GET 保持现状，仅增加下列两个固定查询方法，不提供任意 URL、路径、HTTP method 或 body passthrough：

| 方法 | 唯一 HTTPS target | 目的 |
| --- | --- | --- |
| POST | `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` | 用户六券相关的农行柜台报价评估 |
| POST | `https://www.chinabond.com.cn/cbiw/GetBase/queryBondByCode` | 用户六券身份及基本资料评估 |

## 官方页面证明及证明限度

已保留 [报价页](https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/) SHA-256 `45067cf0a994918662e315c5ec894e396a7b02cfe0f45ae6b3d87af9b402d2f6`：`queryByForm`读取日期、债券类型/搜索/剩余期限/机构/排序筛选，170–188行 POST 的七字段 JSON；success 仅读取 `cashBondList` / `newIssueBondList`，建表并关闭 loading。526–527行两个 hidden sort 默认为空；583–584行 `0002` 标注农业银行。页面原静态默认是 `0001` 工商银行；本评估主动固定 `0002`，不能说农行是页面默认。

已保留 [债券详情模板](https://www.chinabond.com.cn/chinaBond_dong/zqzycxylb/?zqdm=250420) SHA-256 `51fae21a0fb3370edde1b183a10f3bdc71ae98e1a6efedfee8ec04cd31f8d1fe`：104行从 URL 读取 `zqdm`，119–126行 POST 单一 `bondCode`，`success == true` 时读取 `result.data.list[0]` 并填充详情单元格。页面另有 `/cbiw/center/onlineStore` 收藏动作，携带 Cookie / userId / status / withCredentials；它不在本合同中，不能执行或转发。其他 Ajax、动态机构查询、下载、收藏、账号和写入路径全部不授权。

这些实际调用链和纯展示 callback 支持“查询/读取”的页面语义，依据不限于端点名称；不声称取得服务器源码或证明服务器内部没有访问日志等副作用。详情页68行引用 jQuery3.7.1，查询未指定 contentType/processData；[jQuery 官方默认](https://api.jquery.com/jQuery.ajax/)将对象序列化为 form-urlencoded。本合同据此固定表单请求，属于明确评审的编码选择；原依赖脚本未采集，不能称已观察浏览器实际 wire。禁止为模仿浏览器而补 Cookie、X-Requested-With、Referer、Origin 或指纹。

## 精确请求 schema

实现只暴露 `quote()` 和 `detail(bond_code)` 两个入口；日期由评估开始时的 Asia/Shanghai 本机日历日固定，不是报价事实。请求发送前必须仍是同一天；不接受 caller date、历史范围或任意字段。请求 body 每次由固定 schema 重新构造，不接受原始 dict、headers、URL 或 session 参数。

报价 `Content-Type: application/json`，七个字段全部为严格字符串且键集合精确如下：

```json
{"quotationDate":"YYYY-MM-DD","bondFeature":"","bondNameAbbr":"","remTerm":"","traderCode":"0002","sortInfoForFirstTab":"","sortInfoForSecondTab":""}
```

`quotationDate`必须严格 ISO 有效日期，且等于本轮固定日和发送时 Asia/Shanghai 当前日。其余六字段都是上述唯一 literal，不开放类型/期限/搜索/排序或机构枚举扩展。空筛选和空排序来自实际 DOM 默认；读取该日农行全表，只对六个允许代码做字段评估，不建立全市场序列。机构身份仍须由实际响应逐条核验，固定请求筛选不证明响应归属。

详情 `Content-Type: application/x-www-form-urlencoded; charset=UTF-8`；唯一键为 `bondCode`，严格字符串且只允许 `250420`、`230407`、`250220`、`269953`、`2604106`、`260016`。ASCII wire 固定为 `bondCode=<allowed-code>`，无重复键、附加字段或编码变体。

## 资源、安全与证据合同

每个手工隔离评估 phase 最多8个网络请求：每券详情一次、报价最多两个不同采集时刻，各查询一次尝试；失败也消耗预算，无 retry/自动重建 phase 复试。两个报价请求至少相隔60秒，仅用于采样，不能由此宣称冻结60分钟 production cadence 已验证；同一外部阻断不重复请求。全 host 请求间隔至少5秒，等待上限60秒，连接5秒/读取10秒；响应流累计预算30秒，检查之间的单次阻塞仍受10秒读取上限，不声称严格30秒墙钟截止。并发预算原子保留。每份响应（含解压后）固定最多2 MiB；超限保留有界前缀及截断标志，不能给它完整响应 hash。

沿用现有 `public_addresses` 和全部地址 `is_global` 判定，每请求重新校验；未知、非公网或解析失败拒绝。保持正常 HTTPX TLS证书/主机名验证、`trust_env=False`、无 auth、每请求新空 cookie jar、无持久 session、无 redirect following；重定向与降级一律拒绝，Location仅作新目标证据。无代理/TLS开关、任意自定义headers和认证注入；HTTPX基础传输测试替身只用于隔离tests，真实运行使用默认验证TLS的HTTPTransport、retries=0。不得弱化既有 PublicHTTP GET。

响应 MIME只允许 `application/json`；严格 UTF-8 JSON，拒绝重复键、NaN/Infinity、畸形/过深结构及非对象根。报价必须有 `cashBondList` / `newIssueBondList` 两个对象数组；详情 `success` 必须为 bool，true 时 `data.list` 为0或1个对象，非空必须 `bondCode` 精确匹配请求；false/空列表记录缺失。额外 JSON metadata仅保留原件，不解释为事实。未知结构/MIME、非2xx、redirect或完整性异常均不能进入字段事实；先保留有界安全原件和否定证据。HTTP成功与schema成功分别记录，不能写死200。

原件在隔离私有目录独占写入：实际方法/完整target、固定body及hash、开始/完成时间、DNS结果、实际状态/MIME/安全Location、完整body SHA-256或截断prefix hash、parser/contract版本、执行Git SHA和TLS配置。不持久化响应Cookie/token/secret，不执行HTML/JS；JSON意外包含认证/会话secret时拒绝保存body，仅保存其hash及安全否定元数据，不将脱敏内容冒充原件。证据不可覆写，无business DB/source registry/pin/window写入。每字段保留原JSON路径/值、响应hash、身份/机构/日期/单位依据和未验证原因。

## 金融及治理边界

保留MD-02的ABC自身优先/自身fallback以及WU-017来源替换ACR要求。本合同不是ChinaBond SOURCE-05、PROFESSIONAL_MARKET_AGGREGATOR主源、生产轮询、bulk permission、字段口径或稳定性批准，不实现production adapter。新返回真实资料才更新六券16 quote +22 contract（228行）矩阵；满足适用性证据后另建source-substitution ACR，不与本记录合并。

用户买入全价对应页面 `sellDirtyPrice`，卖出全价对应 `buyDirtyPrice`；实际price basis、面值单位、币种、YTM和原始报价日期时间仍逐项证据化。HTTP Date/fetched_at/UI选日不是报价时间；有真实日期、时间及timezone才能计算lag，否则保持null。至少两个正常采集时刻的真实报价观测才讨论稳定性；两次HTML、重复旧quote或两个HTTP成功不能代替两个真实周期。

详情null默认、零coupon renderer、365/360/366/N/A等条件展示均不当事实；缺失face/day-count/settlement/calendar/compounding/ex-coupon仍MISSING / NOT_EVALUATED。原23条MOF同名候选保留来源，不因返回表格自动接受或补齐债券代码绑定。SOURCE-01/02/03/05/06继续NOT_VALIDATED，release/Gate8/Gate9未声明，production cleanup DISABLED。

独立review检查本精确固定正文、HTML调用链/字节hash、schema及安全边界。只有review PASS后以单独publication固定V3 manifest（25正文：3变更/新增，22不变继承），再集成到main；manifest引用已存在的work SHA、不自引用。保留V2 freeze `1fa3e58695436987b9c9b8dec66db1dfb2368253`及原publication历史。后续受限assessment实现需另行精确SHA独立审查/集成后才作真实POST；本次docs-only不声称实现或任何source Gate完成。
