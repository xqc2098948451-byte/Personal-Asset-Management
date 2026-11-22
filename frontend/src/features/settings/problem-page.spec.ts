import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import SettingsView from '../../views/SettingsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { ApiError } from '../../api/client'

describe('approved problem-first page', () => {
  it('shows today and window position without historical date headings, and keeps waiting folded', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [{ lane: 'fund-nav', name: '基金净值', status: 'FAILED', reason: 'SOURCE_FETCH_FAILED',
      scheduled_slot: '2026-11-09T10:00:00Z', next_slot: '2026-11-10T10:00:00Z', checked_at: '2026-11-09T10:01:00Z', business_date: '2026-11-06',
      today: { date: '2026-11-10', evaluated_at: '2026-11-10T09:00:00Z', phase: 'BEFORE', status: 'FAILED',
        window_start: '2026-11-10T10:00:00Z', window_end: '2026-11-10T10:15:00Z', next_start: '2026-11-10T10:00:00Z', continuing: true, reason: null } }] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const list = wrapper.get('[data-current-problems]')
    expect(list.element.tagName).toBe('DIALOG')
    expect(list.attributes('open')).toBeUndefined()
    expect(wrapper.text()).not.toContain('今日需关注')
    expect(list.text()).toContain('2026-11-10')
    expect(list.findAll('.monitor-day')).toHaveLength(0)
    const issue = list.get('[data-problem-root="fund-nav"]')
    expect(issue.get('summary').text()).toContain('窗口外 · 待开始')
    expect(issue.get('summary').text()).toContain('持续未恢复')
    expect(issue.get('summary').text()).toContain('2026-11-09')
    expect(wrapper.findAll('details[open]')).toHaveLength(0)
    wrapper.unmount()
  })
  it('has three sections, keeps fund work on asset pages and keeps expanded evidence on reread', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [{ lane: 'fund-nav', name: '基金净值', status: 'FAILED', reason: 'SOURCE_FETCH_FAILED',
      scheduled_slot: '2026-11-08T02:00:00Z', next_slot: '2026-11-09T02:00:00Z', checked_at: '2026-11-08T02:01:00Z', business_date: '2026-11-05' }] })
    const transport = fixtureTransport({ '/api/v1/system/health/': health })
    const wrapper = mount(SettingsView, { props: { transport } }); await flushPromises()
    const list = wrapper.get('[data-current-problems]')
    const summary = wrapper.get('[data-monitor-summary]')
    const tasks = wrapper.get('[aria-label="采集任务"]')
    expect(summary.element.compareDocumentPosition(tasks.element) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(tasks.element.nextElementSibling).toBe(wrapper.get('[data-backup]').element)
    expect(list.find('[data-monitor-refresh]').exists()).toBe(true)
    expect(list.text()).toContain('部分基金的最新净值')
    expect(list.findAll('[data-problem-root="fund-nav"]')).toHaveLength(1)
    expect(wrapper.findAll('details[open]')).toHaveLength(0)
    const issue = list.get('[data-problem-root="fund-nav"]')
    issue.element.setAttribute('open', '')
    await wrapper.get('[data-monitor-refresh]').trigger('click'); await flushPromises()
    expect(issue.element.hasAttribute('open')).toBe(true)
    expect(wrapper.findAll('.monitor-page > section').map(section => section.get('h2').text())).toEqual(['运行概况与需处理事项', '采集任务', '数据备份'])
    expect(wrapper.find('[role=tablist]').exists()).toBe(false)
    expect(transport.calls.map(call => call.path)).not.toContain('/api/v1/system/fund-checks/')
    expect(wrapper.find('.monitor-page > .common-card').exists()).toBe(false)
    expect(transport.calls.every(call => call.options === undefined)).toBe(true)
    wrapper.unmount()
  })
  it('dates risk-rule evidence to the saved assessment when the page is read later', async () => {
    const risk = clone(wire.assets.risk)
    risk.calculated_at = '2026-09-04T08:30:00+08:00'
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/risk/': risk }) } })
    try {
      await flushPromises()
      const drawer = wrapper.get('dialog').element as HTMLDialogElement
      drawer.showModal = () => drawer.setAttribute('open', '')
      await wrapper.get('[data-open-problems]').trigger('click')
      const disclosures = wrapper.get('[data-current-problems]').findAll('details')
      const assessment = disclosures.find(item => item.text().includes('EXECUTION_POLICY_MISSING'))
      expect(assessment?.text()).toContain('2026-09-04 08:30:00')
    } finally { wrapper.unmount() }
  })
  it('stops representing previous successful responses as current after a later health read fails', async () => {
    const transport = fixtureTransport()
    let fail = false
    const wrapper = mount(SettingsView, { props: { transport: { request: async (path, options) => {
      if (fail && path === '/api/v1/system/health/') throw new ApiError(503, 'SYSTEM_HEALTH_UNAVAILABLE')
      return transport.request(path, options)
    } } } }); await flushPromises()
    fail = true
    await wrapper.get('[data-monitor-refresh]').trigger('click'); await flushPromises()
    expect(wrapper.get('[data-monitor-summary]').text()).toContain('当前运行状态无法判断')
    expect(wrapper.get('[data-current-problems]').text()).toContain('健康资料读取失败')
    expect(wrapper.get('[data-current-problems]').text()).not.toContain('当前已核实的项目运行正常')
    wrapper.unmount()
  })
})
