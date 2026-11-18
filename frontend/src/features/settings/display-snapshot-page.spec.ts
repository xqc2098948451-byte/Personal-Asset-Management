import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import SettingsView from '../../views/SettingsView.vue'
import { api } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); api.state.authenticated = null })
describe('independent monitor safety refresh', () => {
  it('uses fresh health evidence while an unrelated financial snapshot is stale', async () => {
    const now = new Date().toISOString(), future = new Date(Date.now() + 30_000).toISOString()
    const health = clone(wire.assets.health)
    health.data.scheduler.status = 'HEALTHY'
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
      expect(wrapper.text()).toContain('调度器：正常 · 数据库：可读取')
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
      expect(count).toBe(4)
    } finally { wrapper.unmount() }
  })
})
