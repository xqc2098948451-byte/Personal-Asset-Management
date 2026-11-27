import { describe, expect, it } from 'vitest'
import { dcaBindingResult, dcaDeductions, dcaReversalResult } from './contracts'

const envelope = { schema_version: 'dca-deductions-v1', request_id: 'synthetic', data_generation: 1 }
const plan_id = '11111111-1111-4111-8111-111111111111'

describe('Stage 1 deduction DTOs', () => {
  it('admits an empty ledger and a binding response with a null account', () => {
    expect(dcaDeductions({ ...envelope, data: { plans: [], cash_accounts: [], records: [] } }).data.records).toEqual([])
    expect(dcaBindingResult({ ...envelope, data: { plan_id, cash_position_id: null } }).data.cash_position_id).toBeNull()
  })

  it('rejects unsupported envelopes, non-record reversal results and numeric money values', () => {
    expect(() => dcaDeductions({ ...envelope, schema_version: 'cashflow-command-context-v1' })).toThrow('INVALID_RESPONSE')
    expect(() => dcaReversalResult({ ...envelope, data: { id: plan_id, status: 'REVERSED' } })).toThrow('INVALID_RESPONSE')
    expect(() => dcaDeductions({ ...envelope, data: { plans: [{ plan_id, cash_position_id: null,
      fund_code: 'TEST001', frequency_kind: 'WORKDAY', amount_minor: 12345 }], cash_accounts: [], records: [] } })).toThrow('INVALID_RESPONSE')
  })
})
