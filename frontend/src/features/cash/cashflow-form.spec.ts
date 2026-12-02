import { describe, expect, it } from 'vitest'
import { dcaBindingResult, dcaDeductions, dcaReversalResult } from './contracts'

const envelope = { schema_version: 'dca-deductions-v1', request_id: 'synthetic', data_generation: 1 }
const plan_id = '11111111-1111-4111-8111-111111111111'

describe('Stage 1 deduction DTOs', () => {
  it('admits an empty ledger and a binding response with a null account', () => {
    expect(dcaDeductions({ ...envelope, data: { plans: [], cash_accounts: [], records: [] } }).data.records).toEqual([])
    expect(dcaBindingResult({ ...envelope, data: { plan_id, cash_position_id: null } }).data.cash_position_id).toBeNull()
  })

  it.each([['2026-12-02', '2026-12-02'], [null, null], [undefined, null]])(
    'decodes an optional confirmation date of %s', (confirmed_date, expected) => {
      const data = {
        id: plan_id, plan_id, fund_code: 'TEST001', cash_position_id: plan_id, cash_account_name: '合成现金账户',
        deduction_date: '2026-12-01', amount_minor: '1000', status: 'CONFIRMED', skip_reason: null,
        confirmation_nav_date: '2026-12-01', confirmed_date, confirmed_units_micro: '6000000',
        net_amount_minor: '1000', fee_minor: '0', created_at: '2026-12-01T09:00:00Z', reversed_at: null,
        reversible: true,
      }
      const ledger = dcaDeductions({ ...envelope, data: { plans: [], cash_accounts: [], records: [data] } })
      expect(ledger.data.records[0]).toMatchObject({ confirmation_nav_date: '2026-12-01', confirmed_date: expected })
    },
  )

  it('rejects unsupported envelopes, non-record reversal results and numeric money values', () => {
    expect(() => dcaDeductions({ ...envelope, schema_version: 'cashflow-command-context-v1' })).toThrow('INVALID_RESPONSE')
    expect(() => dcaReversalResult({ ...envelope, data: { id: plan_id, status: 'REVERSED' } })).toThrow('INVALID_RESPONSE')
    expect(() => dcaDeductions({ ...envelope, data: { plans: [{ plan_id, cash_position_id: null,
      fund_code: 'TEST001', frequency_kind: 'WORKDAY', amount_minor: 12345 }], cash_accounts: [], records: [] } })).toThrow('INVALID_RESPONSE')
  })
})
