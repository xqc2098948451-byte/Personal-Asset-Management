import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import SettingsView from '../../views/SettingsView.vue'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { api } from '../../api/client'
import { operationalReason } from './format'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); api.state.authenticated = null })
describe('independent monitor safety refresh', () => {
  it('bypasses formal health caching only for a manual recheck', async () => {
    const healthPath = '/api/v1/system/health/'
    const transport = fixtureTransport({ [healthPath + '?refresh=1']: wire.assets.health })
    const request = vi.spyOn(api, 'request').mockImplementation((path, options) => transport.request(path, options))
    const wrapper = mount(AdminSystemView)
    try {
      await flushPromises()
      expect(request.mock.calls.filter(([path]) => path.startsWith(healthPath)).map(([path]) => path)).toEqual([healthPath])
      await wrapper.get('.monitor-recheck').trigger('click')
      await flushPromises()
      expect(request.mock.calls.filter(([path]) => path.startsWith(healthPath)).map(([path]) => path)).toEqual([healthPath, healthPath + '?refresh=1'])
      expect(operationalReason('INCOMPLETE_PROTECTION_OR_INTEGRITY')).toBe('行情保留保护状态尚未初始化')
    } finally { wrapper.unmount() }
  })
  it('keeps formal scheduling healthy during a passive refresh with server clock skew', async () => {
    vi.useFakeTimers()
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    api.state.authenticated = true
    vi.setSystemTime(new Date('2026-11-25T01:00:00Z'))
    const health = clone(wire.assets.health)
    const fallback = fixtureTransport()
    let reads = 0
    vi.spyOn(api, 'request').mockImplementation(async (path, options) => {
      if (path !== '/api/v1/system/health/') return fallback.request(path, options)
      reads++
      Object.assign(health.data.scheduler, { status: 'HEALTHY', reason: null, generation: 4,
        observed_at: new Date(Date.now() + (reads < 3 ? 2_000 : 16_000)).toISOString(),
        lease_expires_at: new Date(Date.now() + 7_000).toISOString(), heartbeat_deadline_seconds: 15 })
      return fixtureTransport({ [path]: health }).request(path, options)
    })
    const wrapper = mount(AdminSystemView)
    try {
      await flushPromises()
      expect(wrapper.get('[title="第 4 代"]').text()).toBe('运行中')
      await vi.advanceTimersByTimeAsync(30_000)
      expect(reads).toBe(2)
      expect(wrapper.get('[title="第 4 代"]').text()).toBe('运行中')
      expect(wrapper.get('[data-current-problems]').text()).not.toContain('调度与租约需核对')
      await vi.advanceTimersByTimeAsync(8_000)
      expect(wrapper.get('[title="第 4 代"]').text()).toBe('运行中')
      await vi.advanceTimersByTimeAsync(22_000)
      expect(wrapper.get('[title="第 4 代"]').text()).toBe('待核验')
    } finally { wrapper.unmount() }
  })

  it('uses fresh health evidence while an unrelated financial snapshot is stale', async () => {
    const now = new Date().toISOString(), future = new Date(Date.now() + 30_000).toISOString()
    const health = clone(wire.assets.health)
    Object.assign(health.data.scheduler, { status: 'HEALTHY', observed_at: now, heartbeat_deadline_seconds: 30, lease_expires_at: future })
    health.data.database.status = 'HEALTHY'
    const metadata = { schema_version: 1, scope: 'SYSTEM', state: 'CURRENT', generated_at: now,
      valid_until: future, version: 'test', reason: null }
    const transport = fixtureTransport({
      '/api/v1/system/health/': { ...health, display_snapshot: metadata },
      '/api/v1/risk/': { ...wire.assets.risk, display_snapshot: { ...metadata, scope: 'ACCOUNT', state: 'STALE' } },
    })
    const wrapper = mount(SettingsView, { props: { transport } })
    try {
      await flushPromises()
      expect(wrapper.find('[data-snapshot-stale]').exists()).toBe(true)
      expect(wrapper.get('.monitor-stats').text()).toContain('调度与租约运行中')
      expect(wrapper.get('.monitor-stats').text()).toContain('数据库可读取')
    } finally { wrapper.unmount() }
  })

  it('keeps recorded tasks and their Beijing inspection date visible through expiry and recovery', async () => {
    const payload = clone(wire.assets.health)
    Object.assign(payload.data.collectors, { lanes: [{
      lane: 'SP500', name: '标普 500 参考行情', frequency: 'INTRADAY', status: 'CHANGED', reason: null,
      scheduled_slot: null, next_slot: null, business_date: '2026-11-19', checked_at: '2026-11-19T23:00:00Z',
      today: { date: '2026-11-20', evaluated_at: '2026-11-19T23:05:44Z', phase: 'AFTER',
        status: 'COMPLETED', window_start: null, window_end: null, next_start: null, continuing: false, reason: null },
    }] })
    Object.assign(payload.data.scheduler, { status: 'HEALTHY', observed_at: new Date().toISOString(),
      heartbeat_deadline_seconds: 30, lease_expires_at: new Date(Date.now() + 30_000).toISOString() })
    payload.data.database.status = 'HEALTHY'
    let expired = true
    const normal = fixtureTransport()
    const wrapper = mount(SettingsView, { props: { transport: { async request(path, options) {
      if (path !== '/api/v1/system/health/') return normal.request(path, options)
      return fixtureTransport({ [path]: { ...payload, display_snapshot: { schema_version: 1, scope: 'SYSTEM', state: expired ? 'STALE' : 'CURRENT',
        generated_at: '2026-11-19T23:05:46Z', valid_until: new Date(Date.now() + (expired ? -5000 : 30000)).toISOString(),
        version: 'synthetic', reason: expired ? 'DISPLAY_SAFETY_EVIDENCE_EXPIRED' : null } } }).request(path, options)
    } } } })
    try {
      await flushPromises()
      const tasks = wrapper.get('[aria-label="采集任务"]')
      expect(tasks.text()).toContain('标普 500 参考行情')
      expect(tasks.get('thead').text()).toContain('上次状态')
      expect(wrapper.get('.monitor-dateline').text()).toContain('2026-11-20')
      expect(wrapper.get('.monitor-stats').text()).toContain('07:05:44')
      expect(wrapper.get('.monitor-stats').text()).not.toContain('运行中')
      expired = false
      await wrapper.get('[data-monitor-refresh]').trigger('click')
      await flushPromises()
      expect(tasks.text()).toContain('标普 500 参考行情')
      expect(tasks.get('thead').text()).not.toContain('上次状态')
      expect(wrapper.get('.monitor-stats').text()).toContain('运行中')
    } finally { wrapper.unmount() }
  })

  it('uses the live scheduler overlay only until the first lease or safety deadline', async () => {
    vi.useFakeTimers()
    const clock = new Date('2026-11-21T01:00:00Z')
    vi.setSystemTime(clock)
    const health = clone(wire.assets.health)
    Object.assign(health.data.scheduler, { status: 'HEALTHY', observed_at: clock.toISOString(),
      lease_expires_at: '2026-11-21T01:00:03Z', heartbeat_deadline_seconds: 15 })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({
      '/api/v1/system/health/': { ...health, display_snapshot: { schema_version: 1, scope: 'SYSTEM',
        state: 'STALE', generated_at: '2026-11-21T00:54:00Z', valid_until: '2026-11-21T00:54:30Z',
        reason: 'DISPLAY_SAFETY_EVIDENCE_EXPIRED', version: 'older', safety_checked_at: clock.toISOString(),
        safety_valid_until: '2026-11-21T01:00:15Z' } },
    }) } })
    try {
      await flushPromises()
      const status = wrapper.get('.monitor-stats > div:first-child strong')
      expect(status.text()).toBe('运行中')
      await vi.advanceTimersByTimeAsync(3100)
      expect(status.text()).toBe('待核验')
    } finally { wrapper.unmount() }
  })

  it.each([
    { response: 'legacy', heartbeatSeconds: 15, leaseSeconds: 3 },
    { response: 'current snapshot without safety metadata', heartbeatSeconds: 3, leaseSeconds: 15 },
  ])('expires scheduler evidence in every current view for a $response', async ({ response, heartbeatSeconds, leaseSeconds }) => {
    vi.useFakeTimers()
    const clock = new Date('2026-11-21T01:00:00Z')
    vi.setSystemTime(clock)
    const health = clone(wire.assets.health)
    Object.assign(health.data.scheduler, { status: 'HEALTHY', observed_at: clock.toISOString(),
      heartbeat_deadline_seconds: heartbeatSeconds, lease_expires_at: new Date(clock.getTime() + leaseSeconds * 1000).toISOString() })
    const metadata = { schema_version: 1, scope: 'SYSTEM', state: 'CURRENT', generated_at: clock.toISOString(),
      valid_until: '2026-11-21T01:00:30Z', version: 'projection', reason: null }
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({
      '/api/v1/system/health/': response === 'legacy' ? health : { ...health, display_snapshot: metadata },
    }) } })
    try {
      await flushPromises()
      const summary = wrapper.get('.monitor-stats > div:first-child strong')
      expect(summary.text()).toBe('运行中')
      await vi.advanceTimersByTimeAsync(3000)
      expect(summary.text()).toBe('待核验')
    } finally { wrapper.unmount() }
  })

  it('keeps health checks running while a financial auxiliary read hangs', async () => {
    vi.useFakeTimers()
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    api.state.authenticated = true
    const fallback = fixtureTransport()
    let count = 0
    const wrapper = mount(SettingsView, { props: { transport: { async request(path, options) {
      if (path === '/api/v1/risk/') return await new Promise(() => {})
      if (path === '/api/v1/system/health/') count++
      return fallback.request(path, options)
    } } } })
    try {
      await flushPromises()
      await vi.advanceTimersByTimeAsync(30_001)
      await flushPromises()
      expect(count).toBe(2)
    } finally { wrapper.unmount() }
  })
})
