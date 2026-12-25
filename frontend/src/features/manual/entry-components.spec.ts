import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises as flushVue, mount } from '@vue/test-utils'
import { draftMemory } from '../../api/client'
import ManualConfirmationDrawer from './ManualConfirmationDrawer.vue'
import { fixturePreview } from './manual-fixtures'
import type { ManualCandidate, ManualContext, ManualTransport } from './types'

const id = '11111111-1111-4111-8111-111111111111'
const mounted: ReturnType<typeof mount>[] = []
function setup(module: 'equity' | 'gold' | 'bond' = 'equity', holdings: ManualContext['holdings'] = []) {
  const context: ManualContext = { schema_version: 1, module, period: '2026-10', data_generation: 3,
    base_revisions: {}, last_confirmation: null, previous_period: '2026-09', previous_period_facts: [],
    carry_forward_candidates: [], holdings, dca_plans: [] }
  for (const holding of holdings) context.base_revisions[holding.holding_id!] = { holding_revision: holding.revision_id, dca_revision: null }
  const request = vi.fn(async (path: string, options?: { body?: unknown }) => {
    if (path.includes('calibration-context')) return { data_generation: 3, data: { cash_positions: [
      { position_id: id, revision_id: id, cash_kind: 'INVESTMENT', storage_label: '活期', amount: { value: '1000', unit: 'CNY', scale: 2 } },
    ] } }
    if (path.includes('/context/')) return { data: context }
    if (path.endsWith('/preview/')) {
      const body = options!.body as { candidate: ManualCandidate }
      return { data: { ...body, ...fixturePreview(body.candidate, context), preview_id: id, content_hash: 'a'.repeat(64),
        preview_binding: 'synthetic-only', expires_at: Math.floor(Date.now() / 1000) + 600, high_impact: [], challenge: null } }
    }
    return { data: { id, module, period: '2026-10', as_of_date: '2026-10-12', confirmed_at: '2026-10-12T08:00:00Z',
      preview_id: id, content_hash: 'a'.repeat(64), published_generation: 4 } }
  })
  const view = mount(ManualConfirmationDrawer, { props: { modelValue: true, module, period: '2026-10', asOf: '2026-10-12', transport: { request } as ManualTransport },
    attachTo: document.body, global: { stubs: { teleport: true, transition: false } } })
  mounted.push(view)
  const button = (name: string) => view.findAll('button').find(item => item.text() === name)!
  const input = (label: string) => view.get(`input[aria-label="${label}"]`)
  const body = () => request.mock.calls.find(([path]) => path.endsWith('/preview/'))?.[1]?.body as { candidate: ManualCandidate } | undefined
  return { view, request, button, input, body }
}
async function addFund(h: ReturnType<typeof setup>, value: string, profit: string) {
  await flushPromises(); await h.button('新增基金事实').trigger('click')
  await h.input('基金代码').setValue('TESTENTRY')
  if (h.view.find('select[aria-label="基金类别"]').exists()) await h.view.get('select[aria-label="基金类别"]').setValue('sp500')
  await h.input('已持有份额（份）').setValue('12.5')
  await h.input('当前市值（元）').setValue(value)
  await h.input('浮动盈亏（元，可为负）').setValue(profit)
}
async function flushPromises() {
  await flushVue()
  await vi.dynamicImportSettled()
}
beforeEach(() => draftMemory.clear())
afterEach(() => { mounted.splice(0).forEach(view => view.unmount()); document.body.innerHTML = '' })

describe('new holding entry uses reported amounts instead of requiring an undisplayed cost', () => {
  it.each(['equity', 'gold', 'bond'] as const)('switches the %s add form to purchase only when a cash account is selected', async module => {
    const h = setup(module)
    await h.view.setProps({ initialAction: { kind: 'holding-add' } })
    await flushPromises()
    const dropdown = h.view.get<HTMLSelectElement>('select[aria-label="扣款现金账户"]')
    if (module === 'bond') {
      const preview = h.button('预览变更')
      expect(dropdown.element.compareDocumentPosition(preview.element) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect((preview.element as HTMLButtonElement).form).toBe(h.view.get('form').element)
    }
    expect(dropdown.findAll('option')[0]?.text()).toBe('不从现金账户扣款')
    expect(dropdown.findAll('option')[1]?.text()).toContain('活期')
    expect(h.button('预览变更')).toBeDefined()
    await dropdown.setValue(id)
    await flushPromises()
    expect(h.button('预览买入')).toBeDefined()
    expect(h.view.findAll('select[aria-label="扣款现金账户"]')).toHaveLength(1)
    expect(h.button('预览变更')).toBeUndefined()
    expect(h.view.find('.el-drawer__header').exists()).toBe(false)
    await dropdown.setValue(dropdown.findAll('option')[0]!.element.value)
    expect(h.button('预览变更')).toBeDefined()
  })

  it('shows six banks with ABC selected for a new bond holding', async () => {
    const h = setup('bond')
    await h.view.setProps({ initialAction: { kind: 'holding-add' } })
    await flushPromises()
    const bank = h.view.get<HTMLSelectElement>('select[aria-label="开户行"]')
    expect(bank.element.value).toBe('ABC')
    expect(bank.findAll('option').map(option => option.text())).toEqual([
      '工商银行', '农业银行', '中国银行', '建设银行', '交通银行', '招商银行',
    ])
  })

  it('submits the selected holding’s bank on a revision', async () => {
    const h = setup('bond', [{ holding_id: id, revision_id: id, confirmation_id: id, as_of_date: '2026-10-12',
      archived: false, module: 'bond', bond_code: 'BONDENTRY', bank_code: 'CCB',
      quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: { value: '10000', unit: 'CNY', scale: 2 } },
      total_cost: { value: '10125', unit: 'CNY', scale: 2 } }])
    await flushPromises()
    expect(h.view.get('.manual-fact-card').text()).toContain('建设银行')
    await h.button('编辑事实').trigger('click')
    const bank = h.view.get<HTMLSelectElement>('select[aria-label="开户行"]')
    expect(bank.element.value).toBe('CCB')
    expect(bank.element.disabled).toBe(true)
    await h.view.get('form').trigger('submit'); await flushPromises()
    expect(h.body()?.candidate.changes[0]).toMatchObject({ operation: 'REVISE', holding_id: id, bank_code: 'CCB' })
    expect(h.view.get('.manual-preview').text()).toContain('建设银行')
  })

  it('scrolls the rendered preview and confirmation controls into view after previewing', async () => {
    const h = setup()
    await addFund(h, '1350.15', '100.01')
    const previous = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'scrollIntoView')
    const scroll = vi.fn()
    Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', { configurable: true, value: scroll })
    try {
      await h.view.get('form').trigger('submit'); await flushPromises()
      expect(scroll).toHaveBeenCalledExactlyOnceWith({ behavior: 'smooth', block: 'nearest' })
      const target = scroll.mock.contexts[0] as HTMLElement
      expect(target.contains(h.view.get('.manual-preview').element)).toBe(true)
      expect(target.contains(h.button('确认保存').element)).toBe(true)
    } finally {
      if (previous) Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', previous)
      else Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView')
    }
  })

  it.each([
    ['equity', '1350.15', '100.01', '1250.14'],
    ['gold', '1350.15', '-100.01', '1450.16'],
    ['equity', '0.3', '+0.1', '0.2'],
    ['equity', '90071992547409.93', '0.01', '90071992547409.92'],
  ] as const)('derives exact %s fund cost from value %s and profit %s', async (module, value, profit, cost) => {
    const h = setup(module); await addFund(h, value, profit)
    expect(h.view.find('input[aria-label="总成本（元）"]').exists()).toBe(false)
    expect(h.view.get('[data-derived-cost]').text()).toContain(cost)
    await h.view.get('form').trigger('submit'); await flushPromises()
    const candidate = h.body()!.candidate
    expect(candidate.changes[0]).toMatchObject({ units: { value: '12.5' } })
    expect(candidate.changes[0]).not.toHaveProperty('total_cost')
    expect(candidate.changes[0]).toMatchObject({ reported: { market_value: { value },
      unrealized_pl: { value: profit.replace(/^\+/, '') }, nav_date: null } })
    expect(Object.keys(candidate).sort()).toEqual(['as_of', 'carry_forward', 'changes', 'dca_changes', 'module', 'period', 'schema_version'])
    for (const key of ['entryInputs', 'reportedValue', 'reportedProfit', 'unitPrice']) expect(JSON.stringify(candidate)).not.toContain(key)
    expect(h.request.mock.calls.some(([path]) => path.endsWith('/commit/'))).toBe(false)
    expect(h.view.find('.manual-preview').exists()).toBe(true)
    await h.button('确认保存').trigger('click'); await flushPromises()
    const signed = h.request.mock.calls.find(([path]) => path.endsWith('/commit/'))![1]!.body as { candidate: ManualCandidate }
    expect(signed.candidate.changes[0]).toMatchObject({ total_cost: { value: cost, unit: 'CNY', scale: 2 } })
  })

  it.each([
    ['100', '101', '负'], ['100', '', '浮动盈亏'],
    ['100.001', '0', '2'], ['92233720368547758.07', '-0.01', '范围'],
  ])('does not preview invalid derived cost (%s, %s)', async (value, profit, reason) => {
    const h = setup(); await addFund(h, value, profit)
    await h.view.get('form').trigger('submit'); await flushPromises()
    expect(h.body()).toBeUndefined()
    expect(h.view.text()).toContain(reason)
    expect((h.input('当前市值（元）').element as HTMLInputElement).value).toBe(value)
  })

  it('retains calculation inputs in the tab draft when the drawer is reopened', async () => {
    const h = setup(); await addFund(h, '1350.15', '-100.01')
    await h.view.setProps({ modelValue: false }); await h.view.setProps({ modelValue: true }); await flushPromises()
    expect((h.input('当前市值（元）').element as HTMLInputElement).value).toBe('1350.15')
    expect((h.input('浮动盈亏（元，可为负）').element as HTMLInputElement).value).toBe('-100.01')
    expect(h.view.get('[data-derived-cost]').text()).toContain('1450.16')
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })

  it('uses the confirmed CNY100 denomination and actual trade total despite a price-product difference', async () => {
    const h = setup('bond'); await flushPromises(); await h.button('新增债券事实').trigger('click')
    await h.input('债券代码').setValue('  bondEntry  ')
    await h.view.get('select[aria-label="开户行"]').setValue('BOCOM')
    expect((h.input('债券代码').element as HTMLInputElement).value).toBe('BONDENTRY')
    await h.input('本次买入结算日').setValue('2026-10-10')
    await h.input('成交份额（份，每份面值100元）').setValue('100')
    await h.input('交易单价（元/每百元面额）').setValue('100.1234')
    await h.input('交易总价（元）').setValue('10012.35')
    expect(h.view.get('[data-trade-reference]').text()).toContain('10012.34')
    expect(h.view.get('[data-trade-reference]').text()).toContain('0.01')
    expect(h.view.find('input[aria-label="总成本（元）"]').exists()).toBe(false)
    expect(h.view.find('select[aria-label="债券余额计量方式"]').exists()).toBe(false)
    await h.view.get('form').trigger('submit'); await flushPromises()
    expect(h.body()!.candidate.changes[0]).toMatchObject({ bond_code: 'BONDENTRY', bank_code: 'BOCOM', quantity: { basis: 'UNITS_CONVERSION', face_amount: { value: '10000' },
      original_units: { value: '100' }, face_value_per_unit: { value: '100' }, unit_source: { kind: 'USER_MANUAL' } },
      total_cost: { value: '10012.35' } })
    expect(h.request.mock.calls.some(([path]) => path.endsWith('/commit/'))).toBe(false)
    await h.button('确认保存').trigger('click'); await flushPromises()
    const saved = h.request.mock.calls.find(([path]) => path.endsWith('/commit/'))![1]!.body as { candidate: ManualCandidate }
    expect(saved.candidate.changes[0]).toMatchObject({ total_cost: { value: '10012.35' } })
    expect(h.view.emitted('recorded')?.[0]?.[0]).toMatchObject({ id, module: 'bond', period: '2026-10',
      published_generation: 4, description: expect.stringContaining('BONDENTRY') })
  })

  it('requires valid reference price and exactly representable face amount without rewriting the trade total', async () => {
    const h = setup('bond'); await flushPromises(); await h.button('新增债券事实').trigger('click')
    await h.input('债券代码').setValue('BONDENTRY')
    await h.input('本次买入结算日').setValue('2026-10-10')
    await h.input('成交份额（份，每份面值100元）').setValue('0.000001')
    await h.input('交易单价（元/每百元面额）').setValue('not-price')
    await h.input('交易总价（元）').setValue('100.01')
    await h.view.get('form').trigger('submit'); await flushPromises()
    expect(h.body()).toBeUndefined()
    expect(h.view.text()).toContain('面额')
    expect((h.input('交易总价（元）').element as HTMLInputElement).value).toBe('100.01')
  })
})
