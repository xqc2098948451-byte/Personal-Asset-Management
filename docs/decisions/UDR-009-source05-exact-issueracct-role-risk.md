# UDR-009 — SOURCE-05 issuerAcct 精确字段残余角色风险接受

Decision date: 2026-10-14。Authority: 用户 `USER DECISION — SOURCE-05 issuerAcct EXACT FIELD RISK EXCEPTION` 明确 `OPTION B APPROVED`；指定 starting main `6b88f1ff3bbb6604c34fddec688e9db114ee7fe1`。这是明确批准的最小风险处置，不是默认值、搜索结论或新的来源许可。

仅接受 `USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK`。正式编码、账户类型、认证用途仍 UNKNOWN；不得写成 PROVEN_PUBLIC_IDENTIFIER / PROVEN_NON_SENSITIVE_FIELD / PROVEN_ACCOUNT_TYPE / PROVEN_NON_AUTHENTICATION_FIELD。

唯一范围为 HTTPS `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`、POST、农行 `traderCode="0002"`、ACR-007 固定七字段请求、已受审 S05-REAL-OBSERVED-STRICT-v1 候选的同一精确结构、`$.cashBondList[].issuerAcct`、non-null STRING、`^[A-Za-z][0-9]{10}$`。不得迁移给其他端点、机构、路径、字段、类型、形状或未来 schema。日期只请求意图，不是返回行日期。

依据仅为同一完整 private raw 的全内容独立审查、未检出实际禁止材料、218行的精确形状、31公开发行主体组的强对应关系、受审公开材料中未观察认证使用、一次有界官方字典调查无正式定义；不把一体内关系称跨周期稳定性或形式安全证明。

先[ACR-010](../architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md)与对应最小IPCR：candidate→冻结diff→fresh独立安全review零实质→publication→普通integration。完成后才实施精确schema/security验证及合成正反fixtures，另经fresh独立安全review。仅该完整绑定成立的 K02 字段角色门禁允许风险例外；其他 K02、敏感值检测、unknown field/type/null/nesting 全部继续拒绝。

issuerAcct 不进入任何业务输出、身份匹配、join、source06富集、provenance业务字段、展示、计算或normalized tables，仅作为忽略的已验证transport/schema字段；不得将其值复制到fixtures/logs/chat。

Schema准入仍单独审查和发布；BodyStore仍NOT_ADMITTED且无raw自动搬移，现raw遵守ACR-009隔离规则。B只在治理与精确安全实现通过以后关闭S05-SEC-ROLE，不关闭业务、生产transport、留存或SOURCE-05，不能开始WU-017。TIME_ONLY_UNZONED保持，scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。SOURCE-02 V3/ACR-008/IPCR-005规则继承不变并继续独立工作。
