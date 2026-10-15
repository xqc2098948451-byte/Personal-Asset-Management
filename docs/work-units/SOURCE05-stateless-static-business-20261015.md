# SOURCE-05：stateless 波官方静态业务与条款证据（2026-10-15）

新增业务闭合建议 **0**；九项 **REQUIRED_BLOCKING** 保留，合格真实正常发布周期 **0**，SOURCE-05 **NOT_PASS**。本包新增发现农行个人客户协议的明示信息使用限制；其对本项目通过 ChinaBond 匿名获取公开报价的适用性未获证明，单列来源准入待决项。不能把它扩大为全网禁令，也不能继续只写旧的 residual terms 而隐去该条款。

本作者候选起点为 `ca59ccd04b3fd13f12592145e10bc1a9bd12d182`，隔离分支 `stateless-source05-business-20261015`。遵循本轮用户指令37–48、56–61，继承 Product V4 / Frontend V3 / Architecture V15 / Plan V12。只新增本文件与 [paired JSON](SOURCE05-stateless-static-business-20261015.json)，等待 fresh exact-SHA 独立准确性审查；不授予任何来源或运行模块准入。

[已接受业务范围](SOURCE05-postfreeze-business-accepted-20261015.json)和[上一轮九项矩阵](SOURCE05-linux-unified-business-20261015.json)保留：ChinaBond / ABC0002、当前受审现券全价范围 CNY、投资者买入=sellDirtyPrice、卖出=buyDirtyPrice、全价/每100面值、curTimeStr 为承办银行报价发布时间。固定 POST endpoint、七字符串 profile、S05-REAL-OBSERVED-STRICT-v1 不变。issuerAcct 仅保留已受审 exact path/类型/pattern 例外，正式角色 UNKNOWN、业务排除，其他K02继续阻断。本包没有读取或重放旧私有报价。

| 业务项 | 精确状态 | 增量及仍需证据 |
| --- | --- | --- |
| S05-R05A / row business date | UNKNOWN_NULL_ONLY_OBSERVED | 行日期仍缺可核验字段或官方保证；本包不重读私有报价 body，继承已受审 NULL 摘要。 |
| S05-R05B / quotationDate to every returned row binding | NOT_PROVEN | 请求键、页面标题和银行当日发布义务未定义所有返回行的日期及前次值 fallback。 |
| S05-R06B / curTimeStr timezone | TIME_ONLY_UNZONED | 农行规则文本默认北京时间仍未桥接 ChinaBond 字段的时区、offset 或行日期。 |
| S05-R07A / empty/no quote behavior | UNKNOWN | 缺本接口空数组、无匹配、未发价、休市、暂停和故障的区分合同。 |
| S05-R07B / one-sided behavior | UNKNOWN | 缺单侧可用性和 null/空串/零/sentinel 语义；银行双边制度不定义接口异常编码。 |
| S05-R07C / suspension/unavailable behavior | UNKNOWN | 新增协议明确银行可调整开闭市并全部/部分暂停业务，但未定义接口的行/侧/机构/服务表示或恢复。 |
| S05-R07D / stale/previous behavior | UNKNOWN | 缺公开 cash 服务保留、跨日回传、撤回、替换、expiry 合同。RFQ 时限仍不可移植。 |
| S05-R08 / genuine normal publication cycles | QUALIFIED_CYCLES_0 | 仅静态资料和条款审计；没有获准真实报价观察，不把 fetched_at、hash 或文字示例计作周期。 |
| S05-R09 / holiday/non-trading behavior | UNKNOWN | 协议允许假日调整开闭市，但未定义 dbiw 非交易日空/旧/错误/不可用行为或适用日历版本。 |

农行[2026-02-02公告](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/t20260202_2550366.htm)正文L173–190说明2026-1规则自2月5日起生效，并列个人ABC(2023)7004-1、对公ABC(2023)7004-2附件。实际个人附件的[PDF](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/W020260202599393311510.pdf)正文第1页L1标号是ABC(2023)7004-1；工具metadata标题误列ABC(2022)，本包以正文为准。该公告不能证明没有后续修订。

个人协议第2页3.2.7（工具L77–79）对甲方客户设定未经银行书面授权的信息使用限制，列举的范围含交易报价和成交价。第1页L10–20定义双方、签署后业务语境，第5页8.1/8.2（L217–224）绑定新签约及已签约存量客户生效。这是明示客户合同限制，不能略写为单纯许可不明。现有证据没有本用户签约状态，也没有条款对 ChinaBond 匿名公开数据消费的适用链；本包不检查私人账户、不推断合同约束、不声称所有访问者均受同一条款约束。

同协议第3页4.1.4–4.1.6（L100–108）允许系统升级、报价错误、节假日及列明突发因素下调整开闭市和全部/部分暂停业务。这只补足银行可能暂停的情形，仍未定义 dbiw 的返回编码、缺侧、删行、旧值、恢复或日历，不闭合S05-R07C/R09。

公告页脚直达的农行[网站声明](https://www.abchina.com/cn/PublicPlate/documents/201512/t20151228_817036.htm)知识产权第1/2项规定复制和引用等条件，第5项允许附条件非商业浏览、下载，第6项保留第三方内容权利（工具L28–40、46–49）。网站访客声明、签约客户报价信息义务、ChinaBond公开转发是三个适用对象；网站非商业下载条款不自动覆盖周期采集、加工、长期留存或再分发。既有ChinaBond声明的非商业下载/第三方内容边界继续引用[原受审评估](SOURCE-admission-closure-20261013.md)及[UDR-005](../decisions/UDR-005-chinabond-bounded-use.md)，本轮未重新获取该声明，不把旧资料冒充当前复核。

最小适用性待决是：确认个人客户协议及第三方权利条件是否覆盖本项目拟议的匿名、有界、私有 ChinaBond 农行报价收集/使用，或取得覆盖该用途的来源授权。当前不能认定已证明覆盖全网的 explicit prohibition；也不能认定可忽略新明示限制。**本lane停止新增农行报价获取、加工和发布，保留纯静态审计**，待 exact scope 结论。若确认拟议用途落入禁止，按UDR-005和本轮指令停止affected用途，用户风险接受不能替代来源授权。此项为九项业务语义以外的来源准入限制，不改业务阻断计数，不阻塞通用transport和基金独立可执行工作。

本轮4次search/16查询；固定格式规范、接口键、日期、单侧、旧价等有限查询没有取得新增字段桥接合同。有限无结果不证明合同不存在。10个web工具事件完整返回字符串已保全，含6次open/10目标、1次find/3目标、1次click/2目标；内部wire/cache/retry/DNS/peer/TLS不可观察。新增条款依据是官方web工具文本，**不是官方HTTP原件hash**。可得个人PDF结果覆盖L0–231，尾页后续open超时；对公PDF只取得元数据及搜索首段，正文后续open超时，不据其声明同款限制。公告和网站声明正文已读。没有声称已取得完整个人/对公PDF原字节或作过PDF视觉验证。

为原件保全尝试4个确定官方静态URL，四次DNS预检查均得到非公网198.18.0.38并在socket前拒绝，实际HTTP请求 **0**，未代理、改DNS、弱化TLS或重试各URL；失败原始记录保留。本包随后不再尝试该本地路径。既有FAQ、结算规则文章及DOC三份公开静态原件在原存储外离线复核并复制到本包，hash一致，保留原捕获时间，不计新捕获/新发布周期。

外部目录：`D:/Asset Manage/stateless-source-evidence-20261015/source05/`。

| 证据 | SHA256 | hash对象 |
| --- | --- | --- |
| evidence-manifest.json | `19b12172a1eef1174d6118b9f02acd2f8bade91343982ab5051956030ba5ab84` | 作者清单字节 |
| source-locators.json | `3aa15ea3af9ca6159a8d0233f85e7090e439567e66681764e84a9953350a85d2` | 官方工具文本定位及逐段hash |
| web-tool-events-final.json | `a34a4f725d30e468861ecc1d252edc318b523fa65705a63a8c7d30ad4f7e7ff3` | 完整可得工具返回字符串，不是HTTP raw |
| static-terms-captures.json | `153e8a5f003a3dc4a87aa458afa7dc4d86f66065a6bbd3d208023d547b9aa64c` | 四URL DNS前拒绝原记录 |
| offline-verification.json | `8b644b118a34d3574be9cf694735278711338937992da13277cc8eef473aa47d` | 66正文逐blob及复用原件核验 |

验证采用 verification-before-completion 原则：66份冻结正文 manifest/HEAD/worktree blob 一致，mismatch=0，backend tree仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。只新增两份证据文档，不改runtime、frozen、status或旧STOP根。docs-only不跑无关full backend，不继承1946为本波新PASS。上述0次quote/detail POST、业务API、私有body读取、BodyStore/预算写、对外联络、scheduler启用是作者有记录的操作声明，不冒充独立完整absence审计。

curTimeStr仍TIME_ONLY_UNZONED，timezone UNKNOWN、lag NOT_EVALUATED，无FRESH声称。transport/adapter/BodyStore未由本包准入，SOURCE-05 NOT_PASS、WU-017未实施；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。
