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
    await w.get('form').trigger('submit'); await flushPromises()
    expect(request.mock.calls.filter(([p]) => p.includes('/commit/'))).toHaveLength(0)
    expect(w.text()).toContain('9000.00')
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
