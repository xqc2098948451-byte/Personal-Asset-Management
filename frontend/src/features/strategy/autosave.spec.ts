import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiClient, ApiError, draftMemory } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import StrategyView from '../../views/StrategyView.vue'
import { createStrategyModel } from './model'
import { groupSwitchFields, goalFields, conservativeDefaults } from './fields'
import { wire } from '../../../tests/fixtures/read'

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v))
function server(readOverview?: () => unknown) {
  let current: any = clone(contract.current), resolveWrite: (() => void) | undefined
  let hold = false, holdPreview = false, rejectPreview = false
  let resolvePreview: (()=>void)|undefined
  const posts: any[] = []
  const fetcher = vi.fn(async (path: any, init: RequestInit = {}) => {
    const url = String(path), body = init.body ? JSON.parse(String(init.body)) : {}
    const response = (data: any, status = 200) => new Response(JSON.stringify(data), { status })
    if (url === '/auth/csrf/') return response({ csrfToken: 'test' })
    if (url === '/api/v1/overview/' && readOverview) return response(readOverview())
    if (url.endsWith('/current/')) return response(current)
    if (url.includes('?')) return response(contract.history)
    if (url.endsWith('/preview/')) {
      if(rejectPreview){rejectPreview=false;throw new ApiError(409,'STALE_GENERATION')}
      if(holdPreview)await new Promise<void>(resolve=>{resolvePreview=resolve})
      const changes: any[] = []
      for (const [name, next] of Object.entries(body.candidate.parameters) as any) {
        const old = current.data.configuration.parameters[name]?.value ?? (groupSwitchFields[name] ? true : null)
        if (JSON.stringify(old) !== JSON.stringify(next.value)) changes.push({ path: name, old, new: next.value, type: next.type, unit: next.unit })
      }
      for (const [name, spec] of Object.entries(goalFields)) if (JSON.stringify(current.data.configuration.goal[name]) !== JSON.stringify(body.candidate.goal[name])) changes.push({ path: 'goal.'+name, old: current.data.configuration.goal[name], new: body.candidate.goal[name], type:spec.type, unit: spec.unit === 'currency' ? 'CNY' : spec.unit })
      return response({data:{ ...body, preview_id:'911cd1ce-d90f-4505-9c38-a25911194664', content_hash:'a'.repeat(64), expires_at:2000000000, challenge:'test', change_summary:{kind:'USER_CHANGE',changes}}})
    }
    if (init.method === 'POST') {
      posts.push(body)
      if (hold) await new Promise<void>(resolve => { resolveWrite=resolve })
      current = {...current, data_generation:current.data_generation+1, strategy_version_id:'69461e15-41d8-4168-8d9c-184287920631', activation:{...current.activation,strategy_version_id:'69461e15-41d8-4168-8d9c-184287920631'},data:{...current.data,id:'69461e15-41d8-4168-8d9c-184287920631',parent_version:current.data.id,schema_version:body.candidate.schema_version,content_hash:body.content_hash,configuration:body.candidate}}
      return response(current,201)
    }
    return response({code:'NOT_FOUND'},404)
  })
  return { client:new ApiClient(fetcher as typeof fetch), posts, conflict:()=>{rejectPreview=true},
    remote:(name:string,value:any)=>{current.data.configuration.parameters[name].value=value;current.data.id='69461e15-41d8-4168-8d9c-184287920631';current.strategy_version_id=current.data.id;current.activation.strategy_version_id=current.data.id;current.data_generation++},
    pausePreview:()=>{holdPreview=true}, resumePreview:()=>{holdPreview=false;resolvePreview?.()}, hold:()=>{hold=true}, release:()=>{hold=false;resolveWrite?.()} }
}
beforeEach(()=>{draftMemory.clear();vi.useFakeTimers()})
afterEach(()=>vi.useRealTimers())
describe('strategy debounce and continuous drafts',()=>{
  it('polls the published goal snapshot until the newly saved strategy is reflected', async () => {
    const overview = clone(wire.assets.overview)
    overview.strategy_version_id = contract.current.data.id
    overview.data_generation = contract.current.data_generation
    const net = { ...overview.data.personal_total, metric_key: 'finance.net_assets',
      value: '10000.00', state: 'EVALUATED', not_evaluated_reason: null }
    Object.assign(overview.data, { net_assets: net })
    const readOverview = vi.fn(() => overview)
    const serverState = server(readOverview)
    const w = mount(StrategyView, { props: { client: serverState.client } })
    await flushPromises()
    expect(readOverview).not.toHaveBeenCalled()
    await w.get('[data-strategy-tab="bond"]').trigger('click')
    expect(w.get('.duration-hint').text()).toContain('容忍度为超出区间后的警告缓冲')
    await w.get('[data-strategy-field="bond.duration.target"] input').setValue('2')
    await vi.advanceTimersByTimeAsync(900)
    expect(serverState.posts).toHaveLength(1)
    expect(readOverview).toHaveBeenCalledTimes(1)
    await w.get('[data-strategy-tab="goals"]').trigger('click')
    await flushPromises()
    expect(w.get('.goal-summary').text()).not.toContain('10000.00 元')
    await vi.advanceTimersByTimeAsync(1500)
    overview.strategy_version_id = w.get('[data-current-version]').attributes('title')!
    overview.data_generation++
    net.value = '12000.00'
    await vi.advanceTimersByTimeAsync(1800)
    expect(w.get('.goal-summary').text()).toContain('12000.00 元')
    expect(readOverview).toHaveBeenCalledTimes(4)
    await vi.advanceTimersByTimeAsync(10_000)
    expect(readOverview).toHaveBeenCalledTimes(4)
    w.unmount()
  })
  it('adopts a remote version when clean and never submits stale untouched fields on the next edit',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();s.remote('bond.duration.target','2');await m.load(true)
    expect(m.dirtyCount.value).toBe(0);expect(m.state.draft!.parameters['bond.duration.target']!.value).toBe('2')
    m.setParameter('bond.duration.lower_tolerance','0.1');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts[0].candidate.parameters['bond.duration.target'].value).toBe('2');m.dispose()
  })
  it('resumes valid drafts after explicitly querying a generation conflict',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();s.conflict();m.setParameter('bond.duration.target','2')
    await vi.advanceTimersByTimeAsync(900);await flushPromises();expect(s.posts).toHaveLength(0);expect(m.state.error).toBeTruthy()
    await m.load(true);await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1);expect(m.state.draft!.parameters['bond.duration.target']!.value).toBe('2');m.dispose()
  })
  it('merges unrelated remote edits but requires re-entering a concurrently changed field',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();m.setParameter('bond.duration.target','2.1')
    s.remote('bond.duration.target','2.2');s.remote('bond.duration.lower_tolerance','0.1');await m.load(true)
    expect(m.state.draft!.parameters['bond.duration.target']!.value).toBe('2.1')
    expect(m.state.draft!.parameters['bond.duration.lower_tolerance']!.value).toBe('0.1')
    await vi.advanceTimersByTimeAsync(900);await flushPromises();expect(s.posts).toHaveLength(0)
    m.setParameter('bond.duration.target','2.1');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1);expect(s.posts[0].candidate.parameters['bond.duration.lower_tolerance'].value).toBe('0.1');m.dispose()
  })
  it('retains a concurrent-field conflict across page recreation instead of silently applying it',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();m.setParameter('bond.duration.target','2.1')
    s.remote('bond.duration.target','2.2');await m.load(true);m.dispose()
    const restored=createStrategyModel(s.client);await restored.load();await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(0);expect(restored.state.validationErrors['bond.duration.target']).toContain('其他窗口')
    restored.setParameter('bond.duration.target','2.2');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(restored.dirtyCount.value).toBe(0);expect(restored.state.validationErrors['bond.duration.target']).toBeUndefined();restored.dispose()
  })
  it('never submits a valid numeric prefix after recreating an incomplete invalid draft',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();m.setParameter('bond.duration.target','2.1')
    m.fieldError('bond.duration.target','请输入完整数字。');m.dispose()
    const restored=createStrategyModel(s.client);await restored.load();await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(0);expect(restored.state.fieldErrors['bond.duration.target']).toBeTruthy()
    restored.fieldError('bond.duration.target','');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1);restored.dispose()
  })
  it('saves after 900ms, ignores unchanged values and preserves a newer draft during an in-flight save',async()=>{
    const s=server(), m=createStrategyModel(s.client)
    await m.load();m.setParameter('bond.duration.target','2')
    await vi.advanceTimersByTimeAsync(899);expect(s.posts).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1);await flushPromises();expect(s.posts).toHaveLength(1)
    m.setParameter('bond.duration.target','2');await vi.advanceTimersByTimeAsync(900);expect(s.posts).toHaveLength(1)
    s.hold();m.setParameter('bond.duration.target','2.1');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    m.setParameter('bond.duration.target','2.2');s.release();await flushPromises()
    expect(m.state.draft!.parameters['bond.duration.target']!.value).toBe('2.2')
    await vi.advanceTimersByTimeAsync(900);await flushPromises();expect(s.posts).toHaveLength(3)
    m.dispose()
  })
  it('keeps invalid target/range drafts until all fields form a coherent strategy',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load()
    m.setParameter('bond.duration.target','4');m.setParameter('bond.duration.lower','1');m.setParameter('bond.duration.upper','3')
    await vi.advanceTimersByTimeAsync(900);expect(s.posts).toHaveLength(0)
    expect(m.state.validationErrors['bond.duration.target']).toBeTruthy()
    m.setParameter('bond.duration.upper','5');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1);expect(m.state.draft!.parameters['bond.duration.target']!.value).toBe('4');m.dispose()
  })
  it('rejects a delayed valid preview when the still-focused input now contains 25x',async()=>{
    const s=server(),w=mount(StrategyView,{props:{client:s.client},attachTo:document.body})
    await flushPromises();await w.get('[data-strategy-tab="bond"]').trigger('click')
    const input=w.get<HTMLInputElement>('[data-strategy-field="bond.duration.target"] input')
    input.element.focus();s.pausePreview();await input.setValue('25');await vi.advanceTimersByTimeAsync(900)
    await input.setValue('25x');s.resumePreview();await flushPromises()
    expect(s.posts).toHaveLength(0)
    expect(input.element.value).toBe('25x')
    expect(input.attributes('aria-invalid')).toBe('true')
    await vi.advanceTimersByTimeAsync(900);expect(s.posts).toHaveLength(0)
    await input.setValue('25');await vi.advanceTimersByTimeAsync(899);expect(s.posts).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1);await flushPromises()
    expect(s.posts).toHaveLength(1);expect(s.posts[0].candidate.parameters['bond.duration.target'].value).toBe('25')
    w.unmount()
  })
  it('requires a fresh preview even when an intervening invalid edit is repaired to the same numeric value',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();s.pausePreview()
    m.setParameter('bond.duration.target','25');await vi.advanceTimersByTimeAsync(900)
    m.fieldError('bond.duration.target','输入未完成');m.fieldError('bond.duration.target','')
    s.resumePreview();await flushPromises()
    expect(s.posts).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(899);expect(s.posts).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(1);await flushPromises();expect(s.posts).toHaveLength(1);m.dispose()
  })
  it('keeps an invalid newer edit when the previously submitted valid write returns',async()=>{
    const s=server(),w=mount(StrategyView,{props:{client:s.client},attachTo:document.body})
    await flushPromises();await w.get('[data-strategy-tab="bond"]').trigger('click')
    const input=w.get<HTMLInputElement>('[data-strategy-field="bond.duration.target"] input')
    input.element.focus();s.hold();await input.setValue('25');await vi.advanceTimersByTimeAsync(900)
    expect(s.posts).toHaveLength(1)
    await input.setValue('25x');s.release();await flushPromises();await vi.advanceTimersByTimeAsync(900)
    expect(input.element.value).toBe('25x');expect(input.attributes('aria-invalid')).toBe('true')
    expect(w.get('.strategy-status').text()).toContain('需检查输入')
    expect(s.posts).toHaveLength(1);expect(s.posts[0].candidate.parameters['bond.duration.target'].value).toBe('25')
    w.unmount()
  })
  it('reschedules the latest draft when editing continues during preview',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load();s.pausePreview()
    m.setParameter('bond.duration.target','2');await vi.advanceTimersByTimeAsync(900)
    m.setParameter('bond.duration.target','2.3');s.resumePreview();await flushPromises()
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1)
    expect(s.posts[0].candidate.parameters['bond.duration.target'].value).toBe('2.3');m.dispose()
  })
  it('keeps unbalanced weights in the draft and applies exact weights only after balancing',async()=>{
    const s=server(),m=createStrategyModel(s.client);await m.load()
    m.setParameter('bond.benchmark.curve.CYCC000','0.5');await vi.advanceTimersByTimeAsync(900)
    expect(s.posts).toHaveLength(0);expect(m.state.validationErrors['bond.benchmark.curve.CYCC000']).toBeTruthy()
    m.setParameter('bond.benchmark.curve.CYCC021','0.15');await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1)
    expect(s.posts[0].candidate.parameters['bond.benchmark.curve.CYCC000'].value).toBe('0.5');m.dispose()
  })
  it('preserves saved settings until an explicit group reset applies conservative defaults',async()=>{
    const s=server(),w=mount(StrategyView,{props:{client:s.client}});await flushPromises()
    expect(w.get('.allocation-options').findAll('.common-card')).toHaveLength(2)
    await w.get('[data-strategy-tab="goals"]').trigger('click')
    expect(w.get('[aria-label="目标计划摘要"]').text()).toContain('月均计划投入')
    await w.get('[data-strategy-tab="allocation"]').trigger('click')
    expect(w.get<HTMLInputElement>('[data-strategy-field="allocation.equity.lower"] input').element.value).toBe('55')
    expect(s.posts).toHaveLength(0)
    await w.get('[data-reset-group="allocation"]').trigger('click')
    await w.get('[data-reset-group="bond"]').trigger('click')
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(s.posts).toHaveLength(1)
    for(const [key,value] of Object.entries(conservativeDefaults))expect(s.posts[0].candidate.parameters[key].value).toEqual(value)
    w.unmount()
  })
  it('keeps the focused input through autosave with four permanent bond sections',async()=>{
    const s=server(),w=mount(StrategyView,{props:{client:s.client},attachTo:document.body});await flushPromises()
    await w.get('[data-strategy-tab="bond"]').trigger('click')
    const groups=w.findAll('[data-bond-group]');expect(groups).toHaveLength(4)
    expect(groups.every(g=>g.element.tagName==='SECTION')).toBe(true)
    const duration=w.get('[data-bond-group="duration"]')
    const field=w.get('[data-strategy-field="bond.duration.target"]')
    const input=field.get('input');input.element.focus();await input.setValue('2.4')
    await vi.advanceTimersByTimeAsync(900);await flushPromises()
    expect(field.get('input').element).toBe(input.element);expect(document.activeElement).toBe(input.element)
    expect(duration.isVisible()).toBe(true)
    expect(w.find('a').exists()).toBe(false);expect(w.text()).not.toContain('策略版本历史');expect(w.find('[data-apply-strategy]').exists()).toBe(false)
    w.unmount()
  })
})

it('mounts execution on demand and keeps the same trial draft across tabs', async () => {
  const overview = { ...wire.assets.overview, strategy_version_id:contract.current.data.id }
  const read = vi.fn(() => overview)
  const w = mount(StrategyView, { props:{ client:server(read).client } })
  await flushPromises()
  const select = (id:string) => w.get(`[data-strategy-tab="${id}"]`).trigger('click')
  expect(w.find('.trial').exists()).toBe(false)
  await select('execution')
  await flushPromises()
  expect(w.find('.preset-bar').exists()).toBe(false)
  await w.get('.trial header button').trigger('click')
  await w.get('.trial input').setValue('12.34')
  await select('bond')
  expect(w.get('.trial').isVisible()).toBe(false)
  expect(w.get('.preset-bar').isVisible()).toBe(true)
  await select('execution')
  expect(w.get<HTMLInputElement>('.trial input').element.value).toBe('12.34')
  expect(read).toHaveBeenCalledTimes(1)
  w.unmount()
})
