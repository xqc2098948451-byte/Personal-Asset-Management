import { label, reason } from '../read/format'
export const present = (value: string | number | null | undefined, unit = '') => value == null ? '未提供' : `${value}${unit ? ` ${unit}` : ''}`
export const yes = (value: boolean | null | undefined) => value == null ? '未知' : value ? '是' : '否'
export const when = (value: string | null | undefined) => value == null ? '未提供' : `${new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  hour12: false }).format(new Date(value))}（北京时间）`
export const kind = (value: string) => ({ nav: '基金净值', fx: '汇率', index: '指数', gold: '黄金', quote: '债券报价', constraint: '申购约束', metadata_status: '元数据状态', body: '原文' })[value] ?? value
const messages: Record<string, string> = {
  FUND_CNY_NAV: '人民币基金净值', FUND_METADATA: '基金身份与规则', FUND_PURCHASE_CONSTRAINTS: '基金申购状态与限额',
  ABC_0002_BOND_QUOTES: '农业银行 0002 柜台现券报价（五类债券）', BOND_CONTRACTS: '已确认债券条款',
  NO_ADMITTED_LIVE_PRODUCER: '未准入实时采集', CLOSED_AS_ALLOWED: '按既有决定关闭；未准入实时采集',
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
}
export const operationalReason = (value: string | null | undefined) => value && messages[value] ? messages[value] : reason(value)
export const operationalLabel = (value: string | null | undefined) => value && messages[value] ? messages[value] : label(value)
