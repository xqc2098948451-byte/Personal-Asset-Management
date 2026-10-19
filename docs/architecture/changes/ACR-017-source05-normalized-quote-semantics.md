# ACR-017 — SOURCE-05 normalized quote semantics

Status: CANDIDATE / NOT PUBLISHED. Target: `ARCHITECTURE_BASELINE_V18`; published predecessor: `ARCHITECTURE_BASELINE_V17`. Product: `PRODUCT_BASELINE_V7 / BCR-007`; plan: `IMPLEMENTATION_PLAN_V15 / IPCR-014`; FRONTEND_BASELINE_V4 inherited unchanged. Exact base main: `469b0c87d674d949cc3761e620cc62cff4dcbaaf`.

## 1. Authority / prospective scope

Owner 的 SOURCE-05 RESIDUAL BUSINESS SEMANTICS GOVERNANCE（2026-10-19）为本轮授权。[BCR-007](../../changes/BCR-007-source05-derived-ytm-and-quote-semantics.md) 冻结11项=7 observed+1 enriched+2 calculated+1 normalized context。本候选仅前瞻覆盖 MD-05 / MD-10、RC-03 中 SOURCE-05 旧语义及 TEST-04 对应验收，不更改其他 source、retention、预算、计算器实现或前端视觉。旧 ACR/STOP/evidence 保留原时点，不将其他 source 的官方 YTM 角色一并取消。

同一 exact candidate HEAD 须 Product/business、Architecture/security、Implementation/DAG 三类 fresh independent PASS / 0 material findings；本轮到 reviewed candidate 为止，不 publication、不改 manifests/status、不 main merge/push。正式发布后才能另行开展工程工作；SOURCE05 PASS 仍是 WU-017 runtime gate。

## 2. 已有证据、Owner 决策及可复核限制

只消费以下已有本地证据；本轮零 ChinaBond 网络请求、零新增资料搜索。文件 hash 绑定已有产物，不将投影/DOM/导出冒充 raw response。UI01 是受限/旧结果；UI02 为实际交互与233行/五类别/日期查询，calendar pass 为首页日历与报价交叉验证。233行分类119/70/16/18/10，总数233、coverage5/5、ABC row binding PASS；日期16日223、19日233、18日休且无结果。原件保持不改。

| 本地证据（仓库外） | SHA-256 |
| --- | --- |
| `D:/Asset Manage/source05-ui01-evidence-20261019/owner-return.json` | `351370d9d98dee3821e6a3b1cfd0aafe9c8f6f1bf6108aa5c83fb9b6a10c4d23` |
| `D:/Asset Manage/source05-ui01-evidence-20261019/verification.json` | `d6de62a755e9780aa45c1096ea0ce5343bd313071ba0f0ad70742b1e8c038fb8` |
| `D:/Asset Manage/source05-interactive-ui-pass-20261019/abc-current-rows.json` | `92f6d2ae64f28186404cad363c482793c9ad48ec3e3156bef029f0f370e1e367` |
| `D:/Asset Manage/source05-interactive-ui-pass-20261019/five-category-live-coverage.json` | `a2a965c114cc473112401d0a4d2b15a6c8003eabccef42db9efa97d7337a972a` |
| `D:/Asset Manage/source05-interactive-ui-pass-20261019/date-binding-tests.json` | `ce1c699aee3aae8327a7a845f58f0ad7a4edbfbbcd4ed5eb5cd366bd44335727` |
| `D:/Asset Manage/source05-interactive-ui-pass-20261019/ui-backend-correlation.json` | `be7ee01fc7d5a5c4bcf63cd89c515c38840fb33ac8a60f1acdf97d6ca58c9fc4` |
| `D:/Asset Manage/source05-interactive-ui-pass-20261019/source05-remaining-gap-ledger.json` | `d30c722d9770e6914fa6eabc61b73c81a84f87318ce31e2d10b8aeb7afefce07` |
| `D:/Asset Manage/source05-interactive-ui-pass-20261019/verification.json` | `d7a2f90433c12ae8598220382a99d7e0de34a44e77dde388f894eb3160436326` |
| `D:/Asset Manage/source05-calendar-validation-20261019/calendar-october-2026.json` | `62c34c5254c1c94ed4b8f00d1e9f34d63f4c786185079f2d7cbdacae748c5f2d` |
| `D:/Asset Manage/source05-calendar-validation-20261019/quote-calendar-crosscheck.json` | `b2e51a3307d2507a7e0e9ffad7a23a665f116b7e8d9f69557844254752fd1b82` |
| `D:/Asset Manage/source05-calendar-validation-20261019/date-resultset-binding.json` | `ef7da911774bef6292fbbf5873a992d48dd3309354e7df832bac1f20e9b82a0b` |
| `D:/Asset Manage/source05-calendar-validation-20261019/timezone-evidence.json` | `e0c731c69facd1a8695aa2d006ec7e8d72bd2691b6a7598106289ea2ada7ba09` |
| `D:/Asset Manage/source05-calendar-validation-20261019/source05-calendar-conclusion.json` | `b777d0bbff6afaa951b7e6697caccd60f41add1d550121485b3b24c6cfbb1818` |
| `D:/Asset Manage/source05-calendar-validation-20261019/verification.json` | `2fb7836277d4cecf06e3d1393187a202c931c19d957240276927ab2d6beb185a` |

可选 `D:/Asset Manage/source05-owner-xhr-adjudication-20261019/` 本轮核验不存在。Owner 当前指令明确确认 live XHR 的 sellDirtyPrice/buyDirtyPrice、quotationDate/quotationDateStr=null、curTimeStr 与同次查询绑定结论；这属于 Owner 提供的治理输入。本地 UI02 ui-backend-correlation 仅是页面声明/关联分析，不是完整 live network trace。现有已审 exact-v1 schema 是另一份历史安全证据，不能冒充当前233行 response 已过 strict validator。未来 actual normalization 必须逐次满足 §3，不以本候选或 Owner 业务裁定替代响应/schema/security evidence。

Owner timezone policy 同样是独立 provenance，不是 ChinaBond 官方 timezone claim。当前两个正常日期的观测被 Owner 接受为 bounded V1 count2，并非重写历史严格观察次数或证明长期稳定。

## 3. 日期及时间正规化（全部条件 AND）

每个接受单元必须建立可审计 query/result-set binding：唯一查询标识/关联证据、固定 request 中唯一有效 explicit quotationDate、同次官方 UI 标题及其回显日期、实际 response 身份/安全的完整 body hash 或明确不可用、parser/schema version 与 validation verdict。禁止重用旧 UI 标题、将另一次 XHR/导出拼成同一次证明。

以下五项必须全部成立：(1) 单一 explicit quotationDate，(2) 官方 UI 标题回显同日，(3) XHR 属于同一次查询，(4) response strict schema/security PASS，(5) result set 没有日期冲突，才能 `quote_date=validated result-set business date`、`QUOTE_DATE_BASIS=VALIDATED_RESULT_SET_CONTEXT`。合法日期不晚于允许的 as-of/future-date 规则，日期冲突不得覆盖或择一猜测。保留 raw `quotationDate=null` 和 `quotationDateStr=null` / `ROW_SOURCE_QUOTATION_DATE_FIELD=NULL`；不得声称 ROW_FIELD_DATE。按日筛选、HTTP Date、fetched_at、当前系统日期单独均不足。

缺任一绑定/无唯一日期/标题不匹配/混批/冲突：本次单元不发布 dated accepted quote，不推进 last_success_data_date，不形成 FRESH/精确 lag；保留安全可保留的观测及原 last accepted quote，受影响计算 NOT_EVALUATED。schema/security 失败则拒绝整个受影响响应，不把未准入 raw 行当已接受报价；是否可保存原件仍受独立 BodyStore/privacy 合同约束。正常空结果不创建行或 quote_date，记录的是 query context 的 NO_NEW_QUOTE_FOR_QUERY_CONTEXT。

`curTimeStr` 必须完整严格 HH:MM:SS 且时分秒有效；quote_date 已按上述验证、Owner policy 有效时才构造 quote_timestamp（如2026-10-19T11:00:38+08:00）。保存 raw curTimeStr、normalized quote_date、timezone_basis 以及 policy version/effective scope。`QUOTE_TIMEZONE=Asia/Shanghai`、`UTC_OFFSET=+08:00`、`TIMEZONE_BASIS=OWNER_CONFIRMED_BEIJING_TIME_V1`、`OFFICIAL_SOURCE_TIMEZONE_CLAIM=NO`。policy 撤销/缺失、时串无效时 timestamp=null / NOT_EVALUATED，不用 OS/HTTP 时区；已经独立验证的 date/price 事实可保留，其相关日期级 freshness 仍按原规则独立判断。

## 4. 合同富集及双侧 YTM

`sellDirtyPrice → CLIENT_BUY_FULL_PRICE`（客户从农行买）；`buyDirtyPrice → CLIENT_SELL_FULL_PRICE`（客户卖给农行）。SOURCE_OBSERVED 只有 code/name/type/coupon/remaining maturity/两侧价格7项；schema字段转义/单位转换不改变其来源属性。

`bondMaturityStr=ORIGINAL_TENOR`，绝不是 maturity_date。maturity_date 只从同一 instrument identity 的已接受 WU-018/SOURCE-06 合同 revision 富集，保存 field-level source/revision/effective context；未知/冲突不得猜年份或采用另一券。已有 WU-018 dated listing facts/BondInstrumentRevision 只在该已接受字段角色内使用，不等同完整 BondConventionsRevision；当前实现不被本治理升级为完整合同。

各侧 YTM 使用该侧 full price 和 exact accepted BondConventionsRevision（完整金融合同角色或经正式对齐的等价合同），消费既有 RC-03/WU-010 经验证求解能力，WU-017 不复制/改造金融算法。mandatory inputs：maturity date、coupon schedule、principal schedule、face amount、currency、day-count、compounding、settlement convention、calendar、ex-coupon、contract revision，以及既有计算接口要求的起息/发行日、frequency、evaluation/settlement date、结算日现金流与不规则期等。settlement date 必须由已验证 quote context 加明确结算惯例确定，不默认等于报价日；每100全价与面额现金流按已验证单位一致缩放；如接口使用净价，accrued 转换也必须有已接受完整合同，不能重复加息或猜 accrued。

逐侧求解 P(y)=该侧 dirty price，校验价格 basis/currency/units、合同匹配和求解有效性。任一 mandatory input 缺失/不可靠、unsupported contract、日期/单位冲突或 solver failure：该侧 ytm_value=null、status=NOT_EVALUATED、封闭 reason；无 accepted maturity revision 时 maturity_date=null、双侧YTM不可评估。保留已合格的官方价格事实，不因 conventions 不足丢整行。不猜通用惯例，不用 coupon/price/current yield 替代。

输出至少 ytm_value、ytm_origin=SYSTEM_CALCULATED、quote_source_id、quote_date、quote_side、price_basis、price_value、bond_contract_revision_id、calculation_convention_version、calculated_at；同时绑定 accepted snapshot/input revision，NOT_EVALUATED 保留可知 provenance/reason。两侧不可交叉算、不可显示官方YTM。其它来源若真有官方 YTM 仍是独立 source fact；无须为 SOURCE-05 制造官方YTM核对项。WU-018 数据可用性是字段级可评估条件，不新增 WU-017 predecessor 或 DAG edge。

## 5. 单侧、无新报价、suspension 和旧值

业务正规化层为独立 sides：sellDirtyPrice present/buyDirtyPrice null → client buy available / client sell unavailable；反向同理。不可复制另一侧、中间价、成本或推导另一侧。当前样本双侧仅为 CURRENT_OBSERVED_ROWS_TWO_SIDED；不再以真实单侧样本作 V1 business blocker，未来使用 synthetic normalized-input fixtures。

**wire schema 与业务可用性分层**：当前已审 exact-v1 profile 的两个 price 字段是 STRING，不因本业务合同改成 nullable。真实 response 中出现未经批准的 null/type/字段变化仍 strict fail closed，整个受影响 response 不准入；若未来确需接纳 null wire variant，必须先完成独立 exact schema/security 治理审查。上述 synthetic fixture 只证明 normalizer 的 no-fill 逻辑，不证明新 wire schema 合格。禁止为单侧而绕过 validator。

空查询 = NO_NEW_QUOTE_FOR_QUERY_CONTEXT / FAIL_CLOSED_NO_NEW_QUOTE；缺 row = NO_CURRENT_NEW_QUOTE；`SUSPENSION_SEMANTICS=UNKNOWN_UNLESS_SOURCE_EXPLICIT`，未知/未批准的新增 suspension 字段仍受 strict schema 拒绝，必须是正式准入的明确标志才可表达。

无新 quote 或 fetch failure 保留每个 instrument+source+side+price basis+face unit+currency key 最后 accepted 原 price/date/side/source，`STALE_FALLBACK_SEMANTICS=KEEP_LAST_ACCEPTED_ORIGINAL_DATE`。有新单侧值只更新该侧；另一侧继续保留旧 accepted 值及自己的原日期，并明确本次 unavailable / fallback provenance。当前 side availability、last accepted history、freshness 与 calculation status 分开，不能将旧值当作本次新报价；无可靠 freshness context 时 NOT_EVALUATED，可靠时按原规则 FRESH/STALE，超过阈值 STALE；从无 accepted 值才 MISSING。无零价、假行/假日期，不改旧 quote_date 为今天；沿用现有 fallback/conflict/correction/pin/GC 保护，不新增保留或删除权限。

## 6. V1 calendar closure

ChinaBond 首页业务日历仅作 business-day/rest-day classification、freshness evaluation、expected new-quote availability；按具体 calendar evidence/version/as-of 保存并应用已有 freshness 配置，不发明新阈值。不可用/不明确时该依赖未知，不推断正常日义务或永久机构能力。不得用于 suspension、到期、发行状态；REST 不意味着该日所有业务事件停止。

2026-10-16 非休/223行；2026-10-19 非休/233行；2026-10-18 休/“暂无符合条件的数据！”。正式 bounded 结论：

| Key | Value |
| --- | --- |
| NORMAL_CYCLE_EVIDENCE_COUNT | 2 |
| MULTI_NORMAL_CYCLE_STATUS | PASS_FOR_V1_BOUNDED_SCOPE |
| CHINABOND_BUSINESS_CALENDAR_STATUS | PASS_FOR_V1_BOUNDED_SOURCE05_CALENDAR_USE |
| HOLIDAY_NONTRADING_STATUS | PASS_FOR_V1_OBSERVED_REST_DAY_BEHAVIOR |

正式发布后不再将三项列为 V1 business blocker；不要求无限 future holiday、长期稳定或真实单侧新样本。未来实际改版/冲突仍按既有 fail-closed source-validation discipline 处理。

## 7. 安全、terms 与工程门槛保持

继承 ACR-007/010/014 的当前 exact-v1 bounded security：fixed endpoint `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`（无 query string）、POST、traderCode=0002；七 key 恰好 quotationDate、traderCode、bondFeature、bondNameAbbr、remTerm、sortInfoForFirstTab、sortInfoForSecondTab，值域及其他固定值不变。anonymous/no auth/no financial cookies/no ambient proxy；TLS、全部 DNS/实际 peer 验证、opportunity budgets、timeout、2MiB、retry/redirect 限制不变。issuerAcct 仅 exact residual-risk exception，正式角色 UNKNOWN，禁止返回/归一化/业务使用；global K02/未知 schema fail closed 均不变。本候选不改变任何安全数值或 allowlist。

历史 STOP roots 永久封存，包括 `5f8547d6d54b743bb164ecb1a5de19e25d1a572c`、`54e0525616dfc895d0c43043b8a8b128fe154601`、`59d11fa5cc9578b16ae37e64aaaf5ca679715cff` 及已存在的其他 STOP 记录，不复用或修复。当前独立状态 `PRODUCTION_TRANSPORT_STATUS=NOT_ADMITTED`、`BODYSTORE_STATUS=NOT_ADMITTED`、SOURCE05≠PASS。browser/XHR success、语义候选、schema 既有单独审查均不授予 transport/BodyStore/source admission。

UDR-005 bounded personal-use risk acceptance 不是 explicit licence；既有 source-use ledger 中适用限制（含 quote 使用/复制/处理/保留未获授权的受影响用途）及权威明确禁止优先规则继续约束，不能用本业务治理消除 terms gate。没有新增 source-use permission。

`SOURCE05_BUSINESS_SEMANTICS=READY_FOR_FRESH_REVIEW`；未来仍需 exact transport/schema/security、必要 BodyStore、合法用途边界与 fresh SOURCE05 closure review 独立满足；精确 SOURCE05 PASS 后 WU-017 才可实施，继承 targeted→fresh independent code review→fresh full backend→普通集成。本次不执行上述工程工作。
