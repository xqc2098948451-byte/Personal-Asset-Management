# Fresh Independent Accuracy Review — Round 2

审查结论：**PASS**。审查人：Codex 独立子代理 `/root/offline_access_fresh_review`；未参与诊断实现，仅提出并复核第一轮 F1。审查日期：2026-10-18。

本次冻结清单 `FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018-review-input-sha256.json` 的 SHA256 为 `87397d80000e16ae60123cc95369e248b8a7a43675f69ffa07543b88dfbf2b7d`。13 个冻结文件及 requests/shares/hosts/managers 四类数据的 canonical SHA256 均通过；19 项语义控制和受网络拒绝钩子保护的离线重建通过，重跑前后冻结文件、主 JSON 与 Markdown 均逐字节稳定。

## 第一轮 F1 已修正

重新逐份读取第一轮指出的 10 条请求对应原始正文，确认所有正文均明确说明安全威胁拦截。新增两个精确中文模式覆盖这些文字，逐请求保存正文引用，独立指标已改为 `waf_indicator=EXPLICIT`。修正依据是正文安全策略证据，没有由状态码自动推断 WAF。

| 指标 | 复核结果 |
|---|---:|
| 独立显式安全策略/WAF 指标 | 13 |
| 其中 HTTP 403 | 2 |
| 其中 HTTP 405 | 8 |
| 其中 HTTP 200 挑战正文 | 3 |
| 互斥请求主类 WAF_OR_ANTI_BOT_EXPLICIT | 3 |

独立指标与主类是两个维度，不能将 13 再加入请求主类合计。原 2 次 `HTTP_403`、8 次 `HTTP_405` 主类保留，广发与宝盈的 `explicit_waf_supported` 已同步改为 `YES`，份额/主机派生计数与逐请求证据一致。普通 403/405 的反例仍通过，中文 403/405 正例已加入控制。F1 状态为 **CORRECTED**，没有未处理的必须修正项。

第一轮两份 CHANGES_REQUIRED 审查文件按原字节归档，SHA256 与我当时记录一致；旧冻结清单也按原字节归档。`review-correction.json` 固定了这些哈希。旧清单中的通用文件名表示修正前历史字节，不能要求其与当前修正后文件相同。旧冻结 11 文件中恰有说明列出的 7 文件变化，source-manifest 等其余 4 文件未变。

## 通过的核心核查

- 本次及第一轮均严格离线；只读取本地证据、执行 Git 只读操作及获准的离线验证/重建。没有执行 capture、fetch、DNS 查询、HTTP、浏览器或搜索。重建网络审计事件为 0。开头 fetch 与后文严格禁网冲突时遵守 `NEW_NETWORK_REQUESTS=0` 合理；`origin/main=f8755c497314995171a86ea1c009ebcef819b83c` 仅为未刷新的本地缓存引用。
- 从 R3 真实枚举列 `primary_unresolved_reason` 与 `eligibility=UNRESOLVED` 联合筛出 24 条精确份额、5 家管理人。`unresolved_reason` 是说明文本，字面匹配为 0；显式 schema 映射已披露，上游未改。
- 第一轮独立读取 10 份历史 manifest，按实际 LF 分行合并 START/COMPLETED，按 URL、开始时间和 form 去重。6678 条候选尝试记录经范围筛选得到 261 次：目标/管理人路径 193 次、同主机传输反证 68 次。本轮逐请求来源、HTTP 状态、错误文本和可用 raw 哈希再次核对一致，原始输入未变。68 次反证覆盖份额为空，不进入目标份额 blocker。
- 主分类独立复算仍为 SUCCESS_HTTP 231、TLS 7、403 2、405 8、HTTP 200 显式挑战主类 3、协议断连 1、UNKNOWN 9；其余类别为 0。正常 3xx 为 14 次，SUCCESS_HTTP 只表示观察到响应，不等于当前业务字段可用。
- 145 个实际 raw 文件哈希全部核验；165 条请求有当前保存的 body 文件，其中 4 份跳转正文为零字节。其余 96 次没有当前可用正文，不据此补猜 WAF 或业务内容。
- 9 次 UNKNOWN 均有 `AssertionError: NON_PUBLIC_DNS`、已返回的 198.18.x 地址，且本轮用 `ipaddress.is_global` 独立确认非公网。历史采集器源码显示其在 `getaddrinfo` 返回后、HTTP 前因地址预检断言中止；没有执行采集器。有限枚举下 UNKNOWN 加明确预检子类型是合理处理，高置信度限于已保存的近因。
- DNS 解析失败请求 0、主机 0、涉及份额 0、仅 DNS 0、混合 DNS 0、无 DNS 24；地址预检拒绝另涉及 22 条份额。`LOCAL_DNS_CONFIGURATION_PROBLEM=NOT_PROVEN` 及 `DOES_NOT_SUPPORT_DNS_AS_PRIMARY_CAUSE` 成立，前提是 DNS 在此指解析失败；报告已明确披露预检拒绝，不能将结论解释为没有 DNS 地址预检现象。
- HTTP 405 排除同请求 DNS 失败；7 次 TLS 都有明确 SSL EOF 原文，没有与 connect/read/total timeout 混淆，历史范围内 timeout 为 0。主机“至少一次解析成功”只按已有 HTTP 响应计算，地址返回另列；没有持久或本机 DNS 故障断言。
- 逐份额仍为 16 条 MIXED_TECHNICAL_FAILURES、8 条 OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE，全部失败主类保留；普通网页、目录、法规材料或跳转不等于当前精确份额直销申购状态可闭合。
- R3 冻结的 55 文件均未改，79 行业务状态保持 20/28/2/29，24 条目标仍 UNRESOLVED；SOURCE01、eligible/NAV 输入未改，SOURCE02 保持 PARTIAL/NOT_PASS。相对 R3 无已跟踪文件改动，新增文件均为本诊断前缀；HEAD 仍为 R3，未 push、未 merge。
- 19 项控制、源行/错误/哈希守恒及 CSV/JSON 逐值一致性通过。最终准确性判断同时来自独立原始正文复核，不仅依赖复用分类器的控制结果。

## 局限与解释边界

`method_not_allowed` 布尔字段仅记录 HTTP 405 响应状态的语义。8 次 405 正文实际显示安全策略拦截，Allow 均未记录；不能据此证明原 GET 不适合端点，更不能证明改成 POST 有效。本轮未尝试任何 method 或替代端点。

本审查限于保存的历史记录，未验证当前网站状态、DNS 地址来源、是否存在透明代理、拦截厂商或完整网络根因。明确安全策略拦截可作为 WAF/security 指标，但不能指定厂商或部署架构。高置信度指日志近因，并不等于底层完整归因。无可用正文的请求仍有内容判断局限；同主机其他产品响应只用于传输反证。零网络核查覆盖审查操作、脚本静态核查及重建网络审计钩子，并非操作系统全流量取证。

本次只写最终审查 JSON 和本 Markdown。冻结主体已满足准确性审查；主报告最终 RESULT/review 摘要和输出总哈希仍由实现者按冻结政策最终化，不得改变已审查的数据或冻结输入。
