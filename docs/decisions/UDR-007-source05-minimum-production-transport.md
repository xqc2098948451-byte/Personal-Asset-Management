# UDR-007 — SOURCE-05 最小生产运输与证据变更授权

Decision date: `2026-10-14`（Asia/Shanghai）。Authority: 用户明确决定 `USER DECISION — SOURCE-05 MINIMUM PRODUCTION TRANSPORT CHANGE / APPROVED`。Decision: `USER_APPROVED_MINIMUM_ACR_IPCR_FORMATION_REVIEW_AND_PUBLICATION / NO_SOURCE_OR_IMPLEMENTATION_PASS`。

用户批准以 [已审查提案](../work-units/SOURCE05-minimum-transport-change-proposal-20261014.md)形成最小正式 ACR、对应 IPCR，fresh independent review 零实质问题后冻结/发布，不需要重复请求同一批准。仅允许固定匿名 read-query POST `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`、`traderCode="0002"`、一次明确 `quotationDate` 与固定七字段请求；日期参数只是 Shanghai business-date intent，不证明响应各行业务日期。精确边界由 [ACR-007](../architecture/changes/ACR-007-source05-minimum-production-transport.md)列明。

保持公网 DNS/SSRF、默认 TLS、无 redirect/auth/金融 Cookie/Token/持久 Cookie/ambient proxy、既有 PublicHTTP timeouts、2 MiB、5秒 host 间隔、每机会一次尝试及无 retry storm。完整生产响应原件必须先经严格JSON MIME、精确闭合schema、显式无敏感字段验证及独立review；未知schema/字段扩张 fail closed。截断hash不是完整body hash，closed projection不是raw。准入原件仍依 WU-012 private BodyStore与保护合同。

未批准 generic detail POST、整市场爬取、批量历史、其他机构、账户/金融登录、付费或认证渠道、安全弱化、scheduler activation、destructive cleanup、Release/Deployment/Gate8/Gate9。六券只作bootstrap/validation，不能作永久生产白名单。[UDR-005](UDR-005-chinabond-bounded-use.md)继续是有界私有非商业用户风险接受及剩余条款不确定性，不是来源明确许可。

ACR/IPCR发布后继续SOURCE-05必需语义评估：分母/per100、币种、请求日期与各行日期绑定、curTimeStr/时区、no-quote/suspended、多个真实正常周期及holiday/non-trading。不得从市场惯例推定。只有新的精确SOURCE-05 PASS与fresh independent review零实质问题后才能实施WU-017；该实现仍须targeted tests、独立code review、fresh complete backend regression及普通集成。现有其他SOURCE、已完成WU和冻结产品规则不因本决定改变。
