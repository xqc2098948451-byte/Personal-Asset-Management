import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { fixtureTransport } from '../../../tests/fixtures/read'
import { coverage, timeline } from '../../../tests/fixtures/reconciliation'
import RepaymentCoverage from '../finance/RepaymentCoverage.vue'

it.each([
  ['BUDGET_CASH_OR_BOND_INPUT_UNSET', '支出和定投预算'],
  ['BOND_TERMS_UNAVAILABLE', '还本付息'],
  ['DCA_CALENDAR_BUDGET_UNKNOWN', '交易日历'],
  ['NEW_REASON', '核对偿债资料'],
])('偿债时间轴用中文解释 %s', async (reason, guidance) => {
  const transport = fixtureTransport({
    '/api/v1/finance/coverage/': coverage,
    '/api/v1/finance/coverage/timeline/': { ...timeline, data: { ...timeline.data,
      timeline: { state: 'UNAVAILABLE', reason, steps: [] } } },
  })
  const view = mount(RepaymentCoverage, { props: { transport } })
  await flushPromises()
  const note = view.get('#repayment-timeline .coverage-note-warning').text()
  expect(note).toContain(guidance)
  expect(note).not.toContain(reason)
  view.unmount()
})
