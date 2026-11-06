import { describe, expect, it } from 'vitest'
import { quotePurchase, purchaseUnits } from './purchase'
import { decodeProductSummary, decodePurchaseTerms } from '../fund-fees/contracts'
import { summaryFixture } from '../fund-fees/summary-fixtures'

describe('exact inclusive purchase fees', () => {
  const other = (discount = '1') => ({ schema_version: 1 as const, channel: 'OTHER' as const,
    channel_name: '支付宝', discount, official_summary: summaryFixture() })
  it('uses one-tenth of the official rate for one 折 and rounds net money half up', () => {
    expect(quotePurchase('100', other())).toMatchObject({ fee: '0.12', net: '99.88' })
    expect(purchaseUnits('99.88', '1.2345')).toBe('80.91')
  })
  it('selects the tier by gross amount and discounts a fixed fee', () => {
    expect(quotePurchase('500000', other())).toMatchObject({ fee: '399.68', net: '499600.32' })
    expect(quotePurchase('5000000', other())).toMatchObject({ fee: '100.00', net: '4999900.00' })
  })
  it('uses an explicit actual direct-sales fee, including exact zero', () => {
    expect(quotePurchase('100', { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '1.23' })).toMatchObject({ fee: '1.23', net: '98.77' })
    expect(quotePurchase('100', { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0' })).toMatchObject({ fee: '0.00', net: '100.00' })
  })
  it('never treats an unknown, unavailable or invalid fee as zero', () => {
    expect(quotePurchase('100', undefined)).toMatchObject({ error: expect.stringContaining('未知') })
    expect(quotePurchase('100', { ...other(), official_summary: undefined })).toHaveProperty('error')
    for (const discount of ['11', '-1', '0.12345']) expect(quotePurchase('100', other(discount))).toHaveProperty('error')
    expect(quotePurchase('1', { schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '2' })).toHaveProperty('error')
  })
  it('keeps every original document field and rejects a mismatched share or malformed tiers', () => {
    const summary = summaryFixture()
    expect(decodeProductSummary({ schema_version: 'fund-product-summary-v1', data: { code: '017641', summary, issue: null } }, '017641').summary).toEqual(summary)
    expect(() => decodeProductSummary({ schema_version: 'fund-product-summary-v1', data: { code: '019172', summary, issue: null } }, '019172')).toThrow()
    const bad = other(); bad.official_summary.subscription[1]!.lower = '500001'
    expect(() => decodePurchaseTerms(bad)).toThrow()
    expect(() => decodePurchaseTerms(null)).toThrow()
  })
})
