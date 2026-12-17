import { afterEach, expect, it } from 'vitest'
import { reconciliation } from '../../../tests/fixtures/reconciliation'
import { privacyMode } from '../theme/privacy'
import { cashAmount, readReconciliation, transitGroups } from './reconciliation'

afterEach(() => { privacyMode.value = false })

it('preserves exact minor units and separates overlapping transit evidence', () => {
  const { page, data } = readReconciliation(reconciliation('dca'))
  expect(page.count).toBe(1)
  expect(data.events[0].category).toBe('dca')
  expect(cashAmount(data.events[0].delta_minor)).toBe('-123.45')
  const groups = transitGroups(data.in_transit)
  expect(groups.map(group => cashAmount(group.items?.[0].amount))).toEqual(['123.45', '10.00', '90071992547409.93'])
  privacyMode.value = true
  expect(groups.map(group => cashAmount(group.items?.[0].amount))).toEqual(['****', '****', '****'])
  expect(cashAmount(null)).toBe('待核验')
})

it('distinguishes missing inputs from empty buckets and rejects invalid evidence', () => {
  const raw = reconciliation()
  Object.assign(raw.data.in_transit, { simulated_investments: null, bound_dca_deductions: [] })
  const groups = transitGroups(readReconciliation(raw).data.in_transit)
  expect(groups[0].items).toBeUndefined()
  expect(groups[1].items).toEqual([])
  expect(() => readReconciliation({ ...raw, pagination: null })).toThrow()
  raw.data.checks.ledger.status = 'OK'
  expect(() => readReconciliation(raw)).toThrow()
  raw.data.checks.ledger.status = 'PASS'
  raw.data.events[0].amount_minor = 2 ** 53
  expect(() => readReconciliation(raw)).toThrow()
})
