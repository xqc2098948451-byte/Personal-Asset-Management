# S&P500 PHASE A：独立复核失败，按门禁停止

RESULT = PHASE_A_REVIEW_FAILED_STOPPED_BEFORE_PHASE_B
PHASE_A_REVIEW = FAIL
SP500_CURRENT_DIRECT_SALES_SCOPE = PARTIAL
PHASE_B_STATUS = NOT_STARTED_PHASE_A_FAIL_GATE

两份Owner提供的官方PDF已直接读取并逐页核对。007721 A、007722 C：2026-09-18公告自2026-09-21暂停申购与定投，当前精确产品页显示关闭。022523 D：未继承A/C全面暂停，当前精确页显示申购及定投开放；仍受2026-09-01公告自09-02生效的100元限制。单基金账户、单笔及单日累计、含定投；每日恰好100元边界原文有保留，不作无条件可执行认定。这些仅是已核实的产品业务观察。

最终未决原因：2025-06-03公告确实列明三个代码及销售机构/直销中心/网上直销系统规则，但排除尚未开通或暂停业务；当前精确销售页与最新招募说明书仍保留具体上线查询条款。公开直销入口跳转登录查询页，提示交易已迁往APP/微信服务号，未显示exact份额实际上线情况。未登录、未填表、未操作验证码。因此不能把一般产品“开放”提升为当前境内个人可在管理人自有直销渠道申购的证明。

独立Reviewer否决候选的PROVEN及D CURRENTLY_AVAILABLE推广。正式21行CSV保留上游原字段及UNRESOLVED判定，仅增加phase_a观察列。完整79行保留基线文件与上游原列逐值一致；被否决候选有独立快照和哈希映射，不作为已批准结果。

SP500保持AVAILABLE4 / TEMPORARY14 / INELIGIBLE0 / UNRESOLVED3。
完整79行保持AVAILABLE22 / TEMPORARY39 / INELIGIBLE2 / UNRESOLVED16。
上游16是SP5003与NASDAQ10013之和，不能称为16条NASDAQ100未决。PHASE B未开始，也未生成其清单、业务Revision、eligible或NAV input。

下一步：Owner需提供当前官方直销渠道三个exact code实际上线及个人申购范围的证据；已核实的A/C暂停和D限额事实可复用。参见owner-followup.csv中的官方入口及查看位置。SOURCE02继续NOT_PASS。没有修改生产代码，没有push或merge。
