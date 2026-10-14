# SOURCE-02 Wave8 精确补证候选

本轮 authoring base `663c5573d46590820a18e5e341cb747aef434af9`，分支 `source02-wave8-exact-20261014`；治理为 `MANUAL_GIT_GOVERNANCE`。Product/Frontend V3、Architecture V11、Plan V8 及 55 冻结正文保持。本包是证据作者候选，独立精确 SHA 审查待根代理安排；**SOURCE-02 仍 NOT_PASS，WU-014/016 未实施。**

本轮只关闭两个逐产品管理人字段，40 个既有明确名称主码的 manager mapping 从 **37/40 增至 39/40**；剩余 `159501`。13 条既有关系候选仍 **10 已证明 / 3 未决**，不是完整反向联接集合。82 份额分类保持：22 `OFFICIAL_CURRENT_POSITIVE`、0 `NO_CURRENT_RESTRICTION_PUBLISHED`、22 临时排除、18 不适格、20 未决；五个独立 missing vector 保持。完整目标基金数、完整所需份额数及两指数的完整池成员仍 UNKNOWN。

固定范围继续为中国证监会《公募基金产品索引（截至2026-06-30）》，原件 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。307 个发现候选及 40 个名称主码只用于发现/映射；不把它们当作已接受 target universe，不重开快照后的开放世界完整性。原 wave6/wave7 包、收据和 raw 保留；[新机器包](SOURCE02-wave8-exact-evidence-20261014.json)用固定 base 的 Git blob/SHA256 精确引用输入，逐项保留七前提及其原 locator。易方达四个相关份额的 `161130→159696` 关系继承 wave7 已闭合事实，未重新证明或重分类。

## 新闭合的管理人身份

| 主码 | 精确法律身份 / 管理人 | 新原件与证明范围 |
| --- | --- | --- |
| 513100 | 纳斯达克100交易型开放式指数证券投资基金 / 国泰基金管理有限公司 | [国泰官方公告](https://www.gtfund.com/contents/2013/12/20-837b15571b554173b442daee8baf6611.html)，原件 `bd25ce5a53b942d1e640fd4d2e480ebccfdbeb795ff1207d073e1b495ac741f5`，19,645 bytes，HTTP200，capture `2026-10-14T15:25:39.954281+00:00`；原始 HTML LF60–101 的同一公告表分别明列法定名、简称、513100、基金管理人名称。送出日 2013-12-20，仅用于身份绑定，不用其历史节假日暂停/恢复证明当前可申购。 |
| 159659 | 招商纳斯达克100交易型开放式指数证券投资基金（QDII） / 招商基金管理有限公司 | [招商官方公告](https://www.cmfchina.com/web/fundnoticedetail/226132/index.html)，原件 `365c421e6069770bdcde31d5b176f2fc5bbf1b1f7541877b9f74d7870f1a62d7`，173,455 bytes，HTTP200，capture `2026-10-14T15:25:40.526839+00:00`；LF414 第一段明确“本基金管理人”法人、旗下精确法定产品及159659，LF420–424署名/日期为2026-09-17。仅绑定身份，不从场内停复牌公告推出场外个人自身直销资格。 |

同一原件的 byte offset、length、fragment SHA256、解码方式及完整提取文本记录在机器包。两项均使用产品正文的明确关系，不使用 CSRC 简称前缀、公司介绍、SEO 或 footer。[40 主码新投影](SOURCE02-wave8-exact-managers-20261014.csv)保留原身份来源与未知项，只有两个 `new_manager_fact=true`。

`159501` 新保全[嘉实官方多产品更名文章](https://www.jsfund.cn/main/a/20260126/484070.shtml)，原件 `6ce91a4acbf39c076bc43b171d16254799c5fdc372ba5b63b045c5a0085d42df`，44,598 bytes，HTTP200，capture `2026-10-14T15:25:40.881174+00:00`，LF488 明列“纳指ETF嘉实（159501）”。文章缺完整法定名/逐产品管理人字段，末段泛指“本产品”发行与管理也不能替代本产品法律绑定，所以只留 lead，manager 不升级。已发现交易所精确公告，但新 SZSE 静态主机正常 DNS guard 返回非公网地址，在 HTTP 前阻断。

## 关系与份额的实际剩余

| 范围 | 本轮有限结果及剩余 |
| --- | --- |
| 016532→候选159501 | 嘉实官方2024中期报告检索线索明确目标基金名称与159501，但实际链接含百分号，不由本轮解码/改写绕过既有 SourceSpec；未取得可准入完整 raw 的 feeder 定义。159501 列表/更名文章不能替代该关系。 |
| 017028→候选159612 | 国泰官方2025中期报告线索明确目标159612；原始管理人文件链接含百分号，未请求。已受审 parent159612 与 benchmark/ETF_FEEDER 事实继承，但 feeder 的合格目标定义与个人自身直销前提仍未闭合。 |
| 019524→候选513110 | 未取得新可准入管理人法律目标定义或精确所需份额向量；保留既有快照身份及管理人事实，不从名称或同集团身份推断关系。 |
| 南方016452/016453/021000 | 历史大陆个人自身直销已成立，本轮没有重证。官网检索仍列2026-07-08金额限制公告；实际打开的 legacy 产品页是空动态公告/产品模板，status 页面未取得有效内容。旧 literal 不重取。因此当前充分限制检查仍未完成，不能用 absence rule。 |
| 嘉实016532/016533/016534/016535/021838 | 继承 wave6 精确全面暂停及2026-02-03起始日；先缺 legal target 和精确个人自身直销底层资格。不重取暂停表，也不凭暂停单独升级临时排除。 |
| 易方达八个未决份额 | 原身份/class/currency 和已闭合161130目标关系保留；新官方公开直销超市 lead显示2023旧日期，当前不能成立。新vip主机正常DNS guard阻断；旧API、百分号literal及代销迁移不复用为自身直销证明。 |
| 国泰160213/017028 | 160213原历史个人认购事实保留，但当前类别/完整向量连续性与充分current检查仍缺；e.gtfund.com正面限额为检索线索，旧关闭host不重试。017028直销限额法律线索仍未取得合格raw。 |
| 摩根017642/019175 | 017642美钞开通历史与当前CASH渠道表问题保持；019175检索仍同时显示USD发行币种、首次1CNY及追加1USD，冲突未解决。未借CNY/SPOT或相邻class资格。 |
| 007721/018043/513110/019524/019736 | 五missing均保留。天弘未取得新法律向量；宝盈同一C类概要线索不证明A类，旧TLS边界不重试；HTPB/SSE旧DNS边界不重试。513110若为场内ETF，不强行构造场外自身直销份额，也不虚造A/C/USD siblings。 |

上表中的 web 内容均为 discovery lead，不充当已保全官方 response 或新资格事实；搜索未命中不证明产品不存在/无限制。机器包给25个代码保留精确原 gap，所有 `absence_rule_used=false`。本轮成功 HTTP 原件只闭合两个管理人字段，不能声称已完成25个代码的当前全量刷新。

## 访问、验证和边界

外部包：`D:/Asset Manage/continuation-evidence/source02-wave8-exact-20261014/`。9 个 guarded literal 候选：6 次正常 DNS、3 次HTTP200、3 次DNS guard失败、3 个既有 literal/closed-host跳过；3 份唯一新 raw 合计237,698 bytes。DNS失败发生于 `disc.static.szse.cn`、`static.cmfchina.com`、`vip.efunds.com.cn`，均未HTTP且不重试。另有12次官方域限定web工具调用，43条query、1个open、1个click；内部HTTP数量不可观察，与guarded请求分开报告。

原 `PublicHTTP`/`SourceSpec` 不改：max_attempts1、TLS验证、全公网DNS、匿名空cookie、无ambient proxy/auth、拒绝redirect、2MiB、一般host≥5秒/摩根≥30秒；无网络设置调整、登录、交易或绕过百分号目标规则。来源使用条款与recurring-use仍独立 `NOT_ADMITTED_NOT_IMPLEMENTED`，没有取得来源明示许可，也没有在本轮无相关新证据时宣称条款闭合。

提交前作者自检收据保存于外部包的 `author-verification.json`，核验新 raw/fragment、继承 raw/输入blob、55 frozen、20+5代码集合、39/40 manager及10/13关系计数，检查Git范围与`git diff --check`。这只证明本候选证据记录的作者自检，不是独立review或SOURCE PASS。只新增本轮MD/JSON/CSV；冻结正文、旧证据、源码/运行树、归档`.gpt-codex`及accepted manifest/history不改。Docs-only未跑full backend；1946 PASS仍属用户给定的既有运行树结果，本轮不重新宣称fresh回归。ordinary commit后等待fresh exact-SHA独立审查，不push、不merge。Scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。
