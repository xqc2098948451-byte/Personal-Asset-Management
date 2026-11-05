import { label, reason } from '../read/format'
export const present = (value: string | number | null | undefined, unit = '') => value == null ? '未提供' : `${value}${unit ? ` ${unit}` : ''}`
export const yes = (value: boolean | null | undefined) => value == null ? '未知' : value ? '是' : '否'
export const when = (value: string | null | undefined) => value == null ? '未提供' : `${new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hour12: false }).format(new Date(value))}（北京时间）`
export const kind = (value: string) => ({ nav: '基金净值', fx: '汇率', index: '指数', gold: '黄金', quote: '债券报价', constraint: '申购约束', metadata_status: '元数据状态', body: '原文' })[value] ?? value
const messages: Record<string, string> = {
  YIELD_NOT_COLLECTED: '尚未采集收盘收益率曲线',
  YIELD_RESULT_UNVERIFIED: '已有采集记录，完成结果待核实或已中断；不会自动重跑',
  YIELD_COLLECTION_FAILED: '最近收盘收益率曲线采集失败',
  YIELD_COMPLETE: '最近采集已完成；业务日期沿用来源原值',
  YIELD_HEALTH_METADATA_UNVERIFIED: '收盘收益率曲线采集元数据尚无法验证',
  FUND_CNY_NAV: '人民币基金净值', FUND_METADATA: '基金身份与规则', FUND_PURCHASE_CONSTRAINTS: '基金申购状态与限额',
  ABC_0002_BOND_QUOTES: '农业银行 0002 柜台现券报价（五类债券）', BOND_CONTRACTS: '已确认债券条款',
  NO_ADMITTED_LIVE_PRODUCER: '未准入实时采集', CLOSED_AS_ALLOWED: '按既有决定关闭；未准入实时采集',
  DAILY_CLOSE_DISPLAY_ONLY: '每日收盘参考行情（仅展示）',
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
  ORIGINAL_FACT_DATES_RETAINED: '本次实际复核，保留原业务日期',
  BACKUP_PROVIDER_NOT_IMPLEMENTED_WU039: '备份提供方尚未接入', LEASE_EXPIRED: '调度租约已过期', NO_HEARTBEAT: '尚无心跳记录',
  NO_BACKUP_RECORD: '尚无备份记录', BACKUP_FAILED: '最近备份失败', BACKUP_RUNNING: '备份正在运行',
  RESTORE_TEST_FAILED: '最近恢复验证失败', LOCAL_RESTORE_NOT_TESTED: '尚未验证本地恢复',
  INDEPENDENT_COPY_NOT_DELIVERED: '独立副本尚未交付', READY: '本地包就绪', PASS: '本地恢复验证通过',
  LOCAL_ONLY: '仅本地', NOT_DELIVERED: '未交付',
  PARSED_NO_NEW_DATA_DATE: '解析完成，但没有新的业务数据日期', NO_BOUND_POLICY: '尚未绑定刷新策略', NO_JOB_DEFINITION: '尚无作业定义',
  NO_RETENTION_POLICY: '尚无留存策略', NO_RETAINED_ROWS: '尚无保留记录', CATEGORY_NOT_SUPPORTED: '该类别尚不支持',
  RETENTION_WINDOW_CONFLICT: '留存配置不足以覆盖受保护历史窗口；继续保留窗口与边界数据，请检查留存配置',
  NO_SCHEMA_EVIDENCE: '结构版本证据未提供', INCOMPLETE_COVERAGE: '覆盖不完整', NO_ACCEPTED_MARKET_DATA: '尚无已接纳行情日期',
  LEASE_LOST: '运行失去租约，保留已提交进度', NOT_VALIDATED: '未经验证', VALIDATED: '已验证',
  SOURCE_IDENTIFIER: '来源标识级证据', MARKET_SOURCE_REVISION: '来源版本级证据', USER_MANUAL: '用户人工确认',
  MANUAL_MAINTENANCE: '人工维护', RELEASE: '软件发布', RECOVERY: '恢复记录', LATEST: '只处理最近槽位', SKIP: '跳过错过槽位',
  PROTECTED_REFERENCE: '引用仍受保护', PARSE_FAILED: '数据解析失败', SOURCE_CAPTURE_FAILED: '来源采集失败',
  PRESENT: '已保留', PRUNING: '清理中', PRUNED: '已裁剪', MISSING: '缺失',
  JOB_ERROR: '作业执行失败，需检查运行记录', DB_LOCKED: '数据库正忙，本次作业未完成',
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
  SKIPPED_BUDGET: '本次采集预算不足，已跳过', FENCE_LOST: '作业执行权已失效，保留已提交进度',
}
export const operationalReason = (value: string | null | undefined) => value ? [...new Set(value.split(';').map(part => {
  const token = part.trim().replace(/^(?:current|metric|configuration):/, '')
  return messages[token] ?? reason(token)
}))].join('；') : reason(value)
export const operationalLabel = (value: string | null | undefined) => value && messages[value] ? messages[value] : label(value)
