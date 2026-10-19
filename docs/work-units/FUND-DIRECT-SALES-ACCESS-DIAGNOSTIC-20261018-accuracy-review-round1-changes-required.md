# Fresh Independent Accuracy Review

审查结论：**CHANGES_REQUIRED**。审查人：Codex 独立子代理 `/root/offline_access_fresh_review`；未参与被审诊断实现。审查日期：2026-10-18。

本次审查针对冻结清单 `FUND-DIRECT-SALES-ACCESS-DIAGNOSTIC-20261018-review-input-sha256.json`，SHA256 为 `1de5fb61da02d1b22b666c3dbd18bbaf916122158ad5369237e712f6efebcaff`。清单中的 11 个文件及 requests/shares/hosts/managers 四类数据的 canonical SHA256 均核验通过；允许的离线重建、验证完成后仍逐字节一致。

## 必须修正：遗漏中文明确安全策略拦截证据

分类器只匹配英文或供应商标识，遗漏了 2 次 HTTP 403 和 8 次 HTTP 405 的原始响应体中的明确中文安全策略拒绝信息：

> 您的访问请求可能对网站造成安全威胁，请求已被阻断。
>
> 您的请求可能存在威胁，已被拦截！
>
> 如存在错误拦截，请联系网站管理员并提供 Event ID

这符合用户指令第 9 节所举 `access denied by security policy` 的语义。该判断来自正文，绝非由 403/405 状态码推断。应保留 `HTTP_403`、`HTTP_405` 主分类，同时将这 10 次请求的独立 `waf_indicator` 改为 `EXPLICIT`，附上正文证据。可认定安全策略拦截，但不能据此指定 WAF 厂商或完整部署架构。

| 历史阶段 | 请求 ID | 状态码 |
|---|---|---:|
| SHARE_VECTOR_R1_RETAINED | A0014、A0036、A0037 | 405 |
| SHARE_VECTOR_R2 | R0163 | 403 |
| SHARE_VECTOR_R3 | T0011 | 405 |
| SHARE_VECTOR_R4 | V0014 | 403 |
| PHASE_B_INITIAL | B0012 | 405 |
| PHASE_B_R2 | C0040 | 405 |
| PHASE_B_R3 | D0005、D0006 | 405 |

独立显式安全策略/WAF 指标合计应由 **3 改为 13**；天弘 3 次不变，广发增加 8 次，宝盈增加 2 次。应同步修正请求、份额、主机、管理人和汇总中的派生指标；广发及宝盈的 `explicit_waf_supported` 应为 `YES`。主 HTTP 分类计数、DNS 统计及当前 16/8 份额主阻断分组无需因此改变。验证需增加中文 403/405 正例，并保留普通 403/405 不自动认定 WAF 的反例。

具体源文件物理行、原始 body 路径和哈希已保存在本审查 JSON 的 `findings[0].affected_requests`。

## 已通过的独立核查

- 全程仅执行本地文件读取和 Git 只读操作；未执行 fetch、解析查询、HTTP、浏览器或搜索。离线重建在网络审计拒绝钩子下运行，未出现网络事件。开头 fetch 与后文禁网冲突时遵守 `NEW_NETWORK_REQUESTS=0` 是正确处理；`origin/main` 仅是未刷新的本地缓存引用。
- R3 原 CSV 的 `unresolved_reason` 是说明文本，字面匹配为 0；真实枚举列 `primary_unresolved_reason` 与 `eligibility=UNRESOLVED` 联合筛选，得到 24 条精确份额、5 家管理人。显式披露 schema 映射且未修改上游，是合理解释。
- 独立读取 10 份历史 JSONL，包括 R1 reference、share-vector R2/R3/R4/R5、管理人官网、EID、Phase B 初始/R2/R3。按实际 LF 分行，事件 START/COMPLETED 合并，再按 URL、开始时间、form 去重；6678 条候选尝试记录经范围筛选得到 261 次。193 次用于份额/管理人分析，68 次只作为同主机传输反证，覆盖份额列表为空。
- 261 次主分类独立复算一致：SUCCESS_HTTP 231、TLS 7、403 2、405 8、显式挑战主类 3、协议错误 1、UNKNOWN 9；其余类别为 0。HTTP 正常 3xx 有 14 次，并不构成重定向失败或业务可用证明。
- 145 个实际 raw 文件哈希全部核验；对应 165 条请求含已保存的 body 文件，其中 4 个是零字节跳转正文。其余 96 次没有当前可用的原始 body，不能从 HTTP metadata 补猜正文或 WAF。
- 全部 9 个 UNKNOWN 均为 `AssertionError: NON_PUBLIC_DNS`，有已返回的 198.18.x 地址。仅阅读历史采集器源码确认其在 `getaddrinfo` 返回后因 `is_global` 断言拒绝，HTTP 前中止。用户枚举缺少该类型时，保留 UNKNOWN 并明确 `NON_PUBLIC_DNS_ADDRESS_PREFLIGHT_REJECTION` 子类型及高置信近因是合理的；不代表全部日志不足，也不代表地址异常的来源已查明。
- 真正 DNS 解析失败请求 0、涉及主机 0、涉及份额 0、仅 DNS 0、混合 DNS 0、无 DNS 24；地址预检拒绝另外涉及 22 条份额。`LOCAL_DNS_CONFIGURATION_PROBLEM=NOT_PROVEN` 正确。`DOES_NOT_SUPPORT_DNS_AS_PRIMARY_CAUSE` 只有在 DNS 明确定义为解析失败并同时披露上述预检现象的前提下成立；当前报告已披露此区别。
- 403/405、TLS、协议断连和 timeout 没有混作解析失败。7 次 TLS 均有明确 SSL EOF 原文；历史范围没有 timeout。所有 HTTP 405 都排除同请求 DNS 失败，已有 Allow 字段按原记录保留；HTTP 405 本身不足以证明更换 method 可解决该安全策略拦截。
- 主机“至少一次解析成功”只依据已有 HTTP 响应；仅返回地址的情形另列 `DNS_ANSWER_RETURNED_AT_LEAST_ONCE`，没有推断 persistent/local DNS 故障。没有把其他产品的业务结果借给 24 条目标。
- 逐份额主阻断为 16 条 MIXED_TECHNICAL_FAILURES、8 条 OFFICIAL_PATH_RETURNED_BUT_CONTENT_UNUSABLE，全部观察到的失败主类保留。易方达 8 条仍存在当前字段/精确份额绑定缺口，历史 HTML/法定材料返回不等于当前直销申购可闭合。
- R3 冻结的 55 个文件均未改，79 行状态保持 20/28/2/29；24 条仍 UNRESOLVED。SOURCE01 哈希、eligible/NAV 输入均与 R3 一致，SOURCE02 保持 PARTIAL/NOT_PASS。Git 相对 R3 无已跟踪文件改动，新增文件均为本诊断前缀；HEAD 仍为 R3，未 push、未 merge。
- 原 `verify.py` 的 17 项语义控制通过，`build.py` 与 `verify.py` 重跑后冻结字节未变。但它们复用分类器，不能替代独立正文审查；中文安全拒绝遗漏正是现有控制未覆盖的情形。

## 审查局限

本审查只能说明当前仓库保存的历史轨迹；未重试任一网络路径，无法确定当前网站状态、DNS 地址来源、是否存在透明代理、WAF 厂商或可行替代 method。高置信度描述的是已保存状态/异常的近因，不是完整底层根因。未保存正文的请求存在内容可用性限制。网络零请求核查覆盖本审查调用、被审脚本静态检查及重建审计钩子，并非操作系统或全网流量取证。

本次仅写审查 JSON 和本 Markdown；必须修正项交由实现者处理，并重新冻结后复审。此版不能宣告整体准确性审查 PASS。
