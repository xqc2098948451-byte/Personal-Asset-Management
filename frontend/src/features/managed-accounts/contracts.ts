import { api } from '../../api/client'
import { integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'
import type { Decoded } from '../read/decode'

const endpoint = '/api/v1/admin/accounts/'
const tokenPattern = /^[A-Za-z0-9_-]{43}$/
const optionalTimestamp = (value: unknown) => {
  if (value == null) return null
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value)
    && Number.isFinite(Date.parse(value)) ? value : invalid()
}
const account = shape({
  id: integer, username: text, status: oneOf('PENDING', 'ACTIVE', 'DISABLED'),
  created_at: optionalTimestamp, activated_at: optionalTimestamp, last_login_at: optionalTimestamp,
  invite_expires_at: optionalTimestamp,
})
const page = shape({ accounts: list(account), next_after: nullable(integer) })
const invitation = shape({
  account,
  token: value => typeof value === 'string' && tokenPattern.test(value) ? value : invalid(),
  expires_at: value => typeof value === 'string' && Number.isFinite(Date.parse(value)) ? value : invalid(),
})
export type ManagedAccount = Decoded<typeof account>
export type AccountInvitation = Decoded<typeof invitation>
export type AccountFilters = { query: string; status: ManagedAccount['status'] | '' }

export function tokenFromHash(hash: string): string | null {
  const token = hash.slice('#token='.length)
  return hash.startsWith('#token=') && tokenPattern.test(token) ? token : null
}

export async function listAccounts(after: number | null, filters: AccountFilters) {
  const params = new URLSearchParams()
  if (filters.query) params.set('q', filters.query)
  if (filters.status) params.set('status', filters.status)
  if (after !== null) params.set('after', String(after))
  const query = params.toString()
  return page(await api.request(query ? `${endpoint}?${query}` : endpoint))
}

export async function issueAccount(username: string) {
  return invitation(await api.request(endpoint, { method: 'POST', body: { username } }))
}

export async function reissueAccount(id: number) {
  return invitation(await api.request(`${endpoint}${id}/reissue/`, { method: 'POST' }))
}

export async function disableAccount(id: number) {
  const result = record(await api.request(`${endpoint}${id}/disable/`, { method: 'POST' }))
  return account(result.account)
}

export async function activateAccount(token: string, password: string) {
  const result = record(await api.request('/auth/activate/', { method: 'POST', body: { token, password } }))
  if (result.activated !== true) invalid()
}
