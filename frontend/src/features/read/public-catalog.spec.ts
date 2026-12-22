import { afterEach, expect, it, vi } from 'vitest'
import { dividendCatalog, returnCatalog } from './public-catalog'
import { fixtureTransport } from '../../../tests/fixtures/read'
import comparisons from '../../../tests/fixtures/fund-returns-accepted-response.json'

afterEach(() => vi.unstubAllGlobals())

function disk() {
  const rows = new Map<string, { buster: string }>()
  vi.stubGlobal('indexedDB', { open() {
    const request = { onsuccess: () => {}, result: { close() {}, transaction() {
      const tx = { oncomplete: () => {}, objectStore: () => ({
        put: (value: { buster: string }, key: string) => rows.set(key, value),
        get: (key: string) => ({ result: rows.get(key) }),
        delete: (key: string) => rows.delete(key),
      }) }
      queueMicrotask(() => tx.oncomplete())
      return tx
    } } }
    queueMicrotask(() => request.onsuccess())
    return request
  } })
  return rows
}

const snapshot = { schema_version: 1, scope: 'PUBLIC', state: 'CURRENT', version: 'a'.repeat(64),
  valid_until: new Date(Date.now() + 60_000).toISOString(), generated_at: new Date().toISOString() }

it('persists only decoded public fields and rejects obsolete catalog versions', async () => {
  const rows = disk(), path = '/api/v1/equity/dividend-research/'
  const data = { schema_version: 'dividend-research-v1', operational: true, purpose: 'LIVE_OFFICIAL_DATA',
    observed_on: null, screening_date: '2026-11-10', candidate_leads: 74, collected_leads: 1, records: [{
      parent_code: '123456', index_code: 'x', eid_fund_id: 'x', review_flag: false, status: 'COLLECTED',
      issue: null, fund_name: null, shares: [{ code: '123456', share_name: 'example', profile_status: 'ACCEPTED',
        nav: null, nav_collection_mode: 'SCHEDULED', live_nav: { status: 'MISSING', nav_collection_mode: 'SCHEDULED',
          unit_nav: null, as_of_date: null, observation_id: null } }],
    }],
    methods: Array.from({ length: 24 }, () => ({ index_code: 'x', index_name: 'x', rule_group: 'x',
      methodology_url: 'x', holdings: ['private'] })), personal_total: 'private' }
  for (const scope of ['ACCOUNT', 'SYSTEM', 'PUBLIC']) {
    const catalog = dividendCatalog(fixtureTransport({ [path]: { ...data, display_snapshot: { ...snapshot, scope } } }))
    const current = await catalog.load()
    if (scope !== 'PUBLIC') { expect(rows.size).toBe(0); continue }
    expect(current.records[0]!.shares[0]!.nav_collection_mode).toBe('SCHEDULED')
    const saved = await catalog.restorePublic()
    expect(saved?.records[0]!.shares[0]).toMatchObject({ nav_collection_mode: null, live_nav: null })
    expect(JSON.stringify(rows.get(path))).not.toContain('SCHEDULED')
    expect(JSON.stringify(rows.get(path))).not.toContain('private')
    rows.get(path)!.buster = 'old'
    expect(await catalog.restorePublic()).toBeUndefined()
  }
})

it('round trips only the requested public return series', async () => {
  const rows = disk()
  const comparison = comparisons[0]!
  const index = comparison.data.index === 'SP500' ? 'SP500' : 'NASDAQ100'
  const kind = comparison.data.bounds!.kind === 'QUARTERLY' ? 'quarter' : 'year'
  const path = `/api/v1/equity/fund-returns/?index=${index}&kind=${kind}`
  const client = fixtureTransport({ [path]: { ...comparison, display_snapshot: snapshot } })
  const catalog = returnCatalog(client, index, kind)
  const result = await catalog.load()
  expect(await catalog.restorePublic()).toEqual(result)
  expect(rows.size).toBe(1)
  expect(await returnCatalog(client, index, kind === 'year' ? 'quarter' : 'year').restorePublic()).toBeUndefined()
})
