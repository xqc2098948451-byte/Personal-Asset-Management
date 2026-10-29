## 2026-10-29 Architecture V26 最新有效市场代候选 — 未发布

[ACR-025](changes/ACR-025-latest-market-staged-trial.md)落实[UDR-012](../decisions/UDR-012-personal-backup-latest-market-data.md)/[UDR-013](../decisions/UDR-013-wu042-staged-trial-admission.md)，配套ProductV12/BCR012、PlanV23/IPCR022，FrontendV4及79需求/44WU/100边不变。须精确独审、普通集成及manifest发布后生效；下方正文保留原字节/时点，冲突部分仅此前瞻覆盖。

普通公开输入不再按积累完整旧行情/历史窗口为默认目标；每精确source/type/instrument/share/currency/unit/quote-side/basis、FX/reference或index/constraint语义key，只保留/备份最新有效业务日完整accepted代。新代完整取得、身份/日期/内容/coverage校验、原子发布且新市场包可验证后，旧代在计算/read/backup与有效依赖排空后进入有界替代清理。partial/conflict/失败/旧日期重复不构成替代；休市/QDII滞后保留last-good原日期，不按fetched_at/24小时TTL清空。低频身份/合同/conventions/日历/来源版本保留到兼容替代接受，不套一天期限。准入来源/schema/真实日期证明及访问上限不改，未admitted作业仍关闭。

个人事实/策略版本/风险与历史原件/报告/更正链/必要审计保持；保存冻结输出、日期/来源/单位/版本及紧凑hash证明，逐项安全释放已结束的旧普通输入强引用。确实缺少旧输入的精确重算和趋势窗口返回RECOMPUTE_UNAVAILABLE/NOT_EVALUATED，不回写旧报告、不造行情、不假绿；此项覆盖旧MD-06/07对普通采集输入要求保留全部历史窗口的冲突部分。既有不可变source-validation/失败验收证据独立保留，保护有精确owner/scope/释放条件，不能普遍pin全部旧普通行情或转存目录冒称清理完成。

GC仅走受审retention服务；事务重查key/代、generations、有效保护与FK，有界prune intent及恢复，协调共享body/PRUNING；未知引用、活跃lease或未解决冲突保留并报告。合法PRUNED与PRESENT/required意外缺失严格区分。不直接SQL删除、不关闭FK、不改个人历史或覆运行库。分拆包/组合与缺市场降级恢复合同见ACR-025，避免全库个人备份继续保存全部普通旧行情。

NON_PRODUCTION_STAGED_TRIAL_V2最低准入后可开始月观察，WU042仍待完成、40/44；真实G3六代码两个推进披露日期周期和完整G4/G6/G7仍须月内关闭/独审/集成才41/44。仅复用未变子系统实际G1/G2及显式兼容证据；不重跑已完成全套，新差异定向/安全/恢复/集成验证，不称新RC完整重测。到期停业务/报告/暂停及正式Gate5/8/9边界不变。

---

# 公开市场数据架构

V19 storage candidate：[ACR-018](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)，`CANDIDATE / NOT PUBLISHED`，只前瞻修正 WU012 storage lifecycle；Product V7 / Frontend V4 / ACR017 业务 provenance 继承。当前 transport 基础 ADMITTED（production 为 registered-profile infrastructure V1），BodyStore NOT_ADMITTED、SOURCE05 NOT_PASS；以下旧 transport/phase 状态保留历史，不覆盖当前 DEVELOPMENT_STATUS。本波无 runtime/source 请求/调度/清理/发布。

V18 candidate authority：[ACR-017](changes/ACR-017-source05-normalized-quote-semantics.md) / BCR-007 / IPCR-014；CANDIDATE / NOT PUBLISHED。仅MD-05/MD-10相关SOURCE-05语义精确覆盖旧phase；其它source与安全、terms、预算、retention、STOP合同不变。

V17 direct-sales evidence candidate：[ACR-016](changes/ACR-016-source02-owner-default-direct-sales.md) / ProductV6 / PlanV14，仅BCR005精确21code的DIRECT_SALES_ELIGIBILITY允许Owner default，policy OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19，当前official negative > positive > default；Owner provenance无official声明/URL。八组632格强制official，690EID+21Owner=711业务格，58direct EID保留，29/48/2/0不变。EID主源/manager非生产、安全/NAV/其他WU不变；fresh source closure PASS后本轮继续WU014候选后STOP，不016/020/activation/push/merge。新合同须三类fresh review及publication，当前NOT PUBLISHED；下述旧phase全EID/STOP仅原时点，按本记录精确覆盖。

V16 SOURCE02 source-role candidate：[ACR-015](changes/ACR-015-source02-eid-unified-formal-source.md) / ProductV5 / PlanV13：PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID，MANAGER_PRODUCTION_DEPENDENCY=NO。EID 中管理人依法披露且 exact scope/字段语义/时点可验证的文件、公告、状态/限制可作正式源；只替代旧 SOURCE02 的 manager 网站强制生产路径，旧change records保留。方向不代表 EID 字段已覆盖/已准入；manager历史不填EID-only覆盖。Linux运输/安全/HTTP production授权边界不改，现有WU013 dated NAV合同独立。本轮无runtime；新合同须三类fresh独立review全PASS及metadata-only publication，当前NOT PUBLISHED。

V15 governing candidate: [ACR-014](changes/ACR-014-linux-unified-source-infrastructure.md) fixes Linux production, Windows development-only, a shared GenericOfficialSourceTransport and equal-default/independent FundRefreshPolicy/BondRefreshPolicy. It prospectively supersedes Windows-only production mechanisms in ACR-011/012; platform-neutral network/time/persistence/schema safeguards continue under the exact replacement contract. Historical phase notes below retain their original time/scope. Only exact review + manifest publication + ordinary integration makes V15 effective. ProductV4/FrontendV3 remain unchanged; four old STOP roots remain immutable. New implementation is authorized only after that governance gate, with scheduler/cleanup disabled and deployment/Gates unclaimed.

ACR-012 / V13最小覆盖：预算与时间授权以[ACR012](changes/ACR-012-source05-option-a-reservation-ledger.md)为准。固定 Windows Known Folder operational SQLite 与 operator DB、worktree、证据/BodyStore路径无关；所有同host生产GET/POST共享host pending、5秒及Retry-After，quote另共享固定profile的3600秒、slot/day上限。事务先commit SPENT_PENDING；持久化后fresh时间校验，DNS/socket/TLS后final authorization直接进入唯一应用请求write；completion时间下界不早于实际wire，以同一事务保留spent历史并提交完整退避和READY，异常后只接受旧pending或完整新READY/否则拒绝。普通并发/重启/crash/损坏/clock/持久化仍受保护；只排除故意当前用户重置本地预算，其他安全不免除。missing/corrupt不自动建空账本，未知pending不自动恢复。严格网络、pure validator、独立NOT_ADMITTED BodyStore、quarantine与10业务阻断继承不变；本段不发布治理或启用source I/O/scheduler。

ACR-011 / V12新运输合同：[ACR011](changes/ACR-011-source05-layered-transport-source-budget.md)取代旧Wave8停止候选的运输预算设计，绝不修补/集成该分支。固定source profile/host/role，TokenUser SID固定HKU64账本，caller DB/evidence/worktree/CWD及路径拼写不参与budget identity；host GET/POST共享interval/Retry-After。FixedSourceProfile→SourceBudget→SafeHTTPTransport→独立strict-v1 ResponseValidator→AcceptedResponse→独立BodyStore。运输只网络/有界内存，不写DB/BodyStore/quarantine；无完整pre-write合同不得写BodyStore。全部业务10required、TIME_ONLY_UNZONED、SOURCE02/DAG及旧issuerAcct精确例外继承；准入和发布条件见ACR011。

ACR-010 / V11精确覆盖：UDR009批准issuerAcct的USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK，正式编码/账户/auth仍UNKNOWN。只在固定quoteURL、POST、0002、ACR007七请求字段、同一受审v1结构/已接受schema版本及$.cashBondList[].issuerAcct non-null STRING全串ASCII letter+10digits成立时允许specific K02角色例外；所有其他K02/敏感值/unknown field/type/null/nesting仍拒绝。不输出该值或用于任何业务/身份/joins/provenance。schema与BodyStore/transport/SOURCE均另审，无raw搬移；TIME_ONLY_UNZONED及业务required保持。生效与实施前置详见[ACR010](changes/ACR-010-source05-exact-issueracct-role-risk.md)，旧ACR009仅一次capture原scope保留。

ACR-009 / V10 一次隔离例外：按UDR-008允许固定农行0002/既有七字段/一个quotationDate的一次机会，将完整≤2MiB严格JSON-MIME原字节保存于仓库外当前用户私有本地quarantine，尚未闭合schema/K02检查不作为该隔离capture的拒绝理由；运输安全及JSON完整性仍必须满足。禁止正常BodyStore/DB/Git/logs/fixtures/cloud/backup/telemetry/chat。仅离线结构/完整敏感分析与独立review后才提出严格生产schema及精确K02解释，不能自动复制入BodyStore；actual prohibited secrets停并按ACR-009销毁。其他ACR-007生产准入条件不变。

ACR-008 / V9 当前合同：[BCR-002](../changes/BCR-002-official-snapshot-availability-evidence.md) 覆盖旧 ACR-005 的开放世界/仅当前正面规则。逐份额 eligibility 与 evidence_basis 分开，CURRENTLY_AVAILABLE 支持 OFFICIAL_CURRENT_POSITIVE / NO_CURRENT_RESTRICTION_PUBLISHED；后一类必须证明精确身份/class/currency/标的、此前大陆个人管理人自身直销，成功完成当前官方网站/法律公告有界检查且无后来限制/冲突。记录最后正面证据日、检查截止、来源列表、explicit-current-positive/absence-rule-used；访问失败或证据缺失不能据缺负面推可购。TEMPORARY_CURRENT_EXCLUSION / INELIGIBLE / UNRESOLVED 分开。固定 snapshot/source/version/publication/cutoff/discovery，快照内全部目标/份额向量解决；recurring-use/terms 单独准入，不伪称明示许可。

Published baseline before ACR-002: `ARCHITECTURE_BASELINE_V2`（原 manifest / Git 引用保留）

Baseline: `ARCHITECTURE_BASELINE_V3`

Status: `FIXED WORK CANDIDATE / PENDING EXACT-SHA INDEPENDENT REVIEW AND PUBLICATION`

本V3候选只纳入 [ACR-002](changes/ACR-002-chinabond-assessment-post.md) 的assessment-only POST例外；[ACR-001](changes/ACR-001-market-data-rolling-retention.md) 和其余语义不变。原阶段记录属于历史，当前实现/授权状态见DEVELOPMENT_STATUS；本次仅docs-only合同，不批准生产adapter、来源替换或部署。

Authority: `PRODUCT_BASELINE_V2` / `FRONTEND_BASELINE_V2`，产品发布 commit `0194b36d91b24b0e70b9e1a3d9638b469b930df4`。

<a id="md-01"></a>
## MD-01 分级、来源证据与边界

Requirement IDs: OPS-001、OPS-002、SYS-007、EQ-003、EQ-004、GOLD-004、BOND-003。

Tier 1 为账户估值/关键风险/冻结核心展示必需的可靠数据；Tier 2 为可选增强；Tier 3 为 v1 不做的困难、低可靠/低价值数据。Tier 是业务重要性，不代表适配器已通过稳定性验证。本轮只验证官网/文档来源存在，未写或运行 collector，所有数据类别的运行验证状态均为 NOT_VALIDATED。

优先选择管理人/托管人/监管披露、发行人和农行自身公开数据。证监会说明披露渠道包括基金管理人、托管人与电子披露网站；这是候选来源的依据，不是公开批量 API/自动采集许可保证。[证监会信息披露规则](https://www.csrc.gov.cn/csrc/c106256/c1653985/content.shtml)、[基金电子披露网站说明](https://www.csrc.gov.cn/csrc/c101877/c1029541/1029541/files/%E9%99%84%E4%BB%B6%EF%BC%9A%E3%80%8A%E5%85%B3%E4%BA%8E%E5%AE%9E%E6%96%BD%E3%80%88%E5%85%AC%E5%BC%80%E5%8B%9F%E9%9B%86%E8%AF%81%E5%88%B8%E6%8A%95%E8%B5%84%E5%9F%BA%E9%87%91%E4%BF%A1%E6%81%AF%E6%8A%AB%E9%9C%B2%E7%AE%A1%E7%90%86%E5%8A%9E%E6%B3%95%E3%80%89%E6%9C%89%E5%85%B3%E9%97%AE%E9%A2%98%E7%9A%84%E8%A7%84%E5%AE%9A%E3%80%8B.pdf)。

只允许匿名公开信息，不接入账户、金融登录、OTP、金融 Cookie/Token；拒绝绕过 CAPTCHA、反爬、认证或使用私有 App 接口。网站公开可见不等于可批量采集；未来逐源检查条款、许可、限速、数据日期与访问稳定性，记录来源审批结果。无付费数据源依赖；若关键数据最终只能付费获取，须单独用户决策，不能默认订购。

<a id="md-02"></a>
## MD-02 数据类别设计矩阵

Requirement IDs: EQ-003、EQ-004、EQ-009、GOLD-004、BOND-003、BOND-005、OPS-004、OPS-006。

表中“保留前次”只保留明确日期的 stale 数据，不生成新的 observation/as_of_date。交易日与披露时刻来自对应 source/instrument calendar，不按 HTTP 抓取日期判最新。

| 类别 / Tier | Preferred source | Fallback source | Update cadence / freshness | Failure behavior | Legal / stability consideration |
| --- | --- | --- | --- | --- | --- |
| mainland fund unit NAV / T1 | 实际基金管理人官网、对应份额官方净值披露 | 托管人或 CSRC 同份额/同 NAV date 披露；无可靠替代则保留前次 | 披露后日更，失败有界重试；股票约3有效交易日可配置 | STALE/MISSING，无法可靠估值时 NOT_EVALUATED | 逐管理人适配，HTML/API格式、份额/币种核对，不能用累计净值代单位净值 |
| QDII NAV / T1 | 管理人 QDII 官方净值与公告 | 托管人/监管同日期披露 | 按本基金正常 NAV 披露周期、境内/境外休市及披露滞后；不机械要求今天 | 保留 nav_date，区分正常滞后与超期；不推算未公布 NAV | 各基金周期分别配置/验证，不承诺共同 T+n；公告与净值版本关联 |
| FX reference / conditional T1 | 实际非CNY持仓需要时，CFETS/中国货币网官方人民币汇率中间价 | 人民银行同口径公开披露；无可靠替代则保留前次 | 银行间交易日披露后，valuation使用不晚于NAV/估值日期的rate并保留日期向量/单位 | 无rate/报价单位不明使相关合计NOT_EVALUATED；不默认为1 | [官方中间价说明](https://www.chinamoney.com.cn/chinese/bkccpr/)仅支持参考方向，批量访问/条款仍待验证；不代表可成交换汇价 |
| fund metadata + manager direct-sales OTC universe / T1 | CSRC 产品目录固定 scope/discovery；CSRC EID 中管理人依法披露的 exact-share 法律文件/公告/状态/限制，在字段语义、时点、exact scope 可验证时作为正式源，PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID；仅直销资格按BCR005精确21code允许标明的Owner default，其余八组强制official | 不要求 manager website 生产 fallback 或每管理人 adapter；manager 历史仅 historical/corroboration/manual reference，不补 EID-only 缺格；缺证 coverage MISSING | 每日增量、每周全面比对、重大公告触发；metadata/直销状态独立阈值 | 保留旧版本和不完整原因；局部列表或第三方代销不能标直销池完整 | S&P/Nasdaq 两池须逐份额证明官方直销当前可申购，名称相似不能替代法律文件，限额仍可申购不排除 |
| S&P 500 index reference / T2 | [S&P DJI 官方指数页](https://www.spglobal.com/spdji/en/indices/equity/sp-500/)的可使用公开收盘参考 | 有合法许可且标明原指数/日期的其他公开官方披露；否则不展示 | 美股收盘后日更、美国交易日/时间区判断 | 省略增强参考或 STALE，不用 ETF/基金 NAV 冒充指数 | 价格/总回报 index variant 和许可需核查；官网可见不证明历史数据重分发权限 |
| Nasdaq 100 index reference / T2 | [Nasdaq NDX 官方页](https://indexes.nasdaq.com/Index/Overview/NDX) | 同标的、合法使用的公开官方参考；否则不展示 | 收盘后日更，正常披露时差，阈值可配置 | 同上；不能把 Nasdaq Composite 当 NDX | 保存 index identifier/return type/currency，许可/限速验证 |
| China low-vol dividend relevant reference / T1 NAV、T2 benchmark | 仅当前投资基金管理人 NAV；该基金招募说明书明确的真实 benchmark 发布机构 | 官方托管/监管同基金 NAV；benchmark 无可靠源则不展示 | NAV 日更、约3有效交易日；benchmark 按其披露周期 | 不扫描全市场，不推定所有低波红利跟踪同一指数 | 用户具体基金代码尚未提供，实施时逐只登记来源和确切 benchmark |
| current gold fund NAV / T1 | 仅当前黄金基金管理人官方 NAV | 托管人/CSRC同份额披露 | NAV日更、约3有效交易日可配置 | STALE/MISSING，不用金价直接代替基金 NAV | 黄金参考价为 T2；仅持有基金，不建立黄金全市场池 |
| ABC Bond Market Treasure quotes / T1 | [ChinaBond 专业市场公开报价](https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/)为农业银行公开双边报价的优先候选；经 SOURCE-05 独立准入后才可成为生产主源 | [农行公开债券入口](https://ewealth.abchina.com/Bond/)及已审核自身匿名渠道在安全可访问时作 fallback/cross-check；无已准入新值时仅保留同语义的 accepted 旧值 | 低频采集的初始观察配置见 UDR-006；业务 freshness 仍按已验证农行交易日/源时间、约2交易日可配置 | 单侧不互补；源身份/单位/时间不明不发布可靠新报价；失败保留原 source/date/status；冲突保存双方 | ACR-006 只改变来源角色；ChinaBond provider 不等于农行官网。UDR-005 是有界用户风险接受，明确许可证据仍未解决。机构、侧向、全价、分母/面值单位、币种、业务日期时间、跨正常周期与休市均须独立验证；禁止安全弱化/账户登录 |
| bond basic information / T1 | 发行人官方发行/付息公告、财政部/地方财政、三家政策性银行；农行官方资料辅助 | 合法公开的登记托管机构（中债登等）同券合同信息 | 初始登记+每周变化检查，付息/条款修订校验；静态合同不按报价日阈值判过期 | 缺失现金流/日计数/付息惯例时相应指标NOT_EVALUATED，不虚构惯例 | 公告 PDF 可作为公开市场证据解析，区别于禁止的账户 PDF 导入；不未经许可调用付费估值数据 |

Tier 3：全市场中国低波红利池、全市场黄金池、逐笔行情/盘口、登录后金融账户数据、受限付费数据、低稳定性的复杂增强指标。市场中位 YTM 的同类可比样本是 YTM MARKET_MEDIAN 的必要输入，属于 T1 条件依赖；参考收益率曲线仅在可合法稳定取得时用作 T2，不能当成农行自身报价。无法取得中位样本时，该模式不可评估，不自动切到 FIXED_RANGE 或 DISABLED。

基金元数据目录不是仅按名称匹配的列表：S&P/Nasdaq pool 必须覆盖中国大陆个人可通过管理人官方直销当前申购的场外精确份额（含符合条件联接份额），对 benchmark、币种、份额、管理人直销渠道和当前申购状态逐项证据化并去重。管理人自行运营且明确标识直销的网页、移动应用或其他电子系统可计入；银行、券商、第三方平台、跳转代销不能计入；仅历史可购而未满足 BCR-002 当前检查全部前提不能计入。限额但仍可新增申购不排除；完全暂停新增申购暂时排除并保留状态证据。完整性以评估截止时最新适用官方已发布快照/权威集合为范围；该集合内隐名联接与精确份额仍须解决，以后官方新增基金/份额/更名/联接变化追加新 manifest revision，不保留开放世界无未来新增的阻断义务。任一完整性验证失败保持 coverage 未通过，真实数据 Gate 不得 PASS；不得缩成只持仓或局部列表。

<a id="md-03"></a>
## MD-03 数据处理与质量协议

Requirement IDs: OPS-001、OPS-002、RISK-001、RISK-003、BOND-006。

流程：approved source registry → 小量请求 → 原始响应 hash/evidence → schema/日期/单位/范围验证 → typed observation staging → 冲突检查 → 原子发布 source/universe manifest → 数据状态/风险重评。

HTTPX同步客户端采用匿名公开 GET，auth为空、禁用金融Cookie/Token持久化，连接/读取超时、重试上限、指数退避/jitter、429 Retry-After、每 host rate budget，禁用无界重试。initial cadence 是可调运维选项，不是写死策略。

既有手工隔离assessment例外为 [ACR-002](changes/ACR-002-chinabond-assessment-post.md)：两个固定ChinaBond端点的匿名read-query POST，仅限手工隔离assessment、固定日期/农行0002及六券schema、8请求预算/一次尝试/有界限速及2 MiB响应，既有DNS/SSRF/TLS/无Cookie/无redirect边界不变。不提供generic POST，不注册业务source，不改变MD-02 ABC source角色或MD-05真实source验证要求；source替换仍须独立ACR。

这两个POST的隔离assessment响应证据适用 [ACR-003](changes/ACR-003-chinabond-assessment-safe-projection.md)：默认且本阶段始终只留完整响应hash（截断仅前缀hash）和闭合类型的六券只读字段投影，不落盘原始body或任意响应文本。此assessment例外不改变其他来源及生产原始证据合同。

[ACR-004](changes/ACR-004-chinabond-corrected-selector-time.md)仅将该评估的旧代码 `2604106` 纠正为 `2604103`，并为既有 `curTimeStr` 增加闭合格式的安全投影；不从请求日期或本机时间补造来源时区/报价时间。

[ACR-006](changes/ACR-006-chinabond-abc-source-role.md)生效后仅使 MD-02 的 ChinaBond 主候选/ABC fallback 角色成立。现有 POST 仍是 ACR-002/003/004 的手工隔离 assessment-only 合同；不得转成生产 POST 或定时任务。未来 production transport/retained-evidence 合同须单独精确审查并在需改变冻结边界时走最小 ACR，不以 source-role 决定替代。ChinaBond 报价和 SOURCE-06 合同事实分开，字段 provenance 始终保留 provider、quote institution、exact target、field locator、semantic/unit、source date/time 的验证状态、fetched_at/hash/parser/revision；不把 provider 的汇总收益率冒称为农行提供的官方 YTM。

新增有条件生产例外仅依 [ACR-007](changes/ACR-007-source05-minimum-production-transport.md)和UDR-007：固定 `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`、七字段JSON、`traderCode="0002"`和一个严格日期；调用者不可控制target/headers/机构/extra keys/日期区间。保持公网DNS/SSRF、默认TLS、无redirect/auth/金融Cookie/Token/持久cookies/ambient proxy、既有PublicHTTP timeout、2MiB、host最小5秒、一次机会一次尝试。DNS预检不冒称实际socket绑定，连接公网与DNS变化边界须精确实现review；未通过不准入。六券仅验证，通用代码路径不做永久白名单，未知类别/同券证据不足安全缺失；detail POST/其他机构/whole market/history不批准。

完整响应须严格JSON MIME、精确闭合schema/字段/type、显式无敏感字段验证及独立review后才可保全原字节到WU-012 private BodyStore；具体response schema当前未准入。未知字段/结构/error schema或敏感内容fail closed，不存body/accepted quote或任意日志文本。截断只称prefix hash，projection/脱敏/重序列化不是raw；准入后原件和metadata仍受既有retention/pins保护。该有条件边界发布不批准SOURCE-05或WU-017实现，不启用scheduler/cleanup；原手工例外不被重释。

观测唯一键含 instrument/source/as_of/payload hash；源对同日期更正以 revision 追加。同日期冲突不“最后抓到覆盖所有”，保存双方证据并标 CONFLICT，经过定义好的官方 source priority / correction lineage 才消解。fallback 必须同 instrument/share class/currency/date/quote side，不一致则不拼接出虚假全套数据。

原始证据分 immutable 来源/完整性 metadata 与内容寻址大响应 body，过滤响应 secrets/cookies；限制 MIME/大小、无执行、source allowlist，不接受浏览器任意 URL。相同内容可共享 body，不合并不同 source/date/semantic 事实。body availability 明确 PRESENT/PRUNING/PRUNED，剪除后保留所需 metadata/hash，不假装 body 可用。market importer 不具有更新 Holding/CashPosition 或删除 accepted observation/evidence 的权限；GC 只通过 retention service。

<a id="md-04"></a>
## MD-04 Freshness 与失败语义

Requirement IDs: OPS-004、OPS-005、OPS-006、RISK-001、RISK-002、RISK-003。

有效数据状态规则：无有效记录=MISSING；未解决来源/单位/归属矛盾=CONFLICT；有效记录超配置阈值=STALE；有效且在正常披露窗口=FRESH。多项汇总保留 counts/reasons，显示优先 CONFLICT > MISSING > STALE > FRESH（只用于 Data Status，不是投资风险严重度）。

新鲜度采用业务 as_of_date 与具体 calendar/disclosure window；股票/黄金约3有效交易日、农行约2交易日、人工持仓/现金约40天按策略配置。QDII 考虑正常披露周期，不硬编码固定滞后。calendar 数据本身需要来源/版本；无法判断交易日时不能宣称 FRESH。

Job failure 保留已接受观测与原日期，更新 JobRun/collector health；last_attempt 与 last_success 分离。HTTP 200/重抓到旧 NAV 只说明访问成功，不能刷新 last_success_data_date。STALE 不自动提高投资风险；如果数据仍可靠可显示有日期的估算，否则 dependent calculations NOT_EVALUATED。

<a id="md-05"></a>
## MD-05 未来真实数据验证准入

Requirement IDs: EQ-003、BOND-003、OPS-002、OPS-DEPLOY-001。

后续 REAL_PUBLIC_DATA_COLLECTION_VALIDATION_PASS 至少验证每个 T1 实际 source/份额/日期/单位，包含多个正常披露周期、周末/休市/QDII滞后、农行两侧及11字段、两个官方直销当前可申购份额池的完整性、source conflict 和断网。fixtures 通过不代表 live source PASS；记录原始证据、解析版本、人工与官网核对结果、访问条款检查。

当前未执行上述验证。已知 source integration risk：农行匿名报价完整性、官方直销份额池当前性与完整性、指数使用许可，以及具体用户基金来源/披露周期。它们阻止未来相关验收/部署，不是本架构遗漏需求，也不能通过购买付费源或金融登录默默解决。[农行官网数据说明与业务规则公告](https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/t20260202_2550366.htm)是来源核查参考，不代替机器采集验证。

SOURCE-05 source-use evidence 与 [UDR-005](../decisions/UDR-005-chinabond-bounded-use.md)风险接受分开，terms不变成explicit permission，权威明确禁止优先。V18候选改由[ACR-017 §3](changes/ACR-017-source05-normalized-quote-semantics.md)五项AND验证同次单日request/UI标题/XHR/strict schema-security/无日期冲突后形成VALIDATED_RESULT_SET_CONTEXT；raw行quotationDate/quotationDateStr仍NULL，不称ROW_FIELD_DATE。缺证不发布dated accepted quote、不推进成功业务日期，保留旧accepted原值。Owner确认Asia/Shanghai/+08 policy与严格HH:MM:SS、validated quote_date共同构造timestamp，保留raw/date/basis，OFFICIAL_SOURCE_TIMEZONE_CLAIM=NO；不使用OS默认时区。ChinaBond不承担完整合同；WU-018/SOURCE-06精确accepted revision提供maturity及计算conventions，dated listing facts不等同完整金融合同。

V18 SOURCE-05业务语义按ACR-017 §4–6：7 observed+1 maturity enriched+2 system YTM+1 normalized date，逐侧全价+精确合同计算，mandatory缺项NE但保留quote；单侧独立不补齐，缺行不推停牌，无新quote保留旧accepted原price/date/side/source。Owner已接受normal count2、bounded calendar/rest三项PASS，发布后不再是V1业务阻断，无需真实单侧新样本或无限holiday证明。price denominator/per100、currency及逐响应日期/安全条件仍须可靠。transport、strict schema/security、必要BodyStore、terms边界及fresh source review独立满足后才SOURCE05精确PASS，再实施WU017；targeted、独立code review、fresh full backend和普通集成纪律继承。

Gate3/source-validation/contract fixture 的证据按独立 release/validation 有效窗口建立 SOURCE_VALIDATION pin，包含所需 observation、metadata/body、source/parser versions 与人工核对资料。由 validation owner 明确释放，不用普通行情保留天数替代验证证据周期；本冻结工作不宣称真实源 PASS。

<a id="md-06"></a>
## MD-06 滚动保留、资格与安全兜底

Requirement IDs: EQ-003、EQ-004、EQ-007、EQ-009、BOND-003、BOND-005、BOND-006、GOLD-004、RISK-001、RISK-002、RISK-003、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006。

公开市场 `IMMUTABLE != PERMANENTLY RETAINED`：记录存在时不能静默变更，合法 retention GC 可移除不再需要的旧公开观测。账户事实、策略、审计、风险历史、snapshots/reports/amendments 为非市场 GC 历史；instrument identity、bond terms/conventions、source/calendar versions 为长期低频资料，不套用高频行情期限。分类见 [ACR-02](changes/ACR-001-market-data-rolling-retention.md#acr-02-数据分类)。

删除须同时满足：允许管理的数据类别、严格早于分类 cutoff、不需要于当前 valuation/risk 或 in-flight run、不属于任一 required-history window/边界依赖、不是活跃 instrument/source/semantic key latest accepted fallback、不参与 unresolved conflict/correction、无有效 pin、不需要于 active source validation、不被要求原件的 durable object/backup/read lease 引用，且保护解析完整确定。日期/保护未知不删，事务内重查版本与 FK；精确合同见 [ACR-03](changes/ACR-001-market-data-rolling-retention.md#acr-03-确定性-gc-资格与并发保护)。

保护 key 区分 share class/currency、quote side/basis/unit、FX pair/reference type、index variant、constraint scope；只保护当前全局“最新一行”不足以保留有效语义。最后 accepted NAV 500 天且无新有效值仍保留，避免 GC 把 STALE 变 MISSING。FX as-of floor/当前 universe/快照捕获窗口依赖也保护。窗口由 calculator 明确 scope/horizon/calendar/完整性及前置样本；retention 不发明金融期限。策略过激时拒删保护行、显示维护配置问题，不截短窗口或关闭风险规则。

<a id="md-07"></a>
## MD-07 Pin 与原始证据生命周期

Requirement IDs: OPS-001、OPS-002、HIST-003、HIST-004、OPS-DEPLOY-001。

V19 前瞻合同见 [ACR-018 §2–8](changes/ACR-018-bodystore-durable-write-intent-lifecycle.md)：strict validator / sensitive scan / exact profile-request-hash-MIME-size-UTC PASS → DB PREPARED intent commit → 唯一 BodyStore file fsync/atomic replace/readback → 同一 DB transaction 创建/取得 RawBody、自己的 RawMarketEvidence、direct durable SOURCE_VALIDATION body pin、intent linkage 并标 PUBLISHED。无效响应零 intent/文件/metadata/pin，intent commit 失败不得触发 filesystem mutation。

RawBodyWriteIntent 是 WU012 shared planned primitive，不是第二 store。PREPARED+valid file 恢复相同幂等 publication；无file且无RawBody/published evidence并安全协调后 CLOSED_NO_BODY；损坏/link/path/未知 BLOCKED_INTEGRITY（nonterminal hold，不删/覆盖/下载/发布）。root audit 只读受控路径/hash/DB身份，无身份final hash=UNTRACKED_BODY_INTEGRITY_FAILURE并STOP；crash temp单列explicit reconciliation，不自动清理。writer/reconciler/retention须协调并重查state/generations，不按TTL/PID/年龄判断；N intents→1 body→N evidence保留各request/date/capture。direct pin_body 复用 RetentionPin / ProtectionOwner / PIN_CLASSES / generations / release事务，无Observation要求；SOURCE05_SOURCE_VALIDATION resolver True活跃/False明确retired/None未知fail closed，只有False+审计reason+existing事务才release，无自动expiry。现有GC资格仍全部适用，PREPARED/hold及任何有效pin/reference阻止删除。legacy WU012接受不被否定，既有source本波不迁移；scheduler/cleanup DISABLED。

Pin classes 为 CURRENT_CALCULATION、REQUIRED_HISTORY_WINDOW、LATEST_ACCEPTED_FALLBACK、UNRESOLVED_CONFLICT、SOURCE_VALIDATION、EXPLICIT_HISTORICAL_EVIDENCE。target/scope、reason/class、owner/reference、created time、optional expiry、durable/temporary、所需 row/body 依赖都明确；到期不自动释放仍有 owner/引用的保护，不确定 fail closed。本轮不实现模型。完整语义见 [ACR-06](changes/ACR-001-market-data-rolling-retention.md#acr-06-retention-pin-语义)。

body 独立期限到期后，也仅当全部关联保留条件满足、无 retained body reference/pin/backup/read lease 时可物理剪除。metadata-only 身份引用须明确不再要求 body；一个 observation 到期不影响共享 body 的其他有效引用。来源/hash metadata 保留于仍需追溯的记录/历史 manifest，PRUNED 明确表示内容不在，PRESENT 意外缺失必须报 integrity failure。持久 prune intent 与并发同 hash 重建契约见 [ACR-07](changes/ACR-001-market-data-rolling-retention.md#acr-07-raw-evidence-metadatabody-与内容寻址)。

<a id="md-08"></a>
## MD-08 Retention configuration 与失败边界

Requirement IDs: UI-007、OPS-001、OPS-004、OPS-005、OPS-006、OPS-007、RISK-001、RISK-002、RISK-003。

期限为运维/system 配置，独立于投资策略参数与 freshness。分别支持 observation、raw body、universe version retention、batch size、cadence/预算、可选维护阈值，保存 policy version/cutoff 依据。无效/未配置禁删；不在 ACR 确定任意最终天数，WU-012 执行前决定默认值。未来 job/health 见 [JOB-05](08-background-jobs.md#job-05)，历史 GC 后证据契约见 [ACR-05](changes/ACR-001-market-data-rolling-retention.md#acr-05-历史产物独立证据契约)。

普通 cleanup 失败意味着存储继续保留与 maintenance warning，不直接产生 RED、MISSING/CONFLICT 或 NOT_EVALUATED；实际误删必要数据是独立 system integrity failure，必须停止受影响清理/发布并走恢复。保留过多可告警，不能以磁盘目标绕过保护。

<a id="md-09"></a>
## MD-09 当前用途准入、统一adapter与基金刷新

Requirement IDs: OPS-008、OPS-009、OPS-010、EQ-003、EQ-010。ACR013生效后，本节有界解释替代旧正文/历史记录对terms/recurring-use的未限定解释；不改旧证据。

### 当前V1准入

`CURRENT_SOURCE_USE_ADMITTED_FOR_V1`必须逐source绑定用途/scope、检查时点、source/adapter/version、当前可用访问路径及当前已知条款。要求来源身份可靠、当前能安全取得所需数据、当前已知条件没有明示禁止该用途、不绕认证/访问控制、返回值可校验、出处可记录、自动刷新可配置、失败fail closed并保留last valid snapshot，且adapter可替换。审查必须记录发现/未解决的当前条款和用途限制；没有明示禁止不等于explicit licence。不能把未知的当前禁止风险用“无须预测未来”掩盖。

不要求来源、URL、格式或自动化条件在任何未定义长期、1年/10年/100年永远不变。未来有权威明示禁止时，停受影响adapter/use，保留最后有效snapshot及原日期，标STALE/SOURCE_UNAVAILABLE，受控替换或另获授权；先前准入不能覆盖后来禁止。旧recurring-use/NOT_ADMITTED_NOT_IMPLEMENTED记录保留为历史；本轮不把任何source改成ADMITTED。

### Adapter / normalized snapshot合同

每adapter至少声明source_id、adapter_id、adapter_version、normalized output contract/version、provenance及validation result、capture/fetch timestamp、适用source/business data date、failure state。获取在预算/transport层，源字段解释在adapter/normalization层，业务服务不向transport回传任意URL/schema/cookie或caller admission bool。替换adapter不重写Strategy/Risk/Rebalance/持仓语义；替代源仍须当前用途与源身份/条款/安全/输出兼容审查，涉及已保护来源范围/安全边界变更仍走相应change record，不自动继承旧SOURCE PASS。

候选必须含snapshot type/version、scope、source/adapter/output-contract版本、所需精确身份和单位/币种、data-status、日期向量、validation/provenance/evidence refs。先在事务外拉取校验，再短事务原子发布完整版本及current pointer；partial/conflict/失去lease/失败不得半写覆盖旧accepted完整snapshot，允许仅存独立candidate/attempt。失败保留last valid snapshot，不改其源日期/fetched_at，不把missing当0或当前有效。状态按实际可用STALE/SOURCE_UNAVAILABLE/PARTIAL/MISSING/CONFLICT/NOT_EVALUATED，状态更新不改历史payload；修正append-only新revision。

snapshot artifact自足/required input/pin及BodyStore准入仍遵ACR001/010/012，last valid保护不等于保留所有旧raw forever；必须保留current/latest fallback、history/window、validation/pin与backup要求。SOURCE05未知/未准入材料不因统一adapter合同写入BodyStore。

### 基金合法范围与来源职责

当前manifest固定CSRC《公募基金产品索引（截至20260630）》cutoff2026-06-30、issue2026-07-19、web PubDate/generated2026-08-22 19:47:19，分别记录，不推断同一日期/时区。先官方/法律适用QDII完整集合与固定主代码精确交集，再法律target index/ETF/feeder关系筛SP500/Nasdaq100，之后完整OTC share/class/currency向量；不得用短名QDII、第三方分类、机构额度或汇总统计代替代码级集合。混合benchmark仅包含指数不自动纳入，ETF target不制造OTC A/C；以后产品/份额进入新manifest revision。

SOURCE02以CSRC EID为正式生产统一入口（PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID；MANAGER_PRODUCTION_DEPENDENCY=NO）。EID内由管理人依法披露的exact-share法律文件、公告、状态/限制，在字段语义/时点/exact scope可验证时可正式使用；披露主体fund manager与source platform CSRC_EID分开。stable identity=eid_fund_id+share_code，canonical URL删除rnd，附官方document/instance identity。方向不是能力声明，不假定EID字段齐全、API可用或已生产准入；manager历史仅historical/corroboration/manual reference，不能填EID-only缺格，也不启manager fallback。逐缺格标EID_FIELD_NOT_AVAILABLE及具体reason/path/result；一般销售机构语句不证明manager-own-direct，status需最新有效公告链，limit需amount/currency/scope/effective date。BCR002双evidence_basis/五分类及成功当前检查前提不变，访问失败不是absence。详见[ACR-015](changes/ACR-015-source02-eid-unified-formal-source.md)。仅DIRECT_SALES_ELIGIBILITY按[ACR-016](changes/ACR-016-source02-owner-default-direct-sales.md)对BCR005精确21code允许Owner default（OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / V1 / effective2026-10-19），优先级为当前official negative > positive > Owner default；default保留YES/OWNER_POLICY_DEFAULT、policy id/version/date、owner_policy_provenance=true、official_source_claim=false、source_id=null/NOT_APPLICABLE、source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT，禁止official URL/document locator。其他八组不可default；58EID直销证据保留，EID身份URL不能当Owner字段的official证明。direct_sales_evidence_basis与availability basis分开。

NAV采用正常披露周期内最新有效官方值，无intraday实时要求；适用时分开nav_date、published_at、fetched_at、snapshot_version、source_id，未知publication/timezone保持未知。季/半年/年报持仓带report_date，不当实时持仓，不以第三方实时估算当官方数据。

SOURCE02新closure须程序验证79/79 exact mapping、23parents/79shares、八个official-required字段632/632、direct-sales79/79（58EID+21Owner）、九business组711/711（690EID+21Owner），分别报告官方与政策覆盖，不称official711。NAV不计WU014 gate。业务freeze29/48/2/0及INELIGIBLE保持；direct-sales default不覆盖purchase状态/限额或其他资格失败。当前用途条件及fresh独立source closure review零实质后才CURRENT_SOURCE_USE_ADMITTED_FOR_V1=PASS/SOURCE02_STATUS=PASS_FOR_WU014_V1_SCOPE，治理本身不授source PASS。closure PASS后本轮可直接实施WU014候选，要求accepted artifact程序输入/normalized source-policy合同、完整性多维检查、snapshot原子发布/current pointer、incoming78不得替换79、失败保last-valid、history追加不原地改及policy provenance/official negative优先可表达。targeted→fresh独立code/security/maintainability review→最终exact tree fresh full后STOP，不016/020、不scheduler/cleanup、不push/merge。既有transport/security/BodyStore/pins及可替换/快照安全合同继承；离线artifact候选不授live HTTP profile或collector准入。旧711全EID/82行分类仅历史阶段证据。

### Cadence / observability

运行cadence是版本化运维配置，与freshness阈值和半年战略rebalance分离。已有日/周/小时示例均是初始配置；安全上限内调频不需Product变更，改变冻结hard ceiling/源访问安全边界仍需治理。实际最优频率运行后按更新频度、成功率、延迟、403/412/429/503/timeout、变更率、freshness/决策价值及资源实测调整，不需预测永久最佳值。

未来安全观测至少last attempted/successful refresh、source data date(可用时)、fetched_at、success/failure及closed category、latency、可安全确定的changed/unchanged、stale、adapter/version；不记录credentials/auth tokens/金融cookies/源合同禁止的敏感raw fields、原headers或原异常文本。scheduler/cleanup本轮均DISABLED。

<a id="md-10"></a>
## MD-10 债券当前用途与运维频率

SOURCE05同样只要求当前用途准入，不保证ChinaBond永久URL/API/schema/自动可用。保留`USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY`，不是explicit licence：仅个人私有、非商业、不转售/公开再分发/public feed或API，不批量历史抓取；后来权威明示禁止即fail closed。

OptionA威胁模型与ACR012安全合同继承：bugs/重复jobs/正常跨进程/restart/retry/crash/clock/正常持久化故障须保护；故意当前OS用户编辑/删除自己状态不作准入对抗要求，其他principal隐私和网络/schema要求不放宽。三个停止根`5f8547d6d54b743bb164ecb1a5de19e25d1a572c`、`54e0525616dfc895d0c43043b8a8b128fe154601`、`59d11fa5cc9578b16ae37e64aaaf5ca679715cff`永久封存；本轮不设计/实现新transport、不修复任何STOP。

现有hard ceilings仍为Asia/Shanghai请求策略08:00:00≤local wall≤19:00:00、每local date/hour最多1机会、每日至多12、quote至少3600秒、同host GET/POST至少5秒及更严格Retry-After，均是上限/下界而非目标频率；严格19点边界不延到19:59。旧JOB02“约每60分钟+收盘”只是例子，收盘不是额外第13次或重试豁免，必须进入同一预算。真实cadence可更低，配置调频不能绕过post-persist/post-TLS最终检查、预算、重启等待和失败消费合同。请求策略时区不证明curTimeStr时区。

WU017仅消费规范化accepted BondQuoteSnapshot/同义合同，adapter外不依赖ChinaBond源JSON；五类production scope保留，无六code白名单。[ACR-017](changes/ACR-017-source05-normalized-quote-semantics.md)为V18候选的精确语义合同，取代SOURCE-05旧10项全部blocking/cycles0的当前解释：Owner bounded normal count2、calendar/rest PASS，双侧YTM改系统计算、日期改五条件result-set context、Owner timezone独立provenance、单侧用synthetic验证。SOURCE05_BUSINESS_SEMANTICS=READY_FOR_FRESH_REVIEW，不是SOURCE05 PASS。未发布前不改变已发布版本；正式发布后工程仍须独立transport/strict-v1/必要BodyStore/terms/source review，当前transport和BodyStore均NOT_ADMITTED。单侧规则不把strict-v1 STRING价格类型改nullable，未知null/type变体仍整响应拒绝。未来有资格的安全观察不循环要求SOURCE05先PASS，但本轮不授权任何新请求或runtime。

ACR010 exact issuerAcct风险/形状例外、globalK02、禁止业务使用、固定endpoint/method/0002/七stringfields、TLS/DNS/peer/限额/无认证代理cookiesredirectretry，以及BodyStore pre-write/retention/pin独立门槛均保留；本节未修改其数值或授予新I/O。
