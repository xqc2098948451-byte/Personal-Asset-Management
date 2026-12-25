import { readFileSync } from 'node:fs'
import { h, KeepAlive, nextTick, ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiClient, ApiError, draftMemory } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import template from '../../../tests/fixtures/strategy-v4.json'
import { crossFieldErrors } from './validation'
import { parseCandidate } from './model'
import GoalSummary from './GoalSummary.vue'
import StrategyView from '../../views/StrategyView.vue'
import { allFields, benchmarkFields, parameterFields, goalFields, groupSwitchFields, displayValue, inputValue, parseInput } from './fields'
import { parseVersion, createStrategyModel } from './model'
import type { Version } from './model'

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value))
const bands = ['allocation.equity', 'allocation.bond', 'allocation.gold',
  'equity.sp500', 'equity.nasdaq100', 'equity.china_low_vol_dividend'] as const
const terms = ['short', 'med', 'long'] as const
function preset(months: number, targets: number[], barbell: number[]) {
  const candidate = clone(template)
  const params = candidate.parameters
  params['survival.tier2_total_months'].value = months
  bands.forEach((key, i) => {
    params[`${key}.lower`].value = String((targets[i]! - 5) / 100)
    params[`${key}.upper`].value = String((targets[i]! + 5) / 100)
  })
  terms.forEach((term, i) => { params[`bond.barbell.${term}_share`].value = String(barbell[i]! / 100) })
  return candidate
}
const balanced = preset(9, [55, 35, 10, 25, 40, 35], [65, 25, 10])
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status })
function setup() {
  let current = { ...clone(contract.current), data: clone(contract.current.data) as Version }
  let commitStatus = 201, previewStatus = 200
  const requests: { path: string; init: RequestInit; body: Record<string, unknown> }[] = []
  const fetcher = vi.fn(async (path: string | URL | Request, init: RequestInit = {}) => {
    const body = init.body ? JSON.parse(String(init.body)) : {}
    requests.push({ path: String(path), init, body })
    if (String(path) === '/auth/csrf/') return response({ csrfToken: 'synthetic-only' })
    if (String(path).endsWith('/presets/')) {
      const conservative = preset(9, [30, 60, 10, 30, 40, 30], [65, 25, 10])
      const aggressive = preset(8, [80, 10, 10, 25, 40, 35], [35, 35, 30])
      return response({ data:{ default:'BALANCED', presets:{ CONSERVATIVE:conservative, BALANCED:balanced, AGGRESSIVE:aggressive } } })
    }
    if (String(path).endsWith('/current/')) return response(current)
    if (String(path).includes('?')) return response(contract.history)
    if (String(path).endsWith('/preview/')) {
      const candidate = body.candidate as Version['configuration']
      const before = current.data.configuration
      const changes = Object.entries(allFields).flatMap(([name, spec]) => {
        const old = before.parameters[name]?.value ?? (groupSwitchFields[name] ? true : null)
        const next = candidate.parameters[name]?.value ?? (groupSwitchFields[name] ? true : null)
        return JSON.stringify(old) === JSON.stringify(next) ? [] : [{ path: name, old, new: next, type: spec.type,
          unit: spec.unit === 'currency' ? 'CNY' : spec.unit }]
      })
      for (const [name, spec] of Object.entries(goalFields)) {
        const old = before.goal[name]!, next = candidate.goal[name]!
        if (JSON.stringify(old) !== JSON.stringify(next)) changes.push({ path: 'goal.' + name, old, new: next,
          type: spec.type, unit: spec.unit === 'currency' ? 'CNY' : spec.unit })
      }
      return response(previewStatus === 200 ? { data: {
      preview_id: '911cd1ce-d90f-4505-9c38-a25911194664', content_hash: 'a'.repeat(64),
      candidate: body.candidate, base_version: body.base_version, base_generation: body.base_generation,
      expires_at: 2000000000, challenge: 'synthetic-test-challenge',
      change_summary: { kind: 'USER_CHANGE', changes },
    }, data_generation: current.data_generation, strategy_version_id: current.data.id, request_id: 'test' }
      : { code: 'INVALID_STRATEGY_SCHEMA' }, previewStatus)
    }
    if (init.method === 'POST') {
      if (commitStatus !== 201) return response({ code: commitStatus === 409 ? 'PREVIEW_EXPIRED' : 'STRATEGY_UNAVAILABLE' }, commitStatus)
      current = { ...current, strategy_version_id: '69461e15-41d8-4168-8d9c-184287920631',
        activation: { ...current.activation, strategy_version_id: '69461e15-41d8-4168-8d9c-184287920631' },
        data_generation: current.data_generation + 1, data: { ...current.data,
        id: '69461e15-41d8-4168-8d9c-184287920631', parent_version: current.data.id,
        schema_version: body.candidate.schema_version,
        content_hash: String(body.content_hash), configuration: body.candidate as typeof current.data.configuration } }
      return response({ ...current, replayed: false }, 201)
    }
    return response({ data: contract.current.data, data_generation: 0, strategy_version_id: contract.current.data.id })
  })
  return { client: new ApiClient(fetcher as typeof fetch), fetcher, requests,
    rejectCommit: (status: number) => { commitStatus = status }, rejectPreview: () => { previewStatus = 400 } }
}

beforeEach(() => { draftMemory.clear() })

describe('strategy workspace feedback', () => {
  it('keeps the draft and suspends automatic saves while cached', async () => {
    const app = setup(), visible = ref(true)
    const w = mount({ render: () => h(KeepAlive, { include: ['StrategyView'] },
      () => visible.value ? h(StrategyView, { client: app.client }) : null) })
    await flushPromises()
    vi.useFakeTimers()
    try {
      await w.get('[data-strategy-tab="bond"]').trigger('click')
      const curve = w.get('[data-bond-group="curve"]')
      await curve.get('button').trigger('click')
      await curve.get('input').setValue('0.01')
      visible.value = false
      await nextTick()
      await vi.advanceTimersByTimeAsync(1200)
      expect(app.requests.filter(r => r.init.method === 'POST')).toHaveLength(0)
      visible.value = true
      await nextTick()
      expect(w.get<HTMLInputElement>('[data-bond-group="curve"] input').element.value).toBe('0.01')
      expect(app.requests.filter(r => r.path.endsWith('/current/'))).toHaveLength(1)
    } finally {
      w.unmount()
      vi.useRealTimers()
    }
  })

  it('never reports a read as a write or a failed load as applied', async () => {
    const app = setup()
    app.fetcher.mockRejectedValueOnce(new TypeError('offline'))
    const w = mount(StrategyView, { props: { client:app.client } })
    await nextTick()
    expect(w.get('.strategy-status').text()).toContain('正在读取')
    expect(w.text()).not.toContain('保存中')
    await flushPromises()
    expect(w.get('.strategy-status').text()).toContain('读取失败')
    expect(w.text()).not.toMatch(/保存中|参数已应用|保存结果未知/)
    await w.get('.error-message button').trigger('click')
    await flushPromises()
    expect(w.get('.strategy-status').text()).toContain('参数已应用')
    w.unmount()
  })

  it('keeps the preset visible across tabs and opens invalid weights for navigation', async () => {
    const app = setup(), w = mount(StrategyView, { props:{client:app.client} })
    await flushPromises()
    const apply = w.findAll('button').find(b => b.text() === '应用预设')!
    await apply.trigger('click')
    await flushPromises()
    await w.get('[data-preset-preview] button:last-child').trigger('click')
    expect(w.find('[data-preset-preview]').exists()).toBe(false)
    await apply.trigger('click')
    await flushPromises()
    await w.get('[data-preset-preview] button').trigger('click')
    await w.get('[data-strategy-tab="bond"]').trigger('click')
    expect(w.get('[aria-label="策略预设"]').isVisible()).toBe(true)
    expect(w.get('[data-reset-group="bond"]').text()).toBe('按均衡预设恢复债券组')
    expect(w.get('[data-bond-group="barbell"]').text()).toContain('距 100% 差额 0')
    const curve = w.get('[data-bond-group="curve"]')
    expect(curve.get('button').attributes('aria-expanded')).toBe('false')
    await curve.get('button').trigger('click')
    await curve.get('input').setValue('bad')
    expect(curve.get('button').attributes('disabled')).toBeDefined()
    await w.get('[data-strategy-tab="goals"]').trigger('click')
    await w.get('.strategy-sticky .field-error').trigger('click')
    expect(curve.get('input').isVisible()).toBe(true)
    w.unmount()
  })
})

describe('UDR015 current cash configuration wording', () => {
  it('shows the active date with the full version ID available on hover', async () => {
    const app = setup(), w = mount(StrategyView, { props: { client: app.client } })
    await flushPromises()
    const version = w.get('[data-current-version]')
    expect(version.text()).toBe(`当前生效 · ${contract.current.activation.effective_at.slice(0, 10)}`)
    expect(version.attributes('title')).toBe(contract.current.data.id)
    w.unmount()
  })

  it('groups the editable allocation sheets with unit-labelled columns and shows additional goal assumptions', async () => {
    const app = setup(), w = mount(StrategyView, { props: { client: app.client } })
    await flushPromises()
    const table = w.get('[aria-label="资产配置比例及容忍"]')
    expect(table.findAll('thead th').map(node => node.text())).toEqual(['类别', '目标下限（%）', '目标上限（%）', '下限容忍（百分点）', '上限容忍（百分点）', '中点'])
    expect(table.get<HTMLInputElement>('[data-strategy-field="allocation.equity.lower"] input').element.value).toBe('55')
    await w.get('[data-strategy-tab="goals"]').trigger('click')
    expect(w.get('[aria-label="目标计划摘要"]').text()).toContain('净资产目标进度')
    expect(w.get('section.goal-assumptions').find('[data-strategy-field="goal.age_reference_age"]').exists()).toBe(true)
    expect(w.get('[data-strategy-field="goal.target_date"] label').text()).toBe('目标日期')
    expect(displayValue('2036-11-03', goalFields.target_date!)).toBe('2036-11-03')
    expect(app.requests.some(request => request.init.method === 'POST')).toBe(false)
    w.unmount()
  })
  it('updates goal progress for the draft target with exact net assets', async () => {
    const w = mount(GoalSummary, { props: { net: '9007199254740993.255', error: '',
      enabled: true, target: '9007199254741000.00', contribution: '—' } })
    expect(w.text()).toContain('6.75 元')
    expect(w.text()).toContain('100.00%')
    await w.setProps({ target: '18014398509482000.00' })
    expect(w.text()).toContain('50.00%')
    await w.setProps({ net: null })
    expect(w.find('progress').exists()).toBe(false)
    expect(w.text()).not.toContain('9007199254740993')
    w.unmount()
  })
  it('keeps the old parameter key while removing the duplicate living expense editor', async () => {
    const app = setup(), w = mount(StrategyView, { props: { client: app.client } })
    await flushPromises()
    expect(w.text()).toContain('现金余额计入战略分母')
    expect(w.get('[data-strategy-field="cash.emergency.include_in_strategic_denominator"]').text()).toContain('现金余额计入战略分母')
    expect(w.find('[data-strategy-field="goal.monthly_living_expense"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('complete immutable strategy DTO and exact units', () => {
  it('matches every frozen backend parameter/goal type, unit, nullable and choices', () => {
    const check = (fields: typeof parameterFields, schema: typeof contract.parameters | typeof contract.goal) => {
      expect(Object.keys(fields).sort()).toEqual(Object.keys(schema).sort())
      for (const [key, spec] of Object.entries(schema)) {
        expect(fields[key]).toMatchObject({ type: spec.type, unit: spec.unit, nullable: spec.nullable,
          scale: spec.scale, minimum: spec.minimum, maximum: spec.maximum,
          choices: key === 'bond.ytm.mode' ? ['WEIGHTED_BENCHMARK', 'FIXED_RANGE', 'DISABLED'] : spec.choices })
      }
    }
    check(parameterFields, contract.parameters); check(goalFields, contract.goal)
    expect(Object.keys(parameterFields)).toHaveLength(65); expect(Object.keys(goalFields)).toHaveLength(10)
  })
  it('round-trips Round 3.8 balanced inputs without rounding benchmark weights', () => {
    const candidate = parseCandidate(clone(balanced))
    const values = {
      'bond.duration.target':'1.8982', 'bond.duration.lower':'1.8', 'bond.duration.upper':'1.97',
      'bond.duration.lower_tolerance':'0.03', 'bond.duration.upper_tolerance':'0.06',
      'bond.ytm.lower_tolerance':'0.0025', 'bond.ytm.upper_tolerance':'0.0025',
      'allocation.equity.lower_tolerance':'0.015', 'equity.nasdaq100.upper_tolerance':'0.115',
      'bond.benchmark.tenor.3':'0', 'bond.benchmark.tenor.6':'0.645951',
      'bond.benchmark.tenor.12':'0.004049', 'bond.benchmark.tenor.24':'0',
      'bond.benchmark.tenor.36':'0.106248', 'bond.benchmark.tenor.60':'0.143752',
      'bond.benchmark.tenor.84':'0.06441', 'bond.benchmark.tenor.120':'0.03559',
    }
    for (const [key,value] of Object.entries(values)) {
      const field = parameterFields[key] ?? benchmarkFields[key]!
      const parsed = parseInput(inputValue(value, field), field)
      expect(parsed).toBe(value)
      candidate.parameters[key]!.value = parsed
    }
    expect(crossFieldErrors(parseCandidate(candidate),{})).toEqual({})
  })
  it('uses exact fraction and percentage-point display without changing DTO decimals', () => {
    expect(displayValue('0.55', parameterFields['allocation.equity.lower']!)).toBe('55%')
    expect(displayValue('0.005', parameterFields['allocation.equity.lower_tolerance']!)).toBe('0.5 个百分点')
    expect(inputValue('0.000001', parameterFields['allocation.equity.upper']!)).toBe('0.0001')
    expect(parseInput('55.125', parameterFields['allocation.equity.upper']!)).toBe('0.55125')
    expect(parseInput('0.0001', parameterFields['allocation.equity.lower_tolerance']!)).toBe('0.000001')
    expect(displayValue(null, parameterFields['bond.duration.target']!)).toBe('未配置')
  })
  it('rejects unknown, missing, wrong-unit and floating-decimal DTOs', () => {
    expect(parseVersion(contract.current.data).id).toBe(contract.current.data.id)
    for (const mutate of [
      (v: any) => { delete v.configuration.parameters['bond.ytm.mode'] },
      (v: any) => { v.configuration.parameters['allocation.equity.lower'].unit = 'years' },
      (v: any) => { v.configuration.parameters['allocation.equity.lower'].value = 0.55 },
      (v: any) => { v.configuration.parameters['DCA.target'] = { type: 'decimal', unit: 'fraction', value: '0.5' } },
    ]) { const value = clone(contract.current.data); mutate(value); expect(() => parseVersion(value)).toThrow() }
  })
})

describe('preview and explicit append-only publication', () => {
  it('keeps multiple edits in one draft and publishes one v3 version through the existing idempotent apply operation', async () => {
    const test = setup(), model = createStrategyModel(test.client, { key: () => 'inline-edit-1' })
    await model.load()
    model.setParameter('allocation.equity.upper', '0.6')
    model.setParameter('allocation.gold.upper', '0.18')
    model.setGroup('settings.equity.enabled', false)
    expect(model.dirtyCount.value).toBe(3)
    expect(test.requests.filter(r => r.init.method === 'POST')).toHaveLength(0)
    await model.applyChanges()
    const posts = test.requests.filter(r => r.init.method === 'POST')
    expect(posts.map(r => r.path)).toEqual(['/api/v1/strategies/preview/', '/api/v1/strategies/'])
    expect(posts[0]!.body.candidate).toMatchObject({ schema_version: 3,
      parameters: { 'settings.equity.enabled': { value: false }, 'allocation.gold.upper': { value: '0.18' } } })
    expect(model.state.saved?.schema_version).toBe(3)
    expect(model.state.current?.configuration.parameters['allocation.equity.upper'].value).toBe('0.6')
    expect(model.dirtyCount.value).toBe(0)
  })
  it('discards unsaved values without creating a new strategy version', async () => {
    const test = setup(), model = createStrategyModel(test.client)
    await model.load()
    model.setParameter('allocation.equity.upper', '0.6')
    model.setGroup('settings.equity.enabled', false)
    expect(model.dirtyCount.value).toBe(2)
    model.discardDraft()
    expect(model.dirtyCount.value).toBe(0)
    expect(model.state.draft?.parameters['allocation.equity.upper'].value).toBe('0.65')
    expect(model.state.draft?.parameters['settings.equity.enabled']).toBeUndefined()
    expect(test.requests.filter(r => r.init.method === 'POST')).toHaveLength(0)
  })
  it('retains the successful view and its read time when refresh fails, without inventing freshness', async () => {
    const test = setup(); let time = Date.now()
    const model = createStrategyModel(test.client, { now: () => time })
    await model.load(); const original = clone(model.state.current)
    expect(model.state.lastReadAt).toBe(new Date(time).toISOString())
    const readAt = model.state.lastReadAt
    test.fetcher.mockRejectedValueOnce(new TypeError('Controlled offline response'))
    time += 60000
    const refresh = model.load(true)
    expect(model.state.loadState).toBe('loading')
    expect(model.state.saveState).toBe('clean')
    await refresh
    expect(model.state.loadState).toBe('error')
    expect(model.state.saveState).toBe('clean')
    expect(model.state.current).toEqual(original); expect(model.state.lastReadAt).toBe(readAt)
    expect(model.state.error).toContain('网络请求未完成')
    expect(test.requests.filter(r => r.init.method === 'POST')).toHaveLength(0)
  })
  it('never posts before a valid summary and independent confirmation; binds exact hash/challenge/key', async () => {
    const test = setup(), model = createStrategyModel(test.client, { key: () => 'fixture-029' })
    await model.load(); model.setParameter('allocation.equity.upper', '0.6')
    await model.save()
    expect(test.requests.filter(r => r.init.method === 'POST')).toHaveLength(0)
    await model.previewChanges(); await model.save()
    expect(test.requests.filter(r => r.path === '/api/v1/strategies/')).toHaveLength(0)
    model.state.confirmed = true
    await model.save()
    const write = test.requests.find(r => r.path === '/api/v1/strategies/')!
    expect(write.body).toMatchObject({ content_hash: 'a'.repeat(64), challenge: 'synthetic-test-challenge',
      base_version: contract.current.data.id, preview_id: '911cd1ce-d90f-4505-9c38-a25911194664' })
    expect((write.init.headers as Record<string, string>)['Idempotency-Key']).toBe('fixture-029')
    expect(model.state.saved?.id).toBe('69461e15-41d8-4168-8d9c-184287920631')
    expect(contract.current.data.configuration.parameters['allocation.equity.upper'].value).toBe('0.65')
  })
  it('invalidates confirmation when any goal or parameter changes after preview', async () => {
    const test = setup(), model = createStrategyModel(test.client)
    await model.load(); await model.previewChanges(); model.state.confirmed = true
    model.setGoal('target_assets', '3200000')
    expect(model.state.preview).toBeNull(); expect(model.state.confirmed).toBe(false)
    await model.save(); expect(test.requests.filter(r => r.path === '/api/v1/strategies/')).toHaveLength(0)
    expect(draftMemory.size).toBe(1)
  })
  it('keeps drafts, rejects expired previews and 409 without success or automatic write retry', async () => {
    let time = Date.now()
    const test = setup(), model = createStrategyModel(test.client, { now: () => time })
    await model.load(); await model.previewChanges(); model.state.confirmed = true
    time = 2000000000 * 1000
    await model.save(); expect(model.state.preview).toBeNull(); expect(model.state.saved).toBeNull()
    time = Date.now(); await model.previewChanges(); model.state.confirmed = true; test.rejectCommit(409)
    await model.save(); expect(model.state.preview).toBeNull(); expect(model.state.saved).toBeNull()
    expect(model.state.error).toContain('重新预览')
    expect(test.requests.filter(r => r.path === '/api/v1/strategies/')).toHaveLength(1)
    expect(draftMemory.size).toBe(1)
  })
  it('shows server feasibility rejection and retains a draft with no publish path', async () => {
    const test = setup(), model = createStrategyModel(test.client)
    await model.load(); model.setParameter('allocation.equity.lower', '1'); test.rejectPreview()
    await model.previewChanges(); expect(model.state.preview).toBeNull()
    expect(model.state.error).toContain('字段需要修改')
    expect(model.state.validationErrors['allocation.equity.lower']).toContain('下限不能高于上限')
    expect(test.requests.filter(r => r.path === '/api/v1/strategies/')).toHaveLength(0)
  })
  it('does not announce success on unavailable storage and never updates old version fields', async () => {
    const test = setup(), model = createStrategyModel(test.client)
    await model.load(); await model.showVersion(contract.current.data.id)
    expect(model.state.detail?.id).toBe(contract.current.data.id)
    await model.previewChanges(); model.state.confirmed = true; test.rejectCommit(503)
    await model.save(); expect(model.state.saved).toBeNull(); expect(model.state.error).toContain('查询当前版本')
    expect(model.state.detail?.configuration).toEqual(contract.current.data.configuration)
  })
  it('shows inline values, hides freshness settings and removes version history', async () => {
    const test = setup(), view = mount(StrategyView, { props: { client: test.client } })
    await flushPromises()
    expect(view.find('[data-strategy-field="freshness.cash.max_age"]').exists()).toBe(false)
    expect((view.get('[data-strategy-field="allocation.equity.lower"] input').element as HTMLInputElement).value).toBe('55')
    expect(view.find('#strategy-history').exists()).toBe(false)
    expect(view.find('[data-apply-strategy]').exists()).toBe(false)
    view.unmount()
  })
})

describe('v4 strategy', () => {
  it('round trips the server preset through preview and save, preserving the personal goal', async () => {
    const app = setup(), model = createStrategyModel(app.client)
    await model.load()
    model.applyPreset(parseCandidate(balanced))
    await model.applyChanges()
    expect(model.state.error).toBe('')
    expect(model.state.current?.configuration).toEqual({ ...balanced, goal: contract.current.data.configuration.goal })
    expect(model.dirtyCount.value).toBe(0)
    model.dispose()
  })
  it('switches presets explicitly and keeps custom controls editable', async () => {
    const app = setup(), w = mount(StrategyView, { props:{ client:app.client } })
    await flushPromises()
    const select = w.get('select[aria-label="策略预设"]')
    expect((select.element as HTMLSelectElement).value).toBe('BALANCED')
    const apply = w.findAll('button').find(button=>button.text()==='应用预设')!
    for (const id of ['CONSERVATIVE','BALANCED','AGGRESSIVE']) {
      await select.setValue(id)
      await apply.trigger('click')
      await flushPromises()
      expect(w.get('[data-preset-preview]').text()).toContain('保留长期目标金额与假设')
      await w.get('[data-preset-preview] button').trigger('click')
      const input = (key:string)=>w.get('[data-strategy-field="'+key+'"] input').element as HTMLInputElement
      expect(input('survival.tier2_total_months').value).toBe(id === 'AGGRESSIVE' ? '8' : '9')
      const centers = bands.map(key => (Number(input(key + '.lower').value) + Number(input(key + '.upper').value)) / 2)
      expect(centers.slice(0, 3)).toEqual(id === 'CONSERVATIVE' ? [30, 60, 10]
        : id === 'BALANCED' ? [55, 35, 10] : [80, 10, 10])
      expect(centers.slice(3)).toEqual(id === 'CONSERVATIVE' ? [30, 40, 30] : [25, 40, 35])
      expect(terms.map(term => Number(input('bond.barbell.' + term + '_share').value)))
        .toEqual(id === 'AGGRESSIVE' ? [35, 35, 30] : [65, 25, 10])
    }
    expect(w.find('[data-strategy-field^="rebalance."]').exists()).toBe(false)
    expect(w.find('[data-strategy-field^="allocation.investment_cash."]').exists()).toBe(false)
    expect(w.get('[data-strategy-field="asymmetric.tactical_derivatives_enabled"] select').attributes('disabled')).toBeDefined()
    await w.get('[data-strategy-field="survival.tier2_total_months"] input').setValue('7')
    expect((draftMemory.get('strategy') as {candidate:Version['configuration']}).candidate.parameters['survival.tier2_total_months']?.value).toBe(7)
    w.unmount()
  })
  it('enforces exact shares, bounds, horizon order and the Phase 2 reservation', () => {
    const candidate = parseCandidate(balanced)
    expect(crossFieldErrors(candidate,{})).toEqual({})
    expect(candidate.parameters['cash.emergency.include_in_strategic_denominator']?.value).toBe(false)
    for (const [key,value] of Object.entries({ 'survival.tier2_total_months':5, 'survival.short_bond_max_days':366,
      'goal.downshift_rearm_ratio':'1' })) {
      const bad = clone(candidate)
      bad.parameters[key]!.value = value
      expect(()=>parseCandidate(bad)).toThrow()
    }
    for (const [key,value] of Object.entries({ 'allocation.equity.lower':'0.550001','bond.barbell.med_share':'0.100001',
      'asymmetric.tactical_share':'0.06','survival.tier1_cash_months':10,'asymmetric.tactical_derivatives_enabled':true })) {
      const bad = clone(candidate)
      bad.parameters[key]!.value = value
      expect(crossFieldErrors(bad,{})[key]).toBeTruthy()
    }
  })
})

it.each(['dispose', 'switch'])('ignores a late strategy read after %s', async reason => {
  const { client } = setup()
  const model = createStrategyModel(client)
  const request = vi.spyOn(client, 'request')
  const loading = model.load()
  expect(request.mock.calls.map(([path]) => path)).toEqual([
    '/api/v1/strategies/current/', '/api/v1/strategies/?limit=20&offset=0',
  ])
  if (reason === 'dispose') model.dispose()
  else client.state.sessionEpoch++
  const replacement = { account: 'new' }
  draftMemory.set('strategy', replacement)
  await loading
  expect(model.state.current).toBeNull()
  expect(model.state.loadState).toBe('loading')
  expect(model.state.history).toEqual([])
  expect(request).toHaveBeenCalledTimes(2)
  expect(draftMemory.get('strategy')).toBe(replacement)
})

it('does not recover an account change as a strategy version conflict', async () => {
  const { client } = setup()
  const onSaved = vi.fn()
  const model = createStrategyModel(client, { onSaved })
  await model.load()
  await model.previewChanges()
  model.state.confirmed = true
  const request = vi.spyOn(client, 'request').mockRejectedValueOnce(new ApiError(409, 'ACCOUNT_SESSION_CHANGED'))
  await model.save()
  expect(request).toHaveBeenCalledOnce()
  expect(onSaved).not.toHaveBeenCalled()
  expect(draftMemory.size).toBe(0)
  expect(model.state.recovery).toBe(false)
})

it('keeps form controls at least 44px tall for coarse pointers', () => {
  const styles = readFileSync('src/styles.css', 'utf8')
  const fieldSource = readFileSync('src/features/strategy/FieldControl.vue', 'utf8')
  const incomeSource = readFileSync('src/features/finance/IncomeAssumptions.vue', 'utf8')
  for (const [source, selectors] of [
    [styles, ['input:not([type])', 'input[type="text"]', 'input[type="number"]', 'select', '.el-input__wrapper', '.field-control input', '.field-control select']],
    [fieldSource, ['.strategy-field :is(input, select)']],
    [incomeSource, ['.income-fields input', '.income-fields :deep(select)']],
  ] as const) {
    const rule = source.match(/@media \(pointer: coarse\)\s*\{([^}]+)}/)?.[1]
    expect(rule).toMatch(/min-height:\s*44px/)
    for (const selector of selectors) expect(rule).toContain(selector)
  }
})

it.each(['unmount', 'account', 'logout'])('ignores successful writes arriving after %s', async reason => {
  const { client } = setup()
  const onSaved = vi.fn()
  const model = createStrategyModel(client, { onSaved })
  await model.load()
  await model.previewChanges()
  model.state.confirmed = true
  const request = vi.spyOn(client, 'request')
  const saving = model.save()
  if (reason === 'unmount') model.dispose()
  else if (reason === 'account') client.state.accountId = 42
  else client.state.authenticated = false
  if (reason !== 'unmount') expect(draftMemory.size).toBe(0)
  const replacement = { account: 'replacement' }
  draftMemory.set('strategy', replacement)
  draftMemory.set('strategy-original-intent', replacement)
  await saving
  expect(request.mock.calls.filter(([path]) => path.includes('current/'))).toHaveLength(0)
  expect(onSaved).not.toHaveBeenCalled()
  expect(model.state.saved).toBeNull()
  expect(model.state.saving).toBe(true)
  expect(draftMemory.get('strategy')).toBe(replacement)
  expect(draftMemory.get('strategy-original-intent')).toBe(replacement)
})
