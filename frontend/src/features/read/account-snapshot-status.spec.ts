import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import CashView from '../../views/CashView.vue'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const checkedAt = '2026-11-22T00:00:00Z'
function snapshot(state: 'CURRENT' | 'ERROR' | 'STALE') {
  return { schema_version: 1, scope: 'ACCOUNT', state, generated_at: checkedAt,
    valid_until: '2026-11-22T00:00:30Z', version: 'test', reason: state === 'ERROR' ? 'DISPLAY_BUILD_FAILED' : null }
}

afterEach(() => { vi.useRealTimers() })

describe('账户页面的快照状态', () => {
  for (const [view, page] of [[OverviewView, 'overview'], [CashView, 'cash']] as const) {
    it.each(['ERROR', 'STALE'] as const)(page + ' 标出上次成功时间和当前状态 %s', async state => {
      const data = { ...wire.assets[page], display_snapshot: snapshot(state) }
      const wrapper = mount(view, { props: { transport: fixtureTransport({ ['/api/v1/' + page + '/']: data }) },
        global: { stubs: { ChartPanel: true, RouterLink: true, ManualControls: true } } })
      try {
        await flushPromises()
        const notice = wrapper.get('[data-snapshot-warning]')
        expect(notice.text()).toContain(state === 'ERROR' ? '更新失败' : '已过期')
        expect(notice.get('time').attributes('datetime')).toBe(checkedAt)
      } finally { wrapper.unmount() }
    })
  }
  it('总览停留到有效期结束时自动提示', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.setSystemTime(new Date(checkedAt))
    const transport = fixtureTransport({ '/api/v1/overview/': { ...wire.assets.overview, display_snapshot: snapshot('CURRENT') } })
    const wrapper = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: true } } })
    try {
      await flushPromises()
      expect(wrapper.find('[data-snapshot-warning]').exists()).toBe(false)
      await vi.advanceTimersByTimeAsync(30001)
      expect(wrapper.get('[data-snapshot-warning]').text()).toContain('已过期')
    } finally { wrapper.unmount() }
  })
})
