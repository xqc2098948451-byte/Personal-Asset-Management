import { KeepAlive, defineComponent, h, ref } from 'vue'
import { useAutoRefresh } from './auto-refresh'
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import CashView from '../../views/CashView.vue'
import EquityView from '../../views/EquityView.vue'
import { api } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { useResource, type ReadTransport } from './resource'

const mounted: Array<{ unmount(): void }> = []
beforeEach(() => {
  vi.useFakeTimers()
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  api.state.authenticated = true
})
afterEach(() => { mounted.splice(0).forEach(w => w.unmount()); vi.useRealTimers(); vi.restoreAllMocks(); api.state.authenticated = null })
function setup(load?: () => Promise<unknown>) {
  let reads = 0
  const data = clone(wire.assets.cash), fallback = fixtureTransport()
  const transport: ReadTransport = { async request<T>(path: string) {
    if (path === '/api/v1/cash/') { reads++; return (load ? await load() : clone(data)) as T }
    return fallback.request<T>(path)
  } }
  const wrapper = mount(CashView, { props: { transport }, global: { stubs: { ChartPanel: true, ManualConfirmationDrawer: true, CashflowForm: true, InvestmentHistory: true, FinancialState: true, RepaymentCoverage: true } } })
  mounted.push(wrapper)
  return { wrapper, data, reads: () => reads }
}
describe('automatic page reads', () => {
  it('keeps fund-pool pagination through the temporary batch mismatch between related reads', async () => {
    let updating = false, release!: () => void
    const fallback = fixtureTransport(), members = Array.from({ length: 57 }, (_, i) => ({ ...clone(wire.assets.pool.data.members.find(row => row.currency === 'CNY')!), share_code: String(500000 + i), target_index: 'sp500' }))
    const transport: ReadTransport = { async request<T>(path: string) {
      if (path === '/api/v1/equity/') {
        const equity = clone(wire.assets.equity); if (updating) equity.data_generation++
        return equity as T
      }
      if (!path.startsWith('/api/v1/equity/fund-pool/')) return fallback.request<T>(path)
      const offset = Number(new URL(path, 'https://fixture.invalid').searchParams.get('offset'))
      if (updating && offset === 0) await new Promise<void>(resolve => { release = resolve })
      const pool = clone(wire.assets.pool); if (updating) pool.data_generation++
      pool.data.members = members.slice(offset, offset + 50) as typeof pool.data.members
      pool.pagination = { limit: 50, offset, count: members.length }; return pool as T
    } }
    const w = mount(EquityView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } }); mounted.push(w)
    await flushPromises()
    await w.findAll('[role="tab"]').find(tab => tab.text() === '基金池')!.trigger('click')
    await flushPromises()
    const pool = w.get('[data-panel="pool"]')
    await pool.findAll('button').find(b => b.text() === '下一页')!.trigger('click')
    expect(w.text()).toContain('第 2 页')
    updating = true; await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(0)
    release(); await flushPromises()
    expect(w.text()).toContain('第 2 页')
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(10)
  })
  it('updates cash periodically without showing source dates or a manual reload button', async () => {
    const { wrapper, data, reads } = setup(); await flushPromises()
    data.data.categories[0]!.amount = '123.45'
    await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(wrapper.text()).toContain('123.45')
    expect(reads()).toBe(2)
    expect(wrapper.findAll('button').some(b => b.text() === '重新读取')).toBe(false)
    expect(wrapper.find('input[type="date"]').exists()).toBe(false)
  })
  it('pauses hidden/offline pages and reads fresh data on return without duplicate focus requests', async () => {
    const { reads } = setup(); await flushPromises()
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(120_000); expect(reads()).toBe(1)
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus'))
    await flushPromises(); expect(reads()).toBe(2)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    window.dispatchEvent(new Event('offline'))
    await vi.advanceTimersByTimeAsync(120_000); expect(reads()).toBe(2)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    window.dispatchEvent(new Event('online')); await flushPromises(); expect(reads()).toBe(3)
  })
  it('waits for the full interval after a short focus change', async () => {
    const { reads } = setup()
    await flushPromises()
    await vi.advanceTimersByTimeAsync(10_000)
    window.dispatchEvent(new Event('focus'))
    await flushPromises()
    expect(reads()).toBe(1)
    await vi.advanceTimersByTimeAsync(50_000)
    expect(reads()).toBe(2)
  })
  it('backs off through focus bursts and resets after success', async () => {
    const refresh = vi.fn().mockRejectedValueOnce(new Error()).mockRejectedValueOnce(new Error()).mockResolvedValue(undefined)
    mounted.push(mount(defineComponent({ setup() {
      useAutoRefresh(refresh, () => false, 30_000)
      return () => h('div')
    } })))
    await vi.advanceTimersByTimeAsync(60_000)
    window.dispatchEvent(new Event('focus'))
    expect(refresh).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(149_999)
    expect(refresh).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(30_001)
    expect(refresh).toHaveBeenCalledTimes(4)
  })
  it('backs off on a resolved resource failure and resets after recovery', async () => {
    const load = vi.fn().mockResolvedValueOnce('ok').mockRejectedValueOnce(new Error('offline')).mockResolvedValue('ok')
    mounted.push(mount(defineComponent({ setup() {
      const page = useResource(load)
      useAutoRefresh(page.refresh, () => page.busy.value, 30_000, () => !!page.error.value)
      return () => h('div')
    } })))
    await flushPromises()
    await vi.advanceTimersByTimeAsync(60_000)
    window.dispatchEvent(new Event('focus'))
    expect(load).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(30_000)
    expect(load).toHaveBeenCalledTimes(3)
    await vi.advanceTimersByTimeAsync(30_000)
    expect(load).toHaveBeenCalledTimes(4)
  })
  it('backs off after repeated cash resource errors even when refresh resolves', async () => {
    const { reads } = setup(async () => { throw new Error('offline') })
    await flushPromises()
    await vi.advanceTimersByTimeAsync(120_000)
    expect(reads()).toBe(3)
    await vi.advanceTimersByTimeAsync(60_000)
    window.dispatchEvent(new Event('focus'))
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(reads()).toBe(3)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(reads()).toBe(4)
  })
  it('does not overlap pending reads or read after logout/unmount', async () => {
    let resolve!: (v: unknown) => void
    const { wrapper, reads } = setup(() => new Promise(r => { resolve = r })); await flushPromises()
    await vi.advanceTimersByTimeAsync(120_000); expect(reads()).toBe(1)
    resolve(clone(wire.assets.cash)); await flushPromises()
    await vi.advanceTimersByTimeAsync(60_000); await flushPromises(); expect(reads()).toBe(2)
    api.state.authenticated = false
    await vi.advanceTimersByTimeAsync(60_000); window.dispatchEvent(new Event('focus')); await flushPromises()
    expect(reads()).toBe(2)
    wrapper.unmount(); mounted.splice(mounted.indexOf(wrapper), 1)
    api.state.authenticated = true
    await vi.advanceTimersByTimeAsync(120_000); window.dispatchEvent(new Event('focus')); await flushPromises()
    expect(reads()).toBe(2)
  })
  it('does not resume polling a cached page when its pending read finishes', async () => {
    const visible = ref(true)
    let release!: () => void
    const refresh = vi.fn()
      .mockImplementationOnce(() => new Promise<void>(resolve => { release = resolve }))
      .mockResolvedValue(undefined)
    const page = defineComponent({ setup() {
      useAutoRefresh(refresh, () => false)
      return () => h('div', 'page')
    } })
    const other = defineComponent({ render: () => h('div', 'other') })
    const wrapper = mount(defineComponent({ render: () =>
      h(KeepAlive, null, { default: () => h(visible.value ? page : other) }),
    }))
    mounted.push(wrapper)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(refresh).toHaveBeenCalledTimes(1)
    visible.value = false
    await flushPromises()
    release()
    window.dispatchEvent(new Event('focus'))
    await vi.advanceTimersByTimeAsync(120_000)
    expect(refresh).toHaveBeenCalledTimes(1)
    visible.value = true
    await flushPromises()
    expect(refresh).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(refresh).toHaveBeenCalledTimes(3)
  })
  it('retains successful data during a failure and recovers automatically on a later read', async () => {
    let fail = false
    const { wrapper } = setup(async () => { if (fail) throw new Error('offline'); return clone(wire.assets.cash) }); await flushPromises()
    const before = wrapper.find('[data-metric-value]')?.text()
    fail = true; await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('保留上次成功视图')
    expect(wrapper.find('[data-metric-value]')?.text()).toBe(before)
    fail = false; await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })
  it('does not refresh while a user is typing in an editor, then resumes after leaving it', async () => {
    const { reads } = setup(); await flushPromises()
    const input = document.createElement('input'); document.body.append(input); input.focus()
    try {
      await vi.advanceTimersByTimeAsync(60_000); await flushPromises(); expect(reads()).toBe(1)
      input.blur(); await vi.advanceTimersByTimeAsync(60_000); await flushPromises(); expect(reads()).toBe(2)
    } finally { input.remove() }
  })
})
