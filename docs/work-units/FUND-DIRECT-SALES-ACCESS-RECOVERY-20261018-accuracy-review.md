# Fresh Independent Accuracy Review

结论：**PASS**。审核对象仅为本轮 ACCESS-RECOVERY 研究包，基线为 `51e13e9b444df0d28f7f3258eeafa4868f070433`。已实际独立运行完整 verify（最终退出码 0），另用独立内存脚本重算并断言集合、继承、业务证据、网络统计、矩阵保护和 SOURCE01 exact join；未发出网络请求，未修改业务数据或生产代码。

最终 79 行：AVAILABLE 22、TEMPORARY 39、INELIGIBLE 2、UNRESOLVED 16。原 27 未决中的国泰 3 条、易方达 8 条取得明确当前暂停证据；其余 52 行原有字段逐值继承。eligible 22，SOURCE01 精确覆盖 3，需 NAV 来源 19。SOURCE02 保持 NOT_PASS。

## 第32节逐项核验

| 项 | 要求 | 结论与证据 |
|---|---|---|
| 1 | 当前Codex resolver返回PUBLIC_GLOBAL | PASS；对本轮保存的Resolve-DnsName A/AAAA 32组及socket交叉验证逐IP用ipaddress独立重判；16 hosts、48观测行均无非公网地址，16个TCP/443连接成功。审核遵守离线约束，没有重发DNS或HTTP。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-resolve-dnsname-raw.json`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-dns.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-hosts.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-phase-a-raw.json`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-dns-capture.ps1` |
| 2 | 无198.18/15后才发HTTP | PASS；38次local请求均晚于Phase A采样完成，各自resolved_target_ips非空且全部global；35次取得HTTP响应的连接peer均global。历史7个非公网阻断host已解除；未用历史fake-IP发本轮HTTP。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-request-manifest.jsonl`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-capture.py`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-phase-a-raw.json` |
| 3 | 未绕过SSRF/private-IP保护 | PASS；审阅collector：普通hostname解析和连接、HTTPS verify=True、trust_env=False、follow_redirects=False、每请求全部地址准入及peer复核。未设置Host绕过、--resolve、direct-IP、代理或登录cookie；生产网络及guard零修改。失败无response的http_sent正确记UNKNOWN。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-capture.py`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-classification-corrections.json`；`git diff/status relative to 51e13e9b444df0d28f7f3258eeafa4868f070433` |
| 4 | 27条target集合正确 | PASS；从git show 51e13的79行精确筛选eligibility=UNRESOLVED得到27代码，与baseline、share-revalidation及最终target集合逐项相同，含国泰3条；其余24条按历史official mapping追溯。 证据：`FUND-CURRENT-DIRECT-SALES-PHASEB-GT-WJ-REVISION-20261018-results.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-baseline.json`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-share-revalidation.csv` |
| 5 | 52条已终态完全继承 | PASS；直接用51e13 Git blob逐代码逐原列比较，52条全部相同，万家019441/019442一并通过。新增研究列对继承行为空，不改变其业务值。 证据：`FUND-CURRENT-DIRECT-SALES-ACCESS-RECOVERY-20261018-results.csv`；`git show 51e13e9b444df0d28f7f3258eeafa4868f070433:docs/work-units/FUND-CURRENT-DIRECT-SALES-PHASEB-GT-WJ-REVISION-20261018-results.csv` |
| 6 | 国泰3条直销资格沿用已接受结论 | PASS；国泰direct_sales_eligibility仍为PROVEN，全部含direct_sales/provenance的原列及prior_qualification_metadata_ref逐值相同；旧evidence_refs完整保留前缀，矩阵直销资格Owner记录原样继承。 证据：`results 017028/017030/160213`；`GT-WJ accepted baseline`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv` |
| 7 | 国泰current purchase使用本轮官方数据 | PASS；AR0001/2/3 exact页面fundcode一致、declare_state=false且申购按钮disabled。AR0013/14原始PDF及PNG明确暂停，AR0006第2页保留其他限制。AR0012每code最近50条temporary目录按日期降序，最早覆盖暂停以前，未见后续恢复。三条TEMPORARY正确；160213 100/100仅inactive设置。 证据：`AR0001`；`AR0002`；`AR0003`；`AR0006 page 2`；`AR0012`；`AR0013`；`AR0014`；`evidence/FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018/AR0013.png`；`evidence/FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018/AR0014.png`；`evidence/FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018/AR0006-page2.png` |
| 8 | Owner截图未伪装direct fetch | PASS；Owner历史资格provenance原样继承；本轮新增PAGE/SUSPENSION/CURRENT-INDEX证据均有独立local request ID、official URL、原始响应和匹配SHA256。EF8新增provenance明确MANAGER_OFFICIAL_DIRECT_FETCH；未把Owner历史记录重标。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-request-manifest.jsonl`；`results direct_sales_provenance and gt_wj_evidence_provenance` |
| 9 | 易方达访问交易状态链而非重复法律材料 | PASS；8条均独立核验exact product页literal exact-code tradestatus XHR及自身响应，individual网上直销/直销中心subscription均false；当前页明确暂停。2026-10-16来自交易状态date参数及/dates，不是NAV日期，effective_from均UNKNOWN。没有EF法律PDF请求，也未用父/兄弟份额推断。 证据：`AR0020`；`AR0021`；`AR0022`；`AR0024-AR0031`；`AR0033-AR0038`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv` |
| 10 | deterministic locator优先search | PASS；首批即国泰exact URL；其他manager复用历史官方locator或统一状态页。search engine请求为0；AR0007/8/9为官网公告目录的有界查询，不是搜索引擎证据。research-only registry明确未验证的华泰category与广发parent绑定限制。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-request-manifest.jsonl`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-locator-registry.json`；`queue-*.json` |
| 11 | dynamic miss不再等于NO_EVIDENCE | PASS；国泰使用嵌入JSON、页面脚本声明的info.fund.report公开批查询；易方达使用每code页面literal公开XHR。share-revalidation记录initial dynamic state与解析方法，locator保留DYNAMIC_RENDER_REQUIRED流程状态；没有因为静态缺字段给业务negative。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-capture.py`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-build.py`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-locator-registry.json`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-share-revalidation.csv`；`AR0005 official public script` |
| 12 | access恢复与business closure分开 | PASS；16host的DNS/TCP通过不等于业务closed。剩余16条仍UNRESOLVED，按份额为WAF6/HTTP405安全策略5/TLS传输5；技术失败只在ACCESS证据中记录，不再标当前DNS阻断，也不当作暂停/不适格业务事实。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-share-revalidation.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv`；`results primary_unresolved_reason` |
| 13 | absence rule未放宽 | PASS；11条新闭合均OFFICIAL_CURRENT_SUSPENSION且absence_rule_used=False；没有新增AVAILABLE。GT公告目录仅补充明确暂停和当前页面，未用无公告推导开放；52条原有规则与状态完整继承。 证据：`results changed 11 rows`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-build.py` |
| 14 | 第三方业务证据为0 | PASS；49条新增evidence全部指向manager官方local请求。WEB0001仅外部工具打开官网失败诊断，business_evidence=false，不进入业务证据；未使用金融登录、私有API、账户token或第三方业务来源。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-evidence.csv`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-request-manifest.jsonl#WEB0001` |
| 15 | 79行守恒 | PASS；独立重算79行=79唯一代码、无重复/缺失/额外；identity列全部一致。22 AVAILABLE、39 TEMPORARY、2 INELIGIBLE、16 UNRESOLVED。仅GT3+EF8共11行从原UNRESOLVED转TEMPORARY。 证据：`final results CSV`；`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018-verify.py`；`independent in-memory recomputation` |
| 16 | eligible/NAV从最终79重建 | PASS；eligible CSV与最终结果CURRENTLY_AVAILABLE的22完整行逐值一致；NAV input22代码集合相同。SOURCE01有6精确contracts，join精确覆盖016452/017641/019172=3，需NAV19；currency/share_class/source_url逐项核对。矩阵/GAPS受保护记录1327/2354条逐值一致，每表只新增27条ACCESS_DIAGNOSTIC_STATUS。 证据：`FUND-CURRENT-OTC-ELIGIBLE-SHARES-20261018-ACCESS-RECOVERY.csv`；`FUND-NAV-SOURCE-NEXT-INPUT-20261018-ACCESS-RECOVERY.csv`；`backend/pam/market/data/source01-v1.json`；`FUND-OFFICIAL-SOURCE-CHANNEL-MATRIX-20261018-ACCESS-RECOVERY.csv`；`FUND-OFFICIAL-SOURCE-CHANNEL-GAPS-20261018-ACCESS-RECOVERY.csv` |
| 17 | SOURCE02仍NOT_PASS | PASS；主报告、matrix及NAV gaps均保持NOT_PASS或未准入。SOURCE01当前文件与51e13原文标准化换行后完全一致；没有adapter/refresh/fail-safe/production admission变更。 证据：`FUND-DIRECT-SALES-ACCESS-RECOVERY-20261018.json#summary/SOURCE02_STATUS`；`source01-v1.json sha256 3533acf36414d147516fecd6f17827314ea6d43a641bdb0a536c3bda4ab96789`；`git scope audit` |

## 关键业务判断

国泰 017028/017030 的完整公告表格明确自 2025-10-17 暂停申购及定投，160213 明确自 2026-09-28 暂停，并注明 2026-09-24 15:00 后申请适用该安排。已直接查看 AR0013/14 的 PNG，与原始 PDF 提取文本逐项对照；也查看 AR0006 第2页，确认节假日恢复保留其他限制。三条当前 exact 页 declare_state=false 且申购按钮禁用。每code当前最近50条 temporary 目录覆盖暂停生效之前，未出现后续恢复。160213 的 100/100 CNY 仅保留为暂停期间 inactive 配置，不构成当前开放权限。国泰既有 Owner provenance 全部继承。

易方达8条均逐一核验自己的 exact 页面和 literal exact-code XHR；个人客户“网上直销”“直销中心”的 subscription 均为 false。响应没有 code echo，但自身页面 literal URL 完成精确绑定；不使用父/兄弟份额响应推断。交易状态日期是 2026-10-16；2026-10-18 抓取的自身页面仍显示暂停提醒。effective_from 均为 UNKNOWN。

## 安全、网络及回归

16 个 host 的本轮系统解析均为 PUBLIC_GLOBAL，TCP/443 均成功；48 行 DNS 观测和32组 Windows A/AAAA 原始结果交叉一致。38 次 local 请求全部在 Phase A 后再次全地址准入，35 个取得 HTTP 响应的 peer 均为公网。未修改 guard、代理配置或生产网络。

网络共39次：38 local + 1 external diagnostic；成功31、失败8、HTTP 2xx 33、retry 0。失败包括 TLS/transport3、WAF1、HTTP405两次、应用参数校验1、外部工具不可访问1。perPage=100 收到 upper bound50 后改50为参数修正1次，不是临时retry；外部工具失败不进入业务证据。剩余份额缺口按行是 WAF6、HTTP405安全策略5、TLS/transport5，均保持 UNRESOLVED，不再标为DNS故障或业务negative。

SOURCE01原文与51e13比较一致，exact covered为016452/017641/019172；完整eligible行和NAV代码集合均由最终22行重建。矩阵/GAPS受保护记录分别1327/2354条逐值继承，每表新增27条访问诊断记录；UNIT_NAV、fees、index reference、FX未改。

## 审核中发现并已解决的问题

collector 已原生补写 transport、ARG_ERR 分类及无响应时 UNKNOWN_NO_RESPONSE_HEADERS；classification-corrections 留存正常化说明。新增 tracked .gitattributes 修改曾触发 verify.git().strip() 误删首行状态空格，导致路径错切；修复为 rstrip 换行后，审核者重新完整运行 verify，退出码0。EF8本轮直取provenance已显式补齐，国泰Owner元数据未动。另已核验 summary 新闭合计数从最终 target 集合重算为0/11/0，78条允许更新的矩阵记录 fallback_validation_status 与业务 closed 状态同步；最后完整 verify 再次退出码0，所审文件哈希与最终磁盘一致。上述变更均已接受，无待修复重大问题。

## 适用边界

这是对本轮保存执行证据的独立离线核验，未再次探测网站。国泰公告目录有界为每code最新50条；易方达状态表日期为2026-10-16，当前页面暂停提醒另在2026-10-18取回。16条业务缺口仍未闭合，审核PASS不表示SOURCE02准入。审核详细重算值、逐份额绑定及所审文件SHA256见同名JSON；最终主报告/validation/hash seal可由主执行者按本verdict刷新。
