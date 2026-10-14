# BCR-002 — 官方快照范围与申购证据依据

Type: `BASELINE CHANGE REQUEST / DOCS ONLY`。Authority: 用户 2026-10-14 的 `CONTINUE EXECUTION — USER DECISION ALIGNMENT FOR SOURCE-02 / SOURCE-05`，决策 A/B 已明确批准候选、独立审查、零实质问题后普通发布及后续执行。旧 Product/Frontend V2 保留于本 Work 的 parent Git；本变更发布 Product/Frontend V3，生效以 BASELINE_MANIFEST 为准。

## 受影响规则与旧义

仅 EQ-003 / Business §3.2 / FE-03：旧 BCR-001 要求目录发布后的开放世界新增覆盖及当前正面申购证明。新规则以评估截止时最新适用的官方已发布基金/产品快照或官方权威集合为本 manifest 的完整性范围；无需证明发布之后任何地方均没有新基金。该快照内所有目标基金及所需精确份额向量仍必须解决，不能只取可访问子集或持仓。

记录 official source identity、official publication/version date、assessment cutoff、discovery method、manifest version。以后官方新增基金、份额、更名、联接关系等进入新的 manifest revision；不改已接受版本及历史。官方快照日期与评估截止分别记录，不把访问时刻冒充发布日。

## 资格与证据依据

逐份额记录 eligibility 与 evidence_basis；两种可申购状态均可纳入业务池，证据强度不得混同：

- `CURRENTLY_AVAILABLE / OFFICIAL_CURRENT_POSITIVE`：管理人当前官方网页或法律文件明确开放申购、正限额或其他正面可购状态。
- `CURRENTLY_AVAILABLE / NO_CURRENT_RESTRICTION_PUBLISHED`：有此前该精确份额对大陆个人开放管理人自身直销的官方证据；当前官方来源成功完成有界检查，未见后来全面暂停、关闭个人直销、零申购、份额终止、机构专属或其他明示禁止，且无当前官方冲突。
- `TEMPORARY_CURRENT_EXCLUSION`：底层大陆个人管理人直销资格成立，但管理人官方证据明确当前全面暂停或不可新增申购。
- `INELIGIBLE`：官方证据明确机构专属、场内 ETF、非管理人直销、错误 benchmark/产品或其他资格失败；没有证据不能归入此类。
- `UNRESOLVED`：必要身份、个人直销、当前检查证据不足或冲突。

使用无后来限制规则前必须分别证明精确身份、class、currency、S&P500/Nasdaq100 benchmark 或 feeder/target 关系及该精确份额此前大陆个人管理人自身直销资格。当前检查必须实际可访问并完成；DNS/TLS/WAF、文件不可访问、身份未决或官方文档冲突均保持 UNRESOLVED。有限关键词未命中不能替代成功且足够覆盖相关当前官方公告/产品/法律来源的检查。记录最后正面官方证据日期、检查截止、检查来源、是否有显式当前正面证据、是否使用无限制规则，以及冲突/限制。

## 前端、API 与业务边界

UI/API/evidence 显式披露 evidence_basis；推荐分别显示“可申购 · 官网当前已确认”和“可申购 · 官网未见限购/暂停公告”。第二类不得冒充管理人当前正面确认；不向客户显示内部 SOURCE ID。限额很低但大于零仍可入池，记录实际范围/金额；已知全面暂停不得被无限制规则覆盖。

第三方代销排除、管理人自身直销、两指数范围、当前持仓/定投独立、执行约束不改 Strategy、无自动交易/账户访问/自动换基金均不变。来源条款、recurring-use、retention/pins 与来源 PASS 独立；用户决策不是来源明示生产复用许可。

## 对齐与执行顺序

Product/Frontend V3 Work → exact frozen diff → fresh 独立零实质审查 → metadata-only Publication → 普通 main 集成/远端核验。然后分别 ACR-008 / Architecture V9、IPCR-005 / Plan V6 对齐来源准入及 SOURCE-02/WU-014/WU-016 验收，各自独立 Work/Review/Publication。只在全部相关治理已发布后从 reviewed v9/82行继续，保留旧证据。

SOURCE-02 PASS 仍要求快照范围全目标/精确向量解决、关系成立、状态分类及版本信息完整、来源使用边界准入，且 fresh 独立审查零实质问题。未齐则 NOT_PASS；不得让已被本变更替代的开放世界完整性要求继续阻断。SOURCE-02 PASS 后依次 WU-014、WU-016，各自 targeted → 独立 code review → fresh complete backend regression → 普通集成。WU-020 DAG、WU-031..038 formal Figma HOLD、scheduler/cleanup/Release/Deployment/Gate8/Gate9不变。本 BCR 无 runtime 变更，不重跑 backend full。
