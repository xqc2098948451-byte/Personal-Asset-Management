import { describe, expect, it } from 'vitest'
import { clone, wire } from '../../../tests/fixtures/read'
import { healthData, readSystem } from './contracts'
import { monitorProblems, monitorCadence, problemGuidance, problemGroups, type MonitorProblem } from './problem-first'
import { fundChecksData } from './fund-checks'

function health() { return readSystem(clone(wire.assets.health), healthData) }
const lane = (fields: Record<string, unknown> = {}) => ({ lane: 'fund-nav', name: '基金净值', status: 'FAILED',
  reason: 'SOURCE_FETCH_FAILED', scheduled_slot: '2026-11-08T02:00:00Z', next_slot: '2026-11-09T02:00:00Z',
  checked_at: '2026-11-08T02:01:00Z', business_date: '2026-11-05', ...fields })
describe('problem-first monitoring evidence', () => {
  it('puts confirmed failures before missing evidence and trading-day sources first without date groups', () => {
    const problem = (id: string, kind: MonitorProblem['kind'], checkedAt: string | null, root = id): MonitorProblem => ({
      id, root, kind, checkedAt, title: id, source: id, impact: '', reason: null, businessDate: null,
      lastSuccess: null, nextCheck: null, technical: [],
    })
    const rows = [problem('new-document', '资料待补', '2026-11-10T02:00:00Z', 'fund-fees'),
      problem('old-service', '运行异常', '2026-11-08T02:00:00Z'),
      problem('old-quote', '采集异常', '2026-11-08T02:00:00Z', 'abc-bond'),
      problem('new-report', '采集异常', '2026-11-09T02:00:00Z', 'fund-returns'),
      problem('unknown', '无法判断', null), problem('difference', '核验差异', '2026-11-09T02:00:00Z')]
    const original = [...rows]
    const groups = problemGroups(rows)
    expect(groups.map(group => group.kind)).toEqual(['运行异常', '采集异常', '核验差异', '无法判断', '资料待补'])
    const ids = groups.flatMap(group => group.rows.map(row => row.id))
    expect(ids).toEqual(['old-service', 'old-quote', 'new-report', 'difference', 'unknown', 'new-document'])
    expect(rows).toEqual(original)
  })
  it('classifies gold and dividend jobs by source, merges lane evidence, and gives actionable next steps', () => {
    const h = health()
    h.collectors.jobs = [{ ...h.collectors.jobs[0]!, job_key: 'dividend-nav-refresh', status: 'FAILED',
      enabled: true, error_category: 'JOB_ERROR', last_attempt_at: '2026-11-08T02:01:00Z' }]
    h.collectors.lanes = [lane({ lane: 'dividend-nav', name: '红利净值', reason: 'SOURCE_FETCH_FAILED' }) as never]
    const rows = monitorProblems({ health: h }).problems.filter(row => row.root === 'dividend-nav')
    expect(rows).toHaveLength(1)
    expect(rows[0]!.kind).toBe('采集异常')
    expect(rows[0]!.technical.join(' ')).toContain('JOB_ERROR')
    expect(rows[0]!.technical.join(' ')).toContain('SOURCE_FETCH_FAILED')
    expect(rows[0]!.reason).toBe('SOURCE_FETCH_FAILED')
    expect(monitorCadence(rows[0]!.root).tier).toBe('开放日披露')
    const guidance = problemGuidance(rows[0]!)
    expect(guidance.owner).toContain('维护者')
    expect(guidance.next).toContain('重新读取')
    expect(guidance.recovery).toContain('成功')
  })
  it('does not manufacture an observer failure before health has loaded', () => {
    expect(monitorProblems({ health: null }).problems).toEqual([])
  })
  it('keeps incomplete monthly fee evidence separate from an actual collection failure', () => {
    const h = health()
    h.collectors.sources = [{ ...h.collectors.sources[0]!, identifier: 'EID_PRODUCT_SUMMARIES', collection_source_id: 'EID_PRODUCT_SUMMARIES',
      enabled: true, status: 'PARTIAL', reason: 'EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE', error_category: null }]
    expect(monitorProblems({ health: h }).problems.find(row => row.root === 'fund-fees')?.kind).toBe('资料待补')
    h.collectors.sources[0]!.reason = 'EID_SUMMARY_COLLECTION_FAILED'
    expect(monitorProblems({ health: h }).problems.find(row => row.root === 'fund-fees')?.kind).toBe('采集异常')
  })
  it('shows one root cause for a failed lane and its source projection, retains business/check dates separately', () => {
    const h = health()
    h.collectors.lanes = [lane() as never]
    h.collectors.sources = [{ ...h.collectors.sources[0]!, identifier: 'SOURCE01', collection_source_id: 'SOURCE01',
      status: 'FAILED', reason: 'SOURCE_FETCH_FAILED', error_category: 'SOURCE_FETCH_FAILED',
      enabled: true, last_attempt_at: '2026-11-08T02:01:00Z' }]
    const rows = monitorProblems({ health: h })
    const nav = rows.problems.filter(row => row.root === 'fund-nav')
    expect(nav).toHaveLength(1)
    expect(nav[0]).toMatchObject({ kind: '采集异常', checkedAt: '2026-11-08T02:01:00Z', businessDate: '2026-11-05', nextCheck: '2026-11-09T02:00:00Z' })
    expect(nav[0]!.impact).toContain('净值')
    expect(rows.other.some(row => row.lane === 'fund-nav')).toBe(false)
  })
  it('separates missing report coverage from a not-due first execution and unchanged data', () => {
    const h = health()
    h.collectors.lanes = [lane({ lane: 'fund-returns', name: '基金报告收益', status: 'PENDING', reason: null }),
      lane({ lane: 'gold-nav', name: '黄金基金净值', status: 'PENDING', checked_at: null, reason: null }),
      lane({ lane: 'abc-bond', name: '债券报价', status: 'UNCHANGED', reason: null })] as never
    const rows = monitorProblems({ health: h })
    expect(rows.problems.find(row => row.root === 'fund-returns')?.kind).toBe('资料待补')
    expect(rows.problems.some(row => row.root === 'gold-nav')).toBe(false)
    expect(rows.other.map(row => row.lane)).toContain('gold-nav')
    expect(rows.other.map(row => row.lane)).toContain('abc-bond')
  })
  it('does not let a newer lane success erase an independently newer failure', () => {
    const h = health()
    h.collectors.lanes = [lane({ status: 'UNCHANGED', reason: null })] as never
    h.collectors.sources = [{ ...h.collectors.sources[0]!, identifier: 'SOURCE01', collection_source_id: 'SOURCE01',
      status: 'FAILED', reason: 'SOURCE_FETCH_FAILED', error_category: 'SOURCE_FETCH_FAILED',
      enabled: true, last_attempt_at: '2026-11-08T03:01:00Z' }]
    expect(monitorProblems({ health: h }).problems.find(row => row.root === 'fund-nav')?.checkedAt).toBe('2026-11-08T03:01:00Z')
  })
  it('merges the affected fund metrics in one issue and uses the actual recorded check time', () => {
    const metric = { expected: '3000', reported: '2998', difference: '-2', status: 'DIFFERENCE' }
    const matched = { ...metric, difference: '0', status: 'MATCH' }
    const checks = fundChecksData({ rule_status: 'USER_RULE_UNVERIFIED', upcoming: [], rows: [{ id: 'check-1',
      fund_code: '017641', module: 'equity', period: '2026-11', as_of_date: '2026-11-07', checked_at: '2026-11-08T03:00:00Z',
      comparison: { units: metric, total_cost: metric, market_value: matched, unrealized_pl: matched, unrealized_return: matched },
      prediction: { reasons: [], applications: [] } }] })
    const rows = monitorProblems({ health: health(), checks })
    expect(rows.problems.filter(row => row.kind === '核验差异')).toHaveLength(1)
    expect(rows.problems.find(row => row.kind === '核验差异')?.impact).toContain('份额、总成本')
    expect(rows.problems.find(row => row.kind === '核验差异')?.checkedAt).toBe('2026-11-08T03:00:00Z')
  })
  it('missing runtime proof is unknown, not current healthy or a collection failure', () => {
    const rows = monitorProblems({ health: health() })
    expect(rows.problems.find(row => row.id === 'runtime-observation')?.kind).toBe('无法判断')
  })
  it('scheduled calendar and budget skips stay in planned waiting rather than current failures', () => {
    const h = health()
    h.collectors.lanes = [lane({ status: 'UNKNOWN', reason: 'SKIPPED_CALENDAR' })] as never
    const rows = monitorProblems({ health: h })
    expect(rows.problems.some(row => row.root === 'fund-nav')).toBe(false)
    expect(rows.other.map(row => row.lane)).toContain('fund-nav')
  })
  it('an incomplete independent observation cannot establish healthy current runtime', () => {
    const h = health()
    h.runtime_observation = { status: 'UNKNOWN', reason: null, sampled_at: '2026-11-08T02:00:00Z', units: [],
      tls_alive: 'ALIVE', database_integrity: 'PASSED' } as never
    expect(monitorProblems({ health: h }).problems.some(row => row.id === 'runtime-observation' && row.kind === '无法判断')).toBe(true)
  })
  it('retains known service and backup failures when the verified observer overall result is unknown', () => {
    const h = health()
    h.runtime_observation = { status: 'UNKNOWN', reason: null, sampled_at: '2026-11-08T02:00:00Z',
      units: [{ unit: 'pam-scheduler.service', active: false, failed: true, restarts: 1 }],
      tls_alive: 'ALIVE', database_integrity: 'PASSED', backup: { daily_status: 'FAILED', restore_status: 'VERIFIED', error_category: 'BACKUP_FAILED' } } as never
    const rows = monitorProblems({ health: h }).problems
    expect(rows.find(row => row.id === 'runtime-services')?.kind).toBe('运行异常')
    expect(rows.find(row => row.id === 'runtime-backup')?.kind).toBe('运行异常')
    expect(rows.find(row => row.id === 'runtime-observation')?.reason).not.toBe('OBSERVATION_PROFILE_UNVERIFIED')
  })
  it('shows a protective stop requirement before the marker has been created', () => {
    const h = health()
    h.runtime_observation = { status: 'STOP_REQUIRED', reason: null, sampled_at: '2026-11-08T02:00:00Z', stop_requested: false,
      units: ['pam-web.service', 'pam-caddy.service'].map(unit => ({ unit, active: true, failed: false, restarts: 0 })),
      tls_alive: 'ALIVE', database_integrity: 'PASSED', backup: { daily_status: 'CURRENT', restore_status: 'VERIFIED' } } as never
    expect(monitorProblems({ health: h }).problems.find(row => row.id === 'protective-stop')?.kind).toBe('运行异常')
  })
  it('preserves a known previous success when source, job and lane share the same root failure', () => {
    const h = health()
    h.collectors.lanes = [lane() as never]
    h.collectors.sources = [{ ...h.collectors.sources[0]!, identifier: 'SOURCE01', collection_source_id: 'SOURCE01',
      status: 'FAILED', reason: 'SOURCE_FETCH_FAILED', error_category: 'SOURCE_FETCH_FAILED', enabled: true,
      last_attempt_at: '2026-11-08T02:01:00Z' }]
    h.collectors.jobs = [{ ...h.collectors.jobs[0]!, job_key: 'fund-nav-refresh', last_success_at: '2026-11-07T02:01:00Z',
      status: 'FAILED', error_category: 'SOURCE_FETCH_FAILED', enabled: true, last_attempt_at: '2026-11-08T02:01:00Z' }]
    const rows = monitorProblems({ health: h }).problems.filter(row => row.root === 'fund-nav')
    expect(rows).toHaveLength(1)
    expect(rows[0]?.lastSuccess).toBe('2026-11-07T02:01:00Z')
  })
})
