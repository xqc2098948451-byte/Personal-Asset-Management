import { Capacitor, CapacitorHttp } from '@capacitor/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiClient } from './client'

vi.mock('@capacitor/core', () => ({
  Capacitor: { isNativePlatform: vi.fn() },
  CapacitorHttp: { request: vi.fn() },
}))

const request = vi.mocked(CapacitorHttp.request)
const origin = 'https://pam.example.test:8443'

function reply(data: unknown, status = 200, headers = {}) {
  return { status, headers, data, url: origin }
}

beforeEach(() => {
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true)
  vi.stubEnv('VITE_API_ORIGIN', origin + '/')
})
afterEach(() => {
  vi.resetAllMocks()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe('Capacitor API transport', () => {
  it('keeps the native CSRF bootstrap and rotated token on the configured same-origin HTTPS session', async () => {
    request.mockResolvedValueOnce(reply({ csrfToken: 'before' }))
      .mockResolvedValueOnce(reply({ authenticated: true }))
      .mockResolvedValueOnce(reply({ authenticated: true, role: 'INVESTOR', account_id: 15 }))
      .mockResolvedValueOnce(reply({ csrfToken: 'after' }))
      .mockResolvedValueOnce(reply({ data: 'saved' }))
    const client = new ApiClient()

    await client.login('fixture', 'test-password')
    await expect(client.checkSession()).resolves.toBe(true)
    await expect(client.request('/api/v1/strategies/', {
      method: 'POST', body: { value: 15 }, idempotencyKey: 'fixture-write',
    })).resolves.toEqual({ data: 'saved' })

    expect(request).toHaveBeenNthCalledWith(1, expect.objectContaining({
      url: origin + '/auth/csrf/', method: 'GET', disableRedirects: true,
    }))
    expect(request).toHaveBeenNthCalledWith(2, expect.objectContaining({
      url: origin + '/auth/login/', method: 'POST', disableRedirects: true,
      headers: expect.objectContaining({ Origin: origin, Referer: origin + '/', 'X-CSRFToken': 'before' }),
      data: JSON.stringify({ username: 'fixture', password: 'test-password' }),
    }))
    expect(request.mock.calls[3][0].url).toBe(origin + '/auth/csrf/')
    expect(request).toHaveBeenNthCalledWith(5, expect.objectContaining({
      url: origin + '/api/v1/strategies/',
      headers: expect.objectContaining({
        Origin: origin, Referer: origin + '/', 'X-CSRFToken': 'after',
        'Content-Type': 'application/json', 'X-PAM-Account-ID': '15', 'Idempotency-Key': 'fixture-write',
      }),
      data: '{"value":15}',
    }))
  })

  it('keeps conditional reads and handles native API errors through the shared response path', async () => {
    const snapshot = { display_snapshot: { id: 42 } }
    request.mockResolvedValueOnce(reply(snapshot, 200, { etag: '"native"' }))
      .mockResolvedValueOnce(reply('', 304))
      .mockResolvedValueOnce(reply({ error: { code: 'SESSION_EXPIRED', request_id: 'native-1' } }, 403))
    const expired = vi.fn()
    const client = new ApiClient(undefined, expired)
    const path = '/api/v1/overview/?filter=a%20b'

    await expect(client.request(path)).resolves.toEqual(snapshot)
    await expect(client.request(path)).resolves.toEqual(snapshot)
    expect(request).toHaveBeenNthCalledWith(2, expect.objectContaining({
      url: origin + path, headers: expect.objectContaining({ 'If-None-Match': '"native"' }),
    }))
    await expect(client.request('/auth/session/')).rejects.toMatchObject({
      status: 403, code: 'SESSION_EXPIRED', requestId: 'native-1',
    })
    expect(expired).toHaveBeenCalledOnce()
  })

  it('rejects absolute or protocol-relative callers and invalid backend origins before using the bridge', async () => {
    const client = new ApiClient()
    for (const path of [origin + '/auth/session/', '//example.test/auth/session/', '/api/../auth/']) {
      await expect(client.request(path)).rejects.toThrow(TypeError)
    }
    for (const invalid of ['', 'http://pam.example.test', origin + '/path', origin + '?q=1', 'https://user@pam.example.test']) {
      vi.stubEnv('VITE_API_ORIGIN', invalid)
      await expect(client.request('/auth/session/')).rejects.toMatchObject({ code: 'INVALID_API_ORIGIN' })
    }
    expect(request).not.toHaveBeenCalled()
  })

  it('does not treat a native redirect as an API result', async () => {
    request.mockResolvedValueOnce(reply({ authenticated: true }, 307, { location: 'https://elsewhere.test/' }))
    await expect(new ApiClient().request('/auth/session/')).rejects.toThrow('Unexpected API redirect')
    expect(request).toHaveBeenCalledOnce()
  })

  it('keeps the Web on relative same-origin fetch even with a configured native origin', async () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false)
    const fetcher = vi.fn().mockResolvedValue(new Response('{"authenticated":false}'))
    vi.stubGlobal('fetch', fetcher)
    await expect(new ApiClient().checkSession()).resolves.toBe(false)
    expect(fetcher).toHaveBeenCalledWith('/auth/session/', expect.objectContaining({ credentials: 'same-origin' }))
    expect(request).not.toHaveBeenCalled()
  })
})

describe('statement PDF preview', () => {
  const path = '/api/v1/fund-statements/preview/'
  const csrf = { csrfToken: 'preview' }
  const common = { Accept: 'application/json', 'Cache-Control': 'no-store', 'X-CSRFToken': 'preview',
    'X-PAM-Account-ID': '15' }

  it('posts the unmodified binary file with same-origin credentials on Web', async () => {
    const fetcher = vi.fn().mockResolvedValueOnce(Response.json(csrf)).mockResolvedValueOnce(Response.json({ ok: true }))
    const client = new ApiClient(fetcher)
    client.state.accountId = 15
    const file = new Blob(['%PDF-1.7'])
    await expect(client.uploadPdf(path, file)).resolves.toEqual({ ok: true })
    expect(fetcher).toHaveBeenNthCalledWith(1, '/auth/csrf/', expect.objectContaining({ method: 'GET' }))
    expect(fetcher).toHaveBeenNthCalledWith(2, path, expect.objectContaining({
      method: 'POST', headers: { ...common, 'Content-Type': 'application/pdf', 'X-PAM-Statement-Channel': 'PDF_UPLOAD' },
      credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    }))
    expect(fetcher.mock.calls[1][1].body).toBe(file)
    expect(request).not.toHaveBeenCalled()
  })

  it.each(['text/csv', 'application/csv', ''])('posts CSV bytes on Web with MIME %s', async type => {
    const fetcher = vi.fn().mockResolvedValueOnce(Response.json(csrf)).mockResolvedValueOnce(Response.json({ ok: true }))
    const client = new ApiClient(fetcher)
    client.state.accountId = 15
    const file = new File(['record_type,fund_code'], type ? 'data' : 'data.CSV', { type })
    await client.uploadPdf(path, file)
    expect(fetcher.mock.calls[1][1].headers['Content-Type']).toBe('text/csv')
    expect(fetcher.mock.calls[1][1].body).toBe(file)
  })

  it('encodes large native files without interior padding or a data URL', async () => {
    request.mockResolvedValueOnce(reply(csrf)).mockResolvedValueOnce(reply({ ok: true }))
    const client = new ApiClient()
    client.state.accountId = 15
    const bytes = new Uint8Array(262144).fill(255)
    bytes[0] = 251
    await client.uploadPdf(path, new Blob([bytes]), { channel: 'WECHAT_DOWNLOAD' })
    expect(request).toHaveBeenNthCalledWith(2, expect.objectContaining({
      url: origin + path, method: 'POST', disableRedirects: true,
      headers: { ...common, 'Content-Type': 'application/x-pam-pdf-base64', 'X-PAM-Statement-Channel': 'WECHAT_DOWNLOAD',
        Origin: origin, Referer: origin + '/' },
      data: btoa('\xfb' + '\xff'.repeat(bytes.length - 1)),
    }))
  })

  it('rejects unsafe paths, empty and oversized files before requesting CSRF', async () => {
    const client = new ApiClient()
    await expect(client.uploadPdf('//other.test/', new Blob(['x']))).rejects.toThrow(TypeError)
    await expect(client.uploadPdf(path, new Blob())).rejects.toMatchObject({ code: 'INVALID_PDF' })
    await expect(client.uploadPdf(path, new Blob([new Uint8Array(10 * 1024 * 1024 + 1)])))
      .rejects.toMatchObject({ status: 413, code: 'STATEMENT_TOO_LARGE' })
    expect(request).not.toHaveBeenCalled()
  })

  it('blocks a changed account before sending, and rejects a late response', async () => {
    const client = new ApiClient()
    client.state.accountId = 15
    request.mockImplementationOnce(async () => { client.state.accountId = 16; return reply(csrf) })
    await expect(client.uploadPdf(path, new Blob(['x']))).rejects.toMatchObject({ code: 'ACCOUNT_SESSION_CHANGED' })
    expect(request).toHaveBeenCalledOnce()
    request.mockResolvedValueOnce(reply(csrf)).mockImplementationOnce(async () => {
      client.state.sessionEpoch++
      return reply({ ok: true })
    })
    await expect(client.uploadPdf(path, new Blob(['x']))).rejects.toMatchObject({ code: 'ACCOUNT_SESSION_CHANGED' })
  })

  it('renews rejected CSRF tokens and follows the shared session expiry handler', async () => {
    const expired = vi.fn(), client = new ApiClient(undefined, expired)
    request.mockResolvedValueOnce(reply(csrf)).mockResolvedValueOnce(reply({ code: 'CSRF_FAILED' }, 403))
      .mockResolvedValueOnce(reply({ csrfToken: 'renewed' }))
      .mockResolvedValueOnce(reply({ error: { code: 'SESSION_EXPIRED', request_id: 'test' } }, 403))
    await expect(client.uploadPdf(path, new Blob(['x']))).rejects.toMatchObject({ code: 'CSRF_FAILED' })
    await expect(client.uploadPdf(path, new Blob(['x']))).rejects.toMatchObject({ code: 'SESSION_EXPIRED', requestId: 'test' })
    expect(request.mock.calls[3][0].headers?.['X-CSRFToken']).toBe('renewed')
    expect(expired).toHaveBeenCalledOnce()
  })
})
