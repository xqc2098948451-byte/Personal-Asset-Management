import { expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiClient } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import balanced from '../../../tests/fixtures/strategy-v4.json'
import { parseVersion, ROOT } from './model'
import StrategyView from '../../views/StrategyView.vue'
import CapitalStatus from './CapitalStatus.vue'

const version = parseVersion({ ...contract.current.data, schema_version:4, configuration:balanced })
it('shows the warning and queue, confirms once with CSRF and refreshes the assessment', async () => {
  const data = { assessment_id:'42', current:true, can_confirm:true, phase:'REARM_PENDING',
    report:{ tactical_reserved_minor:100, floor:{ state:'SHORTFALL', tier1_minor:200, tier2_minor:600,
      cash_used_minor:150, bond_used_minor:300, tier1_gap_minor:50, shortfall_minor:150 },
      plan:{ buy_minor:{ equity:1,bond:2,gold:3 }, q1_minor:{ sp500:456 }, q1_destinations:['MMF','SHORT_BOND'], unallocated_minor:0 },
      fmsa:{ signals:{ sp500:{ drawdown:'-0.125',date:'2026-10-10' } }, valuation:{ PE:23 } } } }
  const confirm = vi.spyOn(window,'confirm').mockReturnValueOnce(false).mockReturnValue(true)
  const post = vi.fn()
  const client = new ApiClient(async (path,init)=>{
    if (path==='/auth/csrf/') return Response.json({ csrfToken:'synthetic-token' })
    if (path===ROOT+'capital/command/') {
      post(init)
      Object.assign(data,{ current:false, can_confirm:false, phase:'ACTIVE' })
      return Response.json({ data:{ phase:'ACTIVE' } })
    }
    expect(path).toBe(ROOT+'capital/')
    return Response.json({ strategy_version_id:version.id,data })
  })
  const w = mount(CapitalStatus,{ props:{ client,version } })
  try {
    await flushPromises()
    expect(w.get('[role="alert"]').text()).toContain('1.50')
    expect(w.get('details').attributes('open')).toBeUndefined()
    expect(w.emitted('assessment')?.[0]?.[0]).toMatchObject({phase:'REARM_PENDING'})
    expect(w.text()).toContain('标普 500 4.56')
    expect(w.text()).toContain('货币基金 / 短债')
    expect(w.text()).not.toMatch(/FMSA|-12.50%/)
    expect(w.text()).not.toContain('PE · 23')
    const button = w.findAll('button').find(b=>b.text()==='确认恢复')!
    await button.trigger('click')
    expect(post).not.toHaveBeenCalled()
    await button.trigger('click')
    await flushPromises()
    expect(post).toHaveBeenCalledTimes(1)
    const init = post.mock.calls[0]![0]
    expect(JSON.parse(init.body)).toEqual({ action:'REARM',assessment_id:'42' })
    expect(init.method).toBe('POST')
    expect(new Headers(init.headers).get('Idempotency-Key')).toBeTruthy()
    expect(new Headers(init.headers).get('X-CSRFToken')).toBe('synthetic-token')
    expect(w.text()).toContain('目标 G · 正常')
    expect(w.findAll('button').some(b=>b.text()==='确认恢复')).toBe(false)
  } finally { confirm.mockRestore(); w.unmount() }
})

it.each(['PAUSE','RESERVE'])('posts %s only for a current, unblocked strategy', async action=>{
  const event = { event_key:'receipt', amount_minor:10000, kind:'SALARY', label:'月薪', as_of_date:'2026-10-10' }
  const data = { assessment_id:'42', current:true, can_confirm:false, phase:'ACTIVE',
    downshift_mode:'MANUAL', pending_savings:[event], report:{ tactical_reserved_minor:0, plan:null,
      floor:{ state:'COVERED', tier1_minor:200, tier2_minor:600, cash_used_minor:600,
        bond_used_minor:0, tier1_gap_minor:0, shortfall_minor:0 } } }
  const post = vi.fn()
  const client = new ApiClient(async (path,init)=>{
    if (path==='/auth/csrf/') return Response.json({ csrfToken:'synthetic-token' })
    if (path===ROOT+'capital/command/') {
      post(JSON.parse(String(init?.body)))
      data.current = false
      return Response.json({ data:action==='PAUSE' ? { phase:'DOWNSHIFT' } :
        { top_up_minor:0, strategic_minor:9500, tactical_minor:500 } })
    }
    return Response.json({ strategy_version_id:version.id,data })
  })
  const confirm = vi.spyOn(window,'confirm').mockReturnValueOnce(false).mockReturnValue(true)
  const w = mount(CapitalStatus,{ props:{ client,version,blocked:true } })
  try {
    await flushPromises()
    expect(w.text()).toContain('月薪')
    // Covered after posting, but removing this receipt leaves tier one unfunded.
    expect(w.get('.capital-pending-panel').text()).toContain('扣除本笔后按边际底线重算：先补缺口，余款')
    const label = action==='PAUSE' ? '手动降档' : '按当前规则切分'
    const button = w.findAll('button').find(b=>b.text()===label)!
    expect(button.attributes('disabled')).toBeDefined()
    expect(w.get('.capital-core-grid').element.children).toHaveLength(3)
    expect(w.get('.capital-pending-panel').text()).toContain('待切分收入 · 1 笔')
    await w.setProps({ blocked:false })
    if (action === 'PAUSE') {
      await button.trigger('click')
      expect(post).not.toHaveBeenCalled()
    }
    await button.trigger('click')
    await flushPromises()
    expect(post).toHaveBeenCalledWith({ action, assessment_id:'42',
      ...(action==='RESERVE' ? { event_id:'receipt', net_minor:10000 } : {}) })
    expect(w.findAll('button').map(b=>b.text())).toEqual(['刷新'])
    expect(w.text()).toContain(action==='PAUSE' ? '已手动降档' : '战略 95.00')
  } finally { confirm.mockRestore(); w.unmount() }
})

it.each([
  ['COVERED',false,false,'ACTIVE',''],
  ['SHORTFALL',false,false,'ACTIVE','生存底线不足'],
  ['COVERED',true,false,'ACTIVE','战术操作已冻结'],
  ['COVERED',false,true,'ACTIVE','组合回撤告警'],
  ['COVERED',false,false,'REARM_PENDING','目标 G 待确认恢复'],
] as const)('shows only relevant allocation alerts for %s / frozen=%s / drawdown=%s / %s', async (state,tactical_frozen,drawdown_alert,phase,alert) => {
  const current = { ...contract.current, data:{ ...contract.current.data, schema_version:4, configuration:balanced } }
  const floor = { state, tier1_minor:200, tier2_minor:600, cash_used_minor:600, bond_used_minor:0,
    tier1_gap_minor:0, shortfall_minor:state==='SHORTFALL'?50:0 }
  const capital = { strategy_version_id:version.id, data:{ assessment_id:'fixture', current:true, phase,
    can_confirm:phase==='REARM_PENDING', report:{ floor, tactical_frozen, drawdown_alert, tactical_reserved_minor:0, plan:null } } }
  const client = new ApiClient(async path=>Response.json(path===ROOT+'current/' ? current :
    path===ROOT+'capital/' ? capital : contract.history))
  const w = mount(StrategyView,{props:{client}})
  try {
    await flushPromises()
    expect(w.find('.preset-bar').exists()).toBe(true)
    expect(w.find('.execution').exists()).toBe(false)
    expect(w.find('.capital-alert').exists()).toBe(!!alert)
    if (alert) expect(w.get('.capital-alert').text()).toContain(alert)
  } finally { w.unmount() }
})
