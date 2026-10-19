# IPCR-014 — SOURCE-05 normalized quote semantics

Status: CANDIDATE / NOT PUBLISHED. Target: `IMPLEMENTATION_PLAN_V15`; published predecessor: `IMPLEMENTATION_PLAN_V14`. Authority: [BCR-007 / Product V7](../../changes/BCR-007-source05-derived-ytm-and-quote-semantics.md)、[ACR-017 / Architecture V18](../../architecture/changes/ACR-017-source05-normalized-quote-semantics.md)。FRONTEND_BASELINE_V4 原正文继承。Base main: `469b0c87d674d949cc3761e620cc62cff4dcbaaf`.

## 1. Only WU-017 contract

仅修订 [WU-017](../WORK_UNITS.md#wu-017) 的输入、输出和未来验收；其直接 predecessor **仍且仅 WU-012**。44 WU、100 direct DAG edges、79 Requirement IDs/primary owner 不变；其余43个 WU section、DEPENDENCY_GRAPH、REQUIREMENT_MAPPING 原字节不动。WU-018 accepted 数据为运行时可选富集/计算输入，不新增 dependency；没有合同就保留 quote、maturity=null、YTM NOT_EVALUATED。既有 WU-010 计算能力及 WU-018 SOURCE-06 角色不重写，WU-017 不复制金融算法。

## 2. 实现合同（未来，非本次实施）

adapter 在经准入 transport / strict validator / 必要 BodyStore 后发布 immutable accepted normalized BondQuoteSnapshot/等价合同；adapter 外不依赖 endpoint JSON。11字段与 provenance 遵 BCR-007，价格方向 sellDirtyPrice=客户买入、buyDirtyPrice=客户卖出。两侧 availability/date/provenance 独立，金融合同缺失不删除安全有效 quote。

每侧 YTM 消费其 full price、同券 exact accepted BondConventionsRevision 与既有经验证 solver；显式检查 ACR-017 §4 全部 mandatory inputs/单位/settlement context，未知/冲突/unsupported/solver failure 返回 null + NOT_EVALUATED/reason。至少输出 ytm_value、ytm_origin=SYSTEM_CALCULATED、quote_source_id、quote_date、quote_side、price_basis、price_value、bond_contract_revision_id、calculation_convention_version、calculated_at。dated listing fact 不自动升级金融合同；无 current-yield 替代。

日期必须 ACR-017 §3 五项 AND，保存同次 query/UI/XHR binding 与 strict validation evidence；raw quotationDate/quotationDateStr 保持 NULL，normalized basis=VALIDATED_RESULT_SET_CONTEXT。timestamp 另须严格有效 HH:MM:SS + 有效 Owner Asia/Shanghai/+08 policy，保留 raw time/date/policy，OFFICIAL_SOURCE_TIMEZONE_CLAIM=NO。日期失败不发布 dated quote/不推进 success data date；保留 last accepted 原值。timezone 失败只阻止依赖该 timestamp 的计算，不伪造其余字段。

使用有版本/as-of 的 bounded ChinaBond calendar；只影响 business/rest、freshness、expected new quote。空结果/异常不造0/新行/新日期，不由缺行推停牌；suspension UNKNOWN_UNLESS_SOURCE_EXPLICIT。单侧不补齐，新侧不得覆盖另一侧旧值；保留 last accepted side/date/source 与 fallback provenance，freshness 按原规则判定，缺可靠条件为 NOT_EVALUATED，从无 accepted 才 MISSING；沿用现有 semantic key/GC/pin 保护。

单侧 synthetic normalized-input fixtures 不扩大当前 strict-v1 的 price STRING-only wire schema；未经独立准入的 null/type/新增字段变体仍整响应拒绝。SOURCE05 exact PASS 仍为实现 gate；本次没有 runtime 测试结果或新 I/O 准入。

## 3. Future tests / acceptance matrix

| 测试组 | 最低正反例与断言 |
| --- | --- |
| identity / observed / direction | 五类与新 code 非六券白名单；7 observed字段；ABC逐行绑定；sellDirtyPrice仅client buy，buyDirtyPrice仅client sell，distinct价格可检测反转；单位/币种冲突不发布错误值 |
| maturity / contracts | 同券 accepted maturity富集；bondMaturityStr只original tenor；缺合同/错券/冲突/dated-only不够时 maturity或相关YTM null/reason，安全有效quote仍在 |
| buy and sell YTM | 独立两侧full-price输入+完整精确revision，既有solver验证预期值；缺每类mandatory input、unsupported/求解失败分别NOT_EVALUATED；provenance逐项含revision/side/price/convention/time；不可称官方YTM |
| result-set date | 五项全满足才规范化；分别缺项、标题不符、非唯一日期、错XHR、复用旧标题、冲突/未来日、schema失败时fail closed；row quotationDate/quotationDateStr始终NULL，禁止ROW_FIELD_DATE |
| timezone | Owner policy有效+严格合法HH:MM:SS构造+08 timestamp；非法时分秒/不完整/带杂串/无policy或撤销时null/reason；保留raw/date/basis，不声称official |
| calendar / no new quote | 16/19正常日、18官方休及空结果；calendar未知不猜；两个normal cycles的bounded closure不等于永久保证；query context与quote date分开，不造行/0/date |
| independent sides | abstract normalized fixtures分别两侧、仅buy、仅sell、两侧皆无；不复制/中间价/成本/推导；真实wire null未获批准仍validator拒绝，不能靠fixture扩大schema |
| suspension | 无row/空集仅NO_CURRENT_NEW_QUOTE；无明确已准入source标志为UNKNOWN；明确标志才能解释，unknown字段仍拒绝 |
| fallback / freshness / protection | 空集/fetch failure/单侧新值保持各key旧price/date/side/source；FRESH/STALE按原规则及未知NE；旧日期不刷新，从无accepted才MISSING；conflict/pin/GC与C/F旧值保护回归 |
| inherited security / integration | fixed endpoint/POST/0002/exact7fields、TLS/DNS/peer、anonymous/no auth/cookies/proxy、budgets/2MiB/retryredirect、issuerAcct不进业务、unknown schema全拒；transport/BodyStore独立准入；targeted→fresh code review→fresh full backend→普通integration |

真实来源 checkpoint 与 synthetic fixture 分开；已批准 bounded 证据可满足 V1 calendar/两正常日期/rest 语义，不继续寻找真实单侧或无限holiday样本。future source fetch 仍须逐响应安全及日期验证。生产transport/BodyStore未准入不因本次治理改变。

## 4. Candidate checks / review / stop

本轮只做 docs validation：git diff --check；稳定ID79、WU44、direct edges100；43未改WU section及graph/mapping、frontend、manifests、DEVELOPMENT_STATUS 与 base blob一致；runtime tree不变，completed仍21/44。无 backend full regression 需求，也不继承旧测试冒充新测试。

同一最终 exact candidate HEAD 的 Product/business、Architecture/security、Implementation/DAG 三类 fresh独立review均须PASS/0 material findings；若修正文档必须正常新commit并对最终HEAD重新确认，不以旧HEAD的PASS替代。review结果作为仓库外回执绑定exact HEAD，不写未来自引用SHA。本轮即使全PASS也不publication。

SOURCE02/SOURCE04、WU-014及已集成WU-016保持最新状态；WU-017 NOT_IMPLEMENTED、WU-020 NOT_ELIGIBLE、scheduler/cleanup DISABLED、completed21/44。旧phase文本只保留历史，不能重置当前已集成状态。`SOURCE05_BUSINESS_SEMANTICS=READY_FOR_FRESH_REVIEW`；`PRODUCTION_TRANSPORT_STATUS=NOT_ADMITTED`、`BODYSTORE_STATUS=NOT_ADMITTED`，无SOURCE05 PASS。最终 `RETURN_TO_OWNER_FOR_SOURCE05_GOVERNANCE_PUBLICATION_DECISION`，不启动下一工程动作。
