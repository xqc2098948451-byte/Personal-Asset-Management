# SOURCE-01 — 晚间真实 NAV 业务日期推进

Date: `2026-10-13`（Asia/Shanghai）。本批用户 Phase 8；只使用已识别的六基金官方目标，没有寻找替代净值网站。状态 `REAL_NEW_BUSINESS_DATES_OBSERVED / SOURCE-01 NOT_VALIDATED`，已接受业务 NAV observations 仍 `0`。

2026-10-13 22:54（本地）对既有五个精确目标各一次匿名 GET：南方历史净值 XLS、两只易方达当前官方页、富国当前页、摩根两份额共用的原官方 week XML。上次比较点是同日 18:16 左右。原 `PublicHTTP`/registry 未修改，公网 DNS、默认 TLS、literal target、无 Cookie/auth/redirect、MIME/8 MiB 上限仍有效，无 retry 或后续新请求。transport observer 保留真实 status，五次均观测 `200`。

## 日期、值与周期

| 精确份额 | 上次 NAV 日期 / 单位净值 | 本次 NAV 日期 / 单位净值 | 本次累计净值 | 单位/语义证据与余项 |
| --- | --- | --- | --- | --- |
| 016452 南方纳指 A | 2026-10-09 / 2.3765 | 2026-10-12 / 2.3598 | 2.3598 | XLS 表头“份额净值(元)”/“份额累计净值(元)”；XLS 无独立代码单元，代码仍由精确官方 target 绑定，完整版本/许可/日历未准入 |
| 000307 易方达黄金联接 A | 2026-10-12 / 2.9585 | 2026-10-13 / 2.9621 | 2.9621 | 官网独立单位/累计 NAV 元标签，日期面板与首行历史表一致 |
| 020602 易方达红利低波联接 A | 2026-10-12 / 1.1110 | 2026-10-13 / 1.1054 | 1.2044 | 同上，不把累计净值当单位净值 |
| 021707 富国红利低波联接 A | 2026-10-12 / 1.0798 | 2026-10-13 / 1.0751 | 1.1038 | 官网 dated unit NAV 面板与同日表格一致；当前单位/完整法律版本准入仍 partial |
| 019172 摩根纳指人民币 A | 2026-10-09 / 1.8179 | 2026-10-12 / 1.8053 | 1.8053 | XML FundCode/FundDate/NetValue/TotalNetValue 精确绑定；XML unit/currency 与现行渠道/法律文件的完整绑定仍缺 |
| 017641 摩根标普人民币 A | 2026-10-09 / 1.7251 | 2026-10-12 / 1.7237 | 1.7237 | 同上 |

这是六基金各自一个**新增、不同业务日的披露观察**（五个网络响应，其中一个覆盖两基金），不把旧历史行/同窗重复 GET 计作新周期。不是六个相互独立的每日运行周期。先前所有重复旧值记录保留；本次 source business date 的真实推进有前后原件支持。来源实际首次发布时间和精确 publication lag 仍 UNKNOWN；仅知道本次抓取时已经可见，不把 fetched_at 写成发布时间。

## 原件、校验与 cadence evidence

本地原件目录 `D:/Asset Manage/continuation-evidence/source01-evening-batch-20261013/`；`requests.json` SHA-256 `c593ae544ed73e71c7f991175405a273a0cacb42b643f462d4487b11c2c268e4`，`comparison.json` SHA-256 `1a52aa4fbeac2192f971dfc445a1c078e57d4379190144c03c7e4743cbfe12c6`。记录逐 target、UTC fetched_at、真实 observed status、原/新 response hash、规范化 code/date/unit-NAV/cumulative-NAV 的 business-fields hash、changed=true、field locator 与 source NOT_VALIDATED。South 原始日期字符串为 `YYYYMMDD`，表中仅作 ISO 展示，原字面值保留。

离线 analyzer 核对五个新 body hash 和五个旧 body hash，South BIFF8 表头/单表/日期唯一性（只读 hash-verified xlrd wheel，不改项目依赖）、两只易方达面板与表格、富国面板与表格、摩根两代码行，以及各日期单调推进和 NAV 正值。离线辅助脚本第一次把易方达表格的涨跌幅列误当累计 NAV 位置，断言拒绝写输出；经原件定位到第4列后修正，最终完整分析 exit 0。未改原件或执行表格公式。

必须保留一个操作限制：本次 helper 为每个 target 创建独立 `PublicHTTP`，两只易方达同 host 请求未共享预算，间隔不足声明的5秒。该阶段已封闭，未重复请求；append-only `operational-annotation.json` 记录实际间隔、helper/request hash与未来共享host预算要求。不能将本次操作描述为 source rate-budget/stability PASS。TLS/SSRF/日期和值的原件证据不因此改写。

这些是手工评估的 cadence 原始样本，没有 production `scheduled_at`，也没有足够正常运行样本作频率优化。UDR-006 生产 schedule 仍 DISABLED；不以本次新 NAV 日期替代SOURCE-01现行完整法律版本、source-use证据、日历/正常披露周期/休市、current channel及跨周期稳定性要求。42/6/32/4 历史字段验收矩阵未回写，不新增业务 observation/source registry/pin/holding。
