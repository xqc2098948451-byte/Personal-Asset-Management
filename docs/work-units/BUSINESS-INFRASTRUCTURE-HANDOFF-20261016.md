# BUSINESS CLOSURE WAVE2 — 下一阶段业务输入合同

Base `4cc99760f171072368fcfbf7fe246827939eff7e`。本版前瞻更新[上一业务handoff](BUSINESS-INFRASTRUCTURE-HANDOFF-20261015.md)，保留旧受审正文与当时结论。这里只定义业务数据/状态/证据输入输出，不创建新的transport实现或设计root。作者候选待fresh exact-Work独立准确性审查，后续publication index绑定受审结果。

**FUND_BUSINESS=PARTIAL；BOND_BUSINESS=PARTIAL；INFRASTRUCTURE_PHASE=NOT_READY。** 本轮完成业务材料、审查、普通文档集成和A–O后STOP；不因合同清晰而启动实现。

## 基金：可重复发现与完整性合同

CSRC固定索引继续只作14,170主码universe anchor，cutoff2026-06-30、official issue2026-07-19、web generated/PubDate2026-08-22 19:47:19分别保留；不补网页时区。EID是法律身份/类型/目标/ETF关系/份额/币种/披露/NAV与变更的主要官方来源；管理人官方来源负责精确个人自身直销和current条件。来源角色不重选。

最新[基金wave2包](FUND-BUSINESS-WAVE2-20261016.json)审计公开页面、JS、身份/披露query合同、fullname索引与XBRL路径，并独立运行known39 positive recall、35negative controls和old308对账。`39/39 recall`是方法必要控制，不是全体完整性证明；禁止手工补回后称完整。标题/简称/当前全名命中仍仅候选，法律目标关系另判。

完整性验收必须固定14,170 → 官方代码级corpus/index → target-sensitive方法 → known39全召回 → 法律目标分类 → 无能隐藏target的未覆盖类。方法必须处理名称不含指数、仅target ETF code、历史改名/转换、parent/share区别、listed ETF与feeder分离及报告省略；当前名称库存无命中不能直接NON_TARGET。

`CompleteTargetUniverse`和`RequiredShareUniverse`继续未获完整证明：SP500/NASDAQ100/total完整counts为UNKNOWN，39/78只为已证明子集。新公开机制审计不能把未读法律正文自动排除。完整份额在target后展开，不能靠中报表/auto-complete推完整class历史；11个旧USD代码未重列不撤销旧受审法律身份。

| 输入/输出 | 必需字段与拒绝边界 |
| --- | --- |
| UniverseAnchor / CandidateCoverage | fixed codes/source/version/original hash/cutoff/独立日期；实际公开query字段、条件、全部分页、exact join、正负控制、对账、未覆盖类和理由；无完整证明不发布完整manifest。 |
| TargetRelation | 主码、法律全名/管理人、QDII法律属性证据、SP500或NASDAQ100直接跟踪/明确target ETF/feeder链、文档版本/hash/页行、cutoff有效性。名称相似或benchmark引用不判target。 |
| RequiredShare | parent/share code、class、currency、currency_form、OTC/listed、creation/addition/conversion/rename/effective interval、cutoff applicability、manager/target relation、法律证据。post-cutoff份额进入未来revision，ETF不制造OTC sibling。 |
| Availability | exact身份/class/currency/target、大陆个人和manager-own-direct前置、成功current检查范围/as-of、最后正面、后来限制/冲突、eligibility/evidence_basis分开。低正限额仍可购，全暂停temporary；访问失败/空模板/冲突不能当absence。 |
| NAV | exact share/class/currency、有限正Decimal unit NAV、真实nav_date、适用时published_at、独立fetched_at、source/version/正常披露周期/calendar/provenance。未知时区不补；HTTP200或重抓旧净值不推进数据日期。 |
| Fund snapshot candidate | scope manifest/目标份额及状态完整性/日期向量/contract/source/adapter版本/validation/provenance。PARTIAL/MISSING/CONFLICT不能覆盖最后接受的完整版本。 |

本轮未重新检查已接受南方三条current正面；其as-of仍2026-10-15T10:58:32.612Z、A/C10元自7/9、I200元自7/21。其他known78状态也保留其原观察时点，不把机制研究日期当current重测。最终required全集未知，不能无差别刷新所有known。

业务target优先不修改[冻结PlanV12/IPCR011](../implementation/changes/IPCR-011-linux-unified-source-infrastructure.md)的official-QDII exact precursor；SOURCE02保留该独立门槛。当前不是“仅剩QDII precursor”，不得据此跳过target/share/current缺口或自行改Plan。

## 债券：静态事实、观测与条款合同

以[新业务矩阵](BOND-BUSINESS-20261016.json)、[八项静态路径日志](BOND-STATIC-PATH-EXHAUSTION-20261016.json)、[领域合同](BOND-DOMAIN-CONTRACT-20261016.json)、[观察合同](BOND-OBSERVATION-MATRIX-20261016.json)和[条款动作矩阵](BOND-TERMS-WAVE2-20261016.json)为精确输入。静态路径审计只证明本轮公开授权范围内已检查的具体路径，不宣称所有资料不存在；成员专线XML文档不自动适用于public dbiw，也不绕认证领取。

九项语义的最终分类由业务矩阵绑定。正常双边/暂停权利/服务时间/记录留存等业务子事实可有官方依据，但不自动给出public API异常编码。静态资料未定义的row日期、request-row绑定、时区及empty/单边/暂停/旧值/holiday mapping仍需有辨别力的未来证据。

本轮最终仍为8项DOCUMENT_PATH_REMAINS、1项OBSERVATION_REQUIRED。具体未读lead是官方教育图片 `https://www.chinabond.com.cn/sczy/sczy_scgl/202509/W020250909513283828764.png`，达到3MiB静态获取上限后已停止；无法排除其相关性，8份exhaustion日志均NO。本轮不重试该路径，不把“已审确切契约发现路径”偷换成全部静态资料穷尽，也不声称图片必含API契约。

| 合同 | 明确边界 |
| --- | --- |
| Request intent | 继承exact endpoint/POST、七string字段、ABC0002及五空筛选器；requested_date只表示请求意图，不证明每行业务日。本轮quote POST=0，不改filter制造场景。 |
| Structural validation | strict-v1已`ADMITTED_EXACT_V1_STRUCTURE_ONLY`，旧NOT_ADMITTED候选是历史作者元数据；全部55 row keys/type/null/2MiB/strict JSON/unknown/duplicate/nonfinite和既有安全边界不变。结构准入没有授权网络/业务消费/storage。 |
| Normalized quote | 仅接受既定ChinaBond/ABC0002 cash full-price/CNY范围，buy=`sellDirtyPrice`、sell=`buyDirtyPrice`、PER_100_FACE_VALUE；数值存在不证明当前可用或可执行。issuerAcct禁止进入业务身份/join/估值/展示/provenance。 |
| 日期时间 | requested_date / row_business_date / publication_time / publication_timezone / fetched_at完全独立；NOT_ESTABLISHED与TIME_ONLY_UNZONED是显式带原因/证据的表示，无date+zone不构造datetime或source lag。操作Asia/Shanghai不证明curTimeStr时区。 |
| Side / quote / freshness | enum存在不等于raw mapping已证明；AVAILABLE两侧/单侧、NO_CURRENT_QUOTE、SUSPENDED、UNAVAILABLE及freshness只在确切mapping证据下成立。UNDETERMINED/NOT_EVALUABLE须显式原因，无UNKNOWN默认填充。 |
| Empty / failures | query envelope与逐券quote分开；空list不能合成每券零价/暂停/假日。transport failure、schema/security rejection、semantic-undetermined分别保留，不清空旧接受snapshot。 |
| Provenance | source/profile/参数、response reference/hash、captureUTC、row locator、映射依据/版本/日期原状态分开；引用和保存仍需独立storage准入，不留issuerAcct业务值，不读/重放旧私有body。 |

未来观察必须先有合法用途/transport/adapter/schema/security/storage与exact bounded scope授权。真实source publication event要有可识别事件标识或独立绑定date/time/zone/官方佐证；hash/price/fetched_at变化alone不算。有限样本不证明普遍request-row或异常保证；无可区分证据即INCONCLUSIVE，不能靠多轮poll补成PASS。最小场景可复用获取机会，先去重再给有限总cap；本轮执行0，qualified cycles0。

### 本用户的条款适用性已收窄

用户确认曾签约且未正式解约，当前官方ABC协议3.2.7与8.1/8.2/9.2/9.3及既有same-product证据共同支持：**APPLICABLE_RESTRICTION_FOUND**，限定拟议ABC报价复制/规范化加工及运营snapshot链。银行书面授权例外尚未确立。匿名渠道、低频、私人非商业目的或新风险接受都不提供该授权。

UDR005原已接受ChinaBond重复自动取得/长期派生报价保留的源级residual，不重新要求泛化接受；它同时明确不能覆盖确证适用的限制。本版前瞻使用新party事实，旧wave1residual结论不改。普通静态协议/规则阅读可继续；孤立人眼查看报价的边界不拿来解锁机器处理链。

受影响quote获取/复制/加工/运营留存和snapshot发布继续withhold。最小后续路径是保持withhold、提供或另行取得精确银行书面授权供独立核验、或另行请求合法替代源/产品范围的受保护治理变更。用户仅接受风险不能解锁；本版不代联系银行、不批准换源。授权核验也不自动给予SOURCE/transport/BodyStore/WU/runtime PASS。

## 共同成功与发布语义

Transport success只表示另行准入的有界访问完成；source validation/normalization success只产生完整按scope验证的staged candidate；snapshot success需immutable版本/current pointer与适用ownership/fence原子发布。完整验证发布链成功后才推进规定的source业务成功标记，数据日期只由真实source date推进。抓到旧NAV、HTTP200、hash变化不是source freshness成功。

失败保留最后有效snapshot及原日期，按事实更新collector health与STALE/SOURCE_UNAVAILABLE/PARTIAL/MISSING/CONFLICT/NOT_EVALUATED；missing不当0，半写/empty-undifferentiated/语义未明候选不覆盖旧完整数据。历史报告继续绑定旧数据和StrategyVersion，更正只追加revision/amendment；retention/pin/backup/BodyStore独立合同不放宽。

Refresh仅继承[ArchitectureV15/ACR014](../architecture/changes/ACR-014-linux-unified-source-infrastructure.md)和PlanV12，不设计或实现：共用schema、fund_refresh/bond_refresh独立config/state/budget/Retry-After/metrics；相同初值Asia/Shanghai08:00:00–19:00:00 inclusive、min3600秒、同local date/hour最多一次、max12/day、enabled=false。每个实际底层请求包括分页都消费机会；更严格host/source退避不放宽。cadence不等于业务freshness，不改变策略，不激活scheduler。

## Readiness / STOP

Fund contract ready **NO**：完整target/share/current证明尚缺。Bond selected-use contract ready **NO**：领域与观察表示已明确，但所选ABC复制加工用途的授权阻断未解；静态语义审计收束不等于源用途已可实施。整体 **NOT_READY**，没有把“只需路径选择”伪称银行许可已经存在。

SOURCE02/05 NOT_PASS、Transport/BodyStore NOT_ADMITTED；WU014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；scheduler/cleanup DISABLED、Figma PENDING/WU031..038 HOLD、Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED、Server NOT_AUTHORIZED。历史STOP roots封存不修复/重测/集成。本轮到[完整A–O返回](BUSINESS-CLOSURE-WAVE2-RETURN-20261016.md)、独立审查、普通文档集成和最终seal后STOP。
