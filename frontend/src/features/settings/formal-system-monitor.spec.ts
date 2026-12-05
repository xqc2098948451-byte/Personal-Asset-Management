import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { api } from '../../api/client'
import FormalOperations from './FormalOperations.vue'
import { adminSettingsData, readAdminHealth } from './contracts'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const occurredAt = '2026-11-26T13:09:00Z'
it('renders optional monitor facts and preserves absent fields and zero values', () => {
  const baseline = wire.assets.health
  const old = readAdminHealth(baseline)
  expect([old.api_health, old.security_audit, old.database.connections]).toEqual([null, null, null])
  const health = readAdminHealth({ ...baseline, api_health: { elapsed_ms: 1.25, cache_hit: false }, data: {
    ...baseline.data,
    database: { ...baseline.data.database, write_elapsed_ms: 0, connections: { total: 5, active: 2, waiting: 0 } },
    scheduler: { ...baseline.data.scheduler, generation: 8, heartbeat_at: occurredAt, lease_expires_at: occurredAt },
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
    const evidence = wrapper.get('[aria-labelledby="formal-system-evidence"]')
    expect(evidence.findAll('.facts-four > div').map(cell => cell.get('dt').text())).toEqual([
      '数据库结构', '调度租约', '数据代次与行情刷新', '健康接口读取耗时',
    ])
    for (const fact of ['0 ms', '总数 5 · 活跃 2 · 等待 0', '代次 8', '最近心跳 2026-11-26 21:09:00',
      '租约到期 2026-11-26 21:09:00', '系统 11', '行情 12', '最近接纳业务日期 2026-11-26', '1.25 ms', '实时采样']) {
      expect(evidence.text()).toContain(fact)
    }
    expect(wrapper.get('.retention-details').text()).toContain('已删除观测7')
    expect(wrapper.get('.retention-details').text()).toContain('运行失去租约')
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
  expect(wrapper.get('[aria-labelledby="formal-system-evidence"]').text()).not.toContain('数据库写入耗时')
  wrapper.unmount()
})

it('renders six business cells and one audit summary when counts are suppressed', () => {
  const baseline = wire.assets.health
  const health = readAdminHealth({ ...baseline, data: {
    ...baseline.data,
    formal_business: { accounts: 2, assessed: 2, bond_duration: null, bond_ytm: null, purchase_execution: null,
      snapshot_period: '2026-10', snapshot_due: false, snapshot_missing: null,
      daily_snapshot: { status: 'UNKNOWN', reason: 'PRIVACY_THRESHOLD', missing: null } },
    security_audit: { pending_accounts: null, disabled_accounts: null, accounts_changed_24h: null,
      account_cooldowns: null, ip_cooldowns: null },
  } })
  const wrapper = mount(FormalOperations, { props: { health, settings: null, now: Date.parse(occurredAt) } })
  const checks = wrapper.get('[aria-labelledby="formal-business"]').findAll('.facts-three > div')
  expect(checks).toHaveLength(6)
  expect(checks[5].text()).toBe('日资产快照暂不汇总')
  const audit = wrapper.get('[aria-labelledby="formal-security-audit"]')
  expect(audit.get('#formal-security-audit').text()).toBe('安全审计汇总')
  expect(audit.text()).toBe('安全审计汇总暂不汇总')
  expect(audit.find('dl').exists()).toBe(false)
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
    await wrapper.get('button[aria-label="查看官方交易日历详情"]').trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith(path)
    const summary = dialog.get('[data-calendar-status] summary').text()
    if (available) expect(summary).toContain('自动更新未启用')
    else {
      expect(summary).toMatch(/状态未获取|读取失败，保留旧视图/)
      expect(dialog.text()).toContain('当前日历更新状态无法判断')
    }
    expect(wrapper.find('[aria-labelledby="formal-system-evidence"]').exists()).toBe(true)
  } finally { wrapper.unmount(); request.mockRestore() }
})

