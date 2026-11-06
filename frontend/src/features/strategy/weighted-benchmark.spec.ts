import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiClient, draftMemory } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import StrategyView from '../../views/StrategyView.vue'
import { createStrategyModel } from './model'
import type { Value } from './fields'

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value))
function setup(mode: Value = 'WEIGHTED_BENCHMARK', fields: Record<string, Value> = {}) {
  const current = clone(contract.current), posts: string[] = []
  const parameters = current.data.configuration.parameters as Record<string, { value: Value }>
  parameters['bond.ytm.mode']!.value = mode
  for (const [key, value] of Object.entries(fields))
    parameters[key]!.value = value
  const client = new ApiClient((async (path: string | URL | Request, init: RequestInit = {}) => {
    const url = String(path)
    if (init.method === 'POST') posts.push(url)
    const value = url === '/auth/csrf/' ? { csrfToken: 'synthetic-weighted-only' }
      : url.endsWith('/current/') ? clone(current) : url.includes('?') ? clone(contract.history)
        : { code: 'INVALID_STRATEGY_SCHEMA', request_id: 'weighted-fixture-validation' }
    return new Response(JSON.stringify(value), { status: url.endsWith('/preview/') ? 400 : 200 })
  }) as typeof fetch)
  return { client, posts }
}

beforeEach(() => draftMemory.clear())

describe('UDR015 weighted benchmark strategy mode', () => {
  it('renders fixed public weights without requiring legacy median samples or inventing tolerances', async () => {
    const h = setup(), view = mount(StrategyView, { props: { client: h.client } })
    await flushPromises()
    expect(view.text()).toContain('加权基准')
    expect(view.text()).toContain('国债40%')
    expect(view.text()).toContain('国开债25%')
    expect(view.text()).toContain('农发行债10%')
    expect(view.text()).toContain('进出口行债10%')
    expect(view.text()).toContain('地方政府债AAA15%')
    expect(view.text()).toContain('10年及以内')
    expect(view.text()).not.toContain('市场中位数参考条件')
    expect(view.find('[data-strategy-field="bond.ytm.reference.currency"]').exists()).toBe(false)
    expect(view.find('[data-strategy-field="bond.ytm.lower"]').exists()).toBe(false)
    expect(view.get('[data-strategy-field="bond.ytm.lower_tolerance"] button').text()).toBe('未设置')
    expect(view.get('[data-strategy-field="bond.ytm.upper_tolerance"] button').text()).toBe('未设置')
    expect(h.posts).toEqual([])
    view.unmount()
  })

  it('offers a separate weighted option and keeps selection in an unsaved draft', async () => {
    const h = setup(null), view = mount(StrategyView, { props: { client: h.client } })
    await flushPromises()
    await view.get('[data-strategy-field="bond.ytm.mode"] button').trigger('click')
    const select = view.get('[data-strategy-field="bond.ytm.mode"] select')
    expect(select.find('option[value="WEIGHTED_BENCHMARK"]').text()).toBe('加权基准')
    expect(select.find('option[value="MARKET_MEDIAN"]').exists()).toBe(false)
    await select.setValue('WEIGHTED_BENCHMARK'); await flushPromises()
    expect(view.text()).toContain('1 项未保存')
    expect(view.text()).not.toContain('市场中位数参考条件')
    expect(h.posts).toEqual([])
    view.unmount()
  })

  it('reads the retired mode without offering it or its sample controls', async () => {
    const h = setup('MARKET_MEDIAN'), view = mount(StrategyView, { props: { client: h.client } })
    await flushPromises()
    expect(view.text()).not.toContain('市场中位数')
    expect(view.text()).toContain('已停用的旧模式')
    expect(view.find('[data-strategy-field="bond.ytm.reference.minimum_sample_size"]').exists()).toBe(false)
    expect(view.text()).not.toContain('国债40%')
    view.unmount()
  })

  it('keeps incompatible old draft controls reachable for clearing when switching modes', async () => {
    const h = setup('MARKET_MEDIAN', { 'bond.ytm.reference.currency': 'CNY' })
    const view = mount(StrategyView, { props: { client: h.client } })
    await flushPromises()
    await view.get('[data-strategy-field="bond.ytm.mode"] button').trigger('click')
    await view.get('[data-strategy-field="bond.ytm.mode"] select').setValue('WEIGHTED_BENCHMARK')
    await flushPromises()
    expect(view.text()).toContain('清除旧参考参数')
    expect(view.text()).not.toContain('市场中位数参考条件')
    expect(view.find('[data-strategy-field="bond.ytm.reference.currency"]').exists()).toBe(false)
    expect(view.text()).toContain('旧控制参数仍保留在草稿中')
    expect(h.posts).toEqual([])
    view.unmount()
  })

  it('allows a weighted preview with unset tolerances and no legacy control fields', async () => {
    const h = setup(null), model = createStrategyModel(h.client)
    await model.load()
    model.setParameter('bond.ytm.mode', 'WEIGHTED_BENCHMARK')
    await model.previewChanges()
    expect(model.state.validationErrors).toEqual({})
    expect(h.posts).toEqual(['/api/v1/strategies/preview/'])
    expect(model.state.draft?.parameters['bond.ytm.lower_tolerance']?.value).toBeNull()
    expect(model.state.draft?.parameters['bond.ytm.upper_tolerance']?.value).toBeNull()
  })

  it.each([
    { 'bond.ytm.lower': '0.01', 'bond.ytm.upper': '0.02' },
    { 'bond.ytm.reference.currency': 'CNY' },
  ])('explains conflicting legacy fields instead of treating them as weighted requirements', async fields => {
    const h = setup(null), model = createStrategyModel(h.client)
    await model.load()
    model.setParameter('bond.ytm.mode', 'WEIGHTED_BENCHMARK')
    for (const [key, value] of Object.entries(fields)) model.setParameter(key, value!)
    await model.previewChanges()
    expect(model.state.validationErrors['bond.ytm.mode']).toContain('加权基准')
    expect(h.posts).toEqual([])
  })
})
