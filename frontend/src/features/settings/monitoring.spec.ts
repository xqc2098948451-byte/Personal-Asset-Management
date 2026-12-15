import { mount } from '@vue/test-utils'
import MonitorOverview from './MonitorOverview.vue'
import { describe, expect, it } from 'vitest'
import { clone, wire } from '../../../tests/fixtures/read'
import { readSystem, healthData } from './contracts'
import { checkDay, currentIssues, groupIssues } from './monitoring'

describe('current monitoring issues', () => {
  it('keeps only current problems, excludes disabled sources, and groups by check day', () => {
    const raw = clone(wire.assets.health)
    Object.assign(raw.data.scheduler, { status: 'DEGRADED', reason: 'LEASE_EXPIRED', observed_at: '2026-11-02T00:00:00+08:00' })
    Object.assign(raw.data.collectors.sources[0], { status: 'FAILED', last_attempt_at: '2026-11-01T23:00:00+08:00' })
    const health = readSystem(raw, healthData)
    const issues = currentIssues(health, null, '2026-11-02T12:00:00+08:00')
    expect(issues.some(row => row.id === 'database')).toBe(false)
    expect(issues.find(row => row.id === 'scheduler')?.status).toBe('异常')
    expect(issues.find(row => row.id.startsWith('source:'))?.businessDate).toBe('2026-10-12')
    const groups = groupIssues(issues)
    expect(groups[0]?.day).toBe('2026-11-02')
    expect(groups.some(group => group.categories.some(category => category.name === '数据源'))).toBe(true)
  })
  it('treats absent check dates and unreadable health as unknown, never healthy', () => {
    expect(checkDay(null)).toBe('检查日期未知')
    expect(currentIssues(null, null, null)).toEqual([])
  })
  it('summarizes repeated risk data failures by affected module', () => {
    const issues = currentIssues(null, wire.assets.risk.data as never, '2026-11-02T12:00:00+08:00')
    expect(issues.length).toBeLessThan(wire.assets.risk.data.data_issues.length)
    expect(issues.some(item => item.source.includes('项规则'))).toBe(true)
    expect(issues.every(item => item.source !== 'current')).toBe(true)
  })
})

const checked = '2026-11-03T04:30:00Z'
function confirmed(source_id = 'SOURCE01') {
  return { source_id, status: 'HEALTHY', reason: null, scope: 'FUND_CNY_NAV', expected_count: 58,
    enabled: true, enabled_at: null, last_attempt_at: '2026-11-02T04:00:00Z', checked_at: '2026-11-02T04:01:00Z',
    captured_at: null, last_outcome: 'UNCHANGED_RECONFIRMED', business_dates: ['2026-10-30'], item_count: 58,
    counts: null, publication_count: 58, item_status_counts: null, timezone: 'Asia/Shanghai', active_start: null,
    active_end: null, min_interval_seconds: null, max_opportunities_per_day: null }
}
function collectorJob() {
  return { status: 'FAILED', reason: null, job_id: 'purchase', job_key: 'purchase-constraint-refresh', enabled: true,
    last_attempt_at: '2026-11-03T04:15:00Z', last_success_at: '2026-11-02T04:00:00Z', scheduled_slot: checked,
    last_outcome: 'FAILED', error_category: 'JOB_ERROR', schema_validation_status: 'NOT_APPLICABLE', last_success_data_date: null }
}
describe('logical collection monitoring', () => {
  it('decodes all six banks and explains a per-bank budget skip under the shared quote job', () => {
    const raw = clone(wire.assets.health)
    const banks = [
      ['SOURCE05', 'ABC_0002_BOND_QUOTES'],
      ['SOURCE05_ICBC', 'ICBC_0001_BOND_QUOTES'],
      ['SOURCE05_BOC', 'BOC_0003_BOND_QUOTES'],
      ['SOURCE05_CCB', 'CCB_0004_BOND_QUOTES'],
      ['SOURCE05_BOCOM', 'BOCOM_0171_BOND_QUOTES'],
      ['SOURCE05_CMB', 'CMB_0172_BOND_QUOTES'],
    ]
    const sources = banks.map(([id, scope]) => ({ ...confirmed(id), scope, latest_job_status: 'FAILED' }))
    Object.assign(sources[4]!, { status: 'SKIPPED', reason: 'SOURCE05_BOCOM_BUDGET_UNAVAILABLE' })
    Object.assign(sources[5]!, { status: 'DEGRADED', reason: 'QUOTE_HTTP_STATUS' })
    Object.assign(raw.data.collectors, {
      confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE', sources },
      jobs: [{ ...collectorJob(), job_id: 'bond-quotes', job_key: 'bond-quote-refresh' }],
      sources: banks.map(([id]) => ({ ...raw.data.collectors.sources[0], identifier: id, collection_source_id: id })),
    })
    const issues = currentIssues(readSystem(raw, healthData), null, checked)
    expect(issues.filter(row => row.id.startsWith('confirmed:')).map(row => row.id))
      .toEqual(['confirmed:SOURCE05_BOCOM', 'confirmed:SOURCE05_CMB'])
    expect(issues.find(row => row.id === 'confirmed:SOURCE05_BOCOM')).toMatchObject({ section: 'pending', source: expect.stringContaining('交通银行') })
    expect(issues.some(row => row.id === 'job:bond-quotes')).toBe(false)
    Object.assign(sources[5]!, { status: 'HEALTHY', reason: null })
    const enrichmentFailure = currentIssues(readSystem(raw, healthData), null, checked)
    expect(enrichmentFailure.find(row => row.id === 'job:bond-quotes')).toMatchObject({ status: '异常' })
  })

  it('groups mapped revisions once and keeps a newer failure over an old receipt and its business date', () => {
    const raw = clone(wire.assets.health)
    Object.assign(raw.data.collectors, { confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE', sources: [confirmed('SOURCE04')] },
      jobs: [collectorJob()], sources: [1, 2].map(n => ({ ...raw.data.collectors.sources[0], source_id: `revision-${n}`,
        collection_source_id: 'SOURCE04', enabled: null, status: 'PARTIAL', reason: 'PARSED_NO_NEW_DATA_DATE', error_category: null })) })
    const issues = currentIssues(readSystem(raw, healthData), null, checked)
    const collection = issues.filter(row => row.category === '数据源' && row.status === '异常')
    expect(collection).toHaveLength(1)
    expect(collection[0]).toMatchObject({ id: 'confirmed:SOURCE04', detail: 'JOB_ERROR', checkedAt: '2026-11-03T04:15:00Z', businessDate: '2026-10-30', section: 'runtime' })
    expect(issues.some(row => row.id === 'job:purchase')).toBe(false)
  })
  it('keeps unbound never-run records readable as one pending group without treating null as enabled or disabled', () => {
    const raw = clone(wire.assets.health)
    raw.data.collectors.sources = Array.from({ length: 96 }, (_, n) => ({ ...raw.data.collectors.sources[0], source_id: `metadata-${n}`,
      enabled: null, enabled_reason: 'NO_BOUND_POLICY', status: 'UNKNOWN', reason: 'NEVER_RUN', error_category: null }))
    const issues = currentIssues(readSystem(raw, healthData), null, checked)
    expect(issues.filter(row => row.id.startsWith('source:'))).toHaveLength(0)
    expect(issues.find(row => row.id === 'unbound-sources')).toMatchObject({ section: 'pending', status: '待确认' })
    expect(issues.find(row => row.id === 'unbound-sources')?.source).toContain('96')
  })
  it('does not hide an actual failed unbound source', () => {
    const raw = clone(wire.assets.health)
    Object.assign(raw.data.collectors.sources[0], { enabled: null, status: 'FAILED', reason: null, error_category: 'PARSE_FAILED' })
    expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id.startsWith('source:'))).toMatchObject({ section: 'runtime', status: '异常' })
  })
  it('separates local backup delivery, disabled collection and missing snapshot from service outages', () => {
    const raw = clone(wire.assets.health)
    Object.assign(raw.data.collectors, { confirmed_collection: { status: 'HEALTHY', reason: null,
      sources: [{ ...confirmed('SOURCE03'), enabled: false, status: 'NOT_AVAILABLE', reason: 'CLOSED_AS_ALLOWED' }] } })
    Object.assign(raw.data.backup_restore, { provider_status: 'PARTIAL', provider_reason: 'INDEPENDENT_COPY_NOT_DELIVERED' })
    Object.assign(raw.data.snapshot, { status: 'UNKNOWN', reason: 'NO_SNAPSHOT_RECORD' })
    const issues = currentIssues(readSystem(raw, healthData), null, checked)
    expect(issues.find(row => row.id === 'backup')).toMatchObject({ section: 'pending', status: '待交付' })
    expect(issues.find(row => row.id === 'confirmed:SOURCE03')).toMatchObject({ section: 'disabled', status: '未启用' })
    expect(issues.find(row => row.id === 'snapshot')).toMatchObject({ section: 'pending' })
  })
  it('preserves missing valuation evidence separately and uses the actual configuration reason', () => {
    const risk = clone(wire.assets.risk.data)
    const rule = { module: 'BOND_DURATION', rule_id: 'bond_duration', rule_version: 'v1', scope: 'bond_portfolio' }
    Object.assign(risk, { data_issues: [{ affected_rule_keys: [rule], data_status: 'MISSING', dependency_id: 'current', input_dates: [],
      provenance: [], reason: 'MISSING', reliable_for_rule: true }],
      unknown_rules: [{ definition: rule, reason: 'TARGET_OR_TOLERANCE_MISSING', missing_dependency_ids: ['configuration'] }] })
    const issues = currentIssues(null, risk as never, checked)
    expect(issues).toHaveLength(1)
    expect(issues[0]).toMatchObject({ section: 'pending', detail: 'TARGET_OR_TOLERANCE_MISSING', status: '待配置' })
  })
})

it('retains an unexplained incomplete coverage summary even when source rows look healthy', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE', sources: [confirmed()] }, sources: [], jobs: [] })
  expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'confirmed-collection')).toMatchObject({ section: 'runtime', status: '异常' })
})
it('keeps configuration-only unknown rules even when there is no data issue row', () => {
  const risk = clone(wire.assets.risk.data)
  Object.assign(risk, { data_issues: [], unknown_rules: [{ definition: { module: 'EXECUTION', rule_id: 'purchase_execution', rule_version: 'v1', scope: 'holding-a' },
    reason: 'EXECUTION_POLICY_MISSING', missing_dependency_ids: ['configuration'], input_dates: [] }] })
  expect(currentIssues(null, risk as never, checked)).toEqual([expect.objectContaining({ section: 'pending', status: '待配置', detail: 'EXECUTION_POLICY_MISSING' })])
})

it('shows each independent execution gap once and counts distinct affected rules', () => {
  const original = { module: 'EXECUTION', rule_id: 'purchase_execution', rule_version: 'v1', scope: 'holding_a' }
  const second = { ...original, scope: 'holding_b' }
  const configOnly = { ...original, scope: 'holding_c' }
  const combined = 'EXECUTION_POLICY_MISSING; current:PURCHASE_CONSTRAINT_MISSING'
  const evaluation = (definition: typeof original, reason: string, missing: string[]) =>
    ({ definition, reason, missing_dependency_ids: missing, input_dates: [] })
  const evidence = (rule: typeof original, date: string) => ({
    affected_rule_keys: [rule], data_status: 'MISSING', dependency_id: 'current', input_dates: [{ as_of_date: date }],
    provenance: [], reason: 'PURCHASE_CONSTRAINT_MISSING', reliable_for_rule: false,
  })
  const risk = { unknown_rules: [evaluation(original, combined, ['configuration', 'current']),
    evaluation(second, combined, ['configuration', 'current']), evaluation(configOnly, 'EXECUTION_POLICY_MISSING', ['configuration'])],
    data_issues: [evidence(original, '2026-11-01'), evidence(original, '2026-11-02'), evidence(second, '2026-10-30')] }
  const issues = currentIssues(null, risk as never, checked)
  expect(issues).toHaveLength(2)
  const policy = issues.find(row => row.detail === 'EXECUTION_POLICY_MISSING')
  expect(policy).toMatchObject({ section: 'pending', status: '待配置', businessDate: '2026-11-02' })
  expect(policy?.rules?.map(rule => rule.scope)).toEqual(['holding_a', 'holding_b', 'holding_c'])
  const facts = issues.find(row => row.detail === 'PURCHASE_CONSTRAINT_MISSING')
  expect(facts).toMatchObject({ section: 'pending', status: '待确认', businessDate: '2026-11-02', dependencies: ['current'] })
  expect(facts?.rules?.map(rule => rule.scope)).toEqual(['holding_a', 'holding_b'])
})

it('normalizes a repeated bare and dependency-qualified cause for a new rule without a data issue row', () => {
  const rule = { module: 'BOND_YTM', rule_id: 'yield', rule_version: 'v2', scope: 'portfolio' }
  const risk = { data_issues: [], unknown_rules: [{ definition: rule, reason: 'YTM_MODE_MISSING; metric:NEW_CAUSE; NEW_CAUSE',
    missing_dependency_ids: ['configuration', 'metric'], input_dates: [] }] }
  const issues = currentIssues(null, risk as never, checked)
  expect(issues).toHaveLength(2)
  expect(issues.find(row => row.detail === 'NEW_CAUSE')).toMatchObject({ section: 'pending', status: '待确认',
    dependencies: ['metric'], rawReasons: ['metric:NEW_CAUSE', 'NEW_CAUSE'] })
})

it('preserves a conflicting dependency alongside an independent configuration task for the same rule', () => {
  const rule = { module: 'EXECUTION', rule_id: 'purchase_execution', rule_version: 'v1', scope: 'portfolio' }
  const risk = { data_issues: [{ affected_rule_keys: [rule], data_status: 'CONFLICT', dependency_id: 'current',
    input_dates: [], reason: 'CONFLICT', reliable_for_rule: false }],
    unknown_rules: [{ definition: rule, reason: 'EXECUTION_POLICY_MISSING; current:CONFLICT',
      missing_dependency_ids: ['configuration', 'current'], input_dates: [] }] }
  const issues = currentIssues(null, risk as never, checked)
  expect(issues).toHaveLength(2)
  const detail = 'EXECUTION_POLICY_MISSING; current:CONFLICT; CONFLICT'
  expect(issues).toEqual(expect.arrayContaining([expect.objectContaining({ section: 'data', status: '异常', detail, id: `risk:EXECUTION:CONFLICT:${detail}` }),
    expect.objectContaining({ section: 'pending', status: '待配置', detail: 'EXECUTION_POLICY_MISSING' })]))
})

it('retains separate data status keys even when two evidence rows have the same reason', () => {
  const rule = { module: 'ALLOCATION', rule_id: 'allocation', rule_version: 'v1', scope: 'portfolio' }
  const risk = { unknown_rules: [], data_issues: ['MISSING', 'STALE', 'CONFLICT'].map(data_status => ({
    affected_rule_keys: [rule], data_status, dependency_id: 'current', input_dates: [], reason: 'INPUT_UNRELIABLE', reliable_for_rule: false })) }
  const issues = currentIssues(null, risk as never, checked)
  expect(issues.map(row => row.id)).toEqual(['MISSING', 'STALE', 'CONFLICT'].map(status => `risk:ALLOCATION:${status}:INPUT_UNRELIABLE`))
  expect(issues.map(row => row.status)).toEqual(['无法判断', '无法判断', '异常'])
  expect(issues.every(row => row.section === 'data')).toBe(true)
})

it('uses the assessment timestamp when supplied, preserving an unknown assessment time', () => {
  const rule = { module: 'EXECUTION', rule_id: 'purchase_execution', rule_version: 'v1', scope: 'portfolio' }
  const risk = { data_issues: [], unknown_rules: [{ definition: rule, reason: 'EXECUTION_POLICY_MISSING',
    missing_dependency_ids: ['configuration'], input_dates: [] }] }
  const assessmentTime = '2026-10-30T03:00:00Z'
  expect(currentIssues(null, risk as never, checked, null, assessmentTime)[0]?.checkedAt).toBe(assessmentTime)
  expect(currentIssues(null, risk as never, checked, null, null)[0]?.checkedAt).toBeNull()
})
it('retains current notice gaps from a shared evidence row even when only one holding also lacks policy', () => {
  const first = { module: 'EXECUTION', rule_id: 'purchase_execution', rule_version: 'v1', scope: 'holding_a' }
  const second = { ...first, scope: 'holding_b' }, third = { ...first, scope: 'holding_c' }
  const reason = 'PURCHASE_CONSTRAINT_MISSING'
  const issues = currentIssues(null, { data_issues: [{ affected_rule_keys: [first, second], data_status: 'MISSING',
    dependency_id: 'current', input_dates: [], reason, reliable_for_rule: false }],
    unknown_rules: [{ definition: first, reason: 'EXECUTION_POLICY_MISSING; current:' + reason, missing_dependency_ids: ['configuration', 'current'] },
      { definition: third, reason: 'current:' + reason, missing_dependency_ids: ['current'] }] } as never, checked)
  expect(issues).toHaveLength(2)
  expect(issues.find(row => row.detail === reason)?.rules?.map(rule => rule.scope).sort()).toEqual(['holding_a', 'holding_b', 'holding_c'])
})
it('preserves a confirmed failure when a newer job has an unknown result', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE',
    sources: [{ ...confirmed('SOURCE04'), status: 'FAILED', reason: 'PARSE_FAILED' }] },
    jobs: [{ ...collectorJob(), status: 'UNKNOWN', error_category: null }], sources: [] })
  expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'confirmed:SOURCE04')).toMatchObject({
    status: '异常', detail: 'PARSE_FAILED' })
})
it('retains an explicitly disabled collection aggregate as closed information', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'SKIPPED', reason: 'COLLECTION_DISABLED', sources: [] } })
  expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'confirmed-collection')).toMatchObject({ section: 'disabled', status: '未启用' })
})
it('does not create configuration tasks for metadata already covered by an enabled logical source', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'HEALTHY', reason: null, sources: [confirmed('SOURCE02')] },
    sources: [1, 2].map(n => ({ ...raw.data.collectors.sources[0], source_id: `metadata-${n}`, collection_source_id: n === 1 ? 'SOURCE02' : null,
      enabled: null, enabled_reason: 'NO_BOUND_POLICY', status: 'UNKNOWN', reason: 'NEVER_RUN', error_category: null })) })
  const issue = currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'unbound-sources')
  expect(issue?.source).toContain('1 条')
})
it('keeps a mapped job failure with an unknown attempt time visible instead of assuming an old receipt supersedes it', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'HEALTHY', reason: null, sources: [confirmed('SOURCE04')] },
    jobs: [{ ...collectorJob(), last_attempt_at: null }], sources: [] })
  expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'confirmed:SOURCE04')).toMatchObject({ status: '异常', detail: 'JOB_ERROR', checkedAt: null })
})
it('uses explicit maintenance settings to distinguish disabled cleanup from an unknown first run', async () => {
  const { settingsData } = await import('./contracts')
  const raw = clone(wire.assets.health), settings = clone(wire.assets.settings)
  Object.assign(raw.data.retention_maintenance, { status: 'UNKNOWN', reason: 'NEVER_RUN' })
  Object.assign(settings.data.retention_job, { enabled: false })
  const items = currentIssues(readSystem(raw, healthData), null, checked, readSystem(settings, settingsData))
  expect(items.find(row => row.id === 'retention')).toMatchObject({ section: 'disabled', status: '未启用', detail: 'CLEANUP_DISABLED' })
})
it('keeps an unknown confirmed-source activation pending rather than counting it as running', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'HEALTHY', reason: null, sources: [{ ...confirmed(), enabled: null }] }, sources: [] })
  expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'confirmed:SOURCE01')).toMatchObject({ section: 'pending', status: '待确认' })
})

it.each(['DEGRADED', 'PARTIAL', 'UNKNOWN'] as const)('retains whole-batch %s when a later member succeeds and a sibling also fails', wholeStatus => {
  const raw = clone(wire.assets.health)
  const source = { ...confirmed('SOURCE04'), status: wholeStatus, reason: 'JOB_ERROR', last_attempt_at: '2026-11-03T04:00:00Z',
    latest_job_status: 'FAILED', latest_job_error_category: 'JOB_ERROR', latest_job_started_at: '2026-11-03T04:00:00Z', latest_job_finished_at: '2026-11-03T04:02:00Z' }
  const sibling = { ...confirmed('SOURCE01'), status: 'FAILED', reason: 'PARSE_FAILED' }
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE', sources: [source, sibling] },
    jobs: [{ ...collectorJob(), last_attempt_at: '2026-11-03T04:00:00Z' }], sources: [{ ...raw.data.collectors.sources[0],
      source_id: 'member', collection_source_id: 'SOURCE04', enabled: null, status: 'HEALTHY', reason: null, error_category: null,
      last_attempt_at: '2026-11-03T04:01:00Z' }] })
  const result = currentIssues(readSystem(raw, healthData), null, checked)
  expect(result.find(row => row.id === 'confirmed:SOURCE04')).toMatchObject({ section: 'runtime',
    status: wholeStatus === 'UNKNOWN' ? '无法判断' : '异常', detail: 'JOB_ERROR', checkedAt: '2026-11-03T04:00:00Z', businessDate: '2026-10-30' })
  expect(result.find(row => row.id === 'confirmed:SOURCE01')).toMatchObject({ status: '异常', detail: 'PARSE_FAILED' })
})
it('accepts recovery only from a later whole-batch receipt and does not replay an earlier member failure', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'HEALTHY', reason: null,
    sources: [{ ...confirmed('SOURCE04'), last_attempt_at: '2026-11-03T04:00:00Z', checked_at: '2026-11-03T04:02:00Z' }] }, jobs: [],
    sources: [{ ...raw.data.collectors.sources[0], source_id: 'member', collection_source_id: 'SOURCE04', enabled: null,
      status: 'FAILED', reason: null, error_category: 'PARSE_FAILED', last_attempt_at: '2026-11-03T04:01:00Z' }] })
  expect(currentIssues(readSystem(raw, healthData), null, checked).some(row => row.id === 'confirmed:SOURCE04')).toBe(false)
})

it('keeps native budget skips visible as pending rather than successful collection or a service outage', async () => {
  const native = (await import('../../../tests/fixtures/native-budget-collection.json')).default
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { ...native.collectors, sources: [] })
  const issues = currentIssues(readSystem(raw, healthData), null, checked)
  for (const id of ['SOURCE01', 'SOURCE02', 'SOURCE04']) expect(issues.find(row => row.id === `confirmed:${id}`))
    .toMatchObject({ section: 'pending', status: '待确认', detail: 'SOURCE_BUDGET_UNAVAILABLE' })
  expect(issues.find(row => row.id === 'confirmed-collection')).toMatchObject({ section: 'pending', status: '待确认', detail: 'COLLECTION_SKIPPED_PENDING' })
  expect(issues.filter(row => row.category === '数据源' && row.section === 'runtime')).toHaveLength(0)
})
it.each(['FAILED', 'DEGRADED', 'PARTIAL', 'UNKNOWN'] as const)('does not downgrade native budget coverage with a concrete %s source', async status => {
  const native = (await import('../../../tests/fixtures/native-budget-collection.json')).default
  const raw = clone(wire.assets.health), collection = clone(native.collectors.confirmed_collection)
  Object.assign(collection.sources[0]!, { status, reason: 'SOURCE_BUDGET_UNAVAILABLE' })
  Object.assign(raw.data.collectors, { confirmed_collection: collection, jobs: [], sources: [] })
  const issues = currentIssues(readSystem(raw, healthData), null, checked)
  expect(issues.find(row => row.id === 'confirmed:SOURCE01')).toMatchObject({ section: 'runtime', status: status === 'UNKNOWN' ? '无法判断' : '异常' })
  expect(issues.some(row => row.detail === 'COLLECTION_SKIPPED_PENDING')).toBe(false)
})
it.each(['UNRECOGNIZED_SKIP', null])('retains unknown coverage for an unexplained skip %s', reason => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, { confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE',
    sources: [{ ...confirmed(), status: 'SKIPPED', reason, last_outcome: 'SKIPPED' }] }, jobs: [], sources: [] })
  expect(currentIssues(readSystem(raw, healthData), null, checked).find(row => row.id === 'confirmed-collection')).toMatchObject({ section: 'runtime', status: '异常' })
})
it('accepts CALENDAR_REVISION_UNRESOLVED detail reason on calendar collection lane', () => {
  const raw = clone(wire.assets.health)
  Object.assign(raw.data.collectors, {
    lanes: [{
      lane: 'calendar',
      name: '官方交易日历',
      status: 'FAILED',
      scheduled_slot: '2026-12-07T00:15:00Z',
      next_slot: null,
      checked_at: '2026-12-07T00:15:05Z',
      business_date: null,
      reason: 'CALENDAR_REVISION_UNRESOLVED:cn_sse@2027',
    }],
  })
  const parsed = readSystem(raw, healthData)
  expect(parsed.collectors.lanes?.[0]?.reason).toBe('CALENDAR_REVISION_UNRESOLVED:cn_sse@2027')
})

it('keeps the highest priority visible while combining issue filters', async () => {
  const base = { root: 'scheduler', impact: '', source: '', reason: null, checkedAt: null,
    businessDate: null, lastSuccess: null, nextCheck: null, technical: [] }
  const wrapper = mount(MonitorOverview, { props: {
    problems: [{ ...base, id: 'a', title: '行情', kind: '资料待补' },
      { ...base, id: 'b', title: '数据库', kind: '运行异常' }],
    schedulerLabel: '', databaseLabel: '', unavailable: false, busy: false, problemNote: '', summary: '2 项',
  } })
  expect(wrapper.get('.issue-summary').text()).toContain('最高严重度高 · 运行异常 1 项')
  const press = async (name: string) => wrapper.findAll('.issue-filters button').find(b => b.text() === name)!.trigger('click')
  await press('低')
  expect(wrapper.findAll('.monitor-category')).toHaveLength(1)
  await press('资料待补')
  await wrapper.get('input[type=search]').setValue('数据库')
  expect(wrapper.findAll('.monitor-category')).toHaveLength(0)
  await press('清除筛选')
  expect(wrapper.findAll('.monitor-category')).toHaveLength(2)
  wrapper.unmount()
})
