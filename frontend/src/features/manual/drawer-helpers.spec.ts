import { describe, expect, it } from 'vitest'
import { buildConflictSummary, buildFundingOptions, buildLabels, economicFields, factBalance,
  formatFactAmount, fundingKey, resolveRowId, resolveRowTitle } from './drawer-helpers'
import { fundUnits, money, type Fact, type FundChange, type ManualCandidate, type ManualContext } from './types'

const day = '2026-12-01'
const row: Fact = { revision_id: 'r', confirmation_id: 'c', as_of_date: '2026-11-30' }
const holding = { ...row, holding_id: 'h', fund_code: 'ABC', units: fundUnits('2') }
const change: FundChange = { operation: 'REVISE', holding_id: 'h', units: fundUnits('3'),
  total_cost: money('10'), in_transit: { kind: 'NONE' } }
const draft: ManualCandidate = { schema_version: 1, module: 'equity', period: '2026-12', as_of: day,
  changes: [change], carry_forward: [], dca_changes: [] }
const plan = { plan_id: 'p', holding_id: 'h', module: 'equity', fund_code: 'ABC', amount: money('2') }
const context: ManualContext = { schema_version: 1, module: 'equity', period: draft.period, data_generation: 1,
  base_revisions: {}, last_confirmation: null, previous_period: '2026-11', previous_period_facts: [],
  carry_forward_candidates: [], holdings: [holding], dca_plans: [plan] }

describe('funding choices', () => {
  const record = { id: 's', date: day, code: 'ABC', amount_minor: '123' }
  const options = { baseline_date: day, anchor: { id: 'a', as_of: day },
    pending: [record, { ...record, date: '2026-12-02' }, { ...record, code: 'XYZ' }],
    reserves: [{ ...record, id: 'd', amount_minor: '9007199254740993' }] }
  const funded = { ...context, funding_options: options }

  it('matches existing holdings, includes cutoff dates and keeps exact cents and source IDs', () => {
    const choices = buildFundingOptions(draft, funded)
    expect(choices).toEqual([
      { label: '补录期初持仓（现金基线 2026-12-01）', source: { kind: 'HISTORICAL' } },
      { label: '与 2026-12-01 余额校对对账', source: { kind: 'HISTORICAL', anchor_id: 'a' } },
      { label: '待结算定投资金 · 2026-12-01 · 1.23 元', source: { kind: 'PENDING_INVESTMENT', simulation_id: 's' } },
      { label: '已扣款定投 · 2026-12-01 · 90071992547409.93 元', source: { kind: 'DCA_RESERVE', deduction_id: 'd' } },
    ])
    expect(new Set(choices.map(item => fundingKey(item.source))).size).toBe(4)
    expect(fundingKey(undefined)).toBe('')
    expect(fundingKey(choices[1]?.source)).toBe('{"kind":"HISTORICAL","anchor_id":"a"}')
  })

  it('uses explicit codes, suppresses unmatched dates and limits multiple changes to historical options', () => {
    const other = { ...change, fund_code: 'XYZ' }
    expect(buildFundingOptions({ ...draft, changes: [other], as_of: '2026-12-03' }, funded))
      .toEqual([{ label: '待结算定投资金 · 2026-12-01 · 1.23 元', source: { kind: 'PENDING_INVESTMENT', simulation_id: 's' } }])
    expect(buildFundingOptions({ ...draft, changes: [change, other] }, funded)).toHaveLength(2)
    expect(buildFundingOptions({ ...draft, changes: [] }, funded)).toEqual([])
    expect(buildFundingOptions({ ...draft, module: 'cash' }, funded)).toEqual([])
    expect(buildFundingOptions(draft, context)).toEqual([])
    expect(buildFundingOptions()).toEqual([])
  })
})

describe('fact display and labels', () => {
  it('preserves exact text and chooses units, cash or face amount in order', () => {
    const bond = { ...row, quantity: { face_amount: money('0.00') } }
    expect(formatFactAmount(factBalance(bond))).toBe('0.00 元')
    expect(formatFactAmount(factBalance({ ...bond, amount: money('1.20') }))).toBe('1.20 元')
    expect(formatFactAmount(factBalance({ ...holding, amount: money('1') }))).toBe('2 份')
    expect(formatFactAmount(money())).toBe('未提供')
    expect(formatFactAmount(factBalance(row))).toBe('未提供')
  })

  it('resolves bond names by supplied map, holding and quote, with optional bank', () => {
    const bond = { ...row, bond_code: 'X', bank_code: 'BOC', bond_name: ' 行情一 ' }
    const quotes = [{ instrument_code: 'X', name: ' 行情二 ' }]
    expect(resolveRowTitle(bond, 'bond', true, new Map([['X', ' 首选 ']]), quotes)).toBe('首选 X · 中国银行')
    expect(resolveRowTitle(bond, 'bond', false, undefined, quotes)).toBe('行情一 X')
    expect(resolveRowTitle({ ...bond, bond_name: ' ' }, 'bond', false, undefined, quotes)).toBe('行情二 X')
    expect(resolveRowTitle({ ...row, bond_code: 'X' }, 'bond')).toBe('X · 农业银行')
    expect(resolveRowTitle({ ...bond, bond_name: 'X' }, 'bond', false)).toBe('X')
  })

  it('labels existing facts, new changes and independent plans', () => {
    const cash = { ...row, position_id: 'cash', cash_kind: 'INVESTMENT' }
    expect(resolveRowId(cash)).toBe('cash')
    expect(resolveRowId(row)).toBe('')
    expect(resolveRowTitle(cash, 'cash')).toBe('现金余额')
    expect(resolveRowTitle({ ...cash, storage_label: '卡' }, 'cash')).toBe('卡')
    expect(buildLabels([holding], item => resolveRowTitle(item, 'equity'), {
      ...draft, changes: [change, { ...change, operation: 'CREATE', holding_id: 'new', fund_code: '' }],
      dca_changes: [{ operation: 'CREATE', plan_id: 'next', fund_code: 'DEF', amount: money('2'),
        frequency: { schema_version: 1, kind: 'DAILY' }, active: true, effective_date: day }],
    }, context)).toEqual({ h: 'ABC', new: '新增基金', p: 'ABC', next: 'DEF' })
  })
})

describe('conflict summary', () => {
  it('compares the latest holding and plan against edits and removals', () => {
    expect(buildConflictSummary('equity', draft, [], context, null)).toEqual({})
    const removal = { operation: 'REMOVE', plan_id: 'p' } as const
    const summary = buildConflictSummary('equity', { ...draft, dca_changes: [removal] }, [], null, context)
    expect(summary.holdings).toEqual([{ holding_id: 'h', operation: 'REVISE',
      old: { units: holding.units, total_cost: null, in_transit: null, as_of_date: row.as_of_date, archived: false },
      new: { ...change, as_of_date: day } }])
    expect(summary.dca_plans).toMatchObject([{ old: plan, new: removal }])
    expect(summary.holdings?.[0]?.old?.units).not.toBe(holding.units)
  })

  it('compares carry-forward facts and plans to the original baseline', () => {
    const latestPlan = { ...plan, amount: money('5') }
    const latest = { ...context, holdings: [], dca_plans: [latestPlan] }
    const summary = buildConflictSummary('gold', { ...draft, changes: [],
      carry_forward: [{ holding_id: 'h', confirmation_id: 'c', include_dca: true }] }, [holding], context, latest)
    expect(summary.holdings).toMatchObject([{ old: null, new: { units: holding.units, as_of_date: day } }])
    expect(summary.dca_plans).toMatchObject([{ old: latestPlan, new: plan }])
    expect(summary.dca_plans?.[0]?.new).not.toBe(plan)
  })

  it('selects module-specific fields and keeps the cash conflict key', () => {
    const cash = { ...row, position_id: 'a', archived: true, amount: money('1') }
    const summary = buildConflictSummary('cash', { ...draft, module: 'cash',
      changes: [{ position_id: 'a', operation: 'ARCHIVE' }] }, [], null, { ...context, cash_positions: [cash] })
    expect(summary.cash_positions).toMatchObject([{ holding_id: 'a', old: { archived: true, amount: cash.amount } }])
    expect(summary.holdings).toBeUndefined()
    expect(economicFields(cash, 'bond')).toEqual({ quantity: null, total_cost: null, purchase_lots: null, bank_code: null })
  })
})
