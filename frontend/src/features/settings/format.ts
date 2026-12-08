import { label, reason } from '../read/format'
import { diagnosticReason } from '../bonds/diagnostic'
import { bondQuoteBudgetSkips } from './bond-collection'
export const present = (value: string | number | null | undefined, unit = '') => value == null ? '未提供' : `${value}${unit ? ` ${unit}` : ''}`
export const yes = (value: boolean | null | undefined) => value == null ? '未知' : value ? '是' : '否'
export const when = (value: string | null | undefined, showTimeZone = true) => value == null ? '未提供' : `${new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hour12: false }).format(new Date(value))}${showTimeZone ? '（北京时间）' : ''}`
export const kind = (value: string) => ({ nav: '基金净值', fx: '汇率', index: '指数', gold: '黄金', quote: '债券报价', constraint: '申购约束', metadata_status: '元数据状态', body: '原文' })[value] ?? value
type NoticeFailure = { label: string; retry: 'next' | 'laterDay' | 'manual' | 'none'; impact?: string }
const noticeFailures: Readonly<Record<string, NoticeFailure>> = {
  RELATED_NOTICE_PARSE_PENDING: { label: '关联公告待下一轮续查', retry: 'next' },
  NOTICE_IDENTITY_OR_DATE_UNVERIFIED: { label: '基金身份或日期未通过核验', retry: 'next' },
  UNSUPPORTED_OR_AMBIGUOUS_NOTICE: { label: '公告句式暂不支持', retry: 'laterDay' },
  OUTSIDE_CNY_QUERY_SCOPE: { label: '公告不适用于当前人民币份额', retry: 'none', impact: '沿用适用于当前人民币份额的申购规则。' },
  OUTSIDE_PERSONAL_INVESTOR_SCOPE: { label: '公告不适用于个人投资者', retry: 'none', impact: '沿用适用于个人投资者的申购规则。' },
  INSTITUTION_ONLY: { label: '公告仅适用于机构投资者', retry: 'none', impact: '沿用适用于个人投资者的申购规则。' },
  NO_PERSONAL_PURCHASE_RULE_CHANGE: { label: '公告未变更个人申购规则', retry: 'none', impact: '沿用当前个人申购规则。' },
  UNRESOLVED_SHARE_SCOPE: { label: '公告适用份额待核对', retry: 'next' },
  UNRESOLVED_CUSTOMER_SCOPE: { label: '公告适用投资者待核对', retry: 'next' },
  NOTICE_CORRECTION_SCOPE_UNVERIFIED: { label: '更正公告的适用范围待核对', retry: 'next' },
  INVALID_NOTICE_INPUT: { label: '公告正文或必要字段不完整', retry: 'next' },
  NOTICE_DOWNLOAD_FAILED: { label: '公告原件下载失败', retry: 'next' },
  NOTICE_PARSE_FAILED: { label: '公告原件解析失败', retry: 'next' },
  NOTICE_RETRY_PENDING: { label: '公告正文等待补查', retry: 'next' },
  PURCHASE_MONITOR_DOCUMENTS_PENDING: { label: '公告正文待核验', retry: 'next' },
  OFFICIAL_CATALOGUE_EVIDENCE_UNAVAILABLE: { label: '官方公告目录依据缺失', retry: 'manual' },
  OFFICIAL_CATALOGUE_OR_NOTICE_UNCONFIRMED: { label: '官方目录或公告未完成核验', retry: 'next' },
  CATALOGUE_CHANGED: { label: '检查期间公告目录发生变化', retry: 'next' },
  REQUEST_BUDGET: { label: '公告请求达到本轮上限', retry: 'next' },
  MORE_CATALOGUE_PAGES: { label: '公告目录仍有余页', retry: 'next' },
  EID_NOTICE_SOURCE_BACKOFF: { label: '公告来源处于退避期', retry: 'next' },
  EID_NOTICE_CATALOGUE_BACKOFF: { label: '公告目录请求处于退避期', retry: 'next' },
  EID_NOTICE_INCOMPLETE_CATALOG: { label: '公告目录返回不完整', retry: 'next' },
  EID_NOTICE_SOURCE_BUDGET: { label: '公告来源额度已用完', retry: 'next' },
}

function noticeFailure(code: string | null): NoticeFailure | undefined {
  if (!code) return undefined
  if (Object.hasOwn(noticeFailures, code)) return noticeFailures[code]
  if (code.startsWith('EID_NOTICE_')) return { label: acquisitionReason(code)!, retry: 'next' }
}

export function collectionFailureReason(code: string | null) {
  return noticeFailure(code)?.label ?? operationalReason(code)
}

export function collectionFailureGuidance(code: string | null, announcement: boolean, scheduled: boolean) {
  const notice = noticeFailure(code)
  const retry = notice?.retry === 'next' ? (scheduled ? '系统将在后续计划窗口自动续查。' : '计划可用时，系统会自动续查。')
    : notice?.retry === 'laterDay' ? '系统会在后续日期的计划窗口自动复核，仍无法解析时需维护者核对原文。'
      : notice?.retry === 'none' ? '当前查询范围无需重试。'
        : notice?.retry === 'manual' ? '需维护者核对归档目录，自动续查需有可核验的目录依据。'
          : '未确认是否会自动重试，请核对任务回执。'
  return {
    impact: notice?.impact ?? (announcement || notice ? '原生效限额继续适用，待核验公告暂不更新申购状态或限额。'
      : '受影响项目暂未更新，已有有效资料继续保留。'),
    retry,
    automatic: notice?.retry === 'next' || notice?.retry === 'laterDay',
    laterDay: notice?.retry === 'laterDay',
  }
}
const messages: Record<string, string> = {
  EID_PRODUCT_SUMMARIES: '基金官方资料概要',
  EXACT_CNY_SHARE: '精确人民币基金份额',
  EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE: '部分基金份额的官方资料或费用字段尚未核实',
  EID_PRODUCT_SUMMARY_HEALTH_UNAVAILABLE: '官方基金资料概要监控暂不可用',
  EID_SUMMARY_COLLECTION_FAILED: '官方基金资料概要采集失败，详见各份额问题',
  EID_SUMMARY_DAILY_CHECK_OVERDUE: '尚无本期官方资料复核记录',
  EID_SUMMARY_MONTHLY_CHECK_PENDING: '本月官方资料复核尚未完成，沿用已接纳资料',
  EID_COMPREHENSIVE_UNKNOWN: '基金运作综合费率尚未测算或无法提供',
  EID_COMPREHENSIVE_NOT_MEASURED: '官方资料注明基金运作综合费率暂无测算',
  EID_SUMMARY_PURCHASE_NOT_EXPLICIT: '最新资料概要未明确普通个人申购收费标准',
  EID_SUMMARY_PROSPECTUS_NOT_DISCLOSED: '本轮完整官方目录没有可采用的招募说明书，不推断收费为0',
  EID_SUMMARY_SUBSCRIPTION_CLAUSE_UNSUPPORTED: '招募说明书已取得，申购条款尚未成功解析',
  EID_SUMMARY_PDF_TIMEOUT: '官方原文解析超时，属于技术问题，不代表没有资料',
  EID_SUMMARY_PDF_UNAVAILABLE: '官方PDF尚未成功解析，属于技术问题',
  EID_SUMMARY_NETWORK_TIMEOUT: '官方来源连接超时，等待下一合法采集计划',
  EID_SUMMARY_NETWORK_TRANSPORT: '官方来源网络连接失败',
  EID_SUMMARY_HTTP_403: '官方来源拒绝访问，不能判断为没有资料',
  EID_SUMMARY_HTTP_429: '官方来源限流，等待下一合法采集计划',
  EID_SUMMARY_VALIDATION_FAILED: '官方资料采集或校验未完成，属于技术问题',
  FUND_RETURN_TABLE_LAYOUT_UNSUPPORTED: '报告已取得，但份额收益表尚未成功解析',
  FUND_RETURN_NETWORK_TIMEOUT: '报告或基准来源网络超时',
  FUND_RETURN_GROWTH_ENDPOINT: '官方基准已取得，但缺少精确期间端点，不使用相邻日期替代',
  EID_SUMMARY_SUBSCRIPTION_UNKNOWN: '普通个人申购收费标准尚未核实',
  EID_SUMMARY_CATALOG_REGRESSION: '官方目录返回较旧资料，已保留较新已核对版本',
  EID_PRODUCT_SUMMARY_DB_BEHIND_VERIFIED_SEED: '自动采集记录早于已核对版本，暂沿用较新资料',
  DAILY_JOB_NOT_PREPARED: '每日官方资料采集尚未配置',
  EID_SUMMARY_ATTEMPT_INCOMPLETE: '官方基金资料概要采集未完成',
  EID_PRODUCT_SUMMARY_NOT_COLLECTED: '尚未采集官方基金资料概要',
  EID_PRODUCT_SUMMARY_SEED_ONLY: '已核实官方资料已保留，尚无自动采集记录',
  YIELD_NOT_COLLECTED: '尚未采集收盘收益率曲线',
  YIELD_RESULT_UNVERIFIED: '已有采集记录，完成结果待核实或已中断；不会自动重跑',
  YIELD_COLLECTION_FAILED: '最近收盘收益率曲线采集失败',
  YIELD_CURVE_RESPONSE_INVALID: '整条曲线的响应格式无法核验',
  YIELD_TENOR_MISSING: '该期限缺失',
  YIELD_TENOR_DUPLICATE: '该期限重复，无法确认',
  YIELD_TENOR_AXIS_INVALID: '该期限标识无效',
  YIELD_TENOR_VALUE_INVALID: '该期限收益率无效',
  YIELD_COMPLETE: '最近采集已完成；业务日期沿用来源原值',
  YIELD_HEALTH_METADATA_UNVERIFIED: '收盘收益率曲线采集元数据尚无法验证',
  FUND_CNY_NAV: '人民币基金净值', FUND_METADATA: '基金身份与规则', FUND_PURCHASE_CONSTRAINTS: '基金申购状态与限额',
  ABC_0002_BOND_QUOTES: '农业银行 0002 柜台现券报价（五类债券）', BOND_CONTRACTS: '已确认债券条款',
  ICBC_0001_BOND_QUOTES: '工商银行 0001 柜台现券报价',
  BOC_0003_BOND_QUOTES: '中国银行 0003 柜台现券报价',
  CCB_0004_BOND_QUOTES: '建设银行 0004 柜台现券报价',
  BOCOM_0171_BOND_QUOTES: '交通银行 0171 柜台现券报价',
  CMB_0172_BOND_QUOTES: '招商银行 0172 柜台现券报价',
  SOURCE05: '农业银行', SOURCE05_ICBC: '工商银行', SOURCE05_BOC: '中国银行',
  SOURCE05_CCB: '建设银行', SOURCE05_BOCOM: '交通银行', SOURCE05_CMB: '招商银行',
  NO_ADMITTED_LIVE_PRODUCER: '未准入实时采集', CLOSED_AS_ALLOWED: '按既有决定关闭；未准入实时采集',
  DAILY_CLOSE_DISPLAY_ONLY: '每日收盘参考行情（仅展示）',
  INTRADAY_REFERENCE_DISPLAY_ONLY: '盘中参考行情（交易时段每30分钟）',
  INTRADAY_NOT_COLLECTED: '尚未取得盘中行情', INTRADAY_ATTEMPT_INCOMPLETE: '本次盘中采集未完成',
  INTRADAY_SOURCE_LAG: '行情或采集时间尚未推进', INTRADAY_NETWORK_FAILED: '盘中行情来源连接失败',
  INTRADAY_PARSE_FAILED: '盘中行情来源格式或校验未通过', INTRADAY_HTTP_REJECTED: '盘中行情来源响应不可用',
  INTRADAY_RETRY_AFTER: '盘中行情来源要求稍后再试',
  INTRADAY_SOURCE_REGRESSION: '盘中来源时间倒退，保留较新行情',
  FORMAL_REFERENCE_FIRST_RECEIPT_PENDING: '等待正式采集首轮回执',
  FORMAL_REFERENCE_DUE_RECEIPT_MISSING: '本轮已到期，尚无正式回执',
  REFERENCE_DISPLAY_ONLY_LBMA_PENDING: '三项收盘参考已接通；LBMA 待授权，未包含外汇数据',
  REFERENCE_SOURCE_LAG: '来源尚未发布较新的收盘数据', REFERENCE_NOT_COLLECTED: '收盘参考尚未采集',
  REFERENCE_ATTEMPT_INCOMPLETE: '收盘参考采集未完成', REFERENCE_PARSE_FAILED: '收盘参考来源格式或数据校验未通过',
  REFERENCE_HTTP_REJECTED: '收盘参考来源响应不可用', REFERENCE_NETWORK_FAILED: '收盘参考来源连接失败',
  REFERENCE_RETRY_AFTER: '收盘参考来源要求稍后再试', REFERENCE_SAME_DAY_CONFLICT: '同一日期收盘值发生变化，等待核对',
  REFERENCE_DISPLAY_HEALTH_UNAVAILABLE: '每日参考行情状态暂时无法读取',
  ARCHIVED_ACCEPTED: '仅接纳封存资料', UNCHANGED_RECONFIRMED: '实际复核未变化', PUBLISHED: '已发布事实',
  ARCHIVED_FACTS_ONLY: '仅有封存事实，不能证明已实时采集', NO_COLLECTION_REPORT: '尚无可验证采集回执',
  COLLECTION_PROFILE_UNVERIFIED: '采集配置无法验证', COLLECTION_REPORTS_UNVERIFIED: '采集回执无法验证',
  SOURCE_ACTIVATION_UNVERIFIED: '来源实际启用记录无法验证', COLLECTION_COVERAGE_INCOMPLETE: '采集覆盖未全部验证成功',
  NAV_SOURCE_UNMAPPED: '存在尚未绑定已批准净值来源的份额',
  NAV_CALENDAR_UNKNOWN: '部分目标份额的开放日依据待核验',
  NAV_MARKET_CLOSED: '本轮目标份额的对应市场休市',
  NO_ACTIVE_NAV_TARGETS: '本轮没有需要更新净值的有效份额',
  EXACT_CNY_NAV_VALIDATION_FAILED: '官方净值记录未通过人民币份额校验，需核对份额及来源数据。',
  DIVIDEND_NAV_COVERAGE_INCOMPLETE: '部分红利基金份额尚未取得完整净值回执。',
  NAV_CATCHUP_ALREADY_COVERED: '净值已入库，本轮无需补采',
  FEE_MONTH_VERIFIED: '本月费率已核验',
  WEEKLY_FUND_NO_OPEN_DAY: '本周没有确认开放的境内基金交易日',
  WEEKLY_FUND_NO_SLOT_TODAY: '本日没有周资料采集窗口',
  ANNOUNCEMENT_CHECK_UNAVAILABLE: '该组公告缺少完整的份额核验依据',
  ANNOUNCEMENT_CHECK_INCOMPLETE: '该组本日仍有份额待复核',
  ANNOUNCEMENT_CHECK_EXPIRED: '申购证据已过期，等待当日复核',
  FUND_GROUP_RECEIPT_UNAVAILABLE: '本轮尚无可归到该组的回执',
  FUND_GROUP_COVERAGE_INCOMPLETE: '本轮仍有份额待核验',
  FUND_GROUP_NAV_DEMAND_UNAVAILABLE: '本轮净值有部分回执，完整采集范围待核验',
  FUND_GROUP_RETURN_COVERAGE_INCOMPLETE: '本组的季度或年度收益对比尚未齐全',
  FUND_GROUP_NO_FEE_ATTEMPT: '本轮没有该组的费率复核记录',
  PURCHASE_MONITOR_NOT_YET_CHECKED: '该组已纳入公告采集，尚无检查回执',
  PURCHASE_MONITOR_IN_PROGRESS: '该组正在分批复核公告目录',
  PURCHASE_MONITOR_ALREADY_COMPLETE: '该组当日已完成公告检查',
  NOTICE_DOWNLOAD_FAILED: '公告原件下载失败，待补查',
  NOTICE_PARSE_FAILED: '公告原件已归档，解析待重试',
  NOTICE_RETRY_PENDING: '公告正文仍待核验，将在后续计划窗口重试。',
  UNSUPPORTED_OR_AMBIGUOUS_NOTICE: '公告正文表述暂未匹配现有解析规则，需核对原文并补充规则。',
  INVALID_NOTICE_INPUT: '公告正文或必要字段不完整，需核对原件。',
  NOTICE_CORRECTION_SCOPE_UNVERIFIED: '尚未确认更正公告的适用范围，需核对原文。',
  NOTICE_IDENTITY_OR_DATE_UNVERIFIED: '尚未确认公告对应的基金份额或生效日期，需核对原文。',
  UNRESOLVED_CUSTOMER_SCOPE: '尚未确认公告是否适用于个人投资者，需核对原文。',
  OFFICIAL_CATALOGUE_EVIDENCE_UNAVAILABLE: '尚未取得可核验的官方公告目录。暂沿用已有申购依据。',
  OFFICIAL_CATALOGUE_OR_NOTICE_UNCONFIRMED: '官方目录或公告正文未完成核验，需核对本轮回执。',
  CATALOGUE_CHANGED: '检查期间官方公告目录发生变化，需重新核对目录。',
  REQUEST_BUDGET: '本轮公告请求已达上限，余下项目将在后续窗口复核。',
  MORE_CATALOGUE_PAGES: '公告目录仍有余页待核对。',
  SOURCE_FAILED: '来源检查失败，需核对对应来源或份额的回执。',
  CALENDAR_COLLECTION_FAILED: '官方交易日历采集失败，需核对来源回执。',
  FX_SOURCE_FAILED: '中国货币网中间价获取或校验失败，继续沿用最近有效汇率。',
  FX_NOT_PUBLISHED_TODAY: '尚未取得当日中间价，继续沿用最近有效汇率。',
  FX_RESULT_UNVERIFIED: '中间价采集结果尚待核验，继续沿用最近有效汇率。',
  TODAY_WINDOW_MISSED: '本轮采集窗口已结束，尚无成功检查结果；不会把此前的检查时间记作本轮完成时间。',
  TODAY_CALENDAR_UNAVAILABLE: '今天所需的市场日历覆盖不完整，无法判断是否应更新。',
  TODAY_DEFINITION_UNAVAILABLE: '当前作业定义未取得，无法核对启用状态与窗口。',
  TODAY_SCHEDULE_UNAVAILABLE: '当前排期或截止依据不可用，需核对后台配置。',
  TODAY_ATTEMPT_FAILED: '本轮任务已记录失败，需核对实际任务结果。',
  TODAY_DISABLED: '当前采集计划未启用。',
  COLLECTION_AUTHORIZATION_ENDED: '本次采集运行期限已结束。',
  PURCHASE_MONITOR_DOCUMENTS_PENDING: '已检查公告目录，部分公告正文待核验',
  OFFICIAL_CATALOGUE_REVIEWED: '已复核官方公告目录',
  EXPLICIT_CONTINUING_SUSPENSION: '公告明确继续暂停申购',
  EXPLICIT_DAILY_ACCOUNT_SHARE_CAP: '公告明确单账户每日申购份额上限',
  EXPLICIT_OPERATION_RULE: '公告已明确适用的申购规则',
  FUND_METADATA_COVERAGE_INCOMPLETE: '本周目录尚有基金资料待核验',
  ORIGINAL_FACT_DATES_RETAINED: '本次实际复核，保留原业务日期',
  BACKUP_PROVIDER_NOT_IMPLEMENTED_WU039: '备份提供方尚未接入', LEASE_EXPIRED: '调度租约已过期', NO_HEARTBEAT: '尚无心跳记录',
  NO_BACKUP_RECORD: '尚无备份记录', BACKUP_FAILED: '最近备份失败', BACKUP_RUNNING: '备份正在运行',
  RESTORE_TEST_FAILED: '最近恢复验证失败', LOCAL_RESTORE_NOT_TESTED: '尚未验证本地恢复',
  INDEPENDENT_COPY_NOT_DELIVERED: '独立副本尚未交付', READY: '本地包就绪', PASS: '本地恢复验证通过',
  LOCAL_ONLY: '仅本地', NOT_DELIVERED: '未交付',
  PARSED_NO_NEW_DATA_DATE: '解析完成，但没有新的业务数据日期', NO_BOUND_POLICY: '尚未绑定刷新策略', NO_JOB_DEFINITION: '尚无作业定义',
  NO_RETENTION_POLICY: '尚无留存策略', NO_RETAINED_ROWS: '尚无保留记录', CATEGORY_NOT_SUPPORTED: '该类别尚不支持',
  INCOMPLETE_PROTECTION_OR_INTEGRITY: '行情保留保护状态尚未初始化',
  RETENTION_WINDOW_CONFLICT: '留存配置不足以覆盖受保护历史窗口；继续保留窗口与边界数据，请检查留存配置',
  NO_SCHEMA_EVIDENCE: '结构版本证据未提供', INCOMPLETE_COVERAGE: '覆盖不完整', NO_ACCEPTED_MARKET_DATA: '尚无已接纳行情日期',
  LEASE_LOST: '运行失去租约，保留已提交进度', NOT_VALIDATED: '未经验证', VALIDATED: '已验证',
  SOURCE_IDENTIFIER: '来源标识级证据', MARKET_SOURCE_REVISION: '来源版本级证据', USER_MANUAL: '用户人工确认',
  MANUAL_MAINTENANCE: '人工维护', RELEASE: '软件发布', RECOVERY: '恢复记录', LATEST: '只处理最近槽位', SKIP: '跳过错过槽位',
  PROTECTED_REFERENCE: '引用仍受保护', PARSE_FAILED: '数据解析失败', SOURCE_CAPTURE_FAILED: '来源采集失败',
  PRESENT: '已保留', PRUNING: '清理中', PRUNED: '已裁剪', MISSING: '缺失',
  JOB_ERROR: '作业执行失败，需检查运行记录', DB_LOCKED: '数据库正忙，本次作业未完成',
  FEE_RECOVERY_TIME_UNVERIFIED: '历史资料缺少逐份成功复核的时刻，暂不能确认旧失败的恢复边界',
  CALENDAR_UNKNOWN: '交易日历尚未确认，无法判断业务数据是否应更新',
  UNBOUND_SOURCE_RECORDS: '这些来源资料未绑定运行策略，不能据此判断采集失败；其中可包含已由业务来源处理的元数据、目录与公告，需核对运行用途',
  SOURCE05_BUDGET_UNAVAILABLE: '本次债券报价采集预算不可用，已跳过；需核对预算与下次计划',
  SOURCE_BUDGET_UNAVAILABLE: '本次受采集预算、最小间隔或退避限制而跳过，未取得新数据；请核对下次计划',
  SOURCE_BUDGET: '本次已达到采集次数预算而跳过，未取得新数据；请核对下次计划',
  SOURCE_BUDGET_INTERVAL: '距上次采集尚未满足最小间隔，本次跳过，未取得新数据',
  SOURCE_BUDGET_BACKOFF: '来源仍在退避等待期，本次跳过，未取得新数据',
  SOURCE_BUDGET_HOST_BACKOFF: '来源站点仍在退避等待期，本次跳过，未取得新数据',
  SOURCE06_UPSTREAM_BACKOFF: '上游债券条款来源仍在退避等待期，本次跳过，未取得新数据',
  NO_CURRENT_QUOTE_OR_PROTECTED_CODE: '本次没有当前报价或受保护的待处理代码，未执行新采集',
  COLLECTION_SKIPPED_PENDING: '部分来源按明确约束跳过，本次未取得完整的新采集结果；请核对各来源原因与后续计划',
  SOURCE06_REFERENCES_ALREADY_PRESENT: '债券条款已保留，本次未重复采集',
  SNAPSHOT_DISABLED: '当前运行配置未启用月度快照',
  COLLECTION_DISABLED: '已确认的业务来源均明确未启用采集',
  COLLECTION_RUNNING: '采集作业正在运行，尚未完成本次覆盖验证',
  COLLECTION_JOB_STATE_UNVERIFIED: '采集作业状态无法验证，需核对运行记录',
  LATEST_COLLECTION_REPORT_UNAVAILABLE: '最新作业尚无匹配的采集回执，无法确认本次覆盖结果',
  MISSED_SLOT: '已错过计划槽位，按既定策略跳过', SKIPPED_CALENDAR: '当前不在允许采集的日期或时间范围',
  FORMAL_SINGLE_ROUND_PAUSED: '当天统一采集，此轮已暂停',
  SKIPPED_BUDGET: '本次采集预算不足，已跳过', FENCE_LOST: '作业执行权已失效，保留已提交进度',
}
function acquisitionReason(code:string):string|null {
  if(!/^(EID_SUMMARY|EID_NOTICE|FUND_RETURN)_/.test(code))return null
  if(/HTTP_(401|403|405|412)$/.test(code))return '来源限制或拒绝访问，不代表没有资料'
  if(/HTTP_429$|BUDGET|BACKOFF|EXPIRED/.test(code))return '受限流、额度或时间窗口限制，等待下一合法计划'
  if(/HTTP_5\d\d$/.test(code))return '来源服务暂时异常，不代表没有资料'
  if(/NETWORK|FETCH|TRANSPORT/.test(code))return '来源网络获取失败，属于技术问题'
  if(/PDF/.test(code))return 'PDF获取或解析未完成，属于技术问题'
  return '资料解析或校验未完成，不能判断为官方没有资料'
}
export const operationalReason = (value: string | null | undefined) => value ? [...new Set(value.split(';').map(part => {
  const code = part.trim().replace(/^(?:current|metric|configuration):/, '')
  const token = bondQuoteBudgetSkips.includes(code) ? 'SOURCE05_BUDGET_UNAVAILABLE' : code
  return messages[token] ?? noticeFailure(token)?.label ?? (token.startsWith('SOURCE05_') ? diagnosticReason(token) : null) ?? acquisitionReason(token) ?? reason(token)
}))].join('；') : reason(value)
export const operationalLabel = (value: string | null | undefined) => value && messages[value] ? messages[value] : label(value)
