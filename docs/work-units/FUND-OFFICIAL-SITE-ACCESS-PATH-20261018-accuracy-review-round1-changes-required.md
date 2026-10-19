# Fresh Independent Accuracy Review

**状态：CHANGES_REQUIRED**。Fresh independent reviewer：`/root/access_path_fresh_review`。只使用仓库文件和离线重算，未运行DNS/preflight/route采集器，未执行网络解析、HTTP或搜索。仅写本review的JSON和Markdown。

发现1处需要修正的事实文字：`FUND-OFFICIAL-SITE-ACCESS-PATH-20261018.json:174` 的 `findings.environment_facts[2]` 及 `FUND-OFFICIAL-SITE-ACCESS-PATH-20261018-build.py:74` 写“All six typed A answers”。原始记录为18次A调用、18条地址RR、6个唯一地址。请改为“All 18 typed A response records across six hosts …”（或等义），更新受影响freeze并复核。该问题不影响地址判断、0准入/0HTTP和业务状态。

## 独立重算

- 历史261请求中9次NON_PUBLIC_DNS，6 host、22 affected shares；历史四表CSV与JSON逐字段一致。
- 当前36 typed调用（18 A、18 AAAA）+6标准栈=42逻辑调用；实际报文数/缓存命中不可观察。
- 18个A地址RR和6个标准栈地址均为198.18.0.0/15 BENCHMARK_RANGE；6个唯一IP；全部返回TTL=1；18条AAAA为空且无error。
- 6host均ALL_OBSERVED_RESOLVERS_NONPUBLIC，预检全部拒绝，准入0、HTTP0、retry0、redirect0；HTTP表和manifest为空。
- 24份额仍UNRESOLVED。主原因14环境阻断、8易方达历史内容不足、2宝盈历史HTTP安全阻断；22份额的当前环境阻断全部保留为次级事实。

| Host | 历史事件数 | share数 | 当前IP | 历史HTTP响应数 | 最后HTTP |
|---|---:|---:|---|---:|---|
| api.efunds.com.cn | 1 | 4 | 198.18.0.42 | 0 | None / None |
| cdn-thweb.tianhongjijin.com.cn | 2 | 6 | 198.18.0.63 | 24 | 200 / 2026-10-17T07:59:51.192545+00:00 |
| e.efunds.com.cn | 2 | 8 | 198.18.0.64 | 0 | None / None |
| gfwx.gffunds.com.cn | 1 | 5 | 198.18.0.45 | 1 | 200 / 2026-10-17T07:16:16.003976+00:00 |
| huatai-pb.com | 1 | 3 | 198.18.0.66 | 0 | None / None |
| www.huatai-pb.com | 2 | 3 | 198.18.0.43 | 16 | 200 / 2026-10-17T07:46:36.260416+00:00 |

历史HTTP只证明过去已到HTTP层；同host其他基金的记录也仅用于链路反证，不是目标份额业务证据。本轮0HTTP，不声称当前官网可达或新取得业务字段。易方达8条历史内容不足与本轮交易host被拒绝的双重事实清楚保留；宝盈2条只保留已标注的历史故障。

Mihomo接口、DNS 198.18.0.2、两个公共DNS目标和一个benchmark目标均经该接口/next hop198.18.0.2是保存事实。TTL1与benchmark回答支持fake-IP式路径解释，未证明具体规则。本机DNS配置错误=NOT_PROVEN；未观察到系统非公网而公共DNS公网的split。显式公共Server查询经过相同路径，不能证明公共递归服务自身未经改写地返回这些地址。

## §27全部15项

| 项 | 结果 | 核验内容 |
|---:|---|---|
| 1 | PASS | 历史9次NON_PUBLIC_DNS映射正确：独立筛选历史JSON dns_address_preflight_rejected；9条均有NON_PUBLIC_DNS错误及logged IP；与历史requests.csv、source-manifest和host事件ID一致。 |
| 2 | PASS | 22条affected shares集合正确：从9事件share_codes_covered取并集得22条；6host映射逐条核对。24目标仅额外含宝盈019736/019737。 |
| 3 | PASS | DNS resolver结果保留原始记录：dns-raw含6host×3resolver×A/AAAA=36条，preflight-raw含6标准栈调用；DNS CSV/JSON地址、TTL、error、checked_at、finished_at与raw一致。 |
| 4 | PASS | IP分类使用标准库：classify.py使用Python ipaddress及ip_network成员测试；verify完整运行35项语义控制；独立ipaddress确认18地址记录及6标准栈地址都在198.18.0.0/15且is_global=False。 |
| 5 | PASS | public/private判断准确：本轮全部地址为BENCHMARK_RANGE，PUBLIC_GLOBAL=0、PRIVATE_RFC1918=0；6host均ALL_OBSERVED_RESOLVERS_NONPUBLIC，0准入。除ACC-001的一处文字计数外，各数值表正确。 |
| 6 | PASS | 未把DNS差异断言为本机配置错误：LOCAL_DNS_CONFIGURATION_PROBLEM=NOT_PROVEN；系统与显式公共查询均为非公网，split指标=0。Mihomo/198.18.0.2和TTL1为事实；fake-IP仅consistent-with解释，公共Server查询独立干净路径未证明。 |
| 7 | PASS | 未使用direct-IP：本轮preflight脚本只有getaddrinfo，没有HTTP transport；HTTP表和request manifest均空。route采集的IP仅用于只读Find-NetRoute。 |
| 8 | PASS | 未使用--resolve：采集代码无curl/wget或固定目标IP的HTTP传输；limits明确禁止，0 HTTP。 |
| 9 | PASS | 未修改hosts：dns-capture仅Get-Content/Get-FileHash读取hosts，NoHostsFile只作用于诊断调用；保存matching_hosts_entries=[]和原始SHA；无hosts写入代码。 |
| 10 | PASS | 未配置/启用代理或VPN：仅观察既有Mihomo接口；代码没有网络配置命令；proxy环境变量仅记录存在性且本轮为空。既有虚拟接口不能被夸大为本轮创建/改配；0官网HTTP。 |
| 11 | PASS | 未绕过安全预检：preflight以标准getaddrinfo解析并对任何非global地址fail closed；6/6拒绝；git diff显示runtime/security无变更。 |
| 12 | PASS | HTTP仅可对准入正常公网host执行：本轮准入0、HTTP0，全部host停止在地址预检；不存在仅凭公共Server结果执行HTTP的路径。 |
| 13 | PASS | 每host访问有界：6host每个3resolver×A/AAAA共36逻辑typed调用，标准栈6调用；0 GET/HEAD/redirect/retry；2×0+0=0 HTTP上限满足。不将API次数当网络报文数。 |
| 14 | PASS | 第三方销售业务证据为0：本轮唯一新观测为DNS/preflight/route；没有新网页body、没有业务证据或状态更新。公共DNS对照是网络诊断，不是销售业务来源。 |
| 15 | PASS | 业务状态更新遵守原Phase B规则：无业务更新，24条仍UNRESOLVED；explicit_current_positive和absence_rule均false。R3完整79行及34个R3前缀文件与R3 commit字节相同，SOURCE01 baseline SHA相同，backend相对R3无diff。 |

## 冻结与离线验证

- `verify.py`完整main执行通过，35项语义控制；使用`python -B`并只拦截其末尾byte-identical validation写入，避免改写冻结文件。拟输出与既有validation逐字节一致。
- 20份冻结文件SHA256全部匹配；6个canonical数据段、去掉两个最终状态字段的summary及normalized Markdown全部匹配。
- Review freeze SHA256：`a8f65d36f9295ce8093e560299feb6a3f60e143ce09f93ed55eda0d6592e7b07`。
- 当前source input pins 12个；历史上游manifest共76文件、历史source 29文件、raw 145文件哈希均匹配。
- 34份R3前缀文件与R3 commit逐字节相同；R3仍79行（20 available / 28 temporary / 2 ineligible / 29 unresolved）。SOURCE01实际SHA匹配R3 baseline；Git内容仅有既有CRLF检出差别。backend相对R3无diff，base diff仅新增本Work Unit。

## 待完成

仅修复ACC-001并重新冻结后复核。当前JSON/Markdown summary应保持等待状态。后续finalization audit、final SHA和提交尚未产生，不在本review覆盖内。
