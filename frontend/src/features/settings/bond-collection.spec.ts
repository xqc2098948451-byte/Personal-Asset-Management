import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import CollectionTasks from './CollectionTasks.vue'
import type { Health } from './contracts'
import { formalTaskRows } from './formal-task-catalog'
import { collectionImpact, collectionJobLane } from './problem-first'
import { operationalReason } from './format'

it.each(['SOURCE05', 'SOURCE05_ICBC', 'SOURCE05_BOC', 'SOURCE05_CCB', 'SOURCE05_BOCOM', 'SOURCE05_CMB'])(
  'groups %s under the counter bond lane and translates its budget skip', source => {
    expect(collectionJobLane(source)).toBe('abc-bond')
    expect(collectionImpact('abc-bond')).toContain('柜台债券报价')
    expect(operationalReason(`${source}_BUDGET_UNAVAILABLE`)).toContain('预算')
  },
)

it('shows the latest receipt of each bank with checks at different times', async () => {
  const { rows } = formalTaskRows([], [])
  const lane = { ...rows.find(row => row.lane === 'abc-bond')!, name: '农行报价与资料补齐', checked_at: '2026-11-03T01:31:00Z' }
  const collection = { sources: [
    { source_id: 'SOURCE05', last_outcome: 'PUBLISHED', checked_at: lane.checked_at,
      counts: { requested: 1, received: 1, published: 1, failed: 0 } },
    { source_id: 'SOURCE05_CMB', last_outcome: 'FAILED', checked_at: '2026-11-03T01:35:00Z',
      counts: { requested: 1, received: 0, published: 0, failed: 1 } },
    { source_id: 'SOURCE05_BOC', last_outcome: null, checked_at: null, counts: null },
  ] } as NonNullable<Health['collectors']['confirmed_collection']>
  const w = mount(CollectionTasks, { props: {
    lanes: formalTaskRows([lane], []).rows.filter(row => row.lane === 'abc-bond'),
    collectors: { confirmed_collection: collection, weighted_yield: null }, formal: true,
  } })
  expect(w.get('.task-name').text()).toBe('柜台债券报价与资料补齐（6 家银行）')
  expect(w.get('.task-schedule').text()).toBe('柜台债券交易日 09:30–17:30，每小时 :30')
  expect(w.get('.task-output').text()).toContain('最近回执 2 / 6 家银行')
  const dialog = w.get<HTMLDialogElement>('dialog')
  dialog.element.showModal ??= () => { dialog.element.open = true }
  await w.get('button[aria-haspopup="dialog"]').trigger('click')
  await flushPromises()
  const receipts = w.get('[aria-label="银行报价回执"]')
  expect(receipts.text()).toContain('农业银行')
  expect(receipts.text()).toContain('招商银行')
  expect(receipts.text()).toContain('失败 1')
  expect(receipts.text()).not.toContain('中国银行')
  w.unmount()
})
