import { describe, expect, it } from 'vitest'
import { balanceBasis } from './balance-basis'
describe('cash snapshot versus ledger display', () => {
  it('compares exact decimal balances without treating expenses as cash or changing the total', () => {
    expect(balanceBasis('60.10', [
      { classification: 'INVESTMENT', amount: '20.05', unit: 'CNY' },
      { classification: 'EMERGENCY', amount: '20.05', unit: 'CNY' },
      { classification: 'FIXED_EXPENSE', amount: '20', unit: 'CNY' },
    ])).toEqual({ accountTotal: '40.10', mismatch: true })
  })
  it('does not make an equality claim when any nonzero account input is missing or in another currency', () => {
    expect(balanceBasis('1', [{ classification: 'INVESTMENT', amount: null, unit: 'CNY' }])).toBeNull()
    expect(balanceBasis('1', [{ classification: 'INVESTMENT', amount: '1', unit: 'USD' }])).toBeNull()
    expect(balanceBasis('0.30', [{ classification: 'INVESTMENT', amount: '0.1', unit: 'CNY' }, { classification: 'EMERGENCY', amount: '0.2', unit: 'CNY' }])?.mismatch).toBe(false)
  })
})
