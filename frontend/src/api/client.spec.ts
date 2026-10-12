import { describe, expect, it, vi } from 'vitest'
import { ApiClient, ApiError, draftMemory } from './client'

function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), {
  status, headers: { 'Content-Type': 'application/json' },
}) }

describe('same-origin authentication and recoverable memory', () => {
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
