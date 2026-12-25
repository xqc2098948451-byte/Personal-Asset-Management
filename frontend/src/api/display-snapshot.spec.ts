import { describe, expect, it, vi } from 'vitest'
import { ApiClient } from './client'

const snapshot = { data: { example: 'ready' }, display_snapshot: { schema_version: 1, scope: 'PUBLIC',
  state: 'CURRENT', generated_at: '2026-11-10T10:00:00Z', valid_until: '2026-11-10T10:01:00Z', version: 'test', reason: null } }
const ready = () => new Response(JSON.stringify(snapshot), { status: 200, headers: { ETag: '"version1"' } })

describe('conditional display reads', () => {
  it('binds disclosure validators to the account and requires the exact returned tag', async () => {
    const path = '/api/v1/equity/portfolio-disclosures/?valuation_date=2026-10-12'
    const headers = { ETag: 'W/"owner"' }, body = { data: { run_id: 'run', status: 'READY' } }
    const ok = () => new Response(JSON.stringify(body), { headers })
    const fetcher = vi.fn().mockResolvedValueOnce(ok())
      .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
      .mockResolvedValueOnce(ok())
      .mockResolvedValueOnce(new Response(null, { status: 304, headers: { ETag: '"other"' } }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
    const client = new ApiClient(fetcher)
    client.state.accountId = 11
    await client.request(path)
    expect(await client.request(path)).toEqual(body)
    expect(fetcher.mock.calls[1][1].headers['If-None-Match']).toBe(headers.ETag)
    client.state.accountId = 12
    await client.request(path)
    expect(fetcher.mock.calls[2][1].headers['If-None-Match']).toBeUndefined()
    await expect(client.request(path)).rejects.toThrow('INVALID_RESPONSE')
    await expect(client.request(path)).rejects.toThrow('INVALID_RESPONSE')
  })
  it('drops the previous disclosure validator after a no-store response', async () => {
    const path = '/api/v1/equity/portfolio-disclosures/'
    const fetcher = vi.fn().mockResolvedValueOnce(ready())
      .mockResolvedValueOnce(new Response(JSON.stringify({ data: { status: 'MANUAL_REVIEW_REQUIRED' } }),
        { headers: { 'Cache-Control': 'private, no-store' } }))
      .mockResolvedValueOnce(ready())
    const client = new ApiClient(fetcher)
    await client.request(path)
    await client.request(path)
    await client.request(path)
    expect(fetcher.mock.calls[1][1].headers['If-None-Match']).toBe('"version1"')
    expect(fetcher.mock.calls[2][1].headers['If-None-Match']).toBeUndefined()
  })
  it('merges only collectors and requires a live window on health 304', async () => {
    const path = '/api/v1/system/health/', token = 'a'.repeat(64)
    const headers = { 'X-PAM-Collectors': token, ETag: 'W/"health"' }
    const meta = { ...snapshot.display_snapshot, valid_until: new Date(Date.now() + 60_000).toISOString() }
    const checked = new Date().toISOString()
    const fetcher = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ display_snapshot: meta, data: { collectors: { jobs: [] }, runtime_observation: { stop_requested: false } } }), { headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers: { ...headers,
        'X-PAM-Safety-Checked-At': checked, 'X-PAM-Safety-Valid-Until': new Date(Date.now() + 10_000).toISOString() } }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ collectors_ref: token, data: { stop_requested: true } }), { headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
    const client = new ApiClient(fetcher)
    await client.request(path)
    expect(await client.request(path)).toMatchObject({ display_snapshot: { safety_checked_at: checked } })
    expect(await client.request(path)).toEqual({ data: { stop_requested: true, collectors: { jobs: [] } } })
    expect(fetcher.mock.calls[2][1].headers['X-PAM-Collectors']).toBe(token)
    await expect(client.request(path)).rejects.toThrow('INVALID_RESPONSE')
  })
  it('rejects expired health revalidation even with a matching validator', async () => {
    const path = '/api/v1/system/health/', headers = { ETag: 'W/"health"' }
    const meta = { ...snapshot.display_snapshot, valid_until: new Date(Date.now() + 60_000).toISOString() }
    const fetcher = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ display_snapshot: meta,
        data: { runtime_observation: { stop_requested: false } } }), { headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers: { ...headers,
        'X-PAM-Safety-Checked-At': new Date(Date.now() - 16_000).toISOString(),
        'X-PAM-Safety-Valid-Until': new Date(Date.now() - 1_000).toISOString() } }))
    const client = new ApiClient(fetcher)
    await client.request(path)
    await expect(client.request(path)).rejects.toThrow('INVALID_RESPONSE')
  })
  it('reuses an exact same-session body on 304 without parsing an empty response', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(ready()).mockResolvedValueOnce(new Response(null, { status: 304 }))
    const client = new ApiClient(fetcher)
    expect(await client.request('/api/v1/market-references/')).toEqual(snapshot)
    expect(await client.request('/api/v1/market-references/')).toEqual(snapshot)
    expect(fetcher.mock.calls[1][1].headers['If-None-Match']).toBe('"version1"')
  })
  it('does not share bodies across paths or after a session epoch change', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(ready()).mockResolvedValueOnce(ready())
      .mockResolvedValueOnce(new Response(null, { status: 304 }))
    const client = new ApiClient(fetcher)
    await client.request('/api/v1/market-references/')
    await client.request('/api/v1/gold/fund-pool/')
    expect(fetcher.mock.calls[1][1].headers['If-None-Match']).toBeUndefined()
    client.state.sessionEpoch++
    await expect(client.request('/api/v1/market-references/')).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    expect(fetcher.mock.calls[2][1].headers['If-None-Match']).toBeUndefined()
  })
  it('never caches command context or history even if a server sends an ETag', async () => {
    for (const path of ['/api/v1/finance/state/', '/api/v1/cash/calibration-context/', '/api/v1/history/']) {
      const fetcher = vi.fn().mockImplementation(async () => ready())
      const client = new ApiClient(fetcher)
      await client.request(path); await client.request(path)
      expect(fetcher.mock.calls[1]?.[1]?.headers['If-None-Match']).toBeUndefined()
    }
  })
  it('retains market validators but clears private validators across POST', async () => {
    const fetcher = vi.fn(async (path, init) => {
      if (path === '/auth/csrf/') return Response.json({ csrfToken: 'test-token' })
      return init.method === 'POST' ? Response.json({ saved: true }) : ready()
    })
    const client = new ApiClient(fetcher)
    const paths = ['/api/v1/equity/fund-pool/?offset=0', '/api/v1/goals/']
    for (const path of paths) await client.request(path)
    await client.request('/api/v1/manual/preview/', { method: 'POST' })
    for (const path of paths) await client.request(path)
    expect(fetcher.mock.calls.slice(-2).map(([, init]) => init.headers['If-None-Match']))
      .toEqual(['"version1"', undefined])
  })
  it('rejects a pre-write 304 and does not reuse it after a mutation', async () => {
    let resolve!: (response: Response) => void, count = 0
    const fetcher = vi.fn(async (path, init) => {
      if (path === '/auth/csrf/') return new Response(JSON.stringify({ csrfToken: 'test-token' }))
      if (init?.method === 'POST') return new Response(JSON.stringify({ saved: true }))
      count++
      return count === 2 ? await new Promise<Response>(done => { resolve = done }) : ready()
    })
    const client = new ApiClient(fetcher)
    await client.request('/api/v1/equity/')
    const pending = client.request('/api/v1/equity/')
    await client.request('/api/v1/manual/preview/', { method: 'POST' })
    resolve(new Response(null, { status: 304 }))
    await expect(pending).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    await client.request('/api/v1/equity/')
    expect(fetcher.mock.calls.at(-1)?.[1]?.headers).not.toHaveProperty('If-None-Match')
  })
})
