import type { Health } from './contracts'
import { collectionImpact, monitorEvidence, type MonitorProblem } from './problem-first'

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
export function laneWindow(lane: Pick<Lane, 'today' | 'reason'>): string { return windowLabel(lane.today, lane.reason) }

// Project current problems, not a history feed. Preserve real fault evidence
// across local midnight; today's date never replaces checked_at/business_date.
export function todayProblems(rows: readonly MonitorProblem[],
  health: { collectors: Pick<Health['collectors'], 'lanes' | 'jobs'> } | null): MonitorProblem[] {
  const checks = monitorEvidence(health?.collectors)
  const bySource = new Map(checks.map(({ evidence }) => [evidence.lane, evidence]))
  const coveredRoots = new Set(checks.map(({ root }) => root))
  const disabled = (state?: Today | null) => state?.phase === 'DISABLED' || state?.status === 'DISABLED'
  const stateFor = (row: MonitorProblem) => row.today ?? bySource.get(row.component ?? row.root)?.today ?? undefined
  const problems: MonitorProblem[] = rows.filter(row => !disabled(stateFor(row)))
    .map(row => ({ ...row, today: stateFor(row) }))
  for (const { root, evidence: lane } of checks) {
    const state = lane.today
    if (!state || disabled(state)) continue
    const component = lane.source_checks ? lane.lane : undefined
    const issue = (kind: MonitorProblem['kind'], title: string, reason: string | null, checkedAt: string | null,
      impact = collectionImpact(root)): MonitorProblem => ({
      id: `lane:${lane.lane}`, root, component, kind, title: `${lane.name} · ${title}`, source: lane.name, impact,
      reason, checkedAt, businessDate: lane.business_date, nextCheck: state.next_start ?? lane.next_slot,
      lastSuccess: ['CHANGED', 'UNCHANGED'].includes(lane.status) ? lane.checked_at : null,
      technical: [reason ?? state.status], today: state,
    })
    const matches = (reason: string | null) => problems.find(row => row.root === root && row.component === component && row.reason === reason)
    const fault = state.unresolved
    if (fault) {
      const recoveryUnknown = fault.recovery_status === 'UNKNOWN'
      const reason = recoveryUnknown ? 'FEE_RECOVERY_TIME_UNVERIFIED' : fault.reason
      const kind = recoveryUnknown ? '无法判断' : '采集异常'
      const existing = matches(reason)
      const evidence = [fault.reason ?? 'JOB_ERROR', fault.checked_at].filter((value): value is string => !!value)
      if (existing) {
        if (existing.kind !== '采集异常') existing.kind = kind
        existing.technical = [...new Set([...existing.technical, ...evidence])]
      }
      else {
        const carried = issue(kind, recoveryUnknown ? '恢复状态待核验' : '上轮失败尚未恢复', reason, fault.checked_at)
        carried.technical = [...new Set([...carried.technical, ...evidence])]
        problems.push(carried)
      }
    }
    if (!['OVERDUE', 'UNKNOWN', 'FAILED'].includes(state.status)) continue
    const kind = state.status === 'UNKNOWN' ? '无法判断' : '采集异常'
    const isWindowFailure = state.status === 'FAILED'
    const reason = isWindowFailure && (lane.status === 'PARTIAL' ||
      lane.status === 'FAILED' && (!state.reason || state.reason === 'TODAY_ATTEMPT_FAILED'))
      ? lane.reason : state.reason
    const title = isWindowFailure ? '本轮检查失败' : state.status === 'OVERDUE' ? '超时未完成' : '窗口依据不足'
    const existing = matches(reason)
    if (existing) {
      if (existing.kind !== '采集异常') Object.assign(existing, { kind, title: `${lane.name} · ${title}` })
      continue
    }
    const checkedAt = state.window_start && lane.scheduled_slot === state.window_start ? lane.checked_at : null
    problems.push(issue(kind, title, reason, checkedAt, state.status === 'UNKNOWN' && state.reason?.startsWith('TODAY_')
      ? '尚未取得完整日历或排期依据，无法判断今天是否应更新。' : collectionImpact(root)))
  }
  // Keep the drawer key across refreshes, and give independent causes distinct keys.
  for (const row of problems) if (coveredRoots.has(row.root))
    row.id = `lane:${row.component ?? row.root}:${row.reason ?? row.id}`
  return problems
}
