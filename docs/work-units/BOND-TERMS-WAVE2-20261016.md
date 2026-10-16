# 债券条款 wave2 — 适用主体与动作边界

作者候选，Base `4cc99760f171072368fcfbf7fe246827939eff7e`；只新增本MD/JSON，不改旧UDR、受审wave1或冻结正文。fresh exact-Work独立审查待另绑定。机器矩阵：[BOND-TERMS-WAVE2-20261016.json](BOND-TERMS-WAVE2-20261016.json)。

**TERMS = APPLICABLE_RESTRICTION_FOUND**，限定本用户拟进行的ABC债市宝报价复制/规范化加工链。用户本轮明确提供“曾签约、未办理解约”；没有检查账户、交易或签约原件，也没有确认任何书面报价用途授权。不能把该结论扩大为所有ChinaBond匿名访问禁止或过去已发生违约。

## Party、信息与行为三段证据链

官方2026-02-02公告附件仍列ABC(2023)7004-1，公告只修订RFQ业务规则，不能写成协议2026新版本。当前官方协议HTML的intro/1.1/8.1/8.2把服务和生效联系到签约/确认以及存量签约变更；9.2要求正式解约手续，9.3说明单期债券卖出/到期不使协议失效。精确工具行号：intro L161、1.1 L164、8.1 L318、8.2 L320、9.2 L325、9.3 L327。

对**假设从未签约且无继受/加入事实**的匿名ChinaBond读者，审查协议本身没有把匿名浏览列为加入农行协议的行为，不能仅靠此协议称其甲方；这不消除网站或第三方权利。但该假设已不是本用户场景。根据直接用户事实，匿名渠道不能用来取消现有甲方地位。

当前官方协议3.2.7（L211）对相关交易报价的复制、加工作出书面授权例外下的限制；没有把信息范围限定为“仅从农行认证渠道获取”。已受审same-product组合证据将ChinaBond `cashBondList` / ABC0002精确scope与承办银行柜台报价关联，故本项目要规范化的ABC交易报价不是无关资料；并未把ChinaBond称为农行官网，也未外推所有银行/产品。

拟议获取→规范化→私有snapshot留存直接涉及复制/加工。尚无覆盖该用户/内容/渠道/用途的银行书面授权或明确例外，因此工程上继续withhold受影响链。**这是准入阻断判断，不是合同效力或违法责任的司法认定。**

## 不扩大到普通静态阅读

3.2.8（L212）要求甲方获取业务披露文件，3.1.1–3.1.3（L186–190）含业务办理/查询权；农行网站声明知识产权第5款允许遵守声明前提的非商业浏览/下载。因而不能从“任何形式使用”推导本轮协议/规则阅读本身全面被禁。

报价下载若为保存/建库/加工，就是本项目受影响复制链的一环；孤立人眼查看的解释界线可保留residual，但不能用它放行机器采集和规范化snapshot。没有执行任何当前报价查看、quote POST、私有body读取/重放或运行用数据加工。

| 动作 | 本轮/后续状态 | 精确边界 |
| --- | --- | --- |
| STATIC_DOCUMENT_VIEW | CONDITIONALLY_CONTINUE | Noncommercial official agreement/rule/notice reading with source attribution;3.2.8 itself requires business document consultation. Not a live quotation-copy pipeline. |
| STATIC_DOCUMENT_DOWNLOAD | CONDITIONALLY_CONTINUE | Bounded noncommercial legal/rule-document download under site conditions; not permission to harvest quotations or republish third-party content. |
| ISOLATED_HUMAN_QUOTE_VIEW | RESIDUAL_SCOPE_NOT_USED_TO_UNLOCK_PIPELINE | Reviewed clause does not enumerate all isolated viewing situations. Do not declare every personal read unlawful; no live quotation viewing is executed here and this uncertainty cannot authorize copying/normalization. |
| QUOTE_DOWNLOAD_FOR_STORAGE | WITHHELD_APPLICABLE_RESTRICTION | Downloading ABC quotation data to retain/build a database is copying within the planned workflow; no written authorization covering it is established. |
| MACHINE_ACQUISITION_FOR_SNAPSHOT | WITHHELD_APPLICABLE_RESTRICTION | The planned acquisition serves quotation copying and processing. Calling it anonymous or low frequency does not supply the required written-authorization exception. |
| PERIODIC_LOW_FREQUENCY_REFRESH | WITHHELD_APPLICABLE_RESTRICTION | No frequency safe harbor in reviewed clause; the repeated copy/process chain remains affected. This is separate from transport budget rules. |
| NORMALIZE_PROCESS_QUOTATIONS | WITHHELD_APPLICABLE_RESTRICTION | Normalization and derived snapshot creation are the project-specific processing/copying actions directly reached by clause3.2.7; private purpose is not an expressed exception. |
| PERSIST_RAW_OR_NORMALIZED_QUOTATIONS | WITHHELD_APPLICABLE_RESTRICTION | Operational retention entails the affected copying/processing. No BodyStore permission exists independently; do not inspect/replay/delete old sealed evidence. |
| PRIVATE_ANALYSIS_USING_PROPOSED_PIPELINE | WITHHELD_APPLICABLE_RESTRICTION | Private/noncommercial purpose remains bounded user scope, but does not exempt the affected price copying/processing chain. No ban on all mental calculations or unrelated own-account facts is asserted. |
| HISTORICAL_QUOTE_RETENTION | WITHHELD_APPLICABLE_RESTRICTION | No new operational ABC quote history under this pipeline; bulk historical harvest is also excluded by UDR005. Preserve historical immutable sealed evidence without reading/replaying it. |
| REDISTRIBUTION_PUBLICATION_PUBLIC_API | FORBIDDEN_BY_USER_SCOPE_AND_RESTRICTED_SOURCE_USE | User scope excludes resale/public redistribution/API; bank clause also expressly reaches distribution/republication absent authorization. No unasked scope expansion. |
| STATIC_BUSINESS_CONTRACT_RESEARCH | CONTINUE_THIS_WAVE | No quote acquisition: evidence interpretation, field/state definitions and independent accuracy review remain authorized. |
| GENERIC_INFRASTRUCTURE_OR_FUND_WORK | NOT_GLOBALLY_BANNED_BY_THIS_TERMS_FINDING | Independent fund static work continues. This wave separately forbids all infrastructure implementation/design roots; future generic code requires a new wave even if source-specific terms resolve. |

## ChinaBond与UDR005的精确关系

ChinaBond声明第4款的第三方再使用授权边界与第5款附条件非商业浏览/下载继续共读；无专门低频机器获取、规范化长期保存许可，也不把营利限制反推一切非商业处理均许可。

**这组重复自动采集、本地长期派生报价保留的residual本来已被UDR005明文记录和有界接受，不重新要求相同泛化接受。** UDR005同样明确：发现确证适用于拟议用途的权威禁止时优先停止，第三方权利/条款边界变化须复核；它不是source license。本轮新确认的持续签约主体事实，使原来conditional的ABC复制/加工限制进入实际项目范围，不能扩张UDR覆盖它。

旧wave1 `RESIDUAL_TERMS_UNCERTAINTY` 和withhold记录保持当时事实不改；本轮结论前瞻追加。ChinaBond源级residual仍单列保留，银行party限制已经独立足以阻断当前报价加工链。

## 最小后续决策与能解锁的范围

`USER_DECISION_REQUIRED = YES`，类型是**合法路径选择/授权证据**，不是请求接受明确禁止：

1. 继续保持ABC报价链withheld，保留允许的静态研究和独立基金工作。
2. 如已有银行书面授权，仅核其对用户、第三方匿名取得、复制/规范化/留存用途的精确覆盖；否则用户可选择另行寻求授权。本轮不代发咨询/消息。
3. 如用户另行选择替代源/产品范围，后续按适用BCR/ACR/IPCR作明确受保护变更，不能本轮静默换源。

用户风险接受本身不解锁受影响动作；授权经独立核验也只可能移除此条款blocker，不自动准入SOURCE、transport、BodyStore、adapter、snapshot、WU或scheduler。通用基础设施编码未被条款全局禁止，但本轮用户另行禁止所有实现/设计root，仍必须STOP。

## 证据与验证限制

JSON保留exactURL、官方行号、原始/派生hash域、2026公告日期与有效日分离、用户事实外部hash、原受审Git blob及独立scope分析。新web工具文本不冒充HTTP原件；个人协议PDF附件一次timeout即停止，使用完整官方HTML和原受审摘录，未声称取得PDF原字节。`find`漏检8.1/8.2未当作条文不存在；完整页相应段已直接核对。

无生产runtime/新transport设计或实现；无quote获取、私有raw重放、backend tests、STOP根执行；历史与冻结正文不变。条款审查结果不提升业务/SOURCE/WU gate，需与独立受审业务包及最终A–O共同判定。
