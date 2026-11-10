import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import SettingsView from '../../views/SettingsView.vue'
import { api } from '../../api/client'
import { fixtureTransport } from '../../../tests/fixtures/read'

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); api.state.authenticated = null })
describe('independent monitor safety refresh', () => {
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
