import { reactive } from 'vue'

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly code: string,
    public readonly requestId: string | null = null) {
    super(code)
    this.name = 'ApiError'
  }
}

/** Drafts live only in this tab's memory; expiry must not discard unsaved work. */
export const draftMemory = new Map<string, unknown>()
/** A sent financial mutation with an unknown result must retain its exact retry request. */
export const unresolvedMutations = reactive(new Set<string>())
const expiredCodes = new Set(['AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED'])
type RequestOptions = { method?: 'GET' | 'POST'; body?: unknown; idempotencyKey?: string }
function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : {}
}

export class ApiClient {
  readonly state = reactive({ authenticated: null as boolean | null, expired: false, sessionEpoch: 0 })
  private csrfToken: string | null = null
  private lastUsername: string | null = null
  private reads = new Map<string, Promise<unknown>>()
  private readEpoch = 0
  /** Decoded display caches must also invalidate reads taken during a write. */
  get readVersion(): string { return `${this.state.sessionEpoch}:${this.readEpoch}` }

  constructor(private readonly fetcher: typeof fetch = (...args) => fetch(...args),
    private readonly expired: () => void = () => {}) {}

  async request<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
    if (!/^\/(?!\/)[a-zA-Z0-9_/-]+(?:\?[^\\#\r\n]*)?$/.test(path) || path.includes('..')) {
      throw new TypeError('An explicit same-origin API path is required.')
    }
    const method = options.method ?? 'GET'
    if (method === 'GET' && options.body !== undefined) throw new TypeError('GET cannot contain a write body.')
    if (options.idempotencyKey !== undefined && (method !== 'POST'
        || typeof options.idempotencyKey !== 'string'
        || !/^[A-Za-z0-9._:-]{1,128}$/.test(options.idempotencyKey))) {
      throw new TypeError('A validated write idempotency key is required.')
    }
    if (method === 'POST') {
      this.readEpoch++; this.reads.clear()
      try { return await this.send<T>(path, options) }
      finally { this.readEpoch++; this.reads.clear() }
    }
    const key = `${this.state.sessionEpoch}:${this.readEpoch}:${path}`
    const existing = this.reads.get(key)
    if (existing) return existing as Promise<T>
    const pending = this.send<T>(path, options)
    this.reads.set(key, pending)
    try { return await pending } finally { if (this.reads.get(key) === pending) this.reads.delete(key) }
  }

  private async send<T>(path: string, options: RequestOptions): Promise<T> {
    const method = options.method ?? 'GET'
    const headers: Record<string, string> = { Accept: 'application/json' }
    if (options.idempotencyKey !== undefined) headers['Idempotency-Key'] = options.idempotencyKey
    if (method === 'POST') {
      if (!this.csrfToken) {
        const csrf = record(await this.request('/auth/csrf/'))
        if (typeof csrf.csrfToken !== 'string' || !csrf.csrfToken || csrf.csrfToken.length > 128) {
          throw new ApiError(0, 'INVALID_RESPONSE')
        }
        this.csrfToken = csrf.csrfToken
      }
      headers['X-CSRFToken'] = this.csrfToken
      headers['Content-Type'] = 'application/json'
    }
    const controller = method === 'GET' ? new AbortController() : null
    const session = this.state.sessionEpoch
    let timedOut = false
    const read = async () => {
      const response = await this.fetcher(path, { method, headers, credentials: 'same-origin',
        cache: 'no-store', redirect: 'error', signal: controller?.signal,
        body: method === 'POST' ? JSON.stringify(options.body ?? {}) : undefined })
      let value: unknown
      try { value = await response.json() } catch { throw new ApiError(response.status, 'INVALID_RESPONSE') }
      if (timedOut) throw new ApiError(0, 'READ_TIMEOUT')
      if (!response.ok) {
        const details = record(value)
        const code = typeof details.code === 'string' && details.code.length <= 128 ? details.code : 'REQUEST_REJECTED'
        if (response.status === 403 && code === 'CSRF_FAILED') this.csrfToken = null
        if (response.status === 403 && expiredCodes.has(code) && session === this.state.sessionEpoch) {
          this.state.sessionEpoch += 1
          this.state.authenticated = false; this.state.expired = code === 'SESSION_EXPIRED'
          this.csrfToken = null; this.expired()
        }
        throw new ApiError(response.status, code, typeof details.request_id === 'string' ? details.request_id : null)
      }
      return value as T
    }
    // A financial POST may have committed even if its response is lost. Preserve
    // its existing recovery contract; only display GETs have this deadline.
    if (!controller) return read()
    let timer: ReturnType<typeof setTimeout> | undefined
    const timeout = new Promise<never>((_, reject) => {
      timer = setTimeout(() => { timedOut = true; reject(new ApiError(0, 'READ_TIMEOUT')); controller.abort() }, 30_000)
    })
    try { return await Promise.race([read(), timeout]) }
    finally { clearTimeout(timer) }
  }

  async checkSession(): Promise<boolean> {
    try {
      const result = record(await this.request('/auth/session/'))
      if (typeof result.authenticated !== 'boolean') throw new ApiError(0, 'INVALID_RESPONSE')
      this.state.authenticated = result.authenticated
      return result.authenticated
    } catch (error) {
      if (error instanceof ApiError && expiredCodes.has(error.code)) return false
      throw error
    }
  }

  async login(username: string, password: string): Promise<void> {
    const result = record(await this.request('/auth/login/', { method: 'POST', body: { username, password } }))
    this.csrfToken = null // Django rotates the secret on successful login.
    if (result.authenticated !== true) throw new ApiError(0, 'INVALID_RESPONSE')
    if (this.lastUsername !== null && this.lastUsername !== username) draftMemory.clear()
    this.lastUsername = username
    this.state.sessionEpoch += 1
    this.state.authenticated = true; this.state.expired = false
  }

  async logout(): Promise<void> {
    if (unresolvedMutations.size) throw new ApiError(409, 'UNRESOLVED_MUTATION')
    const result = record(await this.request('/auth/logout/', { method: 'POST' }))
    if (result.authenticated !== false) throw new ApiError(0, 'INVALID_RESPONSE')
    this.state.sessionEpoch += 1
    this.state.authenticated = false; this.state.expired = false
    this.csrfToken = null; draftMemory.clear()
  }
}

export const api = new ApiClient()
