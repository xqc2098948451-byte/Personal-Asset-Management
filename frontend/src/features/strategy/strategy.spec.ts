import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ApiClient, draftMemory } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import StrategyView from '../../views/StrategyView.vue'
import { parameterFields, goalFields, displayValue, inputValue, parseInput } from './fields'
import { parseVersion, createStrategyModel } from './model'
import type { Version } from './model'

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value))
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status })
function setup() {
  let current = { ...clone(contract.current), data: clone(contract.current.data) as Version }
  let commitStatus = 201, previewStatus = 200
  const requests: { path: string; init: RequestInit; body: Record<string, unknown> }[] = []
  const fetcher = vi.fn(async (path: string | URL | Request, init: RequestInit = {}) => {
    const body = init.body ? JSON.parse(String(init.body)) : {}
    requests.push({ path: String(path), init, body })
    if (String(path) === '/auth/csrf/') return response({ csrfToken: 'synthetic-only' })
    if (String(path).endsWith('/current/')) return response(current)
    if (String(path).includes('?')) return response(contract.history)
    if (String(path).endsWith('/preview/')) return response(previewStatus === 200 ? { data: {
      preview_id: '911cd1ce-d90f-4505-9c38-a25911194664', content_hash: 'a'.repeat(64),
      candidate: body.candidate, base_version: body.base_version, base_generation: body.base_generation,
      expires_at: 2000000000, challenge: 'synthetic-test-challenge',
      change_summary: { kind: 'USER_CHANGE', changes: body.candidate.parameters['allocation.equity.upper'].value === current.data.configuration.parameters['allocation.equity.upper']!.value ? [] : [
        { path: 'allocation.equity.upper', old: '0.65', new: '0.6', type: 'decimal', unit: 'fraction' },
      ] },
    }, data_generation: current.data_generation, strategy_version_id: current.data.id, request_id: 'test' }
      : { code: 'INVALID_STRATEGY_SCHEMA' }, previewStatus)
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

describe('complete immutable strategy DTO and exact units', () => {
  it('matches every frozen backend parameter/goal type, unit, nullable and choices', () => {
    const check = (fields: typeof parameterFields, schema: typeof contract.parameters | typeof contract.goal) => {
      expect(Object.keys(fields).sort()).toEqual(Object.keys(schema).sort())
      for (const [key, spec] of Object.entries(schema)) {
        expect(fields[key]).toMatchObject({ type: spec.type, unit: spec.unit, nullable: spec.nullable,
          scale: spec.scale, minimum: spec.minimum, maximum: spec.maximum, choices: spec.choices })
      }
    }
    check(parameterFields, contract.parameters); check(goalFields, contract.goal)
    expect(Object.keys(parameterFields)).toHaveLength(65); expect(Object.keys(goalFields)).toHaveLength(10)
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
  it('auto applies a valid edit as a v2 version through the guarded preview', async () => {
    const test = setup(), model = createStrategyModel(test.client, { key: () => 'inline-edit-1' })
    await model.load()
    model.setParameter('allocation.equity.upper', '0.6')
    await model.autoApply()
    const posts = test.requests.filter(r => r.init.method === 'POST')
    expect(posts.map(r => r.path)).toEqual(['/api/v1/strategies/preview/', '/api/v1/strategies/'])
    expect(posts[0]!.body.candidate).toMatchObject({ schema_version: 2,
      parameters: { 'settings.equity.enabled': { value: true } } })
    expect(model.state.saved?.schema_version).toBe(2)
    expect(model.state.current?.configuration.parameters['allocation.equity.upper'].value).toBe('0.6')
  })
  it('retains the successful view and its read time when refresh fails, without inventing freshness', async () => {
    const test = setup(); let time = Date.now()
    const model = createStrategyModel(test.client, { now: () => time })
    await model.load(); const original = clone(model.state.current)
    expect(model.state.lastReadAt).toBe(new Date(time).toISOString())
    const readAt = model.state.lastReadAt
    test.fetcher.mockRejectedValueOnce(new TypeError('Controlled offline response'))
    time += 60000; await model.load(true)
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
  it('shows inline values, hides freshness settings and keeps version history read only', async () => {
    const test = setup(), view = mount(StrategyView, { props: { client: test.client } })
    await flushPromises()
    expect(view.findAll('[data-strategy-field]')).toHaveLength(55)
    expect(view.text()).toContain('未配置')
    expect(view.find('[data-strategy-field="freshness.cash.max_age"]').exists()).toBe(false)
    expect(view.find('[data-strategy-field="allocation.equity.lower"] input').exists()).toBe(false)
    await view.get('[data-strategy-field="allocation.equity.lower"] button').trigger('click'); await flushPromises()
    expect((view.get('[data-strategy-field="allocation.equity.lower"] input').element as HTMLInputElement).value).toBe('55')
    view.get('#strategy-history').element.setAttribute('open', '')
    await view.get('[data-view-version]').trigger('click'); await flushPromises()
    expect(view.get('[data-history-detail]').text()).toContain('只读')
    expect(view.findAll('[data-history-detail] input:not(:disabled)')).toHaveLength(0)
    view.unmount()
  })
})
