import { describe, expect, it } from 'vitest'
import { clone, wire } from '../../../tests/fixtures/read'
import { healthData, readSystem } from './contracts'
import { monitorProblems, problemGroups } from './problem-first'
import { laneWindow, todayProblems } from './today'

const daily = (changes = {}) => ({ date: '2026-11-10', evaluated_at: '2026-11-10T10:10:00Z',
  phase: 'WITHIN', status: 'WAITING', window_start: '2026-11-10T10:00:00Z', window_end: '2026-11-10T10:15:00Z',
  next_start: '2026-11-10T11:00:00Z', continuing: false, reason: null, ...changes })
function health(today: unknown, changes = {}) {
  const value = clone(wire.assets.health)
  Object.assign(value.data.collectors, { lanes: [{ lane: 'fund-nav', name: '基金净值', status: 'PENDING', reason: null,
    scheduled_slot: null, checked_at: null, next_slot: null, business_date: null, today, ...changes }] })
  return readSystem(value, healthData)
}
describe('today-only monitor presentation', () => {
  it('retains authoritative day and slot bounds, never treating an old business date as failure', () => {
    const h = health(daily({ status: 'COMPLETED' }), { status: 'UNCHANGED', business_date: '2026-09-30' })
    expect(h.collectors.lanes![0].today?.date).toBe('2026-11-10')
    expect(todayProblems([], h)).toEqual([])
    expect(laneWindow(h.collectors.lanes![0])).toContain('窗口内')
    expect(laneWindow(h.collectors.lanes![0])).toContain('已检查')
  })
  it('waiting before a window is not a collection failure, after the deadline a missing slot is a problem', () => {
    expect(todayProblems([], health(daily({ phase: 'BEFORE' })))).toHaveLength(0)
    const problems = todayProblems([], health(daily({ phase: 'AFTER', status: 'OVERDUE', reason: 'TODAY_WINDOW_MISSED' })))
    expect(problems).toHaveLength(1)
    expect(problems[0].title).toContain('超时未完成')
    expect(problems[0].checkedAt).toBeNull()
    const stale = todayProblems([], health(daily({ phase: 'AFTER', status: 'OVERDUE' }), {
      status: 'UNCHANGED', checked_at: '2026-11-09T10:01:00Z', scheduled_slot: '2026-11-09T10:00:00Z' }))[0]
    expect(stale.checkedAt).toBeNull()
    expect(stale.lastSuccess).toBe('2026-11-09T10:01:00Z')
  })
  it('preserves unresolved previous failures and their true check times instead of showing historical date groups', () => {
    const h = health(daily({ phase: 'BEFORE', status: 'FAILED', continuing: true }), { status: 'FAILED', reason: 'SOURCE_FETCH_FAILED',
      checked_at: '2026-11-09T10:01:00Z', scheduled_slot: '2026-11-09T10:00:00Z' })
    const rows = todayProblems(monitorProblems({ health: h }).problems, h)
    const issue = rows.find(row => row.root === 'fund-nav')!
    expect(issue.checkedAt).toBe('2026-11-09T10:01:00Z')
    expect(issue.today?.continuing).toBe(true)
    expect(problemGroups([issue])[0]).toMatchObject({ rows: [issue] })
    expect(problemGroups([issue])[0]).not.toHaveProperty('days')
  })
  it('a new running round does not hide its previous unresolved failure', () => {
    const h = health(daily({ status: 'RUNNING', continuing: true,
      unresolved: { scheduled_slot: '2026-11-09T10:00:00Z', checked_at: '2026-11-09T10:01:00Z', reason: 'SOURCE_FETCH_FAILED' } }), {
      status: 'RUNNING', scheduled_slot: '2026-11-10T10:00:00Z' })
    const issue = todayProblems([], h)[0]
    expect(issue.kind).toBe('采集异常')
    expect(issue.checkedAt).toBe('2026-11-09T10:01:00Z')
    expect(issue.today?.status).toBe('RUNNING')
    expect(issue.reason).toBe('SOURCE_FETCH_FAILED')
    expect(issue.id).toBe('lane:fund-nav')
    const pending = { ...issue, kind: '资料待补' as const, reason: 'COVERAGE_INCOMPLETE' }
    const promoted = todayProblems([pending], h)
    expect(promoted).toHaveLength(1)
    expect(promoted[0]).toMatchObject({ id: pending.id, kind: '采集异常', reason: 'SOURCE_FETCH_FAILED' })
    const source = { ...issue, id: 'confirmed:SOURCE01' }
    expect(todayProblems([source], h)[0].id).toBe(issue.id)
  })
  it('separates holiday waiting, between-round waiting and unknown schedule basis', () => {
    expect(laneWindow(health(daily({ phase: 'NOT_DUE', status: 'NOT_DUE' })).collectors.lanes![0])).toBe('今日无需更新')
    expect(laneWindow(health(daily({ phase: 'BETWEEN', status: 'COMPLETED' })).collectors.lanes![0])).toContain('窗口外')
    expect(todayProblems([], health(daily({ phase: 'UNKNOWN', status: 'UNKNOWN', reason: 'TODAY_CALENDAR_UNAVAILABLE' })))[0].kind).toBe('无法判断')
    expect(laneWindow(health(undefined).collectors.lanes![0])).toBe('窗口依据未提供')
    expect(laneWindow(health(daily({ status: 'COMPLETED' }), { reason: 'CALENDAR_NOT_PUBLISHED' }).collectors.lanes![0])).toContain('等待披露')
  })
  it('labels intentionally skipped slots without showing a collection error', () => {
    const h = health(daily({ phase: 'BETWEEN', status: 'NOT_DUE', reason: 'NO_ACTIVE_NAV_TARGETS' }),
      { status: 'UNCHANGED', reason: 'NO_ACTIVE_NAV_TARGETS' })
    expect(laneWindow(h.collectors.lanes![0])).toBe('窗口外 · 等待下一轮 · 本轮无需采集')
    expect(todayProblems([], h)).toEqual([])
  })
  it('does not call ambiguous historical recovery a continuing failure or a success', () => {
    const h = health(daily({ status: 'RUNNING', continuing: false,
      unresolved: { scheduled_slot: '2026-11-09T10:00:00Z', checked_at: '2026-11-09T10:01:00Z',
        reason: 'SOURCE_FETCH_FAILED', recovery_status: 'UNKNOWN' } }), { status: 'RUNNING' })
    const issue = todayProblems([], h)[0]
    expect(issue.kind).toBe('无法判断')
    expect(issue.title).toContain('恢复状态待核验')
    expect(issue.reason).toBe('FEE_RECOVERY_TIME_UNVERIFIED')
    expect(issue.checkedAt).toBe('2026-11-09T10:01:00Z')
    expect(issue.today?.continuing).toBe(false)
  })
})
