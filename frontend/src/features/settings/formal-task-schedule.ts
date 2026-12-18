import { accountRefresh, marketDataRetention } from './formal-task-catalog'
import { bondCollectionSchedule } from './bond-collection'

export const formalGroups = {
  INTRADAY_CONTINUOUS: '盘中与持续任务',
  WEEKDAY_DAILY: '工作日定时采集',
  WEEKEND_ROUTINE: '周末例行维护',
  REPORT_WINDOW: '收益报告与集中披露',
  UNKNOWN: '频率待核验',
} as const
export type FormalGroup = keyof typeof formalGroups

// Display order follows the first regular slot within each group. See docs/CURRENT_VERSION.md.
const reference = '交易时段 · 每半小时第 5 秒'
const fundNav = '工作日 19:15、20:15、21:15、22:15（09:05、23:30 补缺）'
const fundMetadata = '周六 09:00'
const fundFees = '月度复核 · 周六、周日 18:00'
const fundReports = '周日 09:00 / 披露期工作日 10:10'
const schedules: Record<Exclude<FormalGroup, 'UNKNOWN'>, readonly (readonly [string, string])[]> = {
  INTRADAY_CONTINUOUS: [
    ['SP500', reference], ['NASDAQ100', reference], ['SGE_AU9999', reference], ['XAU_CFD', reference],
    ['abc-bond', bondCollectionSchedule],
    [accountRefresh, '变更 3 秒内触发 / 空闲每 5 分钟'],
  ],
  WEEKDAY_DAILY: [
    [marketDataRetention, '每天 05:30 后（日备前）'],
    ['calendar', '每天 08:15、13:15、20:15'],
    ['dividend-announcements', '工作日 08:38、12:08、15:08、17:08、19:40、21:40（22:40 补查）'],
    ['fx-rate', '工作日 09:30（10:00 条件重试）'],
    ['gold-announcements', '工作日 11:08、20:40（23:08 补查）'],
    ['yield-curve', '开市日 18:00（18:30 条件重试）'],
    ['gold-nav', '工作日 18:00、22:00（09:05、23:30 补缺）'],
    ['fund-announcements-NASDAQ100', '工作日 18:20、20:20（22:20 复核）'],
    ['dividend-nav', '工作日 19:00、20:00、21:00（09:05、23:30 补缺）'],
    ['fund-nav-SP500', fundNav], ['fund-nav-NASDAQ100', fundNav],
    ['fund-announcements-SP500', '工作日 19:20、21:20（22:20 复核）'],
  ],
  WEEKEND_ROUTINE: [
    ['fund-metadata-SP500', fundMetadata], ['fund-metadata-NASDAQ100', fundMetadata],
    ['dividend-metadata', '周六 11:00'], ['gold-metadata', '周六 15:00'],
    ['dividend-fees', '月度复核 · 周六 14:00（周日 15:00 补缺）'],
    ['gold-fees', '月度复核 · 周六 16:00（周日 15:00 补缺）'],
    ['fund-fees-SP500', fundFees], ['fund-fees-NASDAQ100', fundFees],
  ],
  REPORT_WINDOW: [
    ['fund-portfolio', '启用后每半小时检查补采 · 按报告期复核'],
    ['fund-returns-SP500', fundReports], ['fund-returns-NASDAQ100', fundReports],
    ['gold-returns', '周日 10:00 / 披露期工作日 14:10'],
    ['dividend-returns', '周日 11:00、14:00 / 披露期工作日 16:10'],
  ],
}

export const formalTaskSchedule = new Map<string, { group: FormalGroup; label: string; order: number }>()
for (const group of Object.keys(schedules) as (keyof typeof schedules)[]) {
  schedules[group].forEach(([lane, label], order) => formalTaskSchedule.set(lane, { group, label, order }))
}
