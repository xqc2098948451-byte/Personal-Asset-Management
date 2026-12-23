import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import AdminSystemView from '../../views/AdminSystemView.vue'
import { fixtureTransport } from '../../../tests/fixtures/read'
import CollectionTasks from './CollectionTasks.vue'
import { formalTaskRows } from './formal-task-catalog'

it('prioritizes abnormal formal tasks within a group and can restore schedule order', async () => {
  const { rows } = formalTaskRows([], [])
  const failed = rows.find(row => row.lane === 'calendar')!
  const w = mount(CollectionTasks, { props: { lanes: rows, formal: true, topology: true } })
  const names = () => w.findAll('tbody')[1].findAll('.task-name').map(n => n.text())
  const order = names()
  await w.setProps({ lanes: rows.map(row => row === failed ? { ...row, status: 'FAILED', today: null } : row) })
  expect(names()[0]).toBe(failed.name)
  expect(w.findAll('.frequency')[1].text()).toContain('异常 1 项')
  await w.findAll('.view-controls button')[3].trigger('click')
  expect(names()).toEqual(order)
  await w.findAll('.view-controls button')[2].trigger('click')
  expect(w.findAll('.task-row')).toHaveLength(1)
  w.unmount()
})

it('separates failed retries from the next scheduled slot', async () => {
  const { rows } = formalTaskRows([], [])
  const lane = { ...rows[0]!, source_checks: null, today: null,
    earliest_retry_at: '2026-12-01T01:15:00Z', next_slot: '2026-12-01T02:30:00Z' }
  const w = mount(CollectionTasks, { props: { lanes: [lane] } })
  const dialog = w.get<HTMLDialogElement>('dialog')
  dialog.element.showModal ??= () => { dialog.element.open = true }
  await w.get('button[aria-haspopup="dialog"]').trigger('click')
  await flushPromises()
  expect(dialog.text()).toMatch(/最近失败重试.*09:15/)
  expect(dialog.text()).toMatch(/下一计划.*10:30/)
  w.unmount()
})

it('groups the formal task catalogue in schedule order and keeps schedule labels on the task rows', async () => {
  const { rows, unconnected } = formalTaskRows([], [])
  for (const id of ['SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD']) {
    expect(rows.some(row => row.lane === id)).toBe(false)
    expect(unconnected.has(id)).toBe(false)
  }
  const w = mount(CollectionTasks, { props: { lanes: rows.reverse(), unconnected, formal: true } })
  expect(w.findAll('tbody .frequency th').map(heading => heading.text())).toEqual([
    '盘中与持续任务2 项', '工作日定时采集12 项', '周末例行维护8 项', '收益报告与集中披露4 项',
  ])
  expect(w.findAll('tbody tr.task-row')).toHaveLength(rows.length)
  const weekdays = w.findAll('tbody')[1]!
  expect(weekdays.get('.task-name').text()).toBe('行情数据保留清理')
  expect(weekdays.get('.task-row').text()).toContain('正式数据库与归档目录')
  expect(weekdays.findAll('.task-schedule').map(label => label.text())).toEqual([
    '每天 05:30 后（日备前）',
    '每天 08:15、13:15、20:15',
    '工作日 08:38、12:08、15:08、17:08、19:40、21:40（22:40 补查）',
    '工作日 09:30（10:00 条件重试）',
    '工作日 11:08、20:40（23:08 补查）',
    '开市日 18:00（18:30 条件重试）',
    '工作日 18:00、22:00（09:05、23:30 补缺）',
    '工作日 18:20、20:20（22:20 复核）',
    '工作日 19:00、20:00、21:00（09:05、23:30 补缺）',
    '工作日 19:15、20:15、21:15、22:15（09:05、23:30 补缺）',
    '工作日 19:15、20:15、21:15、22:15（09:05、23:30 补缺）',
    '工作日 19:20、21:20（22:20 复核）',
  ])
  await w.get('select[aria-label="频率"]').setValue('WEEKDAY_DAILY')
  await w.get('input[type="search"]').setValue('中国货币网（CFETS）')
  expect(w.findAll('.task-row')).toHaveLength(1)
  expect(w.get('.task-name').text()).toBe('美元/人民币中间价')
  expect(w.get('.task-state .outcome').text()).toBe('待接入')
  const dialog = w.get<HTMLDialogElement>('dialog')
  dialog.element.showModal ??= () => { dialog.element.open = true }
  await w.get('button[aria-haspopup="dialog"]').trigger('click')
  await flushPromises()
  expect(dialog.element.open).toBe(true)
  expect(w.get('dialog .schedule').text()).toBe('工作日 09:30（10:00 条件重试） · 北京时间')
  w.unmount()
})

it('resets the abnormal-only filter manually and when topology targets a healthy lane', async () => {
  const { rows } = formalTaskRows([], [])
  const healthy = { ...rows.find(row => row.lane === 'calendar')!, status: 'UNCHANGED' as const, today: null }
  const w = mount(CollectionTasks, { props: { lanes: [healthy], formal: true, topology: true } })
  try {
    const toggle = w.findAll('.view-controls button')[2]
    await toggle.trigger('click')
    expect(w.find('.task-row').exists()).toBe(false)
    const reset = w.get('.task-selects button')
    expect(reset.text()).toBe('重置筛选')
    await reset.trigger('click')
    expect(toggle.attributes('aria-pressed')).toBe('false')
    expect(w.find('.task-selects button').exists()).toBe(false)
    expect(w.get('.task-name').text()).toBe(healthy.name)
    await toggle.trigger('click')
    await w.setProps({ laneFilter: healthy.lane })
    expect(toggle.attributes('aria-pressed')).toBe('false')
    expect(w.get('.task-name').text()).toBe(healthy.name)
  } finally { w.unmount() }
})

it('clears abnormal-only on every topology locate and open of the same healthy lane', async () => {
  const request = vi.spyOn(api, 'request').mockImplementation(fixtureTransport().request)
  const wrapper = mount(AdminSystemView)
  try {
    await flushPromises()
    await wrapper.get('.pipeline select').setValue('dataset:fx-rate')
    const tasks = wrapper.getComponent(CollectionTasks)
    const toggle = tasks.findAll('.view-controls button')[2]
    const locate = wrapper.get('[aria-label="筛选任务 美元/人民币中间价"]')
    for (let i = 0; i < 2; i++) {
      await toggle.trigger('click')
      expect(toggle.attributes('aria-pressed')).toBe('true')
      if (i) expect(tasks.find('.task-row').exists()).toBe(false)
      await locate.trigger('click')
      expect(toggle.attributes('aria-pressed')).toBe('false')
      expect(tasks.findAll('.task-row')).toHaveLength(1)
      expect(tasks.get('.task-name').text()).toBe('美元/人民币中间价')
    }
    const dialog = tasks.get<HTMLDialogElement>('dialog').element
    dialog.showModal = () => { dialog.open = true }
    await toggle.trigger('click')
    await wrapper.get('[aria-label="打开任务 美元/人民币中间价"]').trigger('click')
    await flushPromises()
    expect(toggle.attributes('aria-pressed')).toBe('false')
    expect(dialog.open).toBe(true)
  } finally { wrapper.unmount(); request.mockRestore() }
})
