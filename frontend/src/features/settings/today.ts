import type { Health } from './contracts'
import type { MonitorProblem } from './problem-first'

type Lane = NonNullable<Health['collectors']['lanes']>[number]
type Today = NonNullable<Lane['today']>
const phases: Record<Today['phase'], string> = {
  BEFORE: '窗口外 · 待开始', WITHIN: '窗口内', BETWEEN: '窗口外 · 等待下一轮', AFTER: '窗口已结束',
  NOT_DUE: '今日无需更新', UNKNOWN: '窗口无法判断', DISABLED: '计划未启用',
}
const outcomes: Record<Today['status'], string> = {
  WAITING: '等待检查', RUNNING: '采集中', COMPLETED: '已检查', FAILED: '采集失败', OVERDUE: '超时未完成',
  NOT_DUE: '', UNKNOWN: '依据不足', DISABLED: '',
}
export function windowLabel(today: Today | null | undefined, reason?: string | null): string {
  if (!today) return '窗口依据未提供'
  if (today.reason === 'COLLECTION_AUTHORIZATION_ENDED') return '运行期限已结束'
  const noCheck = today.status === 'NOT_DUE' && today.phase !== 'NOT_DUE'
  const outcome = noCheck ? '本轮无需采集'
    : ['COMPLETED', 'WAITING'].includes(today.status) && reason?.includes('NOT_PUBLISHED') ? '等待披露'
    : outcomes[today.status]
  return [phases[today.phase], outcome].filter(Boolean).join(' · ')
}
export function laneWindow(lane: Lane): string { return windowLabel(lane.today, lane.reason) }

// Project current problems, not a history feed. Preserve real fault evidence
// across local midnight; today's date never replaces checked_at/business_date.
export function todayProblems(rows: readonly MonitorProblem[], health: Health | null): MonitorProblem[] {
  const lanes = health?.collectors.lanes ?? []
  const problems: MonitorProblem[] = rows.filter(row => lanes.find(lane => lane.lane === row.root)?.today?.phase !== 'DISABLED')
    .map((row, index, selected) => ({ ...row,
      id: lanes.some(lane => lane.lane === row.root) && selected.findIndex(item => item.root === row.root) === index ? `lane:${row.root}` : row.id,
      today: lanes.find(lane => lane.lane === row.root)?.today ?? undefined }))
  for (const lane of lanes) {
    const state = lane.today
    const recoveryUnknown = state?.unresolved?.recovery_status === 'UNKNOWN'
    if (state?.unresolved && state.phase !== 'DISABLED' && (recoveryUnknown || !problems.some(row => row.root === lane.lane && row.kind === '采集异常'))) {
      const carried: MonitorProblem = { id: `lane:${lane.lane}`, root: lane.lane, kind: recoveryUnknown ? '无法判断' : '采集异常',
        title: `${lane.name} · ${recoveryUnknown ? '恢复状态待核验' : '上轮失败尚未恢复'}`,
        impact: recoveryUnknown ? '旧记录未保留逐份复核时间，无法核定历史恢复时刻；保留原失败依据。' :
          '新一轮尚未取得成功结果，上轮失败继续保留。', source: lane.name,
        reason: recoveryUnknown ? 'FEE_RECOVERY_TIME_UNVERIFIED' : state.unresolved.reason,
        checkedAt: state.unresolved.checked_at, businessDate: lane.business_date, lastSuccess: null,
        nextCheck: state.next_start ?? lane.next_slot, technical: [state.unresolved.reason ?? 'JOB_ERROR'], today: state }
      const existing = problems.find(row => row.root === lane.lane)
      // Keep a lane's identity across rounds so quiet refresh preserves open details.
      if (existing) Object.assign(existing, carried, { id: existing.id })
      else problems.push(carried)
    }
    if (!state || !['OVERDUE', 'UNKNOWN', 'FAILED'].includes(state.status)) continue
    const existing = problems.filter(row => row.root === lane.lane)
    if (existing.length) {
      if (state.status === 'OVERDUE') for (const row of existing) {
        row.kind = '采集异常'
        row.title = `${lane.name} · 超时未完成`
      }
      continue
    }
    problems.push({ id: `lane:${lane.lane}`, root: lane.lane,
      kind: state.status === 'UNKNOWN' ? '无法判断' : '采集异常',
      title: `${lane.name} · ${state.status === 'OVERDUE' ? '超时未完成' : state.status === 'FAILED' ? '本轮检查失败' : '窗口依据不足'}`,
      impact: state.status === 'UNKNOWN' ? '尚未取得完整日历或排期依据，无法判断今天是否应更新。' :
        '本轮尚未取得成功检查结果，已接纳的有效资料继续保留。',
      source: lane.name, reason: state.reason,
      checkedAt: lane.scheduled_slot === state.window_start ? lane.checked_at : null, businessDate: lane.business_date,
      lastSuccess: ['CHANGED', 'UNCHANGED'].includes(lane.status) ? lane.checked_at : null,
      nextCheck: state.next_start ?? lane.next_slot, technical: [state.reason ?? state.status], today: state })
  }
  return problems
}
