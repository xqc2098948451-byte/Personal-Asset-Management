import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { api } from '../../api/client'
import MonitorOverview from './MonitorOverview.vue'
import PipelineTopology from './PipelineTopology.vue'
import { buildTopology, pipelineGraph } from './monitor-topology'
import { useMonitorSelection } from './useMonitorSelection'
import FormalOperations from './FormalOperations.vue'
import { backupAdvice } from './format'
import { adminSettingsData, readAdminHealth } from './contracts'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const occurredAt = '2026-11-26T13:09:00Z'
const suppressedBusiness = {
  accounts: 2, assessed: 2, bond_duration: null, bond_ytm: null, purchase_execution: null,
  snapshot_period: '2026-10', snapshot_due: false, snapshot_missing: null,
  daily_snapshot: { status: 'UNKNOWN', reason: 'PRIVACY_THRESHOLD', missing: null },
}
const suppressedAudit = {
  pending_accounts: null, disabled_accounts: null, accounts_changed_24h: null,
  account_cooldowns: null, ip_cooldowns: null,
}

it('puts optional monitor facts in four cells and opens retention details below the row', async () => {
  const baseline = wire.assets.health
  const old = readAdminHealth(baseline)
  expect([old.api_health, old.security_audit, old.database.connections]).toEqual([null, null, null])
  const health = readAdminHealth({ ...baseline, api_health: { elapsed_ms: 1.25, cache_hit: false }, data: {
    ...baseline.data,
    database: { ...baseline.data.database, write_elapsed_ms: 0, connections: { total: 5, active: 2, waiting: 0 } },
    scheduler: { ...baseline.data.scheduler, generation: 8, heartbeat_at: occurredAt, lease_expires_at: '2026-11-26T13:10:00Z' },
    market_refresh: { status: 'HEALTHY', reason: null, last_success_data_date: '2026-11-26' },
    retention_maintenance: { ...baseline.data.retention_maintenance, reason: 'LEASE_LOST',
      counts: { ...baseline.data.retention_maintenance.counts, deleted_observations: 7 } },
    formal_business: { accounts: 6, assessed: 6, bond_duration: 0, bond_ytm: 0, purchase_execution: 0,
      snapshot_period: '2026-10', snapshot_due: false, snapshot_missing: null, daily_snapshot: { status: 'PARTIAL', missing: 3 } },
    security_audit: { pending_accounts: 0, account_cooldowns: null, ip_cooldowns: 3, identifier: 'discarded' },
  } })
  expect(health.security_audit).not.toHaveProperty('identifier')
  expect(() => readAdminHealth({ ...baseline, api_health: { elapsed_ms: -1 } })).toThrow()
  const settings = wire.assets.settings.data
  const wrapper = mount(FormalOperations, { props: { health, settings: adminSettingsData({ ...settings,
    data_versions: { ...settings.data_versions, system_data_generation: 11, market_data_generation: 12 } }),
  now: Date.parse(occurredAt) } })
  try {
    const evidence = wrapper.get('#formal-system-evidence')
    expect(evidence.get('h3').text()).toBe('运行、存储与发布')
    const [database, scheduler, storage] = evidence.findAll('.facts-four > div')
    expect(evidence.findAll('.facts-four > div > dt').map(label => label.text())).toEqual([
      '数据库', '调度与接口', '行情、原件与留存', '最近发布与维护',
    ])
    expect(database.text()).toContain('总数 5 · 活跃 2 · 等待 0 · 数据库写入耗时 0 ms')
    expect(scheduler.text()).toContain('租约代次 8')
    expect(scheduler.text()).toContain('最近心跳 2026-11-26 21:09:00 · 租约到期 21:10:00（北京时间）')
    expect(scheduler.text()).toContain('健康接口读取耗时 1.25 ms · 实时采样')
    expect(storage.text()).toContain('系统 11 · 行情 12')
    expect(storage.text()).toContain('最近接纳业务日期 2026-11-26')
    const toggle = storage.get('button')
    expect(toggle.text()).toBe('留存明细')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(evidence.find('.retention-details').exists()).toBe(false)
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    const details = evidence.get('dl + .retention-details')
    expect(toggle.attributes('aria-controls')).toBe(details.attributes('id'))
    expect(details.text()).toContain('已删除观测7')
    expect(details.text()).toContain('运行失去租约')
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(evidence.find('.retention-details').exists()).toBe(false)
    expect(wrapper.get('[aria-labelledby="formal-business"]').text()).toContain('缺失 3 个账户')
    expect(wrapper.get('[aria-labelledby="formal-security-audit"]').text()).toContain('待激活账号0')
    expect(wrapper.get('[aria-labelledby="formal-security-audit"]').text()).toContain('账号维度登录冷却暂不汇总')
    expect(wrapper.findAll('[aria-labelledby="formal-security-audit"] .facts-five > div')).toHaveLength(5)
  } finally { wrapper.unmount() }
})

it('omits unsampled database write latency', () => {
  const baseline = wire.assets.health
  const health = readAdminHealth({ ...baseline, data: {
    ...baseline.data, database: { ...baseline.data.database, write_elapsed_ms: null },
  } })
  const wrapper = mount(FormalOperations, { props: { health, settings: null, now: Date.parse(occurredAt) } })
  expect(wrapper.get('#formal-system-evidence').text()).not.toContain('数据库写入耗时')
  wrapper.unmount()
})

it.each([
  ['2026-11-26T21:09:00+08:00', ' · 同为最近维护或恢复'],
  ['2026-11-26T16:01:00Z', '最近维护或恢复 2026-11-27 00:01:00'],
])('formats maintenance at %s and preserves both dates for a lease spanning midnight', (maintenanceAt, expected) => {
  const baseline = wire.assets.health
  const config = wire.assets.settings.data
  const settings = adminSettingsData({ ...config,
    software_release: { ...config.software_release, occurred_at: occurredAt },
  })
  const health = readAdminHealth({ ...baseline, data: {
    ...baseline.data,
    maintenance: { ...config.software_release, occurred_at: maintenanceAt },
    scheduler: { ...baseline.data.scheduler, heartbeat_at: '2026-11-26T15:59:00Z', lease_expires_at: '2026-11-26T16:01:00Z' },
  } })
  const wrapper = mount(FormalOperations, { props: { health, settings, now: Date.parse(occurredAt) } })
  const [, scheduler, , release] = wrapper.get('#formal-system-evidence').findAll('.facts-four > div')
  expect(scheduler.text()).toContain('最近心跳 2026-11-26 23:59:00 · 租约到期 2026-11-27 00:01:00（北京时间）')
  expect(release.text()).toContain(expected)
  expect(release.text().match(/2026-11-26 21:09:00/g)).toHaveLength(1)
  wrapper.unmount()
})

it('renders a single three-cell row when all gated counts are suppressed', () => {
  const baseline = wire.assets.health
  const health = readAdminHealth({ ...baseline, data: {
    ...baseline.data, formal_business: suppressedBusiness, security_audit: suppressedAudit,
  } })
  const wrapper = mount(FormalOperations, { props: { health, settings: null, now: Date.parse(occurredAt) } })
  const summary = wrapper.get('[aria-labelledby="formal-business"]')
  expect(summary.get('h3').text()).toBe('业务与安全汇总')
  const checks = summary.findAll('.facts-three > div')
  expect(checks.map(cell => cell.get('dt').text())).toEqual(['已取得估值评估', '资产快照', '安全审计汇总'])
  expect(checks[1].text()).toContain('日资产快照 · 暂不汇总')
  expect(checks[2].text()).toBe('安全审计汇总暂不汇总')
  expect(summary.find('.facts-five').exists()).toBe(false)
  wrapper.unmount()
})

it.each([
  ['债券久期待核对', { bond_duration: 0 }, {}],
  ['债券收益率待核对', { bond_ytm: 0 }, {}],
  ['基金申购规则待核对', { purchase_execution: 0 }, {}],
  ['日资产快照', { daily_snapshot: { status: 'HEALTHY', missing: 0 } }, {}],
  ['待激活账号', {}, { pending_accounts: 0 }],
  ['已停用账号', {}, { disabled_accounts: 0 }],
  ['近 24 小时有管理事件的账号', {}, { accounts_changed_24h: 0 }],
  ['账号维度登录冷却', {}, { account_cooldowns: 0 }],
  ['来源 IP 维度登录冷却', {}, { ip_cooldowns: 0 }],
] as const)('expands both grids when only %s is available', (label, business, audit) => {
  const baseline = wire.assets.health
  const health = readAdminHealth({ ...baseline, data: {
    ...baseline.data,
    formal_business: { ...suppressedBusiness, ...business },
    security_audit: { ...suppressedAudit, ...audit },
  } })
  const wrapper = mount(FormalOperations, { props: { health, settings: null, now: Date.parse(occurredAt) } })
  const summary = wrapper.get('[aria-labelledby="formal-business"]')
  expect(summary.findAll('.facts-three > div')).toHaveLength(6)
  expect(summary.findAll('.facts-five > div')).toHaveLength(5)
  const cell = summary.findAll('dl > div').find(item => item.get('dt').text() === label)!
  expect(cell.get('dd').text()).toContain('0')
  wrapper.unmount()
})

it.each([false, true, false])('loads calendar evidence independently when its drawer opens (available: %s)', async available => {
  const path = '/api/v1/system/settings/?calendar=1'
  const transport = fixtureTransport(available ? { [path]: { schema_version: 'trading-calendars-read-v1', data: {
    evaluated_at: occurredAt, groups: [],
    updates: { status: 'DISABLED', reason: 'CALENDAR_AUTO_REFRESH_DISABLED', runtime: null, store: null },
    subscription_constraints: { status: 'UNKNOWN', reason: 'FUND_STATUS_AND_AMOUNT_LIMITS_REQUIRED' },
    nav_disclosure: { status: 'UNKNOWN', reason: 'PER_FUND_DEADLINES_REQUIRED' },
  } } } : {})
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    expect(request).not.toHaveBeenCalledWith(path)
    const dialog = wrapper.get<HTMLDialogElement>('.collection-tasks dialog')
    dialog.element.showModal = () => { dialog.element.open = true }
    const trigger = available ? '.calendar-link button' : 'button[aria-label="查看官方交易日历详情"]'
    await wrapper.get(trigger).trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith(path)
    const summary = dialog.get('[data-calendar-status] summary').text()
    if (available) expect(summary).toContain('自动更新未启用')
    else {
      expect(summary).toMatch(/状态未获取|读取失败，保留旧视图/)
      expect(dialog.text()).toContain('当前日历更新状态无法判断')
    }
    expect(wrapper.find('#formal-system-evidence').exists()).toBe(true)
  } finally { wrapper.unmount(); request.mockRestore() }
})


it('shows only verified local backup and restore when the independent receipt is pending', async () => {
  const baseline = wire.assets.health
  const verified = { status: 'VERIFIED', checked_at: occurredAt }
  const backup = {
    initial: { status: 'PENDING', captured_at: null, restored_at: null, restored_tables: null, database_guards: null },
    daily: verified, restore: verified, independent: { status: 'PENDING', checked_at: null },
  }
  const response = { ...baseline, data: { ...baseline.data, formal_backup: backup } }
  expect(readAdminHealth(response).formal_backup).toMatchObject(backup)
  const transport = fixtureTransport({ '/api/v1/system/health/': response })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    const card = wrapper.get('[data-backup]')
    expect(card.findAll('.formal-facts dt').map(item => item.text())).toEqual(['本机备份', '本机恢复验证'])
    expect(card.text()).not.toContain('独立副本')
    expect(card.text()).not.toContain(backupAdvice)
    expect(wrapper.find('[data-problem-root="backup:independent"]').exists()).toBe(false)
    expect(wrapper.get('[data-current-problems]').text()).not.toContain('独立副本')
  } finally {
    wrapper.unmount()
    request.mockRestore()
  }
})

it('prioritizes protective stops, separates alerts and distinguishes previous recovery evidence', async () => {
  const runtime = {
    status: 'DEGRADED', reason: 'STOP_REQUESTED', sampled_at: occurredAt, https_reachable: true, tls_not_after: null,
    memory_available_bytes: null, memory_total_bytes: null, disk_free_bytes: 10, disk_total_bytes: 100,
    storage_guard: 'failed', storage_guard_reason: 'LOW_DISK_SPACE', stop_requested: true, units: {},
    alerts: ['FORMAL_SERVICE_RESTARTING', 'LOW_DISK_SPACE', 'STOP_REQUESTED'],
  }
  const failed = { status: 'FAILED', checked_at: occurredAt }
  const backup = {
    initial: { status: 'PENDING', captured_at: null, restored_at: null, restored_tables: null, database_guards: null },
    daily: { ...failed, failure_stage: 'encrypt' }, restore: { ...failed, failure_stage: 'verify' },
    independent: { status: 'VERIFIED', checked_at: occurredAt },
  }
  const baseline = wire.assets.health
  const response = { ...baseline, data: { ...baseline.data, formal_runtime: runtime, formal_backup: backup } }
  const decoded = readAdminHealth(response)
  expect(decoded.formal_runtime).toEqual(runtime)
  expect(decoded.formal_backup).toMatchObject(backup)
  Object.assign(backup, { restore: { status: 'PREVIOUS_VERIFIED', checked_at: occurredAt } })
  const transport = fixtureTransport({ '/api/v1/system/health/': response })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    const anchors = wrapper.findAll('nav[aria-label="桌面监控分区"] a').map(link => link.attributes('href'))
    expect(anchors).toEqual(['#sec-overview', '#sec-timeline', '#sec-tasks', '#sec-lineage', '#sec-ops'])
    for (const anchor of anchors) expect(wrapper.findAll(anchor!)).toHaveLength(1)
    const cards = wrapper.findAll('[data-priority]')
    expect(cards).toHaveLength(3)
    expect(cards[0].text()).toContain('切勿自行删除 STOP_REQUESTED 锁文件')
    expect(cards[1].text()).toContain('磁盘剩余空间不足')
    expect(cards[0].findAll('dt').map(label => label.text())).toEqual(['原因', '影响', '建议'])
    expect(wrapper.findAll('[data-problem-root^="runtime:"]')).toHaveLength(3)
    expect(wrapper.get('.formal-operations').text()).toContain('核心服务正在重启')
    for (const selector of ['[data-backup]', '[data-current-problems]']) {
      const content = wrapper.get(selector).text()
      expect(content).toContain('加密备份时失败')
      expect(content).toContain('不能据此确认今天已备份')
    }
    const drawer = wrapper.get<HTMLDialogElement>('[data-current-problems]')
    drawer.element.showModal = () => { drawer.element.open = true }
    expect(wrapper.get('.view-all').text()).toBe('查看全部 ' + wrapper.findAll('[data-problem-root]').length + ' 项')
    await wrapper.get('.view-all').trigger('click')
    expect(drawer.element.open).toBe(true)
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('reads aggregate totals without loading raw source revisions until the drawer requests them', async () => {
  const baseline = wire.assets.health
  const health = readAdminHealth({ ...baseline, data: { ...baseline.data, collectors: {
    ...baseline.data.collectors, sources: [], channel_groups: { unmapped: {
      total: 850, failed: 1, degraded: 0, partial: 0, unknown: 0, receipt_status: null,
      unhealthy_samples: [], unmapped_count: 850, unmapped_samples: [],
    } },
  } } })
  const graph = buildTopology([], health, new Map())
  const { selection, selectEntity } = useMonitorSelection()
  selectEntity(graph.nodes.find(n => n.id === 'source:unmapped'))
  const page = (identifier: string, next_cursor: string | null) => ({ schema_version: 'system-monitor-v1',
    data: { sources: [{ identifier, source_id: identifier, version: 'V1', status: 'HEALTHY',
      last_attempt_at: null, last_outcome: null, enabled: true }], next_cursor } })
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce(page('child1', 'cursor')).mockResolvedValueOnce(page('child2', null))
  const wrapper = mount(PipelineTopology, { props: { graph: pipelineGraph(graph), selection, historical: false } })
  try {
    expect(wrapper.text()).toContain('注册来源 · 850')
    expect(request).not.toHaveBeenCalled()
    await wrapper.get('aside details button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('child1')
    await wrapper.get('aside details button').trigger('click')
    await flushPromises()
    expect(request.mock.calls[1][0]).toContain('channel=unmapped&limit=25&cursor=cursor')
    expect(wrapper.text()).toContain('child2')
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('keeps both fee diagnoses addressable and resets direction and hops on a full-chain jump', async () => {
  const raw = structuredClone(wire.assets.health)
  const check = { status: 'FAILED', scheduled_slot: null, next_slot: null, checked_at: null,
    reason: 'SOURCE_FAILED', business_date: null }
  const lane = 'dividend-fees'
  const shared = 'fund-fees-DIVIDEND'
  Object.assign(raw.data.collectors, { lanes: [{ ...check, lane, name: '红利基金交易费率', source_checks: [
    { ...check, lane, name: '基金池采集', failed_items: [{ code: '000001', reason: 'SOURCE_FAILED' }] },
    { ...check, lane: shared, name: '共用产品资料复核', failed_items: [{ code: '000002', reason: 'SOURCE_FAILED' }] },
  ] }] })
  const transport = fixtureTransport({ '/api/v1/system/health/': raw })
  const request = vi.spyOn(api, 'request').mockImplementation(transport.request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    const panel = wrapper.getComponent(PipelineTopology)
    const selection = panel.props('selection')
    const branches = wrapper.findAll('.task-row').find(row => row.text().includes('红利基金交易费率'))!.findAll('.micro')
    expect(branches.map(row => row.text())).toEqual([expect.stringContaining('000001'), expect.stringContaining('000002')])
    await panel.findAll('[aria-label="血缘方向"] button').find(b => b.text() === '仅上游溯源')!.trigger('click')
    await panel.findAll('[aria-label="血缘跳数"] button').find(b => b.text() === '2跳')!.trigger('click')
    expect(panel.props('graph').direction).toBe('upstream')
    expect(selection.hops).toBe(2)
    for (const [index, component] of [lane, shared, shared].entries()) {
      const before = selection.locateSequence
      await branches[index ? 1 : 0].findAll('button')[3].trigger('click')
      expect(selection).toMatchObject({ entityId: 'consumer:funds', lane, branch: component,
        direction: 'both', hops: 'full', locateSequence: before + 1 })
      expect(panel.get('.diagnosis').text()).toContain(index ? '000002' : '000001')
      expect(panel.get('.diagnosis').text()).not.toContain(index ? '000001' : '000002')
    }
    await panel.get('[aria-label="诊断分支"]').setValue(lane)
    expect(selection.branch).toBe(lane)
    expect(panel.get('.diagnosis').text()).toContain('000001')
    expect(panel.get('.diagnosis').text()).not.toContain('000002')
  } finally { wrapper.unmount(); request.mockRestore() }
})

it('routes priority actions directly without opening the problem list', async () => {
  const row = { id: 'calendar', root: 'calendar', kind: '采集异常' as const, title: '日历异常', impact: '待更新',
    source: '日历', reason: null, checkedAt: null, businessDate: null, lastSuccess: null, nextCheck: null, technical: [] }
  const panel = mount(MonitorOverview, { props: { topology: true, traceLanes: new Map([[row.id, 'calendar']]),
    schedulerLabel: '', databaseLabel: '', problems: [row], unavailable: false, busy: false, problemNote: '', summary: '' } })
  try {
    const actions = panel.findAll('.priorities article button')
    expect(actions.map(button => button.text())).toEqual(['定位血缘', '执行追踪'])
    for (const button of actions) await button.trigger('click')
    expect(panel.emitted('selectEntity')).toEqual([[row]])
    expect(panel.emitted('trace')).toEqual([[row]])
    expect(panel.get('dialog').attributes('open')).toBeUndefined()
    await panel.setProps({ problems: [
      { ...row, kind: '运行异常', id: 'runtime', title: '巡检异常' },
      { ...row, reason: 'LOW_DISK_SPACE' },
    ] })
    expect(panel.get('[data-priority] h3').text()).toContain(row.title)
    expect(panel.get('.issue-summary strong').text()).toContain('核对采集结果')
  } finally { panel.unmount() }
})
