import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiClient, draftMemory } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import StrategyView from '../../views/StrategyView.vue'
import { createStrategyModel } from './model'
import type { Value } from './fields'

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value))
function setup() {
  const posts: string[] = []
  const client = new ApiClient((async (path: string | URL | Request, init: RequestInit = {}) => {
    const url = String(path)
    if (init.method === 'POST') posts.push(url)
    const value = url === '/auth/csrf/' ? { csrfToken: 'synthetic-only' }
      : url.endsWith('/current/') ? clone(contract.current)
        : url.includes('?') ? clone(contract.history)
          : { code: 'INVALID_STRATEGY_SCHEMA', request_id: 'synthetic-validation-id' }
    return new Response(JSON.stringify(value), { status: url.endsWith('/preview/') ? 400 : 200 })
  }) as typeof fetch)
  return { client, posts, model: createStrategyModel(client) }
}
const issues = (model: ReturnType<typeof createStrategyModel>) =>
  (model.state as typeof model.state & { validationErrors?: Record<string, string> }).validationErrors ?? {}

beforeEach(() => draftMemory.clear())

describe('strategy validation explains the rejected fields without changing the draft', () => {
  it('identifies an explicit duration target outside the configured range before any preview request', async () => {
    const h = setup(); await h.model.load()
    h.model.setParameter('bond.duration.target', '5')
    h.model.setParameter('bond.duration.lower', '1')
    h.model.setParameter('bond.duration.upper', '4')
    const before = clone(h.model.state.draft)
    await h.model.previewChanges()
    expect(issues(h.model)['bond.duration.target']).toContain('范围内')
    expect(issues(h.model)['bond.duration.lower']).toBeTruthy()
    expect(issues(h.model)['bond.duration.upper']).toBeTruthy()
    expect(h.posts).not.toContain('/api/v1/strategies/')
    expect(h.model.state.preview).toBeNull()
    expect(h.model.state.draft).toEqual(before)
    h.model.setParameter('bond.duration.target', null)
    expect(issues(h.model)['bond.duration.lower']).toBeUndefined()
    await h.model.previewChanges()
    expect(h.posts).toEqual(['/api/v1/strategies/preview/'])
  })

  it.each([
    ['reversed allocation', { 'allocation.equity.lower': '0.7' }, 'allocation.equity.lower'],
    ['missing duration bound', { 'bond.duration.lower': '1' }, 'bond.duration.upper'],
    ['missing fixed YTM bounds', { 'bond.ytm.mode': 'FIXED_RANGE' }, 'bond.ytm.lower'],
    ['reversed maturity interval', { 'bond.ytm.mode': 'MARKET_MEDIAN', 'bond.ytm.reference.maturity_lower': '4', 'bond.ytm.reference.maturity_upper': '1' }, 'bond.ytm.reference.maturity_lower'],
    ['disabled YTM tolerance', { 'bond.ytm.mode': 'DISABLED', 'bond.ytm.lower_tolerance': '0' }, 'bond.ytm.lower_tolerance'],
    ['retired mode with fixed limits', { 'bond.ytm.mode': 'MARKET_MEDIAN', 'bond.ytm.lower': '0.01', 'bond.ytm.upper': '0.02' }, 'bond.ytm.mode'],
    ['fixed with reference', { 'bond.ytm.mode': 'FIXED_RANGE', 'bond.ytm.lower': '-0.01', 'bond.ytm.upper': '0.02', 'bond.ytm.reference.currency': 'CNY' }, 'bond.ytm.reference.currency'],
    ['missing day count', { 'freshness.gold_market.max_age': null }, 'freshness.gold_market.max_age'],
    ['calendar day with trading calendar', { 'freshness.gold_market.basis': 'CALENDAR_DAYS', 'freshness.gold_market.calendar': 'synthetic_v1' }, 'freshness.gold_market.calendar'],
    ['disclosure with fixed days', { 'freshness.qdii_nav.max_age': 3 }, 'freshness.qdii_nav.max_age'],
    ['non-divisor interval', { 'rebalance.interval_months': 5 }, 'rebalance.interval_months'],
    ['uneven rebalance cycle', { 'rebalance.months': [4, 9] }, 'rebalance.months'],
    ['duplicate rebalance month', { 'rebalance.months': [4, 4] }, 'rebalance.months'],
    ['fraction out of range', { 'allocation.equity.lower': '1.01' }, 'allocation.equity.lower'],
    ['minimum sample count', { 'bond.ytm.mode': 'MARKET_MEDIAN', 'bond.ytm.reference.minimum_sample_size': 0 }, 'bond.ytm.reference.minimum_sample_size'],
  ] as [string, Record<string, Value>, string][])('locates %s', async (_name, fields, field) => {
    const h = setup(); await h.model.load()
    for (const [key, value] of Object.entries(fields)) h.model.setParameter(key, value)
    await h.model.previewChanges()
    expect(issues(h.model)[field]).toBeTruthy()
    expect(h.posts).toHaveLength(0)
  })

  it('explains group feasibility and preserves exact decimal boundaries', async () => {
    const h = setup(); await h.model.load()
    for (const bucket of ['equity', 'bond', 'gold', 'investment_cash']) {
      h.model.setParameter(`allocation.${bucket}.lower`, '0')
      h.model.setParameter(`allocation.${bucket}.upper`, '0.1')
    }
    await h.model.previewChanges()
    expect(issues(h.model)['allocation.equity.upper']).toContain('合计')
    expect(issues(h.model)['allocation.equity.upper']).toContain('100%')
    expect(h.posts).toHaveLength(0)
    for (const [bucket, value] of Object.entries({ equity: '0.333333', bond: '0.333333', gold: '0.333333', investment_cash: '0.000001' })) {
      h.model.setParameter(`allocation.${bucket}.lower`, value)
      h.model.setParameter(`allocation.${bucket}.upper`, value)
    }
    await h.model.previewChanges()
    expect(issues(h.model)).toEqual({})
    expect(h.posts).toHaveLength(1)
  })

  it('locates invalid calendar dates and paired goal references', async () => {
    const h = setup(); await h.model.load()
    h.model.setGoal('age_reference_age', 30)
    await h.model.previewChanges()
    expect(issues(h.model)['goal.age_reference_date']).toContain('成对')
    h.model.setGoal('age_reference_date', '2026-02-30')
    await h.model.previewChanges()
    expect(issues(h.model)['goal.age_reference_date']).toContain('日期')
    expect(h.posts).toHaveLength(0)
  })

  it('explains a negative permitted minimum without throwing or replacing the entered value', async () => {
    const h = setup(); await h.model.load()
    h.model.setGoal('planning_return', '-1')
    await h.model.previewChanges()
    expect(issues(h.model)['goal.planning_return']).toContain('-99.9999')
    expect(h.model.state.draft?.goal.planning_return).toBe('-1')
    expect(h.posts).toHaveLength(0)
  })

  it('allows weighted mode without old references and explains unknown server rejection honestly', async () => {
    const h = setup(); await h.model.load()
    h.model.setParameter('bond.ytm.mode', 'WEIGHTED_BENCHMARK')
    h.model.setParameter('freshness.equity_market.calendar', null)
    h.model.setParameter('rebalance.months', [10, 4])
    await h.model.previewChanges()
    expect(issues(h.model)).toEqual({})
    expect(h.posts).toHaveLength(1)
    expect(h.model.state.error).toContain('未返回具体字段')
    expect(h.model.state.error).toContain('synthetic-validation-id')
  })

  it('shows field links, opens the offending group, focuses its control and clears repaired errors', async () => {
    vi.useFakeTimers()
    const h = setup(), view = mount(StrategyView, { props: { client: h.client }, attachTo: document.body })
    await flushPromises()
    const open = async (name: string) => {
      const button = view.find(`[data-strategy-field="${name}"] button.strategy-value`)
      if (button.exists()) await button.trigger('click')
      await flushPromises()
    }
    const field = (name: string) => view.get(`[data-strategy-field="${name}"] input`)
    await open('bond.duration.target')
    const group = field('bond.duration.target').element.closest('details')!
    group.open = true
    await field('bond.duration.target').setValue('5')
    await open('bond.duration.lower')
    await field('bond.duration.lower').setValue('1')
    await open('bond.duration.upper')
    await field('bond.duration.upper').setValue('4')
    group.open = false
    await field('bond.duration.upper').trigger('blur'); await flushPromises()
    await vi.advanceTimersByTimeAsync(900); await flushPromises()
    expect(view.get('[data-validation-summary]').text()).toContain('修正久期')
    expect(view.get('[data-validation-summary]').text()).toContain('范围内')
    expect((field('bond.duration.target').element as HTMLInputElement).value).toBe('5')
    expect(h.posts).not.toContain('/api/v1/strategies/')
    group.open = false
    const target = view.findAll('[data-validation-summary] button').find(button => button.text().includes('修正久期 下限'))!
    await target.trigger('click'); await flushPromises()
    expect(group.open).toBe(true)
    expect(document.activeElement).toBe(view.get('[data-strategy-field="bond.duration.lower"] input').element)
    await field('bond.duration.lower').setValue('1.5')
    await flushPromises()
    expect(document.activeElement).toBe(field('bond.duration.lower').element)
    await open('bond.duration.target')
    await field('bond.duration.target').setValue('')
    expect(view.find('[data-validation-summary]').exists()).toBe(false)
    expect(field('bond.duration.lower').attributes('aria-invalid')).toBe('false')
    view.unmount(); vi.useRealTimers()
  })
})
