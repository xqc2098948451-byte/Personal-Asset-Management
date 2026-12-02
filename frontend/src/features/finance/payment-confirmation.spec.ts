import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import PaymentConfirmation from './PaymentConfirmation.vue'

const date = '2026-12-02'
const finance = { data: { id: 'financial' }, data_generation: 7 }
const cash = { data: { cash_positions: [{ position_id: 'account', revision_id: 'cash-rev', cash_kind: 'INVESTMENT',
  storage_label: '工资卡', amount: { unit: 'CNY', scale: 2, value: '1000' } }] }, data_generation: 7 }
afterEach(() => { draftMemory.clear(); unresolvedMutations.clear() })

it('credits the adjusted salary to the saved account revision and handles the monthly duplicate', async () => {
  const request = vi.fn(async (path: string, _options?: unknown) => {
    if (path.includes('calibration-context')) return cash
    if (path.includes('/finance/state/')) return finance
    throw new ApiError(409, 'SALARY_ALREADY_RECORDED')
  })
  const w = mount(PaymentConfirmation, { props: {
    payment: { kind: 'salary' }, transport: { request } as ReadTransport,
    base: 'financial', date, account: 'account', suggested: '900.00',
  } })
  await w.get('[data-open-payment]').trigger('click')
  await w.get('[name="payment-amount"]').setValue('915.20')
  await w.get('form').trigger('submit'); await flushPromises()
  expect(request.mock.calls.at(-1)).toEqual(['/api/v1/cash/salary/credit/', {
    method: 'POST', idempotencyKey: expect.stringMatching(/^[A-Za-z0-9_-]+$/), body: {
      base_revision: 'financial', base_generation: 7, as_of_date: date,
      amount: { value: '915.20', scale: 2, unit: 'CNY' }, cash_revision_id: 'cash-rev',
    },
  }])
  expect(w.text()).toContain('本月工资已登记入账')
  expect(w.emitted('saved')).toHaveLength(1)
  w.unmount()
})

it.each([
  { payment: { kind: 'fixed' as const, id: 'expense' }, endpoint: '/api/v1/finance/expenses/settle/',
    fields: { expense_id: 'expense', settled: true } },
  { payment: { kind: 'debt' as const, id: 'debt', index: 2, scheduledPrincipal: 8500, requiresPrincipal: true },
    endpoint: '/api/v1/finance/liabilities/repay/', fields: { debt_id: 'debt', installment_index: 2, principal_minor: 8500 } },
])('resends an unknown $payment.kind result with the exact original body and key', async ({ payment, endpoint, fields }) => {
  let writes = 0
  const request = vi.fn(async (path: string, _options?: unknown) => {
    if (path.includes('calibration-context')) return cash
    if (path.includes('/finance/state/')) return finance
    if (++writes === 1) throw new Error('network response lost')
    return { data_generation: 8, data: { id: 'event', kind: 'EXPENSE', as_of_date: date, amount_minor: 10000,
      generation: 8, financial_revision_id: 'next-financial', cash_position_revision_id: 'next-cash' } }
  })
  const w = mount(PaymentConfirmation, { props: {
    payment, transport: { request } as ReadTransport, base: 'financial', date, account: 'account', suggested: '100.00',
  } })
  await w.get('[data-open-payment]').trigger('click'); await flushPromises()
  await w.get('form').trigger('submit'); await flushPromises()
  await w.get('form').trigger('submit'); await flushPromises()
  const requests = request.mock.calls.filter(([path]) => path === endpoint)
  expect(requests).toHaveLength(2)
  expect(requests[1]).toEqual(requests[0])
  expect(requests[0]?.[1]).toMatchObject({ body: { ...fields, base_revision: 'financial', base_generation: 7,
    cash_revision_id: 'cash-rev', amount: { value: '100.00', unit: 'CNY', scale: 2 },
  } })
  expect(w.emitted('saved')).toHaveLength(1)
  expect(unresolvedMutations.size).toBe(0)
  w.unmount()
})
