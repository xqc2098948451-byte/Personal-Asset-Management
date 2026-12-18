import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import SettingsView from '../../views/SettingsView.vue'
import { api, ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

import { formalTaskRows } from './formal-task-catalog'
import { buildTopology } from './monitor-topology'

it('links portfolio refresh to its report dataset and overlap analysis', () => {
  const base = formalTaskRows([], []).rows[0]!
  const { rows } = formalTaskRows([{ ...base, lane:'fund-portfolio', frequency:'DAILY' }], [])
  expect(rows.find(r => r.lane === 'fund-portfolio')).toMatchObject({ frequency:'REPORT', name:'基金持仓底仓披露' })
  const graph = buildTopology(rows, null, new Map())
  expect(graph.edges).toContainEqual(expect.objectContaining({ source:'job:fund-portfolio-refresh', target:'dataset:fund-portfolio' }))
  expect(graph.edges).toContainEqual(expect.objectContaining({ source:'dataset:fund-portfolio', target:'consumer:fund-overlap' }))
  expect(graph.nodes.find(n => n.id === 'consumer:fund-overlap')?.label).toBe('持仓重合分析')
})

afterEach(() => { api.state.authenticated = null })
describe('WU038 typed system health/settings', () => {
  it('shows independent check time separately from source business date', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [{ lane: 'fund-nav', name: '基金净值', status: 'UNCHANGED',
      scheduled_slot: '2026-11-06T10:00:00Z', next_slot: '2026-11-06T11:00:00Z', checked_at: '2026-11-06T10:02:00Z',
      business_date: '2026-11-05', reason: null }] })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    expect(w.text()).toContain('采集任务')
    expect(w.text()).toContain('已检查，未变化')
    expect(w.get('[aria-label="独立采集计划"]').text()).toContain('2026-11-05')
    w.unmount()
  })
  it('filters configured jobs by both fund group and frequency and retains independent dates', async () => {
    const health = clone(wire.assets.health)
    const entry = { status: 'UNCHANGED', scheduled_slot: null, next_slot: null, checked_at: null, reason: null }
    Object.assign(health.data.collectors, { lanes: [
      { ...entry, lane: 'ann-sp', name: '标普公告', groups: ['SP500'], frequency: 'DAILY', business_date: '2026-11-05' },
      { ...entry, lane: 'ann-nas', name: '纳指公告', groups: ['NASDAQ100'], frequency: 'DAILY', business_date: '2026-11-04' },
      { ...entry, lane: 'fund-metadata', name: '基金资料', groups: ['SP500','NASDAQ100'], frequency: 'WEEKLY', business_date: null },
    ] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const group = wrapper.get('select[aria-label="基金组"]')
    const frequency = wrapper.get('select[aria-label="频率"]')
    await group.setValue('NASDAQ100')
    await frequency.setValue('DAILY')
    const table = wrapper.get('[aria-label="独立采集计划"]')
    expect(table.text()).toContain('纳指公告')
    expect(table.text()).toContain('2026-11-04')
    expect(table.text()).not.toContain('标普公告')
    expect(table.text()).not.toContain('基金资料')
    wrapper.unmount()
  })
  it('finds reference tasks by their published source and keeps the quote and reference cadences distinct', async () => {
    const health = clone(wire.assets.health)
    const lane = { status: 'PENDING', scheduled_slot: null, checked_at: null, next_slot: null,
      reason: null, business_date: null, frequency: 'INTRADAY', groups: [] }
    Object.assign(health.data.collectors, { lanes: [
      { ...lane, lane: 'SP500', name: '标普指数' }, { ...lane, lane: 'abc-bond', name: '柜台报价' },
    ] })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const tasks = w.get('[aria-label="采集任务"]')
    expect(tasks.text()).toContain('交易时段 · 每 30 分钟')
    expect(tasks.text()).toContain('交易日 · 每小时')
    await tasks.get('input[type=search]').setValue('中国债券信息网')
    expect(tasks.get('table').text()).toContain('柜台债券报价与资料补齐（6 家银行）')
    expect(tasks.get('table').text()).not.toContain('标普指数')
    w.unmount()
  })
  it('keeps cadence, source search and filtered receipt count in agreement', async () => {
    const health = clone(wire.assets.health)
    const row = { scheduled_slot: null, checked_at: null, next_slot: null, reason: null, business_date: null, groups: [], status: 'PENDING' }
    Object.assign(health.data.collectors, { lanes: [
      { ...row, lane: 'SP500', name: '指数行情', frequency: 'INTRADAY' },
      { ...row, lane: 'abc-bond', name: '柜台报价', frequency: 'INTRADAY' },
      { ...row, lane: 'calendar', name: '官方日历', frequency: 'INTRADAY' },
      { ...row, lane: 'fund-announcements-SP500', name: '公告记录', frequency: 'DAILY', groups: ['SP500'], round_checked: 2, round_expected: 4 },
    ] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const tasks = wrapper.get('[aria-label="采集任务"]')
    const frequency = tasks.get('select[aria-label="频率"]')
    await frequency.setValue('HOURLY')
    expect(tasks.get('table').text()).toContain('柜台债券交易日 09:30–17:30，每小时 :30')
    expect(tasks.get('table').text()).not.toContain('指数行情')
    expect(tasks.get('[role="status"]').text()).toContain('1 / 1')
    await frequency.setValue('CALENDAR')
    expect(tasks.get('table').text()).toContain('按来源周期 · 交易日历')
    await frequency.setValue('')
    await tasks.get('input[type=search]').setValue('证监会基金披露')
    expect(tasks.get('table').text()).toContain('本轮已检查 2 / 4 份额')
    expect(tasks.get('[role="status"]').text()).toContain('1 / 4')
    expect(tasks.get('table').text()).not.toContain('柜台报价')
    wrapper.unmount()
  })
  it('keeps index report providers and notice receipts in their own fund groups', async () => {
    const health = clone(wire.assets.health)
    const row = { scheduled_slot: null, checked_at: null, next_slot: null, reason: null, business_date: null, status: 'PENDING' }
    Object.assign(health.data.collectors, { lanes: [
      { ...row, lane: 'fund-returns-SP500', name: '标普500基金收益对比', frequency: 'REPORT', groups: ['SP500'] },
      { ...row, lane: 'fund-returns-NASDAQ100', name: '纳指100基金收益对比', frequency: 'REPORT', groups: ['NASDAQ100'] },
      { ...row, lane: 'gold-announcements', name: '黄金基金申购公告', frequency: 'DAILY', groups: ['GOLD'],
        reason: 'PURCHASE_MONITOR_NOT_YET_CHECKED', round_checked: 0, round_expected: 43 },
    ] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const tasks = wrapper.get('[aria-label="采集任务"]')
    const group = tasks.get('[aria-label="基金组"]')
    await group.setValue('SP500')
    expect(tasks.get('tbody').text()).toContain('Vanguard（VOO）')
    expect(tasks.get('tbody').text()).not.toContain('Invesco')
    await group.setValue('NASDAQ100')
    expect(tasks.get('tbody').text()).toContain('Invesco（QQQM）')
    expect(tasks.get('tbody').text()).not.toContain('Vanguard')
    await group.setValue('GOLD')
    expect(tasks.get('tbody').text()).toContain('本轮已检查 0 / 43 份额')
    wrapper.unmount()
  })
  it('shows independent announcement windows, daily coverage and per-share failures', async () => {
    const health = clone(wire.assets.health)
    const entry = { frequency: 'DAILY', next_slot: null, round_expected: 3, round_checked: 2,
      business_date: '2026-12-01', checked_at: '2026-12-01T10:21:00Z',
      scheduled_slot: '2026-12-01T10:20:00Z' }
    const today = { date: '2026-12-01', evaluated_at: '2026-12-01T11:24:00Z', phase: 'BETWEEN',
      status: 'FAILED', window_start: '2026-12-01T10:20:00Z', window_end: '2026-12-01T10:35:00Z',
      next_start: '2026-12-01T12:20:00Z', continuing: false, reason: 'SOURCE_FAILED' }
    Object.assign(health.data.collectors, { lanes: [
      { ...entry, lane: 'fund-announcements-NASDAQ100', name: '纳指100申购公告', groups: ['NASDAQ100'],
        status: 'PARTIAL', reason: 'ANNOUNCEMENT_CHECK_UNAVAILABLE', today, succeeded_count: 1, failed_count: 1,
        failed_items: [{ code: '018044', reason: 'EID_NOTICE_SOURCE_BACKOFF', checked_at: entry.checked_at }] },
      { ...entry, lane: 'fund-announcements-SP500', name: '标普500申购公告', groups: ['SP500'],
        scheduled_slot: '2026-12-01T11:20:00Z', checked_at: '2026-12-01T11:21:00Z',
        status: 'UNCHANGED', reason: null, succeeded_count: 3, failed_count: 0, failed_items: [], round_checked: 3,
        today: { ...today, status: 'COMPLETED', reason: null, window_start: '2026-12-01T11:20:00Z',
          window_end: '2026-12-01T11:35:00Z', next_start: '2026-12-01T13:20:00Z' } },
    ] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const tasks = wrapper.get('[aria-label="采集任务"]')
    expect(tasks.get('tr[data-status="部分成功"]').text()).toContain('18:20')
    expect(tasks.get('tr[data-status="部分成功"]').text()).toContain('成功 1 / 3 · 失败 1')
    expect(tasks.get('tr[data-status="全部成功"]').text()).toContain('19:20')
    const dialog = tasks.get('dialog')
    ;(dialog.element as HTMLDialogElement).showModal = () => dialog.element.setAttribute('open', '')
    await tasks.get('[aria-label="查看纳指100申购公告详情"]').trigger('click')
    expect(dialog.text()).toContain('本轮已检查 2 / 3 份额')
    expect(dialog.text()).toContain('2026-12-01 20:20')
    expect(dialog.get('[aria-label="失败份额"]').text()).toContain('018044')
    expect(dialog.get('.task-evidence').text()).toContain('EID_NOTICE_SOURCE_BACKOFF')
    expect(dialog.get('.task-evidence').attributes('open')).toBeUndefined()
    expect(dialog.text()).not.toContain('工作日晚间净值安排')
    await tasks.get('[aria-label="查看标普500申购公告详情"]').trigger('click')
    expect(dialog.text()).toContain('2026-12-01 21:20')
    expect(dialog.find('[aria-label="失败份额"]').exists()).toBe(false)
    wrapper.unmount()
  })
  it('shows a completed rolling announcement group as a zero-request skip', async () => {
    const health = clone(wire.assets.health)
    const reason = 'PURCHASE_MONITOR_ALREADY_COMPLETE'
    const scheduled = '2026-12-02T15:08:00Z'
    const checked = '2026-12-02T12:45:00Z'
    Object.assign(health.data.collectors, { lanes: [{
      lane: 'gold-announcements', name: '黄金基金申购公告', frequency: 'DAILY', groups: ['GOLD'],
      status: 'UNCHANGED', reason, scheduled_slot: scheduled, checked_at: checked, next_slot: null, business_date: null,
      round_expected: 43, round_checked: 0, succeeded_count: 43, failed_count: 0,
      parents_checked: 18, parents_expected: 18, round_requests: 0,
      today: { date: '2026-12-02', evaluated_at: '2026-12-02T15:10:00Z', phase: 'WITHIN',
        status: 'NOT_DUE', window_start: scheduled, window_end: '2026-12-02T15:23:00Z',
        next_start: null, continuing: false, reason },
    }] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const tasks = wrapper.get('[aria-label="采集任务"]')
    expect(tasks.get('tr[data-status="正常跳过"]').text()).toContain('当日已完成 · 本轮请求 0 次')
    wrapper.unmount()
  })
  it('shows a single fund task and its two source checks with their own dates', async () => {
    const health = clone(wire.assets.health)
    const shared = { status: 'FAILED', scheduled_slot: null, next_slot: null, checked_at: '2026-11-23T10:02:00Z',
      business_date: null, reason: 'EXACT_CNY_NAV_VALIDATION_FAILED', lane: 'fund-nav-GOLD', name: '共用净值采集',
      round_expected: 1, round_checked: 1 }
    const dedicated = { ...shared, status: 'CHANGED', reason: null, lane: 'gold-nav', name: '基金池采集',
      checked_at: '2026-11-23T11:04:00Z', business_date: '2026-11-23', round_expected: 4, round_checked: 4 }
    Object.assign(health.data.collectors, { lanes: [
      { ...shared, lane: 'gold-nav', name: '黄金基金净值', frequency: 'DAILY', groups: ['GOLD'],
        business_date: '2026-11-23', source_checks: [dedicated, shared] },
    ] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } })
    await flushPromises()
    const tasks = wrapper.get('[aria-label="采集任务"]')
    expect(tasks.findAll('tbody tr[data-status]')).toHaveLength(1)
    expect(tasks.get('tbody tr[data-status]').attributes('data-status')).toBe('异常')
    const dialog = tasks.get('dialog')
    ;(dialog.element as HTMLDialogElement).showModal = () => dialog.element.setAttribute('open', '')
    await tasks.get('[aria-label="查看黄金基金净值详情"]').trigger('click')
    const checks = dialog.findAll('.source-check')
    expect(checks).toHaveLength(2)
    expect(checks[0].text()).toContain('本轮已检查 4 / 4 份额')
    expect(checks[0].text()).toContain('2026-11-23 19:04')
    expect(checks[1].get('.outcome').text()).toBe('异常')
    expect(checks[1].text()).toContain('本轮已检查 1 / 1 份额')
    expect(checks[1].text()).toContain('2026-11-23 18:02')
    wrapper.unmount()
  })
  it('shows retained curve data and the rejected tenor separately from the complete benchmark date', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [{ lane: 'yield-curve', name: '收益率曲线', status: 'UNCHANGED', reason: null, scheduled_slot: null, checked_at: null, next_slot: null, business_date: null }], weighted_yield: { status: 'DEGRADED', reason: 'YIELD_COLLECTION_FAILED',
      source_key: 'UDR015_CLOSING_YIELD', last_attempt_at: '2026-11-04T10:00:00Z', last_outcome: 'FAILED',
      request_count: 6, business_date: '2026-11-02', last_success_at: '2026-11-03T10:00:32Z',
      latest_capture: { business_date: '2026-11-03', retained_count: 39, expected_count: 40,
        curves: [{ curve_id: 'CYCC021', failure: null, tenors: [
          { months: 6, source_percent: '1.234', reason: null },
          { months: 12, source_percent: null, reason: 'YIELD_TENOR_VALUE_INVALID' },
        ] }] } } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    const dialog = w.get('.collection-tasks dialog').element as HTMLDialogElement
    dialog.showModal = () => dialog.setAttribute('open', '')
    await w.get('[aria-label="查看收益率曲线详情"]').trigger('click')
    const card = w.get('[data-yield-health]')
    expect(card.text()).toContain('2026-11-03：已保留 39 / 40 个期限点')
    expect(card.text()).toContain('上次完整基准业务日期2026-11-02')
    expect(card.get('tbody').text()).toContain('1.234')
    expect(card.get('tbody').text()).toContain('该期限收益率无效')
    w.unmount()
  })
  it('admits explicit null monitor timestamps before the first EID collection', async () => {
    const health = clone(wire.assets.health)
    health.data.collectors.sources = [{ ...health.data.collectors.sources[0], source_id: 'EID_PRODUCT_SUMMARIES',
      identifier: 'EID_PRODUCT_SUMMARIES', version: 'EID_PRODUCT_SUMMARY_V1', collection_source_id: 'EID_PRODUCT_SUMMARIES',
      enabled: true, status: 'PARTIAL', reason: 'EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE',
      evidence_scope: 'EXACT_CNY_SHARE', validation_record: null, last_attempt_at: null, checked_at: null,
      captured_at: null, items: [] }] as never
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    expect(w.text()).toContain('基金官方资料概要')
    expect(w.text()).toContain('最近检查时间')
    expect(w.text()).not.toContain('当前内容不可用')
    w.unmount()
  })
  it('admits the EID batch monitor and shows its document dates and unresolved shares only in system details', async () => {
    const health = clone(wire.assets.health)
    health.data.collectors.sources = [{ ...health.data.collectors.sources[0], source_id: 'EID_PRODUCT_SUMMARIES',
      identifier: 'EID_PRODUCT_SUMMARIES', version: 'EID_PRODUCT_SUMMARY_V1', collection_source_id: 'EID_PRODUCT_SUMMARIES',
      enabled: true, status: 'PARTIAL', reason: 'EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE',
      evidence_scope: 'EXACT_CNY_SHARE', validation_record: null, checked_at: '2026-11-06T02:00:00Z',
      captured_at: '2026-11-06T01:00:00Z', items: [{ code: '021707', status: 'UNKNOWN', reason: 'EID_COMPREHENSIVE_UNKNOWN',
        origin: 'VERIFIED_PACKAGED', last_attempt_at: null, checked_at: null, captured_at: '2026-11-06T01:00:00Z',
        publication_date: '2026-05-22', verified_on: '2026-11-06', comprehensive_rate: null,
        issues: ['EID_COMPREHENSIVE_UNKNOWN', 'EID_SUMMARY_PURCHASE_NOT_EXPLICIT'] }, {
        code: '019305', status: 'HEALTHY', reason: null, origin: 'EID_STORED', last_attempt_at: null,
        checked_at: '2026-11-06T02:00:00Z', captured_at: '2026-11-06T01:00:00Z',
        publication_date: '2026-06-05', verified_on: '2026-11-06', comprehensive_rate: '0.96' }] }] as never
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    expect(w.text()).toContain('基金官方资料概要')
    expect(w.text()).toContain('021707')
    expect(w.text()).not.toContain('019305')
    expect(w.text()).toContain('资料核对日期')
    expect(w.text()).toContain('最新资料概要未明确普通个人申购收费标准')
    expect(w.get('summary').attributes('open')).toBeUndefined()
    expect(w.text()).toContain('2026-05-22')
    expect(w.text()).toContain('最近检查时间')
    expect(w.text()).not.toContain('当前内容不可用')
    w.unmount()
  })
  it.each([
    ['UNKNOWN', 'YIELD_NOT_COLLECTED', null, null, '尚未采集'],
    ['UNKNOWN', 'YIELD_RESULT_UNVERIFIED', null, 1, '待核实或已中断'],
    ['DEGRADED', 'YIELD_COLLECTION_FAILED', 'FAILED', 3, '最近收盘收益率曲线采集失败'],
    ['HEALTHY', 'YIELD_COMPLETE', 'SUCCEEDED', 6, '最近采集已完成'],
  ] as const)('shows independent curve metadata for %s without promoting other sources', async (status, reason, outcome, requests, message) => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [{ lane: 'yield-curve', name: '收益率曲线', status: 'UNCHANGED', reason: null, scheduled_slot: null, checked_at: null, next_slot: null, business_date: null }], weighted_yield: { status, reason, source_key: 'UDR015_CLOSING_YIELD',
      last_attempt_at: requests === null ? null : '2026-11-03T10:00:00+00:00', last_outcome: outcome,
      request_count: requests, business_date: outcome === 'SUCCEEDED' ? '2026-11-02' : null,
      last_success_at: outcome === 'SUCCEEDED' ? '2026-11-03T10:00:32+00:00' : null,
      payload: 'PRIVATE_PAYLOAD', request_url: 'PRIVATE_URL' } })
    const transport = fixtureTransport({ '/api/v1/system/health/': health })
    const w = mount(SettingsView, { props: { transport } }); await flushPromises()
    const dialog = w.get('.collection-tasks dialog').element as HTMLDialogElement
    dialog.showModal = () => dialog.setAttribute('open', '')
    await w.get('[aria-label="查看收益率曲线详情"]').trigger('click')
    const card = w.get('[data-yield-health]')
    expect(card.text()).toContain('收盘收益率曲线'); expect(card.text()).toContain(message)
    expect(card.text()).toContain('UDR015_CLOSING_YIELD')
    if (outcome === 'SUCCEEDED') expect(card.text()).toContain('2026-11-02')
    expect(card.text()).not.toContain('SOURCE03')
    expect(card.find('button').exists()).toBe(false)
    expect(w.text()).not.toContain('PRIVATE_PAYLOAD'); expect(w.text()).not.toContain('PRIVATE_URL')
    expect(transport.calls.every(row => row.options === undefined)).toBe(true)
    w.unmount()
  })
  it('shows confirmed-source coverage, checks and original fact dates without treating an archive as live success', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { confirmed_collection: { status: 'PARTIAL', reason: 'COLLECTION_COVERAGE_INCOMPLETE', sources: [
      { source_id: 'SOURCE02', status: 'PARTIAL', reason: 'ARCHIVED_FACTS_ONLY', scope: 'FUND_METADATA', expected_count: 79,
        enabled: true, enabled_at: '2026-10-30T00:00:00+00:00', last_attempt_at: '2026-10-30T01:00:00+00:00', checked_at: null,
        captured_at: null, last_outcome: 'ARCHIVED_ACCEPTED', business_dates: ['2026-10-18'], item_count: 79,
        counts: { requested: 0, received: 0, published: 79, failed: 0 }, publication_count: 1,
        item_status_counts: { ARCHIVED_ACCEPTED: 79 }, timezone: 'Asia/Shanghai', active_start: '08:00:00', active_end: '19:00:00',
        min_interval_seconds: 3600, max_opportunities_per_day: 12, private_path: 'C:/private/receipt', requests: ['SECRET_REQUEST'] },
      { source_id: 'SOURCE03', status: 'NOT_AVAILABLE', reason: 'CLOSED_AS_ALLOWED', scope: 'NO_ADMITTED_LIVE_PRODUCER', expected_count: null,
        enabled: false, enabled_at: null, last_attempt_at: null, checked_at: null, captured_at: null, last_outcome: null,
        business_dates: [], item_count: null, counts: null, publication_count: null, item_status_counts: null,
        timezone: 'Asia/Shanghai', active_start: null, active_end: null, min_interval_seconds: null, max_opportunities_per_day: null },
    ] } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    const issues = w.get('[data-current-problems]')
    expect(issues.text()).not.toContain('SOURCE03')
    expect(issues.text()).not.toContain('实时采集成功')
    for (const value of ['C:/private', 'SECRET_REQUEST']) expect(w.text()).not.toContain(value)
    expect(w.find('input:not([type="search"])').exists()).toBe(false)
    w.unmount()
  })
  it('keeps a corrupt collection report explicitly unverified alongside readable legacy evidence', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { confirmed_collection: { status: 'UNKNOWN', reason: 'COLLECTION_REPORTS_UNVERIFIED', sources: [] } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    expect(w.text()).toContain('采集回执无法验证')
    expect(w.get('.monitor-stats').text()).toContain('数据库可读取')
    w.unmount()
  })
  it('shows retention configuration conflict without changing the retained window or investment state', async () => {
    const health = clone(wire.assets.health), settings = clone(wire.assets.settings)
    for (const policy of [health.data.retention_maintenance.current_policy, settings.data.retention_policy]) {
      Object.assign(policy, { status: 'DEGRADED', reason: 'RETENTION_WINDOW_CONFLICT' })
      policy.config.observation_days = 1
    }
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health, '/api/v1/system/settings/': settings }) } }); await flushPromises()
    expect(w.text()).toContain('留存配置不足以覆盖受保护历史窗口')
    expect(w.text()).toContain('1 天')
    expect(w.text()).not.toContain('投资风险 ·')
    expect(w.find('input:not([type="search"])').exists()).toBe(false)
    w.unmount()
  })
  it('does not claim an available backup or independent copy when there is no receipt', async () => {
    const transport = fixtureTransport()
    const w = mount(SettingsView, { props: { transport } }); await flushPromises()
    expect(w.findAll('.monitor-page > section > h2').map(row => row.text())).toEqual(['运行概况与需处理事项', '数据备份'])
    expect(w.get('[data-backup]').text()).toContain('尚无交付凭证')
    expect(w.get('[data-backup]').text()).toContain('待核实')
    expect(w.find('button[aria-label*="恢复"]').exists()).toBe(false)
    expect(w.find('input:not([type="search"])').exists()).toBe(false)
    expect(transport.calls.every(row => row.options === undefined)).toBe(true)
    w.unmount()
  })
  it('renders owner backup and restore records as local only without exposing paths', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.backup_restore, { provider_status: 'PARTIAL', provider_reason: 'INDEPENDENT_COPY_NOT_DELIVERED',
      last_backup: { backup_id: 'backup-1', status: 'READY', started_at: '2026-10-26T08:00:00+08:00', finished_at: '2026-10-26T08:01:00+08:00', copy_scope: 'LOCAL_ONLY', independent_copy: 'NOT_DELIVERED', encrypted: true, error_category: null },
      restore_test: { test_id: 'restore-1', backup_id: 'backup-1', status: 'PASS', started_at: '2026-10-26T08:02:00+08:00', finished_at: '2026-10-26T08:03:00+08:00', error_category: null } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    for (const value of ['已有本机备份', '本机恢复已验证', '2026-10-26 08:01', '2026-10-26 08:03', '尚未交付']) expect(w.text()).toContain(value)
    expect(w.text()).not.toContain('C:/private')
    w.unmount()
  })
  it('keeps scheduler degradation independent of database and source validation/transport/business dates', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.scheduler, { status: 'DEGRADED', reason: 'LEASE_EXPIRED', generation: 4, observed_at: '2026-10-26T09:00:00+08:00' })
    Object.assign(health.data.collectors.sources[0], { status: 'PARTIAL', reason: 'PARSED_NO_NEW_DATA_DATE', last_attempt_at: '2026-10-26T08:00:00+08:00', evidence_kind: 'SourceValidationRecord', evidence_scope: 'MARKET_SOURCE_REVISION', validation_record: { record_id: 'validation-1', recorded_at: '2026-10-26T08:00:00+08:00', access_success: true, parse_success: true, validation_status: 'PARTIAL', new_data_date: null } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    expect(w.get('.monitor-stats').text()).toContain('数据库可读取')
    expect(w.get('.monitor-stats').text()).toContain('调度与租约需核对')
    expect(w.get('[data-current-problems]').text()).toContain('LEASE_EXPIRED')
    expect(w.get('[data-current-problems]').text()).not.toContain('PARSED_NO_NEW_DATA_DATE')
    expect(w.text()).not.toContain('投资风险 ·'); w.unmount()
  })
  it('shows run-bound partial retention, actual counts, cutoff/checkpoint/failure and current policy separately', async () => {
    const health = clone(wire.assets.health)
    const checkpoint = { policy_id: 'old-policy', policy_version: 'old-v1', run_started_at: '2026-10-20T01:00:00+08:00', phase: 'body', cutoffs: { nav: '2024-10-20', body: '2026-04-23' }, protected_skipped_reasons: { PROTECTED_REFERENCE: 3, LEASE_LOST: 2 }, reason: 'LEASE_LOST', pending_body: true }
    const counts = { candidates: 20, deleted_observations: 10, pruned_bodies: 4, pruned_bytes: 12000, protected: 3, skipped: 2 }
    Object.assign(health.data.retention_maintenance, { status: 'PARTIAL', reason: 'LEASE_LOST', counts, last_run: {
      run_id: 'retention-run', status: 'FAILED', scheduled_slot: '2026-10-20T01:00:00+08:00', started_at: '2026-10-20T01:00:00+08:00', finished_at: '2026-10-20T01:01:00+08:00', error_category: 'LEASE_LOST', ...checkpoint, ...counts, checkpoint_summary: checkpoint, failure_reason: 'LEASE_LOST', enabled: null } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
    for (const text of ['部分可用', 'old-v1', 'UDR004-v1', '2024-10-20', '12000 字节', '已提交删除观测', 'PROTECTED_REFERENCE', 'LEASE_LOST', '检查点', '待处理原文', '失败原因']) expect(w.text()).toContain(text)
    expect(w.get('[data-retention-count="deleted_observations"]').text()).toContain('10')
    w.unmount()
  })
  it('preserves skipped versus unknown and never renders unknown settings keys, secret values or paths', async () => {
    const health = clone(wire.assets.health); health.data.retention_maintenance.status = 'SKIPPED'; health.data.retention_maintenance.reason = 'CLEANUP_DISABLED'
    const settings = clone(wire.assets.settings)
    Object.assign(settings.data, { secret_token: 'SECRET_SENTINEL', database_path: 'C:/private/data.sqlite' })
    Object.assign(settings.data.retention_policy.config, { private_path: 'C:/private/body' })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health, '/api/v1/system/settings/': settings }) } }); await flushPromises()
    expect(w.get('[data-current-problems]').text()).not.toContain('CLEANUP_DISABLED')
    for (const forbidden of ['SECRET_SENTINEL', 'C:/private', 'secret_token', 'database_path', '[object Object]']) expect(w.text()).not.toContain(forbidden)
    w.unmount()
  })
  it.each([403, 503])('keeps settings readable if health returns HTTP %s', async status => {
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'SYSTEM_HEALTH_UNAVAILABLE') }) } }); await flushPromises()
    expect(w.find('[role="alert"]').exists()).toBe(true); expect(w.get('[data-backup]').text()).toContain('待核实')
    expect(w.find('[data-system="database"]').exists()).toBe(false); w.unmount()
  })
  it('rejects a mistyped allowed setting instead of displaying a fabricated policy', async () => {
    const settings = clone(wire.assets.settings); Object.assign(settings.data.retention_policy.config, { observation_days: '730' })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/settings/': settings }) } }); await flushPromises()
    expect(w.text()).toContain('不符合已发布合同'); expect(w.get('.monitor-stats').text()).toContain('数据库可读取')
    w.unmount()
  })
  it('shows loading and retains dated health on a failed refresh', async () => {
    let done!: (value: unknown) => void, fail = false
    const fixture = fixtureTransport()
    const transport = { async request<T>(path: string) {
      if (path.endsWith('/health/')) {
        if (fail) throw new ApiError(503, 'SYSTEM_HEALTH_UNAVAILABLE')
        return await new Promise<unknown>(resolve => { done = resolve }) as T
      }
      return fixture.request<T>(path)
    } }
    const w = mount(SettingsView, { props: { transport } }); await nextTick()
    expect(w.findAll('[data-monitor-summary] .read-notice')).toHaveLength(1)
    expect(w.text()).toContain('正在读取'); done(wire.assets.health); await flushPromises()
    fail = true; await w.get('[data-monitor-refresh]').trigger('click'); await flushPromises()
    expect(w.text()).toContain('保留上次成功视图')
    expect(w.get('[aria-label="系统健康读取反馈"]').text()).toMatch(/健康检查.*上次成功：\d\d-\d\d/)
    expect(w.get('.monitor-stats').text()).toContain('上次可读取')
    expect(w.get('[data-backup]').text()).toContain('待核实')
    w.unmount()
  })
  it('renders persisted collector execution, incomplete snapshot, no-confirmation and enabled nonsecret budgets', async () => {
    const health = clone(wire.assets.health), settings = clone(wire.assets.settings)
    Object.assign(health.data.collectors, { jobs: [{ status: 'FAILED', reason: null, job_id: 'collector-1', job_key: 'fund-nav-refresh', enabled: true,
      last_attempt_at: '2026-10-26T08:00:00+08:00', last_success_at: '2026-10-12T08:00:00+08:00', scheduled_slot: '2026-10-26T08:00:00+08:00',
      last_outcome: 'FAILED', error_category: 'PARSE_FAILED', schema_validation_status: 'NOT_APPLICABLE', last_success_data_date: '2026-10-12' }] })
    Object.assign(health.data.account_confirmations.cash, { status: 'UNKNOWN', reason: 'NO_CONFIRMATION_RECORD', confirmation_id: null, period: null, as_of_date: null, confirmed_at: null, source_kind: null })
    Object.assign(health.data.snapshot, { status: 'PARTIAL', reason: 'INCOMPLETE_COVERAGE', snapshot_id: 'snapshot-1', period: '2026-09', period_end: '2026-09-30', captured_at: '2026-10-01T08:00:00+08:00', coverage_status: 'INCOMPLETE', strategy_version_id: 'historical-strategy', valuation_run_id: 'historical-run' })
    Object.assign(settings.data.retention_job, { status: 'HEALTHY', reason: null, enabled: true, config_version: 3, interval_seconds: 604800, missed_policy: 'SKIP', misfire_grace_seconds: 15, max_attempts: 1,
      config: { cleanup_enabled: false, batch_size: 100, runtime_budget_seconds: 30 } })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health, '/api/v1/system/settings/': settings }) } }); await flushPromises()
    const issues = w.get('[data-current-problems]')
    expect(issues.text()).toContain('PARSE_FAILED')
    expect(issues.text()).toContain('月末资产快照覆盖不完整')
    expect(issues.text()).not.toContain('NO_CONFIRMATION_RECORD')
    w.unmount()
  })
  it('rejects a filesystem path in an allowed identity field while ignoring unknown fields', async () => {
    const settings = clone(wire.assets.settings); Object.assign(settings.data.software_release, { release_ref: 'C:/private/release-token' })
    const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/settings/': settings }) } }); await flushPromises()
    expect(w.text()).toContain('不符合已发布合同'); expect(w.text()).not.toContain('C:/private'); w.unmount()
  })
})

it('separates runtime failures, valuation evidence, pending delivery and closed items in the monitoring overview', async () => {
  const health = clone(wire.assets.health)
  Object.assign(health.data.backup_restore, { provider_status: 'PARTIAL', provider_reason: 'INDEPENDENT_COPY_NOT_DELIVERED' })
  Object.assign(health.data.scheduler, { status: 'DEGRADED', reason: 'JOB_ERROR' })
  Object.assign(health.data.snapshot, { status: 'UNKNOWN', reason: 'NO_SNAPSHOT_RECORD' })
  const w = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/system/health/': health }) } }); await flushPromises()
  const runtime = w.get('[aria-label="当前运行问题"]')
  expect(runtime.text()).toContain('作业执行失败')
  expect(runtime.text()).not.toContain('独立副本尚未交付')
  expect(w.get('[data-backup]').text()).toContain('独立副本')
  expect(runtime.text()).not.toContain('NO_SNAPSHOT_RECORD')
  expect(w.get('.monitor-summary').text()).toContain('需处理事项')
  w.unmount()
})
