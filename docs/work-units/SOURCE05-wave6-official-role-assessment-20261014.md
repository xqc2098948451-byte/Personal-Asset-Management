# SOURCE-05 第六波官方 issuerAcct 角色调查与最小治理提案

结论：**正式 public issuer role 证明未找到；K02 保持阻断；SOURCE05 NOT_PASS。** 本记录是 docs-only 作者证据，尚待 fresh exact-SHA 独立复核；不更改冻结正文、schema、运行时或 BodyStore。

起点 `9556d92453e330ed4cf5832e73fbf70f4bd8b587`，治理模式 MANUAL_GIT_GOVERNANCE。使用既有完整结构/上下文审查，没有读取或复制 private raw。唯一原文仍为 269317 bytes / SHA256 `b58bd5aeb4023af46a54c8a97f9e0bb7b72a8d8de4139c9a9bcb854d8d571a07`；218×55，唯一实际 K02 路径 `$.cashBondList[].issuerAcct`。本体中 218 个 11 字符、letter+10digits 标识对应 31 公开发行主体组，未发现实际禁止材料。这是本体内上下文推论，不是正式字典或跨周期稳定性证明。

本次只沿既有 [官方 quote HTML](https://www.chinabond.com.cn/xxwsy/gtyw/gtyw_ltszq/ltszq_xqbj/) 的真实引用：7 个 script、3 个公共导航片段、柜台流通式债券父页；再由父页真实 href 读取“业务规则”和“常见问题”，总计 **13 GET / 13 HTTP200 完整静态原件**，quote/detail/其他业务 API 0。所有请求采用既有受审 numeric socket 边界：全 DNS 公网、peer/TLS、connect5/read10/wall30、完成后 host≥5秒、2MiB、无 redirect/proxy/auth/cookies/retry。未访问 login fragment 或执行 JS。新静态来源全部原字节 hash/URL/path/MIME/采集时刻及逐文件 term counts 在[机器记录](SOURCE05-wave6-official-role-assessment-20261014.json)所引用的外部 inventory；本次没有网页检索工具内部 HTTP 数的推断。

已取得的 13 份原件和既有 quote HTML 均未出现 `issuerAcct` 正式角色映射；7 脚本属于通用页面、日期/日历、cookie、弹层和 loading 工具，没有该 cash quote 模型定义。通用 common.js 含站点登录/退出代码，仅被静态阅读，不能把其站点认证用途关联给未出现的 issuerAcct。“业务规则”页仅列两份储蓄国债（电子式）旧文件（第391/408行），产品不适用，未继续请求；“常见问题”可见列表空（第374–387行），没有契约正文。没有猜 Swagger/字典/API 路径，也没有递归抓取。**未找到仅表示这组精确字节内未找到，不证明官方定义不存在。** 本波到此结束。

| 未闭合项 | 分类 | 当前处置 |
| --- | --- | --- |
| S05-SEC-ROLE：exact issuerAcct 角色或正式受控风险处置 | REQUIRED_BLOCKING | 正式编码/账户类型/authentication UNKNOWN；K02 阻断 |
| S05-SEC-SCHEMA：严格 schema 生产准入与新的独立安全复核 | REQUIRED_BLOCKING | `S05-REAL-OBSERVED-STRICT-v1-NOT-ADMITTED`，NOT_ADMITTED |
| S05-SEC-RETENTION：精确留存/BodyStore 合同及 validator 复核 | REQUIRED_BLOCKING | NO / 本波复制和写入0；schema不自动授予BodyStore |

最小可审阅决策为以下两项，本包没有选择 B：

- **A（当前默认）**：保留 issuerAcct K02-blocking，SOURCE05 继续 NOT_PASS，不改安全合同。
- **B（待用户和治理批准的提案）**：仅对 `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`、POST、农行 `0002`、固定七请求字段、精确 `S05-REAL-OBSERVED-STRICT-v1-NOT-ADMITTED` 及 `$.cashBondList[].issuerAcct` 接受尚未正式定义的残余角色风险；形状限 `^[A-Za-z][0-9]{10}$`，不接收新 schema/type/null/嵌套/field/机构变体。依据是已有全体 private review、未检出实际禁止材料、本体内31公开主体的一一关系，以及本 quote render/static 中未观察到该字段认证用途。排除 issuerAcct 的所有业务输出/计算/展示/身份匹配。所有其他 K02 及所有敏感值/credential 检查仍拒绝，包含此精确字段中的敏感内容。

B 需要用户明确选择/精确风险接受，按 GOV-03 新 docs-only Architecture/security 与 Plan 对齐、fresh 独立复核、publication/普通集成，再单独实施字段修正和正反安全 fixtures；留存合同另审。**B 不宣称该字段已证明非敏感，也不自动准入 schema/BodyStore/SOURCE/WU017。** 当前 ACR-009 明确“既有全局K02不由本ACR修改”，因此不能将 B 静默实施。其他全部业务阻断保持，调查不延长为无限搜索。

完整机器证据见 [role assessment](SOURCE05-wave6-official-role-assessment-20261014.json)。本波 53 冻结正文逐项 blob 匹配；backend/frontend/.gpt-codex 不改，无 full backend 回归。scheduler/cleanup DISABLED、Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED。
