import { describe, expect, it } from 'vitest'
import { purchaseLimit, purchasePresentation } from './purchase-limit'

describe('disclosed purchase limit presentation', () => {
  it('labels the agent channel on a standalone amount', () => {
    expect(purchaseLimit({ limit_text: '5', limit_unit: 'CURRENCY_AMOUNT', currency: 'CNY',
      channel: 'OTHER' })).toBe('代销 · 申购限额：5元（人民币）')
  })
  it('preserves the exact direct daily exclusive and separate-share rule', () => {
    expect(purchaseLimit({ limit_text: '100', limit_unit: 'CURRENCY_AMOUNT', currency: 'CNY',
      channel: 'MANAGER_OWN_DIRECT', scope: 'DAILY_SINGLE_ACCOUNT_AGGREGATE', threshold_inclusive: false,
      aggregation_codes: ['019441'] })).toBe('直销 · 单日单个基金账户累计申购限额：小于100元（人民币）；本份额单独计算')
  })
  it('does not discard an explicitly combined share group or inclusive threshold', () => {
    expect(purchaseLimit({ limit_text: '100', limit_unit: 'CURRENCY_AMOUNT', currency: 'CNY',
      threshold_inclusive: true, aggregation_codes: ['019441', '019442'] })).toContain('不超过100元（人民币）；份额 019441、019442 合并计算')
  })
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

  it('renders single line when direct and agent rules match and parallel lines when they differ', () => {
    const unified = purchasePresentation({
      currency: 'CNY', purchase_status: 'LIMITED', limit_text: '5', limit_unit: 'CURRENCY_AMOUNT',
      channels: {
        direct: { status: 'LIMITED', limit_text: '5', limit_unit: 'CURRENCY_AMOUNT', scope: 'DAILY_SINGLE_ACCOUNT_AGGREGATE',
          threshold_inclusive: false, aggregation_codes: ['019524', '019525', '022664'],
          notes: { out_of_pool_aggregation_codes: ['032048'] } },
        agent: { status: 'LIMITED', limit_text: '5', limit_unit: 'CURRENCY_AMOUNT', scope: 'DAILY_SINGLE_ACCOUNT_AGGREGATE',
          threshold_inclusive: false, aggregation_codes: ['019524', '019525', '022664'],
          notes: { out_of_pool_aggregation_codes: ['032048'] } },
      },
    })
    expect(unified.channelLines).toBeUndefined()
    expect(unified.status).toBe('限额申购')
    expect(unified.limit).toContain('全渠道 · 单日单个基金账户累计申购限额：小于5元（人民币）')
    expect(unified.limit).toContain('含池外份额 032048')

    const split = purchasePresentation({
      currency: 'CNY', purchase_status: 'SUSPENDED', limit_text: null, limit_unit: null,
      channels: {
        direct: { status: 'SUSPENDED', limit_text: null, limit_unit: null },
        agent: { status: 'LIMITED', limit_text: '1', limit_unit: 'CURRENCY_AMOUNT',
          scope: 'DAILY_SINGLE_ACCOUNT_AGGREGATE', threshold_inclusive: true, aggregation_codes: ['017641'] },
      },
    })
    expect(split.channelLines).toEqual([
      { label: '直销', text: '暂停申购' },
      { label: '代销', text: '限额申购 · 单日单个基金账户累计申购限额：不超过1元（人民币）；本份额单独计算' },
    ])
  })
})
