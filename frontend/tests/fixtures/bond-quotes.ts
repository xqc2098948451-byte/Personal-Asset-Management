import { clone, wire } from './read'
/** Hand-checked synthetic CLIENT_BUY/CLIENT_SELL wire fields from api/bonds.py. */
export function quotedBonds() {
  const side = (direction: 'CLIENT_BUY' | 'CLIENT_SELL', value: string | null) => ({ value, unit: 'CNY_PER_100_FACE',
    side: direction, price_basis: 'DIRTY', currency: 'CNY', quote_id: 'synthetic-' + direction, snapshot_id: 'synthetic-quote-snapshot',
    quote_date: '2026-10-12', availability: value === null ? 'MISSING' : 'CURRENT', fallback_reason: null,
    used_in_current_run: false, valuation_input_binding: 'NOT_IN_CURRENT_RUN', source_refs: [], fetched_at: '2026-10-12T09:00:00+08:00',
    not_evaluated_reason: value === null ? 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE' : null })
  const ytm = (value: string | null) => ({ value, unit: 'DECIMAL_RATE', origin: 'SYSTEM_CALCULATED',
    status: value === null ? 'NOT_EVALUATED' : 'EVALUATED', reason: value === null ? 'ACCEPTED_MATURITY_INPUT_UNAVAILABLE' : null,
    quote_id: null, quote_date: '2026-10-12', source_refs: [], used_in_current_run: false })
  return { ...clone(wire.assets.quotes), data: [{ instrument_code: '999000', name: '合成国债测试券', type: '记账式国债',
    coupon: '2.5', coupon_unit: 'PERCENT', maturity: '2034-08-15', maturity_reason: null,
    maturity_contract_revision_id: 'synthetic-contract', remaining_maturity: '7年10个月', remaining_maturity_reason: null,
    coverage: { scope: 'ADMITTED_CURRENT_QUOTE_SIDES', available_sides: ['CLIENT_BUY', 'CLIENT_SELL'], full_market_coverage: 'NOT_ASSERTED' },
    used_in_current_run: false, data_status: null, data_status_reason: 'FIELD_LEVEL_STATUS_NOT_AVAILABLE',
    client_buy_price: side('CLIENT_BUY', '101.25'), client_sell_price: side('CLIENT_SELL', '99.125'),
    client_buy_ytm: ytm('0.031'), client_sell_ytm: ytm(null), quote_date: { client_buy: '2026-10-12', client_sell: '2026-10-12' } }],
    pagination: { limit: 50, offset: 0, count: 1 } }
}
