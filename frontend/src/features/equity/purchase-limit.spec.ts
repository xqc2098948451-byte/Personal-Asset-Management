import { describe, expect, it } from 'vitest'
import { purchaseLimit } from './purchase-limit'

describe('disclosed purchase limit presentation', () => {
  it.each([
    ['100', 'CURRENCY_AMOUNT', 'CNY', '申购限额：100元（人民币）'],
    ['1', 'CURRENCY_AMOUNT', 'USD', '申购限额：1美元'],
    ['9007199254740993.12', 'CURRENCY_AMOUNT', 'CNY', '申购限额：9007199254740993.12元（人民币）'],
    ['0', 'CURRENCY_AMOUNT', 'CNY', '申购限额：0元（人民币）'],
    [null, null, 'CNY', '限额未提供'],
    [' ', 'CURRENCY_AMOUNT', 'CNY', '限额未提供'],
    ['100', null, 'CNY', '申购限额：100（单位未确认）'],
    ['100', 'UNCONFIRMED', 'CNY', '申购限额：100（单位未确认）'],
    ['100', 'CURRENCY_AMOUNT', 'UNKNOWN', '申购限额：100（币种未确认）'],
  ])('keeps amount, currency and uncertainty for %s/%s/%s', (limit_text, limit_unit, currency, expected) => {
    expect(purchaseLimit({ limit_text, limit_unit, currency: currency! })).toBe(expected)
    expect(purchaseLimit({ limit_text, limit_unit, currency: currency! })).not.toMatch(/每日|每笔|CURRENCY_AMOUNT/)
  })
})
