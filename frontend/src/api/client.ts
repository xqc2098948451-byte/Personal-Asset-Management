import { reactive } from 'vue'
import { Capacitor, CapacitorHttp } from '@capacitor/core'

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly code: string,
    public readonly requestId: string | null = null, public readonly details?: Readonly<Record<string, unknown>>) {
    super(code)
    this.name = 'ApiError'
  }
}

/** Drafts live only in this tab's memory; expiry must not discard unsaved work. */
export const draftMemory = new Map<string, unknown>()
/** A sent financial mutation with an unknown result must retain its exact retry request. */
export const unresolvedMutations = reactive(new Set<string>())
const expiredCodes = new Set(['AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED'])
type SessionRole = 'ACCOUNT_ADMIN' | 'INVESTOR'
type RequestOptions = { method?: 'GET' | 'POST'; body?: unknown; idempotencyKey?: string }
export type StatementChannel = 'PDF_UPLOAD' | 'WECHAT_DOWNLOAD' | 'EML_ATTACHMENT'
type ApiResponse = Pick<Response, 'status' | 'ok' | 'headers' | 'json' | 'text'>
const lineagePath = '/api/v1/system/monitor/lineage/'
const readTimeout = 30_000

// Some market responses include owner bindings. Revalidate within this session only.
const marketPaths = new Set([
  'equity/fund-pool', 'equity/fund-returns', 'equity/dividend-research', 'equity/dividend-returns',
  'gold/fund-pool', 'fund-fees', 'fund-product-summary', 'market-references', 'calendars',
  'bonds/market-data', 'bonds/quotes',
].map(route => '/api/v1/' + route + '/'))

function validatePath(path: string) {
  if (!/^\/(?!\/)[a-zA-Z0-9_/-]+(?:\?[^\\#\r\n]*)?$/.test(path) || path.includes('..')) {
    throw new TypeError('An explicit same-origin API path is required.')
  }
}

async function pdfBase64(file: Blob) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  // Complete triples keep padding out of the middle of the encoded stream.
  const chunk = 3 * 8192
  const parts: string[] = []
  for (let offset = 0; offset < bytes.length; offset += chunk) {
    parts.push(btoa(String.fromCharCode(...bytes.subarray(offset, offset + chunk))))
  }
  return parts.join('')
}

export function nativeApiOrigin(): string {
  const value = (import.meta.env.VITE_API_ORIGIN as string | undefined)?.trim() ?? ''
  const url = URL.canParse(value) ? new URL(value) : null
  if (!url || !/^https:\/\/[^/\\?#]+\/?$/i.test(value) || url.username || url.password) {
    throw new ApiError(0, 'INVALID_API_ORIGIN')
  }
  return url.origin
}

async function nativeRequest(path: string, method: 'GET' | 'POST', headers: Record<string, string>,
  body?: string): Promise<ApiResponse> {
  const origin = nativeApiOrigin()
  const response = await CapacitorHttp.request({
    url: origin + path,
    method,
    headers: { ...headers, 'Cache-Control': 'no-store',
      ...(method === 'POST' ? { Origin: origin, Referer: origin + '/' } : {}),
    },
    data: body,
    disableRedirects: true,
    ...(method === 'GET' ? { connectTimeout: readTimeout, readTimeout } : {}),
  })
  const { status, data } = response
  if (status >= 300 && status < 400 && status !== 304) throw new TypeError('Unexpected API redirect.')
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: new Headers(response.headers),
    // Android decodes JSON content types itself and returns raw text for other responses.
    json: async () => typeof data === 'string' ? JSON.parse(data) : data,
    text: async () => typeof data === 'string' ? data : '',
  }
}

function optionalRecord(value: unknown): Record<string, unknown> | undefined {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : undefined
}
const record = (value: unknown) => optionalRecord(value) ?? {}

function monitorSchema(version: unknown) {
  return version === 'system-monitor-v1' || version === 'system-monitor-v2' || version === 'system-monitor-v3'
    || version === 'system-lineage-v1'
}

export class ApiClient {
  readonly state = reactive({
    authenticated: null as boolean | null, role: null as SessionRole | null, accountId: null as number | null,
    expired: false, accountChanged: false, sessionEpoch: 0,
  })
  private csrfToken: string | null = null
  private lastUsername: string | null = null
  private lastAccountId: number | null = null
  private reads = new Map<string, Promise<unknown>>()
  private conditional = new Map<string, { etag: string | null; collectors: string | null; json: string; size: number }>()
  private readEpoch = 0
  /** Decoded display caches must also invalidate reads taken during a write. */
  get readVersion(): string { return `${this.state.sessionEpoch}:${this.readEpoch}` }

  constructor(private readonly fetcher?: typeof fetch,
    private readonly expired: () => void = () => {}) {}

  private invalidateAccountReads() {
    this.readEpoch++
    this.reads.clear()
    for (const key of this.conditional.keys()) {
      if (!key.startsWith('market:')) this.conditional.delete(key)
    }
  }

  private forgetAccountData() {
    draftMemory.clear()
    unresolvedMutations.clear()
    this.state.sessionEpoch += 1
    this.reads.clear()
    this.conditional.clear()
    this.csrfToken = null
    this.lastUsername = null
  }

  async request<T = unknown>(path: string, options: RequestOptions = {}): Promise<T> {
    validatePath(path)
    const method = options.method ?? 'GET'
    if (method === 'GET' && options.body !== undefined) throw new TypeError('GET cannot contain a write body.')
    if (options.idempotencyKey !== undefined && (method !== 'POST'
        || typeof options.idempotencyKey !== 'string'
        || !/^[A-Za-z0-9._:-]{1,128}$/.test(options.idempotencyKey))) {
      throw new TypeError('A validated write idempotency key is required.')
    }
    if (method === 'POST') {
      this.invalidateAccountReads()
      try { return await this.send<T>(path, options) }
      finally { this.invalidateAccountReads() }
    }
    const key = `${this.readVersion}:${this.state.accountId}:${path}`
    const existing = this.reads.get(key)
    if (existing) return existing as Promise<T>
    const pending = this.send<T>(path, options)
    this.reads.set(key, pending)
    try { return await pending } finally { if (this.reads.get(key) === pending) this.reads.delete(key) }
  }

  async uploadPdf<T = unknown>(path: string, file: Blob, options: { channel?: StatementChannel } = {}): Promise<T> {
    validatePath(path)
    if (!file.size) throw new ApiError(400, 'INVALID_PDF')
    if (file.size > 10 * 1024 * 1024) throw new ApiError(413, 'STATEMENT_TOO_LARGE')
    // Read-only preview. Never put the file or response into the read cache.
    return this.send<T>(path, { method: 'POST' }, { file, channel: options.channel ?? 'PDF_UPLOAD' })
  }

  private async send<T>(path: string, options: RequestOptions, pdf?: { file: Blob; channel: StatementChannel }): Promise<T> {
    const method = options.method ?? 'GET'
    const csvExport = method === 'GET' && path.startsWith(lineagePath + '?')
      && new URLSearchParams(path.slice(lineagePath.length)).get('export') === 'csv'
    const headers: Record<string, string> = { Accept: csvExport ? 'text/csv' : 'application/json' }
    const session = this.state.sessionEpoch
    const isApiRequest = path.startsWith('/api/v1/')
    const accountId = isApiRequest ? this.state.accountId : null
    const disclosures = path.split('?')[0] === '/api/v1/equity/portfolio-disclosures/'
    const assertSession = () => {
      if ((accountId !== null || pdf || disclosures) && (session !== this.state.sessionEpoch
          || ((pdf || disclosures) && isApiRequest && accountId !== this.state.accountId))) {
        throw new ApiError(409, 'ACCOUNT_SESSION_CHANGED')
      }
    }
    if (isApiRequest && this.lastAccountId !== null && accountId === null) throw new ApiError(403, 'AUTH_REQUIRED')
    if (accountId !== null) headers['X-PAM-Account-ID'] = String(accountId)
    if (options.idempotencyKey !== undefined) headers['Idempotency-Key'] = options.idempotencyKey
    if (method === 'POST') {
      if (!this.csrfToken) {
        const csrf = record(await this.request('/auth/csrf/'))
        assertSession()
        if (typeof csrf.csrfToken !== 'string' || !csrf.csrfToken || csrf.csrfToken.length > 128) {
          throw new ApiError(0, 'INVALID_RESPONSE')
        }
        this.csrfToken = csrf.csrfToken
      }
      headers['X-CSRFToken'] = this.csrfToken
      headers['Content-Type'] = 'application/json'
    }
    const controller = method === 'GET' ? new AbortController() : null
    const version = this.readVersion
    const monitor = path.startsWith('/api/v1/system/monitor/')
    const cacheKey = marketPaths.has(path.split('?')[0]!)
      ? `market:${this.state.sessionEpoch}:${accountId}:${path}`
      : monitor || disclosures ? `${version}:${accountId}:${path}` : `${version}:${path}`
    const mayCache = method === 'GET' && isApiRequest && !csvExport
      && !/\/(?:history|auth|admin)\//.test(path)
      && !/\/(?:state|context|command-context|calibration-context|trial)\//.test(path)
    const prior = mayCache ? this.conditional.get(cacheKey) : undefined
    const health = path === '/api/v1/system/health/'
    if (prior?.etag) headers['If-None-Match'] = prior.etag
    if (prior?.collectors) headers['X-PAM-Collectors'] = prior.collectors
    let timedOut = false
    const read = async () => {
      const native = !this.fetcher && Capacitor.isNativePlatform()
      let body: string | undefined
      if (pdf) {
        headers['Cache-Control'] = 'no-store'
        headers['X-PAM-Statement-Channel'] = pdf.channel
        const { file } = pdf
        const csv = !native && (file.type === 'text/csv' || file.type === 'application/csv' ||
          (file instanceof File && /\.csv$/i.test(file.name)))
        headers['Content-Type'] = native ? 'application/x-pam-pdf-base64' : csv ? 'text/csv' : 'application/pdf'
        if (native) body = await pdfBase64(pdf.file)
        assertSession()
      } else if (method === 'POST') body = JSON.stringify(options.body ?? {})
      const response = native
        ? await nativeRequest(path, method, headers, body)
        : await (this.fetcher ?? fetch)(path, { method, headers, credentials: 'same-origin',
          cache: 'no-store', redirect: 'error', signal: controller?.signal, body: pdf?.file ?? body })
      if (response.status === 304) {
        if (!prior || timedOut || version !== this.readVersion) throw new ApiError(304, 'INVALID_RESPONSE')
        const cached = JSON.parse(prior.json) as unknown
        if ((monitor || disclosures) && (!prior.etag || response.headers.get('ETag') !== prior.etag
            || (monitor && !monitorSchema(record(cached).schema_version)) || accountId !== this.state.accountId)) {
          this.conditional.delete(cacheKey)
          throw new ApiError(304, 'INVALID_RESPONSE')
        }
        if (health) {
          const meta = record(record(cached).display_snapshot)
          const observation = record(record(record(cached).data).runtime_observation)
          const checked = response.headers.get('X-PAM-Safety-Checked-At') ?? ''
          const until = response.headers.get('X-PAM-Safety-Valid-Until') ?? ''
          const now = Date.now()
          if (!prior.etag || response.headers.get('ETag') !== prior.etag || meta.state !== 'CURRENT'
              || observation.stop_requested !== false || observation.status === 'STOP_REQUIRED'
              || observation.status === 'STOP_REQUESTED' || observation.reason
              || !(Date.parse(String(meta.valid_until)) > now && Date.parse(checked) <= now && now < Date.parse(until)
                && Date.parse(until) - Date.parse(checked) <= 15_000)) {
            this.conditional.delete(cacheKey)
            throw new ApiError(304, 'INVALID_RESPONSE')
          }
          Object.assign(meta, { safety_checked_at: checked, safety_valid_until: until })
        }
        return cached as T
      }
      if (csvExport && response.ok) {
        if (!/^text\/csv(?:;|$)/i.test(response.headers.get('Content-Type') ?? '')) throw new ApiError(0, 'INVALID_RESPONSE')
        const csv = await response.text()
        assertSession()
        if (!csv || timedOut || version !== this.readVersion) throw new ApiError(0, 'INVALID_RESPONSE')
        return new Blob(['\uFEFF', csv.replace(/^\uFEFF/, '')], { type: 'text/csv;charset=utf-8' }) as T
      }
      let value: unknown
      let wire: string | undefined
      try {
        if (mayCache && response instanceof Response && response.headers.has('ETag')) {
          wire = await response.text()
          value = JSON.parse(wire)
        } else value = await response.json()
      } catch { throw new ApiError(response.status, 'INVALID_RESPONSE') }
      if (timedOut) throw new ApiError(0, 'READ_TIMEOUT')
      if (pdf) assertSession()
      if (!response.ok) {
        const responseBody = record(value), error = record(responseBody.error)
        const code = [error.code, responseBody.code]
          .find((code): code is string => typeof code === 'string' && code.length > 0 && code.length <= 128) ?? 'REQUEST_REJECTED'
        const requestId = typeof error.request_id === 'string' ? error.request_id
          : typeof responseBody.request_id === 'string' ? responseBody.request_id : null
        if (response.status === 403 && code === 'CSRF_FAILED') this.csrfToken = null
        if (response.status === 409 && code === 'ACCOUNT_SESSION_CHANGED' && accountId !== null && session === this.state.sessionEpoch) {
          this.forgetAccountData()
          this.state.role = null
          this.state.accountId = null
          this.state.accountChanged = true
          this.state.expired = false
          this.state.authenticated = false
        }
        if (response.status === 403 && expiredCodes.has(code) && session === this.state.sessionEpoch) {
          this.state.sessionEpoch += 1
          this.state.role = null
          this.state.accountId = null
          this.state.authenticated = false; this.state.expired = code === 'SESSION_EXPIRED'
          this.conditional.clear()
          this.csrfToken = null; this.expired()
        }
        throw new ApiError(response.status, code, requestId, optionalRecord(error.details) ?? optionalRecord(responseBody.details))
      }
      assertSession()
      const collectors = health ? response.headers.get('X-PAM-Collectors') : null
      const payload = record(value)
      if (health && payload.collectors_ref !== undefined) {
        const previous = record(record(prior && JSON.parse(prior.json)).data).collectors
        if (!collectors || collectors !== prior?.collectors || collectors !== payload.collectors_ref
            || !previous || version !== this.readVersion) {
          this.conditional.delete(cacheKey)
          throw new ApiError(0, 'INVALID_RESPONSE')
        }
        record(payload.data).collectors = previous
        wire = undefined
        delete payload.collectors_ref
      }
      const etag = response.headers.get('ETag')
      if ((monitor || disclosures) && prior === this.conditional.get(cacheKey)) this.conditional.delete(cacheKey)
      if (mayCache && (!etag || etag.length <= 128)
          && (disclosures ? etag && !/\bno-store\b/i.test(response.headers.get('Cache-Control') ?? '')
            : monitor ? etag && monitorSchema(payload.schema_version) && !('display_snapshot' in payload)
            : (etag && payload.display_snapshot) || (collectors && /^[a-f0-9]{64}$/.test(collectors) && record(payload.data).collectors))
          && version === this.readVersion && !timedOut) {
        const json = wire ?? JSON.stringify(value)
        const size = json.length * 2
        this.conditional.delete(cacheKey)
        if (size <= 8 * 1024 * 1024) this.conditional.set(cacheKey, { etag, collectors, json, size })
        while (this.conditional.size > 80 || [...this.conditional.values()].reduce((sum, entry) => sum + entry.size, 0) > 8 * 1024 * 1024) {
          this.conditional.delete(this.conditional.keys().next().value!)
        }
      }
      return value as T
    }
    // A financial POST may have committed even if its response is lost. Preserve
    // its existing recovery contract; only display GETs have this deadline.
    if (!controller) return read()
    let timer: ReturnType<typeof setTimeout> | undefined
    const timeout = new Promise<never>((_, reject) => {
      timer = setTimeout(() => { timedOut = true; reject(new ApiError(0, 'READ_TIMEOUT')); controller.abort() }, readTimeout)
    })
    try { return await Promise.race([read(), timeout]) }
    finally { clearTimeout(timer) }
  }

  async checkSession(): Promise<boolean> {
    const session = this.state.sessionEpoch
    try {
      const { authenticated, role, account_id } = record(await this.request('/auth/session/'))
      if (session !== this.state.sessionEpoch) return this.state.authenticated === true
      if (typeof authenticated !== 'boolean') throw new ApiError(0, 'INVALID_RESPONSE')
      const managedRole = role === 'ACCOUNT_ADMIN' || role === 'INVESTOR' ? role : null
      const accountId = typeof account_id === 'number' && Number.isSafeInteger(account_id) && account_id > 0 ? account_id : null
      if ((role !== undefined || account_id !== undefined) && (!authenticated || managedRole === null || accountId === null)) {
        throw new ApiError(0, 'INVALID_RESPONSE')
      }
      if (authenticated) {
        if (this.lastAccountId !== null && this.lastAccountId !== accountId) this.forgetAccountData()
        this.lastAccountId = accountId
        this.state.accountChanged = false
      }
      this.state.accountId = accountId
      this.state.role = managedRole
      this.state.authenticated = authenticated
      return authenticated
    } catch (error) {
      if (error instanceof ApiError && expiredCodes.has(error.code)) return false
      throw error
    }
  }

  async login(username: string, password: string): Promise<void> {
    const result = record(await this.request('/auth/login/', { method: 'POST', body: { username, password } }))
    this.csrfToken = null // Django rotates the secret on successful login.
    if (result.authenticated !== true) throw new ApiError(0, 'INVALID_RESPONSE')
    if (this.lastAccountId === null && this.lastUsername !== null && this.lastUsername !== username) draftMemory.clear()
    this.lastUsername = username
    this.state.sessionEpoch += 1
    this.conditional.clear()
    this.state.role = null
    this.state.accountId = null
    this.state.accountChanged = false
    this.state.authenticated = true; this.state.expired = false
  }

  async logout(): Promise<void> {
    if (unresolvedMutations.size) throw new ApiError(409, 'UNRESOLVED_MUTATION')
    const result = record(await this.request('/auth/logout/', { method: 'POST' }))
    if (result.authenticated !== false) throw new ApiError(0, 'INVALID_RESPONSE')
    this.state.sessionEpoch += 1
    this.conditional.clear()
    this.state.role = null
    this.state.accountId = null
    this.state.accountChanged = false
    this.state.authenticated = false; this.state.expired = false
    this.csrfToken = null; draftMemory.clear()
  }
}

export const api = new ApiClient()

export function fetchSystemMonitorLineage(params: URLSearchParams) {
  return api.request(lineagePath + '?' + params)
}

export function downloadSystemMonitorLineageCsv(params: URLSearchParams) {
  const query = new URLSearchParams(params)
  query.set('export', 'csv')
  return api.request<Blob>(lineagePath + '?' + query)
}
