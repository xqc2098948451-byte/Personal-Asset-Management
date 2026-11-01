import { describe, expect, it } from 'vitest'
import { calculateEntry } from './entry'
import type { BondChange } from './types'

const change: BondChange = { operation: 'REVISE', holding_id: '11111111-1111-4111-8111-111111111111',
  quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: { value: '5000', unit: 'CNY', scale: 2 } },
  total_cost: { value: '5107.12', unit: 'CNY', scale: 2 } }
function topup(addedUnits: string, tradeTotal: string, unitPrice: string, baseFace = '5000', baseCost = '5107.12') {
  return calculateEntry(change, { kind: 'BOND_TOPUP', addedUnits, tradeTotal, unitPrice,
    baseFace, baseCost })
}

describe('bond top-up entry', () => {
  it('adds exact face and actual trade total while retaining price-product difference', () => {
    const result = topup('10', '999.99', '99.8765')
    expect(result.errors).toEqual({})
    expect(result.faceAmount).toBe('6000')
    expect(result.totalCost).toBe('6107.11')
    expect(result.totalUnits).toBe('60')
    expect(result.referenceTotal).toBe('998.77')
    expect(result.difference).toBe('1.22')
  })

  it('converts a fractional share exactly at cent precision', () => {
    const result = topup('0.0001', '0.01', '100')
    expect(result.errors).toEqual({})
    expect(result.faceAmount).toBe('5000.01')
    expect(result.totalUnits).toBe('50.0001')
    expect(result.totalCost).toBe('5107.13')
  })

  it.each<[string, string, string, string, string?, string?]>([
    ['0', '10', '100', 'addedUnits'],
    ['0.000001', '0.01', '100', 'addedUnits'],
    ['1', '-1', '100', 'tradeTotal'],
    ['1', '1', '0', 'unitPrice'],
    ['1', '1', '100', 'baseFace', '92233720368547758.07', '0'],
    ['1', '1', '100', 'baseCost', '5000', '92233720368547758.07'],
  ])('rejects invalid top-up (%s, %s, %s)', (units, total, price, field, face, cost) => {
    const result = topup(units, total, price, face, cost)
    expect(result.errors).toHaveProperty(field)
  })
})
