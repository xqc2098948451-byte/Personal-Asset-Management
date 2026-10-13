# IPCR-003 — WU-017 / SOURCE-05 ChinaBond 来源角色对齐

Type: `IMPLEMENTATION PLAN CHANGE / DOCS ONLY`。Authority: Product V2 / Frontend V2 / [ACR-006](../../architecture/changes/ACR-006-chinabond-abc-source-role.md) / Architecture V7。Plan V4 的精确 Work SHA、独立 review、publication/main 集成状态由 IMPLEMENTATION_MANIFEST 记录；本正文不提前宣称已通过。

## 最小责任变更

Plan V3 的 WU-017 security 只允许农行已审核匿名渠道。V4 对齐新架构：ChinaBond 专业市场源是农业银行公开双边报价主候选；ABC 官网在安全可访问时 fallback/cross-check。WU-017继续农行11核心字段、投资者buy/sell、client sell估值、单侧availability/冲突/原日期/retention保护，精确provider与quote institution及字段provenance独立。SOURCE-06/WU-018继续实际相关债券的合同字段组合；静态合同与报价时间/单位不混，缺精确conventions对应指标NOT_EVALUATED，冻结五类别验收不变。

SOURCE-05仍须机构绑定、投资者侧向、full-price、price denominator/face unit、币种、source business date/time、normal cycles/休市及safe freshness。curTimeStr TIME_ONLY_UNZONED不得造date/zone；官方query semantics证实请求报价日期与每返回行业务日期绑定并经独立review后才可使用，时区另须证明。provider yield不冒称农行官方YTM，calculated值不补源字段。

## 生产与调度前置

UDR-005为有界用户风险接受，terms evidence仍UNRESOLVED；明确禁止用途必须停收。现ACR-002/003/004 POST仍手工隔离assessment-only，本IPCR不把它转production。未来production transport/evidence如需冻结合同变更另ACR；source/adapter与前置WU实际approved后才可能启用UDR-006的08–19每小时最多12机会/适用scope。只收集bounded relevant universe，保留backoff/no bursts/no retry storms，runtime观察metadata与后续减频分析由source adapters及WU-020实现，当前schedule DISABLED。

production adapter集成前须相关targeted tests及完整backend regression实际PASS，再独立review/普通集成。历史interrupted full regression继续INTERRUPTED / NOT PASS，只有新的完整run实际通过后才能新增PASS证据，不能回写旧run。

## 不变量与文件范围

只修改计划README、WORK_UNITS中WU-017与authority说明、LOCAL_ACCEPTANCE_PLAN中SOURCE-05及authority说明，新增本IPCR。44个WU、73个唯一primary mapping、100条direct DAG edges和Gate1→9完全不变；DAG/REQUIREMENT_MAPPING不修改。Plan V3旧10正文由immutable Git保留，V4为11正文（3 changed、1 new、7 inherited），两阶段Work/Publication提交并独立review。

BCR-001/ACR-005/IPCR-002及Product/FrontendV2的直销基金规则不重开；SOURCE-01 NAV、SOURCE-02完整性、SOURCE-03可选T2/条件FX不受影响。无production adapter、迁移、runtime/schedule实现或source registry写入，无SOURCE/release/Gate8/Gate9晋升，production cleanup仍DISABLED。
