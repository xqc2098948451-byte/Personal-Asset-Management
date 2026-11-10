import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiClient } from './client'
import { problem } from '../features/read/resource'
afterEach(() => vi.useRealTimers())
describe('bounded reads without mutation retries', () => {
  it('ends a hanging GET, releases deduplication, and allows a successful explicit retry', async () => {
    vi.useFakeTimers()
    let attempts = 0, signal: AbortSignal | null | undefined
    const client = new ApiClient(async (_path, options) => {
      signal = options?.signal; attempts++
      if (attempts === 1) return new Promise<Response>(() => {})
      return new Response(JSON.stringify({ ok: true }))
    })
    const read = client.request('/api/v1/equity/')
    const rejection = expect(read).rejects.toMatchObject({ code: 'READ_TIMEOUT' })
    await vi.advanceTimersByTimeAsync(30_000); await rejection
    expect(signal?.aborted).toBe(true)
    await expect(client.request('/api/v1/equity/')).resolves.toEqual({ ok: true })
  })
  it('bounds response-body reading as well as waiting for response headers', async () => {
    vi.useFakeTimers()
    const client = new ApiClient(async () => ({ ok: true, status: 200, json: () => new Promise(() => {}) }) as Response)
    const result = client.request('/api/v1/system/health/')
    const rejection = expect(result).rejects.toMatchObject({ code: 'READ_TIMEOUT' })
    await vi.advanceTimersByTimeAsync(30_000); await rejection
  })
  it('shows a recoverable timeout explanation rather than an unknown server code', async () => {
    const { ApiError } = await import('./client')
    expect(problem(new ApiError(0, 'READ_TIMEOUT'))).toContain('超时')
  })
  it('does not time out or retry a possibly committed financial POST', async () => {
    vi.useFakeTimers()
    let writes = 0, complete!: (value: Response) => void, settled = false
    const client = new ApiClient(async (path, options) => {
      if (path === '/auth/csrf/') return new Response(JSON.stringify({ csrfToken: 'fixture' }))
      writes++; expect(options?.signal).toBeUndefined()
      return new Promise<Response>(resolve => { complete = resolve })
    })
    const write = client.request('/api/v1/cash/calibration/', { method: 'POST', body: {} }).then(value => { settled = true; return value })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(writes).toBe(1); expect(settled).toBe(false)
    complete(new Response(JSON.stringify({ saved: true })))
    await expect(write).resolves.toEqual({ saved: true })
  })
  it('ignores a late timeout response from an older session', async () => {
    vi.useFakeTimers()
    let complete!: (value: Response) => void
    const client = new ApiClient(async () => new Promise<Response>(resolve => { complete = resolve }))
    const read = client.request('/api/v1/cash/')
    const rejection = expect(read).rejects.toMatchObject({ code: 'READ_TIMEOUT' })
    await vi.advanceTimersByTimeAsync(30_000); await rejection
    client.state.sessionEpoch++; client.state.authenticated = true
    complete(new Response(JSON.stringify({ code: 'SESSION_EXPIRED' }), { status: 403 }))
    await vi.advanceTimersByTimeAsync(0)
    expect(client.state.authenticated).toBe(true); expect(client.state.sessionEpoch).toBe(1)
  })
})
