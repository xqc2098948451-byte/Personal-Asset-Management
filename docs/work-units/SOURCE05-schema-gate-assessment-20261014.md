# SOURCE-05：真实响应准入检查停止于安全规则

本轮起点 main `e8ba5a52df7791e72fe6adc1140ad8f94a6081e5`，Product/Frontend V2、Architecture V8、Plan V5保持已发布。结论为 **SOURCE-05 NOT_PASS / WU-017 NOT_IMPLEMENTED**。本记录不重复申请同一端点权限，不修改冻结正文，不发布生产 adapter、schema 或 transport。

## 一次真实请求及原件状态

先形成仓库外部、有界的临时 assessment transport，经过独立离线审查后才执行一次固定农行0002、七字段、quotationDate=2026-10-14的匿名quote POST。没有detail POST、第二次尝试、其他机构、历史区间、生产调度或金融账户访问。started `2026-10-14T05:50:51.848072+00:00`，completed `2026-10-14T05:50:57.879068+00:00`。

实际HTTP200、严格JSON MIME、identity编码、完整282912字节。只动态解析当次固定host并验证全部地址、向当次一个已验证numeric sockaddr连接一次；TLS握手前后peer及原host TLS校验均完成。已验证DNS地址111.205.80.185是执行metadata，不是硬编码连接配置。完整接收字节hash为 `d0805f6c7f4c3d21f8e0928ff9f908ac090aea35185babab1b0a8a442437faf4`，与05:14旧采样metadata相同。该hash只为执行metadata：**完整响应未留存，不能独立重放或重算其原件hash**；不把新请求、相同hash或synthetic fixtures当新正常publication cycle。

内存检查返回闭合错误枚举 `SENSITIVE_CONTENT`。这是保守敏感字段/内容检测规则的命中结果；未知字段名和值均未输出，不据此断言上游含真实金融账号、Cookie或Token，也没有证明完整body无敏感内容。按用户停止规则，**本次SOURCE-05响应准入工作已经停止，没有重试或为取得数据放宽规则**。没有落盘raw、过滤raw或六券projection；BodyStore写入、accepted quote、完整计算输入、QuantLib调用与新用户持仓均为0。

实际记录：`D:/Asset Manage/continuation-evidence/source05-wave2-schema-20261014/genuine-schema-inspection.json`，SHA256 `177d63faa72119c76c9fdd57d078677a71739b32892965d7964d99dc606c6773`。metadata内transport阶段的EPHEMERAL_ONLY是当时内存状态，最终body_retention为NOT_RETAINED；没有accepted RawMarketEvidence原件。

## 精确schema状态与独立检查

`S05-PAGE-FIELDS-CANDIDATE-v1-NOT-ADMITTED`只采用既已保全官方页面renderer的cash10/newIssue13字段作为严格候选检查，不宣称完整服务端schema。完整JSON必须先满足大小、单个严格application/json及可选UTF-8 charset、合法JSON/无重复key/非有限数、明确敏感规则和精确字段/type/value检查；未知schema不落盘。任何候选shape匹配也仍返回body_admission=false，不能绕过具体schema独立审查而保存完整原件。本次在敏感规则阶段已拒绝，故不能声称已闭合生产schema、未知字段范围或无敏感证明。

第一次独立审查发现极端JSON数字指数引起Decimal InvalidOperation未被关闭捕获，FAIL/1 material；真实网络当时未执行。按复现→新增正负指数红测试→最小DecimalException捕获修复处理，旧源码快照、FAIL回执与失败日志保留。修复后的新精确五文件fresh review为PASS/0 material，独立实际75 PASS（44 transport、16 schema、15新增独立probes），之后才执行上述真实请求。它只批准本次外部assessment安全性，不批准raw留存、生产schema/transport、SOURCE或WU。

| 独立回执 | SHA256 |
| --- | --- |
| `D:/Asset Manage/continuation-evidence/independent-source05-wave2-external-probe-review-20261014.json`（历史FAIL） | `4b88b457829ff182ea86d88daec0423c6e8272e5166fb7cfac78804ab8264c20` |
| `D:/Asset Manage/continuation-evidence/independent-source05-wave2-external-probe-review-20261014-v2.json`（精确修复后PASS） | `31b5f9647a22a13ed919dd981bb4a946c384c6c6d175a31b125b745bc7ca2fd4` |

## 连接路径结论及剩余必需项

现有仓库PublicHTTP和legacy assessment仍是DNS预检后HTTPX/httpcore再次解析，不具备socket绑定；retries=0也不证明stdlib内部只有一次TCP地址尝试。本轮外部候选使用已安装httpcore公开NetworkBackend/ConnectionPool接口：全地址公网单播检查、单个numeric sockaddr连接、发送前及TLS后peer验证、原host SNI/default TLS、无proxy/auth/cookie处理器、无redirect/fallback/retry、严格原始identity流2MiB、Timeout(10,connect=5)、固定机会消费及完成后至少5秒host锁。

这一真实单次连接和离线probes是具体外部候选证据，**不是已集成生产运输准入**。同步OS DNS不能由connect timeout中途取消；候选扣除DNS耗时并在预算耗尽后禁止连接，不声称卡死解析能5秒返回。候选ledger只覆盖自身实例/进程，不覆盖现有PublicHTTP；本轮没有其他ChinaBond网络helper并发，未来生产仍须审查统一host预算。审计与源码hash：`D:/Asset Manage/continuation-evidence/source05-wave2-transport-audit-20261014/audit-manifest.json`，具体行号及限制见同目录READ_ONLY_AUDIT.md。

以下仍全部必需，未降为可选：报价分母/per100、准确币种、请求quotationDate到每返回行业务日期的来源保证、curTimeStr准确含义/时区、no-quote/单侧/暂停/陈旧回传行为、多个真正正常发布周期、holiday/non-trading行为，以及完整闭合schema/明确无敏感证明/具体生产transport准入。既有provider=ChinaBond、农行0002、投资者buy→sellDirtyPrice/sell→buyDirtyPrice及页面full-price证据维持原assessment角色，不因本次请求重新晋升。

精确矩阵：[SOURCE05-schema-gate-criteria-20261014.json](SOURCE05-schema-gate-criteria-20261014.json)。恢复此响应准入路径前仍需取得可审查的实际完整schema与安全分类依据，不能通过放宽未知字段、将projection冒称raw、或反复请求同一body解决。SOURCE-02独立路径继续；WU-017仅在SOURCE-05精确PASS及新独立零实质审查后实施。

本轮无仓库运行代码变化；backend tree仍 `b98b44f2904151f0aee7996c995145a5fd7147e9`。1740 PASS是此前相同tree的真实全量证据，本轮没有重跑或声称新全量测试。UDR-005仍USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY，非来源明确许可。scheduler/cleanup DISABLED；Release/Deployment/Gate8/Gate9/server authorization未声称。
