# BCR-007 — SOURCE-05 derived YTM and quote semantics

Status: CANDIDATE / NOT PUBLISHED. Target: `PRODUCT_BASELINE_V7`; published predecessor: `PRODUCT_BASELINE_V6`. Date: 2026-10-19. Owner authority: SOURCE-05 RESIDUAL BUSINESS SEMANTICS GOVERNANCE, BCR-007 + ACR-017 + IPCR-014. Exact base main: `469b0c87d674d949cc3761e620cc62cff4dcbaaf`.

## 1. 变更范围与生效

本候选仅澄清既有 BOND-005 的 11 项字段来源及相关可用性语义；不新增或删除 Requirement ID，总数仍为 79。继承已发布 FRONTEND_BASELINE_V4，不修改视觉、layout 或前端正文。架构和实施分别由 [ACR-017](../architecture/changes/ACR-017-source05-normalized-quote-semantics.md) / [IPCR-014](../implementation/changes/IPCR-014-source05-normalized-quote-semantics.md) 配套。三类 fresh independent review 绑定同一最终 exact candidate HEAD，全部 PASS / 0 material findings 后仍仅为 REVIEWED GOVERNANCE CANDIDATE，返回 Owner 决定单独 publication；本轮不发布、不改 manifests/DEVELOPMENT_STATUS、不合并或推送 main。

新规则仅在后续正式发布后前瞻生效，精确覆盖旧 SOURCE-05 将 source-provided YTM、row-date scalar、TIME_ONLY_UNZONED、真实单侧样本和无限 holiday evidence 视作固有业务阻断的解释。旧变更记录、源证据及 STOP 历史不改写。未列出的来源、安全及业务合同不变。

## 2. BOND-005 来源矩阵

| BOND-005 字段 | V7 provenance |
| --- | --- |
| code | SOURCE_OBSERVED |
| name | SOURCE_OBSERVED |
| type | SOURCE_OBSERVED |
| coupon | SOURCE_OBSERVED |
| maturity date | WU018_SOURCE06_ENRICHED |
| remaining maturity | SOURCE_OBSERVED |
| client buy price | SOURCE_OBSERVED |
| client buy YTM | SYSTEM_CALCULATED |
| client sell price | SOURCE_OBSERVED |
| client sell YTM | SYSTEM_CALCULATED |
| quote date | NORMALIZED_VALIDATED_RESULT_SET_CONTEXT |

`BOND005_REQUIREMENT_COUNT=11`; `SOURCE_OBSERVED_COUNT=7`; `ENRICHED_COUNT=1`; `SYSTEM_CALCULATED_COUNT=2`; `NORMALIZED_CONTEXT_COUNT=1`；7+1+2+1=11。[业务基线 §4.2](../BUSINESS_BASELINE.md#bond005-v7) 与 [需求追踪](../REQUIREMENTS_TRACEABILITY.md) 使用同一个 BOND-005，不新增 BOND-009 或同义需求。

## 3. 价格、到期日与 YTM

投资者买入全价是客户从农业银行买债，`sellDirtyPrice → CLIENT_BUY_FULL_PRICE`；投资者卖出全价是客户卖债给农业银行，`buyDirtyPrice → CLIENT_SELL_FULL_PRICE`。不得反转、复制另一侧或以中间价/成本补齐。

SOURCE-05 无须直接提供 YTM scalar。客户买入 YTM 使用 sellDirtyPrice，客户卖出 YTM 使用 buyDirtyPrice，分别加同券精确 accepted WU-018 BondConventionsRevision 的合同输入，经既有经验证的现金流收益率求解能力计算。`YTM_ORIGIN=SYSTEM_CALCULATED`；不是农业银行/ChinaBond 官方 YTM 或 SOURCE_PROVIDED_YTM。mandatory inputs 至少包括 maturity date、coupon schedule、principal schedule、face amount、currency、day-count、compounding、settlement convention、calendar、ex-coupon 与 contract revision，且满足既有 RC-03/WU-010 计算接口全部要求。不得猜中国债通用惯例、以 coupon/price 或 current yield 冒充 YTM；缺失、不可靠或求解失败时相应 YTM=null / NOT_EVALUATED，并给出封闭 reason。

`bondMaturityStr`（如 2年/3年/5年）仅为 ORIGINAL_TENOR，不是日历到期日。`MATURITY_DATE_SOURCE=WU018_SOURCE06_BOND_CONTRACT`；只从同券精确 accepted WU-018/SOURCE-06 revision 富集，保留 revision ID/证据及字段有效性。没有可接受合同则 maturity_date=null、两侧 YTM=NOT_EVALUATED，但保留有效官方 quote。已有 dated listing fact 不自动成为完整金融合同或全套 conventions，也不证明当前233券已具备计算输入。

每侧计算 provenance 至少含 ytm_value、ytm_origin=SYSTEM_CALCULATED、quote_source_id、quote_date、quote_side、price_basis、price_value、bond_contract_revision_id、calculation_convention_version、calculated_at；不可评估时保留可知 inputs/provenance 与 reason，不制造数值。

## 4. 日期、时间与日历

raw quotationDate/quotationDateStr 仍为 NULL；只有单一 explicit quotationDate、官方 UI 标题同日回显、同一次查询 XHR 绑定、strict schema/security 通过及 result-set 日期无冲突五项全部满足，normalized quote_date 才可来自经验证的结果集业务日期，`QUOTE_DATE_BASIS=VALIDATED_RESULT_SET_CONTEXT`，绝非 ROW_FIELD_DATE。缺证或冲突不补日期，不把 fetched_at/今天/HTTP Date 当报价日期。具体失败行为见 ACR-017。

Owner V1 明确确认北京时间：`QUOTE_TIMEZONE=Asia/Shanghai`、`UTC_OFFSET=+08:00`、`TIMEZONE_BASIS=OWNER_CONFIRMED_BEIJING_TIME_V1`、`OFFICIAL_SOURCE_TIMEZONE_CLAIM=NO`。只有已验证 quote_date、严格有效 HH:MM:SS 的 curTimeStr 与有效 Owner policy 同时存在才能构造 timestamp，例如 2026-10-19T11:00:38+08:00；同时保存 raw curTimeStr、normalized quote_date、timezone_basis。不得称为官方时区证明或使用 OS 默认时区补缺。

ChinaBond 首页业务日历仅用于 SOURCE-05 V1 business/rest 分类、freshness 与预期新报价可用性。2026-10-16 非休且223行，2026-10-19 非休且233行，2026-10-18 标休且查询“暂无符合条件的数据！”。Owner 接受 `NORMAL_CYCLE_EVIDENCE_COUNT=2` / `MULTI_NORMAL_CYCLE_STATUS=PASS_FOR_V1_BOUNDED_SCOPE`、`CHINABOND_BUSINESS_CALENDAR_STATUS=PASS_FOR_V1_BOUNDED_SOURCE05_CALENDAR_USE`、`HOLIDAY_NONTRADING_STATUS=PASS_FOR_V1_OBSERVED_REST_DAY_BEHAVIOR`。后续发布后这三项不再作为 V1 business blocker；不是永久交易日历、所有未来节假日或单券 suspension 证明。日历不确定时不猜 business/rest 或新报价义务。

## 5. 可用性与原值保护

空结果只表达 NO_NEW_QUOTE_FOR_QUERY_CONTEXT / FAIL_CLOSED_NO_NEW_QUOTE；缺行只表达 NO_CURRENT_NEW_QUOTE，不是停牌。`SUSPENSION_SEMANTICS=UNKNOWN_UNLESS_SOURCE_EXPLICIT`，只有经验证明确 source 标志才可解释 suspension。

`ONE_SIDED_SEMANTICS=INDEPENDENT_SIDE_AVAILABILITY_NO_FILL`：sellDirtyPrice 有、buyDirtyPrice 无时，仅客户买入侧可用；反向同理。当前233行双侧仅说明 CURRENT_OBSERVED_ROWS_TWO_SIDED；无需另找真实单侧样本，未来用 synthetic fixtures 验证。该业务规则不扩大 strict-v1 wire schema 的价格类型准入，实际 null 新变体须单独 schema/security 审查（ACR-017 §5）。

`STALE_FALLBACK_SEMANTICS=KEEP_LAST_ACCEPTED_ORIGINAL_DATE`：无新报价或 fetch failure 时按 instrument/source/side/basis/unit/currency 的既有语义 key 保留最后 accepted 的原 price/date/side/source；freshness 根据既有实际规则为 FRESH/STALE，不因重新抓取或新一天改日期。freshness 依赖无法可靠确认时为 NOT_EVALUATED；原本从无 accepted quote 才为 MISSING。不得生成 price=0、fake row/date、另一侧推导或可成交保证。合同缺失、不可评估指标与报价事实可用性分别表达。

## 6. 证据与保持项

证据清单、hash 与 Owner attestation 边界见 ACR-017 §2。当前 live UI 233行、五类119/70/16/18/10、coverage5/5、ABC row binding PASS 只在已观测范围成立，不是生产接入证明。Owner 确认的 XHR mapping/date 结论作为本次治理输入；可选 owner-xhr-adjudication 目录未形成，不能伪称已保有对应完整 raw XHR 或已完成新响应 strict validation。

`SOURCE05_BUSINESS_SEMANTICS=READY_FOR_FRESH_REVIEW` 是候选合同状态，不是 SOURCE05=PASS。`PRODUCTION_TRANSPORT_STATUS=NOT_ADMITTED`；`BODYSTORE_STATUS=NOT_ADMITTED`；现有 strict exact-v1 schema/security 单独继承。terms 风险接受不等于 explicit permission，已存在的适用禁止/受影响用途停止规则不被本候选解除。

SOURCE02、SOURCE04、WU-014 和已集成 WU-016 当前状态不变。项目仍21/44；WU-017 NOT_IMPLEMENTED，WU-020 NOT_ELIGIBLE，scheduler/cleanup DISABLED。无 runtime、transport、BodyStore、网络请求或额外资料搜索；无 WU/DAG/primary owner 变化。最终仅返回 Owner 作 SOURCE-05 治理 publication 决策。
