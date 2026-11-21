import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'
import { api } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import SettingsView from '../../views/SettingsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const wrappers: Array<{ unmount(): void }> = []
beforeEach(() => {
  vi.useFakeTimers()
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  api.state.authenticated = true
})
afterEach(() => {
  wrappers.splice(0).forEach(wrapper => wrapper.unmount())
  vi.useRealTimers(); vi.restoreAllMocks(); api.state.authenticated = null
})

function fixture() {
  return { schema_version: 'trading-calendars-read-v1', data: {
    evaluated_at: '2026-11-07T04:00:00+00:00', groups: [{ group: 'us_index_funds', calendars: [{
      identifier: 'us_nyse', group: 'us_index_funds', market: 'nyse', timezone: 'America/New_York',
      version: 'LIVE-VERIFIED-2027', fund_code: null, purpose: 'MARKET',
      coverage: { start: '2026-01-01', end: '2027-12-31' },
      coverage_periods: [{ start: '2026-01-01', end: '2027-12-31' }],
      today: { date: '2026-11-06', status: 'OPEN', reason: 'TRADING_DAY' },
      evidence: [{ url: 'https://www.nyse.com/trade/hours-calendars', published_on: null,
        reviewed_on: '2026-11-07', scope: 'Official published calendar revision 2027' }],
      components: [], early_closes: [{ date: '2027-11-26', time: '13:00' }], today_early_close: null,
    }] }], updates: { status: 'PARTIAL', reason: 'ANNUAL_EVIDENCE_MISSING', runtime: {
      enabled: true, epoch: 'verified-epoch', cache_max_age_seconds: 30,
      read_error: null, last_read_succeeded: true }, store: {
      revisions: [{ calendar_id: 'us_nyse', year: 2027, revision_id: 'revision-2027', version: 'verified-hash',
        observed_at: '2026-11-07T04:00:00+00:00', complete: true,
        coverage_start: '2027-01-01', coverage_end: '2027-12-31', timezone: 'America/New_York',
        document_ids: ['document-2027'], source_urls: ['https://www.nyse.com/trade/hours-calendars'] }],
      checks: [{ id: 'check', source_key: 'nyse', url: 'https://www.nyse.com/trade/hours-calendars',
        status: 'SUCCESS', request_key: '', reason: '', slot_at: '2026-11-07T03:15:00+00:00',
        checked_at: '2026-11-07T04:00:00+00:00', document_id: 'document-2027', revision_id: 'revision-2027' }],
      last_check: null, last_activation: '2026-11-07T04:00:00+00:00',
      uncovered: [{ calendar_id: 'us_nasdaq', year: 2027, reason: 'ANNUAL_EVIDENCE_MISSING' }],
    } }, subscription_constraints: { status: 'UNKNOWN', reason: 'FUND_STATUS_AND_AMOUNT_LIMITS_REQUIRED' },
    nav_disclosure: { status: 'NOT_ASSESSED', reason: 'DISABLED_BY_OWNER', policy: 'nav-disclosure-not-assessed-v1' },
  } }
}

async function setup(load: () => Promise<unknown> = async () => fixture()) {
  const calls: Array<{ path: string; method: string }> = []
  const transport: ReadTransport = { async request<T>(path: string, options?: Parameters<ReadTransport['request']>[1]) {
    calls.push({ path, method: options?.method ?? 'GET' })
    return await load() as T
  } }
  const loader = import.meta.glob<{ default: Component }>('./CalendarStatus.vue')['./CalendarStatus.vue']!
  const wrapper = mount((await loader()).default, { props: { transport } })
  wrappers.push(wrapper); await flushPromises()
  return { wrapper, calls }
}

describe('calendar monitoring', () => {
  it('shows precise coverage, versions, official half days and missing annual publication', async () => {
    const { wrapper } = await setup()
    expect(wrapper.get('[data-calendar-status] summary').text()).toContain('交易日历')
    for (const value of ['2026-01-01', '2027-12-31', 'LIVE-VERIFIED-2027', '13:00', '2027-11-26',
      'America/New_York', '年度安排尚未取得完整证据', '官网未提供发布日期']) expect(wrapper.text()).toContain(value)
    expect(wrapper.get('a').attributes('href')).toBe('https://www.nyse.com/trade/hours-calendars')
    expect(wrapper.find('input').exists()).toBe(false)
  })
  it('keeps failed checks explicit without reporting an all-clear state', async () => {
    const data = fixture()
    data.data.updates.status = 'DEGRADED'; data.data.updates.reason = 'CALENDAR_SOURCE_CHECK_FAILED'
    data.data.updates.store.checks[0]!.status = 'FAILED'
    data.data.updates.store.checks[0]!.reason = 'ANNUAL_INCOMPLETE'
    const { wrapper } = await setup(async () => data)
    expect(wrapper.get('[data-calendar-status] summary').text()).toContain('需核对')
    expect(wrapper.text()).toContain('年度安排解析不完整')
    expect(wrapper.text()).not.toContain('全部正常')
  })
  it('keeps initial read failure and stale successful data explicitly unverified', async () => {
    let failed = true
    const { wrapper } = await setup(async () => { if (failed) throw new Error('offline'); return fixture() })
    expect(wrapper.get('[data-calendar-status] summary').text()).toContain('状态未获取')
    expect(wrapper.text()).toContain('当前日历更新状态无法判断')
    failed = false; await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(wrapper.text()).toContain('LIVE-VERIFIED-2027')
    failed = true; await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(wrapper.get('[data-calendar-status] summary').text()).toContain('读取失败')
    expect(wrapper.text()).toContain('保留上次成功视图')
  })
  it('refreshes through GET only and pauses while hidden, offline or logged out', async () => {
    const { calls } = await setup()
    await vi.advanceTimersByTimeAsync(60_000); await flushPromises(); expect(calls).toHaveLength(2)
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(2)
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    document.dispatchEvent(new Event('visibilitychange')); await flushPromises(); expect(calls).toHaveLength(3)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false); window.dispatchEvent(new Event('offline'))
    await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(3)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true); window.dispatchEvent(new Event('online'))
    await flushPromises(); expect(calls).toHaveLength(4)
    api.state.authenticated = false
    await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(4)
    expect(calls.every(call => call.path === '/api/v1/calendars/' && call.method === 'GET')).toBe(true)
  })
  it('rejects malformed coverage and strips unexpected private fields', async () => {
    const data = fixture()
    Object.assign(data.data, { private_path: 'C:/private/calendar', credentials: 'SECRET_CALENDAR' })
    const success = await setup(async () => data)
    expect(success.wrapper.text()).not.toContain('SECRET_CALENDAR')
    data.data.groups[0]!.calendars[0]!.coverage.end = 'not-a-date'
    const failed = await setup(async () => data)
    expect(failed.wrapper.text()).toContain('返回数据不符合已发布合同')
    expect(failed.wrapper.get('[data-calendar-status] summary').text()).toContain('状态未获取')
  })
  it('includes calendar read failure in the system monitoring problem list', async () => {
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({
      '/api/v1/calendars/': new Error('unavailable'),
    }) } })
    wrappers.push(wrapper); await flushPromises()
    const current = wrapper.get('[aria-label="当前运行问题"]')
    expect(current.text()).toContain('交易日历')
    expect(current.text()).toContain('无法判断')
  })
  it('keeps an unpublished future year pending without a calendar runtime failure', async () => {
    const health = clone(wire.assets.health)
    Object.assign(health.data.collectors, { lanes: [{ lane: 'calendar', name: '官方日历', status: 'UNCHANGED',
      scheduled_slot: null, next_slot: null, checked_at: null, business_date: null, reason: null }] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/calendars/': fixture(), '/api/v1/system/health/': health }) } })
    wrappers.push(wrapper); await flushPromises()
    expect(wrapper.get('[aria-label="当前运行问题"]').text()).not.toContain('交易日历')
    expect(wrapper.find('[data-calendar-status]').exists()).toBe(false)
    const dialog = wrapper.get('.collection-tasks dialog').element as HTMLDialogElement
    dialog.showModal = () => dialog.setAttribute('open', '')
    await wrapper.get('[aria-label="查看官方日历详情"]').trigger('click')
    expect(wrapper.get('[data-calendar-status]').text()).toContain('待发布或待核验年份')
  })
  it('does not duplicate an identical calendar job error in monitoring', async () => {
    const data = fixture(), health = clone(wire.assets.health)
    data.data.updates.status = 'DEGRADED'; data.data.updates.reason = 'CALENDAR_SOURCE_CHECK_FAILED'
    Object.assign(health.data.collectors, { jobs: [{ job_id: 'calendar-job', job_key: 'calendar-refresh',
      enabled: true, status: 'FAILED', reason: null, error_category: 'CALENDAR_SOURCE_CHECK_FAILED',
      last_attempt_at: '2026-11-07T04:00:00+00:00', last_success_at: null, scheduled_slot: '2026-11-07T03:15:00+00:00',
      last_outcome: 'FAILED', schema_validation_status: 'NOT_VALIDATED', last_success_data_date: null }] })
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({
      '/api/v1/system/health/': health, '/api/v1/calendars/': data,
    }) } })
    wrappers.push(wrapper); await flushPromises()
    const calendarRows = wrapper.get('[aria-label="当前运行问题"]').findAll('[data-problem-root="calendar"]')
    expect(calendarRows).toHaveLength(1)
  })
  it('surfaces unknown current coverage even when only annual metadata says partial', async () => {
    const data = fixture()
    data.data.groups[0]!.calendars[0]!.today.status = 'UNKNOWN'
    data.data.groups[0]!.calendars[0]!.today.reason = 'OUTSIDE_CALENDAR_COVERAGE'
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/calendars/': data }) } })
    wrappers.push(wrapper); await flushPromises()
    expect(wrapper.get('[data-current-problems]').text()).toContain('当前开放日缺少完整依据')
    expect(wrapper.get('[data-current-problems]').text()).toContain('资料待补')
  })
  it('shows current coverage gaps even with automatic calendar updates disabled', async () => {
    const data = fixture()
    data.data.updates.status = 'DISABLED'
    data.data.updates.reason = 'CALENDAR_AUTO_REFRESH_DISABLED'
    data.data.groups[0]!.calendars[0]!.today.status = 'UNKNOWN'
    const wrapper = mount(SettingsView, { props: { transport: fixtureTransport({ '/api/v1/calendars/': data }) } })
    wrappers.push(wrapper); await flushPromises()
    expect(wrapper.get('[data-current-problems]').text()).toContain('当前开放日缺少完整依据')
  })
  it('includes calendars in the explicit system recheck without duplicate periodic reads', async () => {
    const transport = fixtureTransport({ '/api/v1/calendars/': fixture() })
    const wrapper = mount(SettingsView, { props: { transport } })
    wrappers.push(wrapper); await flushPromises()
    await wrapper.get('[data-monitor-refresh]').trigger('click')
    await flushPromises()
    expect(transport.calls.filter(call => call.path === '/api/v1/calendars/')).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(transport.calls.filter(call => call.path === '/api/v1/calendars/')).toHaveLength(3)
  })
})
