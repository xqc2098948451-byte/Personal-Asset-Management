import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import AdminSystemView from '../../views/AdminSystemView.vue'
import SettingsView from '../../views/SettingsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { api, ApiError } from '../../api/client'
import { monitorLaneFailure } from './problem-first'

describe('approved problem-first page', () => {
  it('commits a decimal purchase notice review from the collection drawer and refreshes health', async () => {
    const health = clone(wire.assets.health)
    const lane = { lane: 'gold-announcements', name: '黄金基金申购公告', status: 'FAILED',
      reason: 'NOTICE_DOWNLOAD_FAILED', checked_at: '2026-12-02T11:00:00Z',
      scheduled_slot: null, business_date: null, next_slot: null,
      failed_items: [{ code: '160719', reason: 'NOTICE_DOWNLOAD_FAILED', checked_at: null }] }
    Object.assign(health.data.collectors, { lanes: [lane] })
    const reviewedHealth = clone(wire.assets.health)
    Object.assign(reviewedHealth.data.collectors, { lanes: [{ ...lane, status: 'UNCHANGED', reason: null, failed_items: [] }] })
    const path = '/api/v1/system/purchase-overrides/'
    const transport = fixtureTransport({ '/api/v1/system/health/': health,
      '/api/v1/system/health/?refresh=1': reviewedHealth, [path + '?pool=GOLD']: { data: { notices: [{
        parent_code: '160719', document_id: '123456', title: '申购限额公告', published_on: '2026-12-02',
        reason: 'NOTICE_DOWNLOAD_FAILED', source_url: 'https://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123456',
      }] } } })
    const request = vi.spyOn(api, 'request').mockImplementation((url, options) => url === path
      ? Promise.resolve({ data: { id: 'review' } }) : transport.request(url, options))
    const wrapper = mount(AdminSystemView)
    try {
      await flushPromises()
      const dialog = wrapper.get<HTMLDialogElement>('.collection-tasks dialog')
      dialog.element.showModal = () => { dialog.element.open = true }
      await wrapper.get('button[aria-label="查看黄金基金申购公告详情"]').trigger('click')
      await flushPromises()
      await dialog.get('button[aria-label="复核申购限额公告"]').trigger('click')
      await dialog.get('select[aria-label="复核结论"]').setValue('LIMITED')
      await dialog.get('input[aria-label="生效日期"]').setValue('2026-12-03')
      await dialog.get('input[aria-label="每日限额（元）"]').setValue('100.1250')
      await dialog.get('input[aria-label="复核说明"]').setValue('已核对公告原文')
      await dialog.get('form').trigger('submit')
      await flushPromises()
      expect(request).toHaveBeenCalledWith(path, { method: 'POST', body: {
        parent_code: '160719', document_id: '123456', disposition: 'APPLICABLE', operation: 'LIMITED',
        limit_amount: '100.1250', effective_date: '2026-12-03', note: '已核对公告原文',
      } })
      expect(request.mock.calls.some(([url]) => url === '/api/v1/system/health/?refresh=1')).toBe(true)
      expect(dialog.find('form').exists()).toBe(false)
    } finally { wrapper.unmount(); request.mockRestore() }
  })

  it.each([0, 1, 2])('groups the summary job with %i failed index fee lanes', async count => {
    const health = clone(wire.assets.health)
    const lanes = ['NASDAQ100', 'SP500'].map((index, i) => ({
      lane: 'fund-fees-' + index, name: index + '费率', status: i < count ? 'FAILED' : 'CHANGED',
      reason: i < count ? 'SOURCE_FAILED' : null, checked_at: '2026-12-02T11:00:00Z',
      scheduled_slot: null, next_slot: null, business_date: null,
    }))
    Object.assign(health.data.collectors, { lanes, jobs: [{
      job_id: 'summary', job_key: 'fund-product-summary-refresh', enabled: true, status: 'FAILED',
      last_attempt_at: '2026-12-02T11:00:00Z', error_category: 'SOURCE_FAILED', reason: null,
      last_success_at: null, scheduled_slot: null, last_outcome: 'FAILED', error_summary: null,
      schema_validation_status: 'NOT_VALIDATED', last_success_data_date: null,
    }] })
    const transport = fixtureTransport({ '/api/v1/system/health/': health })
    const request = vi.spyOn(api, 'request').mockImplementation((path, options) => transport.request(path, options))
    const wrapper = mount(AdminSystemView)
    try {
      await flushPromises()
      const problems = wrapper.get('[data-current-problems]')
      expect(problems.findAll('[data-problem-root^="fund-fees-"]')).toHaveLength(count)
      const job = problems.find('[data-problem-root="job:summary"]')
      expect(job.exists()).toBe(count === 0)
      if (!count) expect(job.get('summary').text()).toContain('基金产品资料概要刷新运行失败')
    } finally { wrapper.unmount(); request.mockRestore() }
  })

  it.each(['FAILED', 'PARTIAL', 'CHANGED', 'WINDOW_FAILED'] as const)('shows job errors only when there is no matching collection failure (%s)', async outcome => {
    const health = clone(wire.assets.health)
    const slot = '2026-12-02T10:00:00Z'
    const windowFailed = outcome === 'WINDOW_FAILED'
    const status = windowFailed ? 'CHANGED' : outcome
    const lane = { lane: 'fund-announcements-NASDAQ100', name: '纳指100申购状态、限额及公告', status,
      reason: status === 'CHANGED' ? null : 'SOURCE_FAILED', checked_at: '2026-12-02T11:00:00Z',
      scheduled_slot: windowFailed ? slot : null, next_slot: null, business_date: null,
      ...(windowFailed ? { succeeded_count: 0, error_summary: 'HTTP 502', today: { date: '2026-12-02', evaluated_at: '2026-12-02T11:00:00Z',
        phase: 'AFTER', status: 'FAILED', window_start: slot, window_end: '2026-12-02T11:00:00Z',
        next_start: null, continuing: false, reason: 'SOURCE_FAILED' } } : {}) }
    const failedJob = { job_id: 'nasdaq-job', job_key: 'purchase-constraint-nasdaq100-refresh',
      enabled: true, status: 'FAILED', reason: null, error_category: 'SOURCE_FAILED', error_summary: 'Request timed out',
      last_attempt_at: '2026-12-02T11:00:00Z', last_success_at: null, scheduled_slot: lane.scheduled_slot,
      last_outcome: 'FAILED', schema_validation_status: 'NOT_VALIDATED', last_success_data_date: null }
    Object.assign(health.data.collectors, { lanes: [lane], jobs: [failedJob,
      { ...failedJob, job_id: 'standalone-job', job_key: 'standalone-refresh' }] })
    const transport = fixtureTransport({ '/api/v1/system/health/': health })
    const request = vi.spyOn(api, 'request').mockImplementation((path, options) => transport.request(path, options))
    const wrapper = mount(AdminSystemView)
    try {
      await flushPromises()
      const problems = wrapper.get('[data-current-problems]')
      const standalone = problems.get('[data-problem-root="job:standalone-job"]')
      expect(standalone.get('summary').text()).toContain('后台任务运行失败')
      expect(standalone.get('summary').text()).not.toContain(failedJob.error_summary)
      expect(standalone.attributes('open')).toBeUndefined()
      standalone.element.setAttribute('open', '')
      expect(standalone.get('.problem-error-summary').text()).toContain(failedJob.error_summary)
      expect(problems.find('[data-problem-root="job:nasdaq-job"]').exists()).toBe(outcome === 'CHANGED')
      const collection = problems.findAll('[data-problem-root="fund-announcements-NASDAQ100"]')
      expect(collection).toHaveLength(outcome === 'CHANGED' ? 0 : 1)
      if (outcome !== 'CHANGED') expect(collection[0]!.get('summary').text()).toContain(lane.name)
      if (windowFailed) {
        expect(collection[0]!.get('summary').text()).not.toContain('HTTP 502')
        collection[0]!.element.setAttribute('open', '')
        expect(collection[0]!.get('.problem-error-summary').text()).toContain('HTTP 502')
      }
    } finally { wrapper.unmount(); request.mockRestore() }
  })

  it('shows collection counts, grouped codes and retry information in the problem drawer', async () => {
    const title = '关于暂停大额申购业务的公告 · 2026-12-02'
    const lane = {
      status: 'PARTIAL' as const, lane: 'dividend-announcements', reason: 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE',
      name: '红利基金申购公告', scheduled_slot: null, business_date: null, checked_at: '2026-12-02T11:00:00Z',
      succeeded_count: 9, failed_count: 11, next_slot: '2026-12-02T12:00:00Z', error_summary: 'HTTP 503',
      failed_items: [
        ...Array.from({ length: 10 }, (_, i) => ({ code: String(123450 + i), reason: 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE',
          checked_at: null, detail: i === 0 ? title : undefined })),
        { code: '123460', reason: 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED', checked_at: null },
      ],
    }
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [lane] })
    const transport = fixtureTransport({ '/api/v1/system/health/': health })
    const request = vi.spyOn(api, 'request').mockImplementation((path, options) => transport.request(path, options))
    const wrapper = mount(AdminSystemView)
    try {
      await flushPromises()
      const problem = wrapper.get('[data-current-problems] [data-problem-root="dividend-announcements"]')
      expect(problem.get('summary').text()).toContain('已成功 9 项，11 项未解析：10 项公告句式暂不支持，1 项基金身份或日期未通过核验')
      expect(problem.get('summary').text()).toContain('下一计划检查 2026-12-02 20:00:00')
      expect(problem.get('summary').text()).not.toContain(lane.error_summary)
      expect(problem.get('summary').text()).not.toContain(title)
      expect(problem.attributes('open')).toBeUndefined()
      problem.element.setAttribute('open', '')
      expect(problem.get('.problem-error-summary').text()).toContain(lane.error_summary)
      const groups = problem.get('[aria-label="待处理明细"]')
      expect(groups.text()).toContain('123450（' + title + '）')
      expect(groups.text()).toContain('原生效限额')
      expect(groups.text()).toContain('自动复核')
      expect(groups.text()).toContain('123457')
      expect(groups.text()).not.toContain('123458')
      await groups.get('button').trigger('click')
      expect(groups.text()).toContain('123459')
      await groups.get('button').trigger('click')
      expect(groups.text()).not.toContain('123459')
      expect(groups.text()).not.toContain(lane.reason)
      expect(problem.get('.monitor-technical').text()).toContain(lane.reason)
    } finally { wrapper.unmount(); request.mockRestore() }
  })
  it('explains pending announcements and out-of-scope reasons from failed lanes', () => {
    const presentation = monitorLaneFailure({
      lane: 'fund-announcements-SP500', status: 'FAILED', reason: 'RELATED_NOTICE_PARSE_PENDING',
      succeeded_count: 0, failed_items: [{ code: '123450', reason: 'RELATED_NOTICE_PARSE_PENDING', checked_at: null }],
    })
    expect(presentation?.summary).toBe('已成功 0 项，1 项待处理：1 项关联公告待下一轮续查（原生效限额继续适用）')
    expect(presentation?.retry).toContain('自动复核')
    const scoped = monitorLaneFailure({
      lane: 'gold-announcements', status: 'FAILED', reason: 'OUTSIDE_CNY_QUERY_SCOPE',
      failed_items: [
        { code: '123450', reason: 'OUTSIDE_CNY_QUERY_SCOPE', checked_at: null },
        { code: '123451', reason: 'OUTSIDE_PERSONAL_INVESTOR_SCOPE', checked_at: null },
      ],
    })
    expect(scoped?.summary).toBe('2 项待处理：1 项公告不适用于当前人民币份额，1 项公告不适用于个人投资者')
    expect(scoped?.retry).toBe('')
    expect(scoped?.groups.map(group => group.retry)).toEqual(['当前查询范围无需重试。', '当前查询范围无需重试。'])
  })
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
