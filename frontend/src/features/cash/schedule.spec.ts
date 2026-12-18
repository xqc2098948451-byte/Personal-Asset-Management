import { flushPromises, mount } from '@vue/test-utils'
import type { ReadTransport } from '../read/resource'
import CashSchedule from './CashSchedule.vue'
import { describe, expect, it, vi } from 'vitest'
import { budgets, calendar, due, type Entry } from './schedule'

describe('现金日程', () => {
  it('代次不一致时暂停合计和导出，同步后恢复', async () => {
    const request = vi.fn(async (path: string) => {
      if (!path.includes('dca-deductions')) throw new Error('offline')
      return { schema_version: 'dca-deductions-v1', request_id: 'test', data_generation: 2,
        data: { plans: [], records: [], cash_accounts: [] } }
    })
    const w = mount(CashSchedule, { props: {
      client: { request } as ReadTransport,
      start: '2026-12-01', plans: [], missing: false, expensesGeneration: 1,
      expenses: [{ cadence: 'MONTHLY', due_month: null, amount_minor: 100, paid: 0n, status: 'UNPAID' }],
    } })
    await flushPromises()
    expect(w.text()).toContain('数据同步中，待各模块代次一致后展示')
    expect(w.find('.schedule-metrics').exists()).toBe(false)
    expect(w.get('header > button').attributes('disabled')).toBeDefined()
    await w.setProps({ expensesGeneration: 2 })
    expect(w.find('.schedule-metrics').exists()).toBe(true)
    expect(w.get('header > button').attributes('disabled')).toBeUndefined()
    w.unmount()
  })
  it('来源不全时标注合计，取消导出后不创建日历', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const w = mount(CashSchedule, { props: {
      client: { request: async () => { throw new Error('offline') } },
      start: '2026-12-01', plans: [], missing: true,
      expenses: [{ cadence: 'MONTHLY', due_month: null, amount_minor: 100, paid: 0n, status: 'UNPAID' }],
    } })
    try {
      await flushPromises()
      expect(w.text()).toContain('合计仅含已知来源')
      await w.get('header > button').trigger('click')
      expect(confirm).toHaveBeenCalledWith(expect.stringContaining('仅含已知来源'))
    } finally { confirm.mockRestore(); w.unmount() }
  })
  it('按剩余预算跨年，年付不重复，保持分值精度', () => {
    const item = { cadence: 'MONTHLY' as const, amount_minor: '9007199254740993', due_month: null, paid: 2n, status: 'PARTIAL' }
    const rows = budgets('2026-12-28', 7, [item, { ...item, cadence: 'ANNUAL', due_month: 1, status: 'PAID' }])
    expect(rows.map(r => [r.date, r.minor])).toEqual([
      ['2026-12-28', -9007199254740991n], ['2027-01-01', -9007199254740993n], ['2027-01-01', -9007199254740993n],
    ])
    expect(budgets('2026-12-25', 7, [{ ...item, status: 'PAID' }])).toEqual([])
  })
  it('按定投生效日锚定周、月并处理短月', () => {
    expect(due('2028-02-29', '2028-01-31', 'MONTHLY')).toBe(true)
    expect(due('2028-02-28', '2028-01-31', 'MONTHLY')).toBe(false)
    expect(due('2026-12-14', '2026-12-07', 'WEEKLY')).toBe(true)
    expect(due('2026-12-13', '2026-12-14', 'DAILY')).toBe(false)
    expect(due('2026-12-13', '2026-12-01', 'WORKDAY')).toBe(false)
  })
  it('合并同日同类提醒，拒绝任意摘要或金额进入日历', () => {
    const row: Entry = { date: '2026-12-31', kind: '还款', minor: -987654321n }
    const text = calendar([row, row, { ...row, kind: '账号\r\nEND:VEVENT' } as unknown as Entry])
    expect(text.match(/BEGIN:VEVENT/g)).toHaveLength(1)
    expect(text).toContain('CALSCALE:GREGORIAN\r\n')
    expect(text).toContain('DTEND;VALUE=DATE:20270101\r\nSUMMARY:还款')
    expect(text).not.toMatch(/账号|987654321/)
    expect(text.endsWith('END:VCALENDAR\r\n')).toBe(true)
  })
})
