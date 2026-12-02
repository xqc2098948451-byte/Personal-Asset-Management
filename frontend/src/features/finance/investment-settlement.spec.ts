import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import InvestmentSettlementForm from './InvestmentSettlementForm.vue'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import type { ReadTransport } from '../read/resource'

afterEach(() => { draftMemory.clear(); unresolvedMutations.clear() })
const binding = () => ({ candidate: { schema_version: 1, module: 'equity', as_of: '2026-11-03', changes: [{ operation: 'CREATE', holding_id: 'new', fund_code: '017641' }], cash_settlement: { kind: 'BUY', amount: { value: '1000', unit: 'CNY', scale: 2 } } },
  base_revisions: {}, base_generation: 7, preview_id: 'preview', content_hash: 'hash', preview_binding: 'signed', challenge: null,
  change_summary: { cash_settlement: { kind: 'BUY', amount: '1000', cash_before: '10000', cash_after: '9000', removed_cost: '0', realized_pl: '0', interest: '0', quantity_delta: '100000000' } } })
const context = { data: { schema_version: 1, module: 'equity', data_generation: 7, holdings: [] } }

async function fill(w: ReturnType<typeof mount>) {
  await flushPromises()
  await w.get('[aria-label="投资结算日期"]').setValue('2026-11-03')
  await w.get('[aria-label="交易代码"]').setValue('017641')
  await w.get('[aria-label="交易份额"]').setValue('100')
  await w.get('[aria-label="实付或实收总额（元）"]').setValue('1000')
}

describe('atomic investment settlement UI', () => {
  it('signs a BUY against the selected cash revision and verifies the debit receipt', async () => {
    const source = { position_id: 'cash', revision_id: 'cash-rev' }
    const proof = { ...source, name: '活期', cash_before: '2000', cash_after: '1000' }
    const signed = binding()
    Object.assign(signed.candidate.changes[0]!, {
      bucket: 'sp500', units: { value: '100', unit: 'fund_units', scale: 6 },
      total_cost: { value: '1000', unit: 'CNY', scale: 2 },
    })
    Object.assign(signed.candidate.cash_settlement, { buy_from: source })
    Object.assign(signed.change_summary.cash_settlement, { buy_from: proof })
    const request = vi.fn(async (path: string, _options?: unknown) => {
      if (path.includes('calibration-context')) return { data_generation: 7, data: { cash_positions: [
        { ...source, cash_kind: 'INVESTMENT', storage_label: '活期', amount: { value: '2000', unit: 'CNY', scale: 2 } },
      ] } }
      if (path.includes('/context/')) return context
      if (path.includes('/preview/')) return { data: signed }
      return { data: { id: 'saved', preview_id: 'preview', content_hash: 'hash',
        purchase_debit: { ...proof, cash_position_id: 'cash', cash_revision_id: 'next-cash-rev' } } }
    })
    const w = mount(InvestmentSettlementForm, { props: {
      module: 'equity', transport: { request } as ReadTransport, purchase: { account: 'cash', code: '017641' },
    } })
    await flushPromises()
    await w.get('[aria-label="投资结算日期"]').setValue('2026-11-03')
    await w.get('[aria-label="交易份额"]').setValue('100')
    await w.get('[aria-label="实付总额（元）"]').setValue('1000')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(request.mock.calls.find(([path]) => path.includes('/preview/'))?.[1]).toMatchObject({
      body: { kind: 'BUY', cash_position_id: 'cash', base_generation: 7 },
    })
    await w.get('[data-investment-commit]').trigger('click'); await flushPromises()
    expect(w.emitted('saved')).toHaveLength(1)
    w.unmount()
  })

  it('discards a preview that arrives after the owner session changes',async()=>{
    let deliver!:(value:unknown)=>void
    const request=vi.fn(async(path:string)=>path.includes('/context/')?context:new Promise(resolve=>{deliver=resolve}))
    const w=mount(InvestmentSettlementForm,{props:{module:'equity',transport:{request} as ReadTransport}})
    await fill(w);await w.get('form').trigger('submit');await flushPromises()
    api.state.sessionEpoch++
    deliver({data:binding()});await flushPromises()
    expect(w.find('[data-investment-commit]').exists()).toBe(false)
    expect(w.get('[aria-label="实付或实收总额（元）"]').element).toHaveProperty('value','')
    w.unmount()
  })
  it('keeps a commit uncertain when its success receipt belongs to another preview',async()=>{
    const request=vi.fn(async(path:string)=>path.includes('/context/')?context:path.endsWith('/preview/')?{data:binding()}:{data:{id:'saved',preview_id:'other',content_hash:'other'}})
    const w=mount(InvestmentSettlementForm,{props:{module:'equity',transport:{request} as ReadTransport}})
    await fill(w);await w.get('form').trigger('submit');await flushPromises()
    await w.get('[data-investment-commit]').trigger('click');await flushPromises()
    expect(w.emitted('saved')).toBeUndefined()
    expect(unresolvedMutations.size).toBe(1)
    w.unmount()
  })
  it('previews without saving then explicitly commits the signed candidate', async () => {
    const request = vi.fn(async (path: string) => path.includes('/context/') ? context :
      path.endsWith('/preview/') ? { data: binding() } : { data: { id: 'saved', preview_id:'preview', content_hash:'hash' } })
    const w = mount(InvestmentSettlementForm, { props: { module: 'equity', transport: { request } as ReadTransport } })
    await fill(w)
    expect(w.get('option[value="china_low_vol_dividend"]').text()).toBe('A股红利')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(request.mock.calls.filter(([p]) => p.includes('/commit/'))).toHaveLength(0)
    expect(w.text()).toContain('9000.00')
    expect(w.get('.realized-pl').classes()).toEqual(['realized-pl'])
    await w.get('[data-investment-commit]').trigger('click'); await flushPromises()
    expect(request.mock.calls.filter(([p]) => p.includes('/commit/'))).toHaveLength(1)
    expect(w.emitted('saved')).toHaveLength(1)
    w.unmount()
  })

  it('invalidates preview when the actual total is edited', async () => {
    const request = vi.fn(async (path: string) => path.includes('/context/') ? context : { data: binding() })
    const w = mount(InvestmentSettlementForm, { props: { module: 'equity', transport: { request } as ReadTransport } })
    await fill(w); await w.get('form').trigger('submit'); await flushPromises()
    await w.get('[aria-label="实付或实收总额（元）"]').setValue('999')
    expect(w.find('[data-investment-commit]').exists()).toBe(false)
    w.unmount()
  })

  it('resolves an uncertain commit from its receipt and never sends a new trade', async () => {
    let commits = 0
    const request = vi.fn(async (path: string) => {
      if (path.includes('/context/')) return context
      if (path.includes('/settlements/')) return { data: { lookup: 'FOUND', records: [{ preview_id: 'preview', content_hash: 'hash' }] } }
      if (path.includes('/preview/')) return { data: binding() }
      commits++; throw new Error('uncertain network response')
    })
    const w = mount(InvestmentSettlementForm, { props: { module: 'equity', transport: { request } as ReadTransport } })
    await fill(w); await w.get('form').trigger('submit'); await flushPromises()
    await w.get('[data-investment-commit]').trigger('click'); await flushPromises()
    expect(unresolvedMutations.size).toBe(1)
    await w.get('[data-investment-resolve]').trigger('click'); await flushPromises()
    expect(commits).toBe(1)
    expect(unresolvedMutations.size).toBe(0)
    expect(w.emitted('saved')).toHaveLength(1)
    w.unmount()
  })

  it('can retry an undelivered trade only with its original body and idempotency key',async()=>{
    let count=0
    const request=vi.fn(async(path:string,_options?:unknown)=>{
      if(path.includes('/context/'))return context
      if(path.endsWith('/preview/'))return {data:binding()}
      if(path.includes('/settlements/'))return {data:{lookup:'NOT_FOUND',records:[]}}
      if(++count===1)throw new Error('never reached server')
      return {data:{id:'saved',preview_id:'preview',content_hash:'hash'}}
    })
    const w=mount(InvestmentSettlementForm,{props:{module:'equity',transport:{request} as ReadTransport}})
    await fill(w);await w.get('form').trigger('submit');await flushPromises()
    await w.get('[data-investment-commit]').trigger('click');await flushPromises()
    await w.get('[data-investment-resolve]').trigger('click');await flushPromises()
    await w.get('[data-investment-retry]').trigger('click');await flushPromises()
    const commits=request.mock.calls.filter(c=>c[0].includes('/commit/'))
    expect(commits[1]?.[1]).toEqual(commits[0]?.[1])
    expect(w.emitted('saved')).toHaveLength(1)
    expect(unresolvedMutations.size).toBe(0);w.unmount()
  })

  it('only releases an unknown trade after a matching durable abandonment proof',async()=>{
    const request=vi.fn(async(path:string,_options?:unknown)=>path.includes('/context/')?context:
      path.endsWith('/preview/')?{data:{...binding(),abandonment_proof:'formal.preview.proof'}}:
      path.endsWith('/abandon/')?{data:{id:'fence',lookup:'ABANDONED',preview_id:'preview',content_hash:'hash'}}:Promise.reject(new Error('unknown')))
    const w=mount(InvestmentSettlementForm,{props:{module:'equity',transport:{request} as ReadTransport}})
    await fill(w);await w.get('form').trigger('submit');await flushPromises()
    await w.get('[data-investment-commit]').trigger('click');await flushPromises()
    expect(unresolvedMutations.size).toBe(1)
    await w.get('[data-investment-abandon]').trigger('click');await flushPromises()
    expect(request.mock.calls.find(([path])=>path.endsWith('/abandon/'))?.[1]).toMatchObject({
      body:{preview_id:'preview',content_hash:'hash',base_generation:7,proof_token:'formal.preview.proof'},
    })
    expect(unresolvedMutations.size).toBe(0)
    expect(w.text()).toContain('已安全撤回')
    expect(w.emitted('saved')).toBeUndefined();w.unmount()
  })

  it('rejects a preview whose signed total differs from the entered intention', async () => {
    const wrong = binding(); wrong.candidate.cash_settlement.amount.value = '1001'
    const request = vi.fn(async (path: string) => path.includes('/context/') ? context : { data: wrong })
    const w = mount(InvestmentSettlementForm, { props: { module: 'equity', transport: { request } as ReadTransport } })
    await fill(w); await w.get('form').trigger('submit'); await flushPromises()
    expect(w.find('[data-investment-commit]').exists()).toBe(false)
    expect(w.find('[role="alert"]').exists()).toBe(true)
    w.unmount()
  })

  it('rejects a signed candidate for a different instrument or quantity', async () => {
    const wrong = binding(); wrong.candidate.changes[0]!.fund_code = 'WRONG'
    const request = vi.fn(async (path: string) => path.includes('/context/') ? context : { data: wrong })
    const w = mount(InvestmentSettlementForm, { props: { module: 'equity', transport: { request } as ReadTransport } })
    await fill(w); await w.get('form').trigger('submit'); await flushPromises()
    expect(w.find('[data-investment-commit]').exists()).toBe(false)
    w.unmount()
  })
})


describe('full close destination', () => {
  const holding = { holding_id: 'position', fund_code: '017641', units: { value: '10', unit: 'fund_units', scale: 6 } }
  const target = { position_id: 'cash-account', revision_id: 'cash-leaf' }
  const cash = { data_generation: 7, data: { cash_positions: [
    { ...target, cash_kind: 'INVESTMENT', storage_label: '回款账户', amount: { value: '100', unit: 'CNY', scale: 2 } },
  ] } }

  it('keeps unfinished reduction inputs for each holding when switching between drafts', async () => {
    const second = { ...holding, holding_id: 'second-position' }
    const request = vi.fn(async (path: string) => path.includes('calibration-context') ? cash :
      { data: { ...context.data, holdings: [holding, second] } })
    function open(id: string) {
      return mount(InvestmentSettlementForm, { props: { module: 'equity', reduceHolding: id,
        transport: { request } as ReadTransport } })
    }
    const first = open(holding.holding_id)
    await flushPromises()
    await first.get('[aria-label="交易份额"]').setValue('1.5')
    await first.get('[aria-label="净到账金额（元）"]').setValue('12.34')
    await first.get('[aria-label="资金去向"]').setValue(target.position_id)
    first.unmount()

    const other = open(second.holding_id)
    await flushPromises()
    expect(other.get('[aria-label="交易份额"]').element).toHaveProperty('value', '')
    await other.get('[aria-label="交易份额"]').setValue('3')
    other.unmount()

    const restored = open(holding.holding_id)
    await flushPromises()
    expect(restored.get('[aria-label="交易份额"]').element).toHaveProperty('value', '1.5')
    expect(restored.get('[aria-label="净到账金额（元）"]').element).toHaveProperty('value', '12.34')
    expect(restored.get('[aria-label="资金去向"]').element).toHaveProperty('value', target.position_id)
    expect(request.mock.calls.every(([path]) => path.includes('context/'))).toBe(true)
    restored.unmount()
  })
  const net = { value: '25.25', unit: 'CNY', scale: 2 }
  const closePreview = () => ({
    ...binding(), candidate: { ...binding().candidate,
      changes: [{ operation: 'REVISE', holding_id: holding.holding_id, units: { ...holding.units, value: '0' },
        total_cost: { ...net, value: '0' } }],
      cash_settlement: { kind: 'SELL', amount: net, close_to: target },
    },
    change_summary: { cash_settlement: {
      ...binding().change_summary.cash_settlement, kind: 'SELL', amount: '25.25', quantity_delta: '-10000000',
      cash_before: '200', cash_after: '225.25', removed_cost: '27.75', realized_pl: '-2.50',
      close_to: { ...target, name: '回款账户', cash_before: '100', cash_after: '125.25' },
    } },
  })
  const receipt = { id: 'receipt', preview_id: 'preview', content_hash: 'hash',
    full_close: { cash_position_id: 'cash-account', cash_revision_id: 'credit', archive_revision_id: 'archive',
      cash_before: '100', cash_after: '125.25' } }

  function mountClose(preview = closePreview()) {
    const request = vi.fn(async (path: string, _options?: unknown) => {
      if (path.includes('calibration-context')) return cash
      if (path.includes('/context/')) return { data: { ...context.data, holdings: [holding] } }
      if (path.endsWith('/preview/')) return { data: preview }
      return { data: receipt }
    })
    const form = mount(InvestmentSettlementForm,
      { props: { module: 'equity', closeHolding: 'position', transport: { request } as ReadTransport } })
    return { request, form }
  }
  async function fillClose(form: ReturnType<typeof mount>) {
    await flushPromises()
    await form.get('[aria-label="投资结算日期"]').setValue('2026-11-03')
    await form.get('[aria-label="净到账金额（元）"]').setValue('25.25')
    await form.get('[aria-label="资金去向"]').setValue(target.position_id)
    await form.get('form').trigger('submit')
    await flushPromises()
  }

  it('previews the full amount for the chosen destination and commits the same signed transfer', async () => {
    const { request, form } = mountClose()
    await fillClose(form)
    const options = request.mock.calls.find(([path]) => path.endsWith('/preview/'))?.[1]
    expect(options).toMatchObject({ body: { holding_id: 'position', kind: 'CLOSE', quantity: null,
      cash_position_id: target.position_id, amount: net } })
    expect(form.text()).toContain('回款账户')
    expect(form.text()).toContain('125.25')
    expect(form.get('.realized-pl.negative').text()).toBe('-2.50 元')
    await form.get('[data-investment-commit]').trigger('click')
    await flushPromises()
    expect(request.mock.calls.find(([path]) => path.endsWith('/commit/'))?.[1]).toMatchObject({
      body: { candidate: { cash_settlement: { kind: 'SELL', close_to: target } } },
    })
    expect(form.emitted('saved')).toHaveLength(1)
    form.unmount()
  })

  it('rejects a preview amount credited to a different cash holding', async () => {
    const preview = closePreview()
    preview.change_summary.cash_settlement.close_to.position_id = 'other-account'
    const { form } = mountClose(preview)
    await fillClose(form)
    expect(form.find('[data-investment-commit]').exists()).toBe(false)
    expect(form.get('[role="alert"]').text()).toContain('预览内容')
    form.unmount()
  })

  it('previews only a partial sale and requires an explicit transfer confirmation', async () => {
    const close = closePreview()
    const preview = {
      ...close,
      candidate: { ...close.candidate,
        changes: [{ ...close.candidate.changes[0]!, units: { ...holding.units, value: '7.5' }, total_cost: { ...net, value: '75' } }],
        cash_settlement: { kind: 'SELL', amount: net, reduce_to: target },
      },
      change_summary: { cash_settlement: { ...close.change_summary.cash_settlement,
        quantity_delta: '-2500000', close_to: undefined, reduce_to: close.change_summary.cash_settlement.close_to } },
    }
    const { archive_revision_id: _archive, ...credit } = receipt.full_close
    const request = vi.fn(async (path: string, _options?: unknown) => {
      if (path.includes('calibration-context')) return cash
      if (path.includes('/context/')) return { data: { ...context.data, holdings: [holding] } }
      if (path.endsWith('/preview/')) return { data: preview }
      return { data: { ...receipt, full_close: undefined, reduction: credit } }
    })
    const form = mount(InvestmentSettlementForm, {
      props: { module: 'equity', reduceHolding: holding.holding_id, transport: { request } as ReadTransport },
    })
    await flushPromises()
    await form.get('[aria-label="交易份额"]').setValue('10')
    await fillClose(form)
    expect(request.mock.calls.some(([path]) => path.endsWith('/preview/'))).toBe(false)
    expect(form.get('[role="alert"]').text()).toContain('小于当前持仓')
    await form.get('[aria-label="交易份额"]').setValue('2.5')
    await fillClose(form)
    expect(request.mock.calls.find(([path]) => path.endsWith('/preview/'))?.[1]).toMatchObject({
      body: { holding_id: holding.holding_id, kind: 'REDUCE', cash_position_id: target.position_id,
        quantity: { value: '2.5', unit: 'fund_units', scale: 6 }, amount: net },
    })
    expect(form.text()).toContain('回款账户')
    expect(form.text()).toContain('125.25')
    expect(request.mock.calls.some(([path]) => path.endsWith('/commit/'))).toBe(false)
    await form.get('[data-investment-commit]').trigger('click')
    await flushPromises()
    expect(form.emitted('saved')).toHaveLength(1)
    form.unmount()
  })
})
