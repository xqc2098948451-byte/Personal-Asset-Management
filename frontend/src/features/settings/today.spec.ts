import { describe, expect, it } from 'vitest'
import { clone, wire } from '../../../tests/fixtures/read'
import { healthData, readSystem } from './contracts'
import { monitorLanes, monitorProblems, problemGroups } from './problem-first'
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
  it('keeps separate actionable causes and evidence dates under a combined fund task', () => {
    const first = { lane: 'gold-nav', name: '基金池采集', status: 'FAILED', reason: 'SOURCE_FETCH_FAILED',
      scheduled_slot: null, next_slot: null, checked_at: '2026-11-09T10:01:00Z', business_date: '2026-11-07',
      today: daily({ status: 'FAILED' }) }
    const other = { ...first, lane: 'fund-nav-GOLD', name: '共用净值采集',
      reason: 'EXACT_CNY_NAV_VALIDATION_FAILED', checked_at: '2026-11-09T11:01:00Z', business_date: null }
    const h = health(daily({ status: 'FAILED' }), { ...first, name: '黄金基金净值',
      source_checks: [first, other] })
    const rows = todayProblems(monitorProblems({ health: h }).problems, h).filter(row => row.root === 'gold-nav')
    expect(rows.find(row => row.reason === first.reason)).toMatchObject({
      checkedAt: first.checked_at, businessDate: first.business_date, source: '黄金基金净值 · 基金池采集',
    })
    expect(rows.find(row => row.reason === other.reason)).toMatchObject({
      checkedAt: other.checked_at, businessDate: null, source: '黄金基金净值 · 共用净值采集',
    })
    const same = health(daily({ status: 'FAILED' }), { ...first, name: '黄金基金净值',
      source_checks: [first, { ...other, reason: first.reason }] })
    const repeated = todayProblems(monitorProblems({ health: same }).problems, same)
      .filter(row => row.root === 'gold-nav' && row.reason === first.reason)
    expect(repeated.map(row => row.checkedAt)).toEqual([first.checked_at, other.checked_at])
    expect(new Set(repeated.map(row => row.id)).size).toBe(2)
  })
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
    expect(issue.id).toBe('lane:fund-nav:SOURCE_FETCH_FAILED')
    const pending = { ...issue, kind: '资料待补' as const, reason: 'COVERAGE_INCOMPLETE' }
    const distinct = todayProblems([pending], h)
    expect(distinct.map(row => row.reason)).toEqual(['COVERAGE_INCOMPLETE', 'SOURCE_FETCH_FAILED'])
    expect(new Set(distinct.map(row => row.id)).size).toBe(2)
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
  it.each(['FEE_MONTH_VERIFIED', 'WEEKLY_FUND_NO_SLOT_TODAY', 'NAV_MARKET_CLOSED', 'CALENDAR_NO_CHECK_DUE'])(
    'leaves planned %s checks in the task table, including after an earlier check', reason => {
      const h = health(daily({ phase: 'NOT_DUE', status: 'NOT_DUE', reason }),
        { status: 'PENDING', reason, checked_at: '2026-11-09T10:01:00Z' })
      expect(todayProblems(monitorProblems({ health: h }).problems, h).filter(row => row.root === 'fund-nav')).toEqual([])
    })
  it.each(['FAILED', 'OVERDUE'])('preserves a decisive %s and an independently uncertain recovery or current coverage', status => {
    const h = health(daily({ phase: 'AFTER', status, reason: status === 'FAILED' ? 'PARSE_FAILED' : 'TODAY_WINDOW_MISSED',
      unresolved: { scheduled_slot: '2026-11-09T10:00:00Z', checked_at: '2026-11-09T10:01:00Z',
        reason: 'SOURCE_FETCH_FAILED', recovery_status: 'UNKNOWN' } }), { status: 'PENDING', reason: 'COVERAGE_INCOMPLETE' })
    const rows = todayProblems(monitorProblems({ health: h }).problems, h).filter(row => row.root === 'fund-nav')
    expect(rows.map(row => [row.kind, row.reason])).toContainEqual(['无法判断', 'FEE_RECOVERY_TIME_UNVERIFIED'])
    expect(rows.map(row => [row.kind, row.reason])).toContainEqual(['采集异常', h.collectors.lanes![0].today?.reason])
    expect(new Set(rows.map(row => row.id)).size).toBe(rows.length)
  })
  it('corrects an overdue projection only for a documented skip of this exact job and window', () => {
    const slot = '2026-11-10T10:00:00Z'
    const h = health(daily({ phase: 'AFTER', status: 'OVERDUE', reason: 'TODAY_WINDOW_MISSED',
      unresolved: { scheduled_slot: '2026-11-09T10:00:00Z', checked_at: '2026-11-09T10:01:00Z', reason: 'PARSE_FAILED' } }),
      { scheduled_slot: slot, status: 'UNKNOWN', reason: 'SKIPPED_BUDGET' })
    const job = { ...h.collectors.jobs[0]!, job_key: 'fund-nav-refresh', scheduled_slot: new Date(slot).toISOString(),
      status: 'SKIPPED' as const, error_category: 'SKIPPED_BUDGET' }
    h.collectors.jobs = [job]
    expect(monitorLanes(h.collectors)[0].today?.status).toBe('NOT_DUE')
    expect(todayProblems([], h).map(row => row.reason)).toEqual(['PARSE_FAILED'])
    expect(h.collectors.lanes![0].today?.status).toBe('OVERDUE')
    job.scheduled_slot = '2026-11-09T10:00:00Z'
    expect(todayProblems([], h).map(row => row.reason)).toContain('TODAY_WINDOW_MISSED')
    job.scheduled_slot = slot
    job.job_key = 'dividend-nav-refresh'
    expect(monitorLanes(h.collectors)[0].today?.status).toBe('OVERDUE')
    job.job_key = 'fund-nav-refresh'
    job.error_category = 'MISSED_SLOT'
    expect(monitorLanes(h.collectors)[0].today?.status).toBe('OVERDUE')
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
