import { beforeEach, describe, expect, it } from 'vitest'
import { ApiClient, draftMemory } from '../../api/client'
import contract from '../../../tests/fixtures/strategy-contract.json'
import { createStrategyModel, parseVersion } from './model'
import { benchmarkFields } from './fields'
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value))
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status })
const changed = { path: 'allocation.equity.upper', old: '0.65', new: '0.6', type: 'decimal', unit: 'fraction' }
beforeEach(() => draftMemory.clear())

describe('review F1: existing scalar value contract', () => {
  it.each([
    ['invalid calendar', (v: any) => { v.configuration.goal.target_date = '2026-02-30' }],
    ['zero year', (v: any) => { v.configuration.goal.target_date = '0000-01-01' }],
    ['invalid UTC date', (v: any) => { v.created_at = '2026-02-30T00:00:00Z' }],
    ['invalid UTC time', (v: any) => { v.effective_at = '2026-01-01T24:00:00Z' }],
    ['non UTC', (v: any) => { v.created_at = '2026-01-01T00:00:00+01:00' }],
    ['noncanonical negative zero', (v: any) => { v.configuration.goal.planning_return = '-0' }],
    ['scaled int64 overflow', (v: any) => { v.configuration.goal.target_assets = '92233720368547758.08' }],
    ['fraction bounds', (v: any) => { v.configuration.parameters['allocation.equity.upper'].value = '2' }],
    ['negative duration', (v: any) => { v.configuration.parameters['bond.duration.target'].value = '-1' }],
    ['integer bounds', (v: any) => { v.configuration.goal.target_age = 151 }],
    ['integer list bounds', (v: any) => { v.configuration.parameters['rebalance.months'].value = [0, 6] }],
    ['identifier syntax', (v: any) => { v.configuration.parameters['freshness.qdii_nav.disclosure_reference'].value = 'bad-id' }],
  ])('rejects %s', (_name, mutate) => {
    const value = clone(contract.current.data); (mutate as (v: any) => void)(value)
    expect(() => parseVersion(value)).toThrowError('INVALID_RESPONSE')
  })
  it('accepts real leap day, valid UTC micros, int64 money maximum and permitted negative yield', () => {
    const value = clone(contract.current.data)
    value.configuration.goal.target_date = '2028-02-29' as any
    value.configuration.goal.target_assets = '92233720368547758.07' as any
    value.created_at = '0001-01-01T00:00:00.000001Z'
    value.configuration.parameters['bond.ytm.lower'].value = '-0.01' as any
    expect(parseVersion(value).configuration.goal.target_date).toBe('2028-02-29')
  })
})

function harness(options: { mutatePreview?: (data: any) => void; failure?: string; reorderedResponse?: boolean } = {}) {
  let current = clone(contract.current), readFails = false, keys = 0
  const writes: { body: any; key: string }[] = [], previews: any[] = []
  const client = new ApiClient((async (path: string, init: RequestInit = {}) => {
    const body = init.body ? JSON.parse(String(init.body)) : null
    if (path === '/auth/csrf/') return response({ csrfToken: 'synthetic-only' })
    if (path.endsWith('/current/')) {
      if (readFails) throw new TypeError('Controlled offline query')
      return response(current)
    }
    if (path.includes('?')) return response({ ...contract.history, data: [current.data] })
    if (path.endsWith('/preview/')) {
      const data = { preview_id: '911cd1ce-d90f-4505-9c38-a25911194664', content_hash: 'a'.repeat(64),
        candidate: body.candidate, base_version: body.base_version, base_generation: body.base_generation,
        expires_at: 2000000000, challenge: 'synthetic-only-original-challenge',
        change_summary: { kind: 'USER_CHANGE', changes: [clone(changed), ...Object.entries(benchmarkFields).filter(([name])=>!current.data.configuration.parameters[name as keyof typeof current.data.configuration.parameters]).map(([name,spec])=>({path:name,old:null,new:body.candidate.parameters[name].value,type:spec.type,unit:spec.unit}))] } }
      options.mutatePreview?.(data); previews.push(clone(data)); return response({ data })
    }
    if (init.method === 'POST') {
      writes.push({ body: clone(body), key: (init.headers as Record<string, string>)['Idempotency-Key']! })
      if (options.failure === '409' || options.failure === '403') return response({ code: 'REJECTED' }, Number(options.failure))
      const id = '69461e15-41d8-4168-8d9c-184287920631'
      const configuration = clone(body.candidate)
      if (options.reorderedResponse) configuration.parameters = Object.fromEntries(Object.entries(configuration.parameters).reverse())
      current = { ...current, strategy_version_id: id, data_generation: 1,
        activation: { ...current.activation, strategy_version_id: id }, data: { ...current.data,
          id, parent_version: body.base_version, schema_version: configuration.schema_version,
          content_hash: body.content_hash, configuration } }
      if (writes.length === 1) {
        if (options.failure === 'network') throw new TypeError('Response lost after accepted write')
        if (options.failure === '503') return response({ code: 'STORAGE_UNAVAILABLE' }, 503)
        if (options.failure === 'invalid') return response({ data: {} }, 201)
      }
      return response({ ...current, replayed: writes.length > 1 }, 200)
    }
    throw new Error('Unexpected synthetic request')
  }) as typeof fetch)
  const model = createStrategyModel(client, { key: () => `original-operation-${++keys}` })
  return { model, client, writes, previews, queryFails: () => { readFails = true }, keyCount: () => keys,
    changeQueriedCurrent: () => {
      const id = '69461e15-41d8-4168-8d9c-184287920632'
      current.strategy_version_id = id; current.activation.strategy_version_id = id; current.data.id = id
      current.data.configuration.parameters['allocation.equity.upper'].value = '0.7'
    } }
}
async function ready(h: ReturnType<typeof harness>) {
  await h.model.load(); h.model.setParameter('allocation.equity.upper', '0.6'); await h.model.previewChanges()
}

describe('review F2: complete base/candidate/summary consistency', () => {
  it.each([
    ['candidate differs from summary', (p: any) => { p.candidate.parameters['allocation.equity.upper'].value = '0.7' }],
    ['old differs from base', (p: any) => { p.change_summary.changes[0].old = '0.5' }],
    ['missing changed field', (p: any) => { p.change_summary.changes = [] }],
    ['missing goal change', (p: any) => { p.candidate.goal.target_assets = '3200000' }],
    ['duplicate path', (p: any) => { p.change_summary.changes.push(clone(changed)) }],
    ['unknown path', (p: any) => { p.change_summary.changes[0].path = 'unknown.upper' }],
    ['unchanged extra path', (p: any) => { p.change_summary.changes.push({ ...changed, path: 'allocation.equity.lower', old: '0.55', new: '0.55' }) }],
  ])('rejects %s with no confirmable preview and no version POST', async (_name, mutate) => {
    const h = harness({ mutatePreview: mutate as (p: any) => void }); await ready(h)
    expect(h.model.state.preview).toBeNull(); expect(h.model.state.error).toContain('未接受')
    h.model.state.confirmed = true; await h.model.save(); expect(h.writes).toHaveLength(0)
  })
  it('accepts authoritative canonical list ordering with complete visible changes', async () => {
    const h = harness({ mutatePreview: p => {
      p.candidate.parameters['rebalance.months'].value = [6, 12]
      p.change_summary.changes.push({ path: 'rebalance.months', old: [4, 10],
        new: [6, 12], type: 'integer_list', unit: 'month_of_year' })
    } })
    await h.model.load(); h.model.setParameter('allocation.equity.upper', '0.6')
    h.model.setParameter('rebalance.months', [12, 6])
    await h.model.previewChanges(); expect(h.model.state.preview).not.toBeNull()
  })
  it.each([
    ['changed requested value', (p: any) => {
      p.candidate.parameters['allocation.equity.upper'].value = '0.7'
      p.change_summary.changes[0].new = '0.7'
    }],
    ['added unrequested goal value', (p: any) => {
      p.candidate.goal.target_assets = '3200000'
      p.change_summary.changes.push({ path: 'goal.target_assets', old: null, new: '3200000', type: 'decimal', unit: 'CNY' })
    }],
  ])('rejects a self-consistent summary with %s', async (_name, mutate) => {
    const h = harness({ mutatePreview: mutate as (p: any) => void }); await ready(h)
    expect(h.model.state.preview).toBeNull(); expect(h.model.state.error).toContain('未接受')
    h.model.state.confirmed = true; await h.model.save(); expect(h.writes).toHaveLength(0)
  })
  it('accepts integer list sorting while preserving the captured requested values', async () => {
    const h = harness({ mutatePreview: p => { p.candidate.parameters['rebalance.months'].value = [4, 10] } })
    await h.model.load(); h.model.setParameter('allocation.equity.upper', '0.6')
    h.model.setParameter('rebalance.months', [10, 4])
    await h.model.previewChanges(); expect(h.model.state.preview).not.toBeNull()
  })
})

describe('review F1 expiry metadata: positive renderable UTC epoch', () => {
  it.each([0, -1, 1.5, Number.MAX_SAFE_INTEGER, 253402300800, 8640000000001])('rejects expiry %s before preview assignment or version POST', async expires_at => {
    const h = harness({ mutatePreview: p => { p.expires_at = expires_at } }); await ready(h)
    expect(h.model.state.preview).toBeNull(); expect(h.model.state.error).toContain('未接受')
    h.model.state.confirmed = true; await h.model.save(); expect(h.writes).toHaveLength(0)
  })
  it.each([
    [1, '1970-01-01T00:00:01.000Z'],
    [2000000000, '2033-05-18T03:33:20.000Z'],
    [253402300799, '9999-12-31T23:59:59.000Z'],
  ])('accepts renderable epoch %s without changing expiry business checks', async (expires_at, expected) => {
    const h = harness({ mutatePreview: p => { p.expires_at = expires_at } }); await ready(h)
    expect(h.model.state.preview).not.toBeNull()
    expect(new Date(h.model.state.preview!.expires_at * 1000).toISOString()).toBe(expected)
  })
})

describe('review F3: resolve original unknown intent with query then explicit same-key replay', () => {
  it('compares complete typed content independently of JSON object property order', async () => {
    const h = harness({ reorderedResponse: true }); await ready(h); h.model.state.confirmed = true; await h.model.save()
    expect(h.model.state.saved?.id).toBe('69461e15-41d8-4168-8d9c-184287920631')
    expect(h.model.state.recovery).toBe(false)
  })
  it('retains only the original intent in tab memory across model recreation and requires a new query', async () => {
    const h = harness({ failure: 'network' }); await ready(h); h.model.state.confirmed = true; await h.model.save()
    const restored = createStrategyModel(h.client, { key: () => { throw new Error('No new operation key during recovery') } })
    expect(restored.state.recovery).toBe(true); expect(restored.state.recoveryReady).toBe(false)
    await restored.retryOriginal(); expect(h.writes).toHaveLength(1)
    await restored.load(); await restored.retryOriginal()
    expect(h.writes).toHaveLength(2); expect(h.writes[1]).toEqual(h.writes[0])
    expect(restored.state.saved?.id).toBe('69461e15-41d8-4168-8d9c-184287920631')
  })
  it.each(['network', '503', 'invalid'])('preserves %s outcome and exact original request', async failure => {
    const h = harness({ failure }); draftMemory.set('other-app', { untouched: true })
    await ready(h); h.model.state.confirmed = true; await h.model.save()
    expect(h.model.state.recovery).toBe(true); expect(h.model.state.saved).toBeNull()
    expect(h.writes).toHaveLength(1); await h.model.save(); await h.model.retryOriginal()
    expect(h.writes).toHaveLength(1)
    await h.model.load(true); expect(h.model.state.recoveryReady).toBe(true)
    expect(h.model.state.recovery).toBe(true); expect(h.model.state.saved).toBeNull()
    const before = clone(h.model.state.draft)
    h.model.setParameter('allocation.equity.upper', '0.7'); h.model.setGoal('target_assets', '4000000')
    expect(h.model.state.draft).toEqual(before)
    await h.model.previewChanges(); expect(h.previews).toHaveLength(1)
    await h.model.retryOriginal()
    expect(h.writes).toHaveLength(2); expect(h.writes[1]).toEqual(h.writes[0]); expect(h.keyCount()).toBe(1)
    expect(h.model.state.saved?.id).toBe('69461e15-41d8-4168-8d9c-184287920631')
    expect(h.model.state.recovery).toBe(false); expect(draftMemory.get('other-app')).toEqual({ untouched: true })
  })
  it('does not allow blind replay after failed query and preserves the original draft', async () => {
    const h = harness({ failure: 'network' }); await ready(h); h.model.state.confirmed = true; await h.model.save()
    h.queryFails(); await h.model.load(true); await h.model.retryOriginal()
    expect(h.model.state.recoveryReady).toBe(false); expect(h.writes).toHaveLength(1)
    expect(h.model.state.draft?.parameters['allocation.equity.upper'].value).toBe('0.6')
  })
  it('keeps the original confirmed operation when the queried current version has since changed', async () => {
    const h = harness({ failure: 'network' }); await ready(h); h.model.state.confirmed = true; await h.model.save()
    h.changeQueriedCurrent(); await h.model.load(true)
    expect(h.model.state.current?.id).toBe('69461e15-41d8-4168-8d9c-184287920632')
    expect(h.model.state.recovery).toBe(true); expect(h.model.state.saved).toBeNull()
    expect(h.model.state.draft?.parameters['allocation.equity.upper'].value).toBe('0.6')
    await h.model.retryOriginal()
    expect(h.writes[1]).toEqual(h.writes[0]); expect(h.keyCount()).toBe(1)
  })
  it.each(['409', '403'])('known %s rejection requires a new preview and preserves draft', async failure => {
    const h = harness({ failure }); await ready(h); h.model.state.confirmed = true; await h.model.save()
    expect(h.model.state.preview).toBeNull(); expect(h.model.state.recovery).toBe(false)
    expect(h.model.state.saved).toBeNull(); expect(h.model.state.draft?.parameters['allocation.equity.upper'].value).toBe('0.6')
  })
})
