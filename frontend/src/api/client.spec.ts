import { describe, expect, it, vi } from 'vitest'
import { ApiClient, ApiError, draftMemory } from './client'
import * as lifecycle from './client'

function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), {
  status, headers: { 'Content-Type': 'application/json' },
}) }

describe('same-origin authentication and recoverable memory', () => {
  it('does not cache monitor responses with missing schema, display metadata or another account', async () => {
    const path = '/api/v1/system/monitor/runs/'
    const headers = { ETag: '"trace"' }
    const fetcher = vi.fn()
    const client = new ApiClient(fetcher)
    client.state.accountId = 1
    for (const value of [{ data: {} }, { schema_version: 'system-monitor-v1', display_snapshot: {} },
      { schema_version: 'system-monitor-v1', data: {} }]) {
      fetcher.mockResolvedValueOnce(new Response(JSON.stringify(value), { headers }))
      await client.request(path)
    }
    client.state.accountId = 2
    fetcher.mockResolvedValueOnce(new Response(null, { status: 304, headers }))
    await expect(client.request(path)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    for (const [, options] of fetcher.mock.calls) expect(options.headers['If-None-Match']).toBeUndefined()
  })
  it('reuses only matching monitor validators without display metadata', async () => {
    const path = '/api/v1/system/monitor/runs/?job_key=calendar-refresh'
    const body = { schema_version: 'system-monitor-v1', data: { runs: [] } }
    const headers = { ETag: '"trace"' }
    const fetcher = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify(body), { headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers: { ETag: '"other"' } }))
    const client = new ApiClient(fetcher)
    await client.request(path)
    expect(await client.request(path)).toEqual(body)
    expect(fetcher.mock.calls[1][1].headers['If-None-Match']).toBe('"trace"')
    await expect(client.request(path)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })
  it.each([2, 3])('isolates v%i timeline validators by account and requires the matching ETag', async version => {
    const path = `/api/v1/system/monitor/timeline/?v=${version}&window=24h`
    const body = { schema_version: `system-monitor-v${version}`, data: { buckets: [], requests: [] } }
    const headers = { ETag: '"timeline"' }
    const fetcher = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify(body), { headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers }))
      .mockResolvedValueOnce(new Response(null, { status: 304, headers: { ETag: '"other"' } }))
    const client = new ApiClient(fetcher)
    client.state.accountId = 1
    await client.request(path)
    expect(await client.request(path)).toEqual(body)
    expect(fetcher.mock.calls[1][1].headers['If-None-Match']).toBe('"timeline"')
    client.state.accountId = 2
    await expect(client.request(path)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    expect(fetcher.mock.calls[2][1].headers['If-None-Match']).toBeUndefined()
    client.state.accountId = 1
    await expect(client.request(path)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    expect(fetcher.mock.calls[3][1].headers['If-None-Match']).toBe('"timeline"')
  })
  it('coalesces identical in-flight reads and releases the entry after completion', async () => {
    let release!: (value: Response) => void
    const fetcher = vi.fn(() => new Promise<Response>(resolve => { release = resolve }))
    const client = new ApiClient(fetcher)
    const first = client.request('/api/v1/overview/'), second = client.request('/api/v1/overview/')
    expect(fetcher).toHaveBeenCalledTimes(1)
    release(response({ value: 'read' })); expect(await first).toEqual(await second)
    const third = client.request('/api/v1/overview/')
    expect(fetcher).toHaveBeenCalledTimes(2)
    release(response({ value: 'new' })); expect(await third).toEqual({ value: 'new' })
  })
  it('keeps an unresolved history mutation recoverable before allowing explicit logout', async () => {
    const pending = (lifecycle as unknown as { unresolvedMutations?: Set<string> }).unresolvedMutations
    const fetcher = vi.fn().mockResolvedValueOnce(response({ csrfToken: 'test-token' })).mockResolvedValueOnce(response({ authenticated: false }))
    const client = new ApiClient(fetcher)
    pending?.add('history-unresolved-correction-v1'); draftMemory.set('pending-fixture', { key: 'same-key' })
    try {
      await expect(client.logout()).rejects.toMatchObject({ code: 'UNRESOLVED_MUTATION' })
      expect(fetcher).not.toHaveBeenCalled(); expect(draftMemory.get('pending-fixture')).toEqual({ key: 'same-key' })
    } finally { pending?.clear(); draftMemory.clear() }
    await client.logout(); expect(client.state.authenticated).toBe(false)
  })
  it('allows only a validated idempotency key on explicit writes', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(response({ csrfToken: 'test-token' }))
      .mockResolvedValueOnce(response({ data: 'saved' }))
    const client = new ApiClient(fetcher)
    await client.request('/api/v1/strategies/', { method: 'POST', body: {}, idempotencyKey: 'fixture.029:request-1' })
    expect(fetcher.mock.calls[1][1].headers['Idempotency-Key']).toBe('fixture.029:request-1')
    for (const key of ['', 'bad\r\nHeader: value', 'x'.repeat(129), 'contains space']) {
      await expect(client.request('/api/v1/strategies/', { method: 'POST', idempotencyKey: key })).rejects.toThrow(TypeError)
    }
    await expect(client.request('/api/v1/strategies/', { idempotencyKey: 'GET-not-write' })).rejects.toThrow(TypeError)
    await expect(client.request('/api/v1/strategies/', { method: 'POST', idempotencyKey: 123 as unknown as string })).rejects.toThrow(TypeError)
    expect(fetcher).toHaveBeenCalledTimes(2)
  })
  it('bootstraps CSRF, rotates it after login and never replays rejected writes', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(response({ csrfToken: 'before' }))
      .mockResolvedValueOnce(response({ authenticated: true }))
      .mockResolvedValueOnce(response({ csrfToken: 'after' }))
      .mockResolvedValueOnce(response({ code: 'CSRF_FAILED' }, 403))
    const client = new ApiClient(fetcher)
    await client.login('owner', 'temporary-test-password')
    await expect(client.request('/auth/logout/', { method: 'POST', body: {} })).rejects.toMatchObject({ code: 'CSRF_FAILED' })
    expect(fetcher).toHaveBeenCalledTimes(4)
    expect(fetcher.mock.calls[1][1].headers['X-CSRFToken']).toBe('before')
    expect(fetcher.mock.calls[3][1].headers['X-CSRFToken']).toBe('after')
    for (const [, init] of fetcher.mock.calls) {
      expect(init.credentials).toBe('same-origin'); expect(init.cache).toBe('no-store')
      expect(init.redirect).toBe('error')
    }
  })
  it('retains current in-memory drafts on session expiry; ordinary 403 is not expiry', async () => {
    const expired = vi.fn()
    draftMemory.set('confirmation', { units: '12.5' })
    const client = new ApiClient(vi.fn().mockResolvedValueOnce(response({ code: 'PERMISSION_DENIED' }, 403))
      .mockResolvedValueOnce(response({ code: 'SESSION_EXPIRED' }, 403)), expired)
    await expect(client.request('/overview')).rejects.toBeInstanceOf(ApiError)
    expect(expired).not.toHaveBeenCalled()
    await expect(client.request('/overview')).rejects.toMatchObject({ code: 'SESSION_EXPIRED' })
    expect(expired).toHaveBeenCalledOnce()
    expect(draftMemory.get('confirmation')).toEqual({ units: '12.5' })
    draftMemory.clear()
  })

  it('invalidates the prior account draft and display cache when a session changes to another investor', async () => {
    const first = { authenticated: true, role: 'INVESTOR', account_id: 21 }
    const second = { authenticated: true, role: 'INVESTOR', account_id: 22 }
    const fetcher = vi.fn().mockResolvedValueOnce(response(first))
      .mockResolvedValueOnce(response({ code: 'SESSION_EXPIRED' }, 403))
      .mockResolvedValueOnce(response(first)).mockResolvedValueOnce(response(second))
    const client = new ApiClient(fetcher)
    await client.checkSession()
    draftMemory.set('fixture-investor-draft', { units: '12.5' })
    lifecycle.unresolvedMutations.add('fixture-investor-mutation')
    try {
      expect(await client.checkSession()).toBe(false)
      expect(await client.checkSession()).toBe(true)
      expect(draftMemory.get('fixture-investor-draft')).toEqual({ units: '12.5' })
      expect(lifecycle.unresolvedMutations.has('fixture-investor-mutation')).toBe(true)
      const oldVersion = client.readVersion
      expect(await client.checkSession()).toBe(true)
      expect(client.readVersion).not.toBe(oldVersion)
      expect(draftMemory.has('fixture-investor-draft')).toBe(false)
      expect(lifecycle.unresolvedMutations.has('fixture-investor-mutation')).toBe(false)
    } finally {
      draftMemory.clear()
      lifecycle.unresolvedMutations.clear()
    }
  })

  it('binds formal API reads and writes to the verified account and clears mismatched sessions', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(response({ authenticated: true, role: 'INVESTOR', account_id: 21 }))
      .mockResolvedValueOnce(response({ value: 'fixture read' }))
      .mockResolvedValueOnce(response({ csrfToken: 'fixture-csrf' }))
      .mockResolvedValueOnce(response({ code: 'ACCOUNT_SESSION_CHANGED' }, 409))
    const client = new ApiClient(fetcher)
    await client.checkSession()
    draftMemory.set('fixture-investor-draft', { units: '12.5' })
    try {
      await client.request('/api/v1/overview/')
      await expect(client.request('/api/v1/strategies/', { method: 'POST', body: {} }))
        .rejects.toMatchObject({ code: 'ACCOUNT_SESSION_CHANGED' })
      expect(fetcher.mock.calls.map(([, init]) => init.headers['X-PAM-Account-ID'])).toEqual([undefined, '21', undefined, '21'])
      expect(client.state.authenticated).toBe(false)
      expect(draftMemory.has('fixture-investor-draft')).toBe(false)
      await expect(client.request('/api/v1/overview/')).rejects.toMatchObject({ code: 'AUTH_REQUIRED' })
      expect(fetcher).toHaveBeenCalledTimes(4)
    } finally {
      draftMemory.clear()
    }
  })

  it('rejects a write whose verified account changed while CSRF was being fetched', async () => {
    let releaseCsrf!: (value: Response) => void
    const csrf = new Promise<Response>(resolve => { releaseCsrf = resolve })
    const fetcher = vi.fn().mockResolvedValueOnce(response({ authenticated: true, role: 'INVESTOR', account_id: 21 }))
      .mockReturnValueOnce(csrf)
      .mockResolvedValueOnce(response({ authenticated: true, role: 'INVESTOR', account_id: 22 }))
      .mockResolvedValueOnce(response({ id: 1 }))
    const client = new ApiClient(fetcher)
    await client.checkSession()
    const eventualWrite = expect(client.request('/api/v1/strategies/', { method: 'POST', body: {} }))
      .rejects.toMatchObject({ code: 'ACCOUNT_SESSION_CHANGED' })
    await client.checkSession()
    releaseCsrf(response({ csrfToken: 'fixture-csrf' }))
    await eventualWrite
    expect(fetcher.mock.calls.map(([path]) => path)).toEqual(['/auth/session/', '/auth/csrf/', '/auth/session/'])
  })

  it('rejects external URLs and malformed auth responses without accepting a session', async () => {
    const fetcher = vi.fn().mockResolvedValue(response({ authenticated: false }))
    const client = new ApiClient(fetcher)
    for (const path of ['https://example.com', '//example.com', '/\\example.com']) {
      await expect(client.request(path)).rejects.toThrow()
    }
    expect(fetcher).not.toHaveBeenCalled()
    expect(await client.checkSession()).toBe(false)
  })
})
