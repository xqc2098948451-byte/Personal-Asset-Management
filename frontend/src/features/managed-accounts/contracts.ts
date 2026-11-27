import { api } from '../../api/client'
import { bool, integer, invalid, list, nullable, oneOf, shape, text } from '../read/decode'
import type { Decoded } from '../read/decode'

const endpoint = '/api/v1/admin/accounts/'
const tokenPattern = /^[A-Za-z0-9_-]{43}$/
const timestamp = (value: unknown) => typeof value === 'string'
  && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value)
  && Number.isFinite(Date.parse(value)) ? value : invalid()
const optionalTimestamp = nullable(timestamp)
const note = (value: unknown) => {
  const result = text(value)
  return [...result].length <= 120 ? result : invalid()
}
const trueFlag = (value: unknown) => value === true ? true : invalid()
const account = shape({
  id: integer, username: text, status: oneOf('PENDING', 'ACTIVE', 'DISABLED'),
  note, has_asset_data: bool,
  created_at: optionalTimestamp, activated_at: optionalTimestamp, last_login_at: optionalTimestamp,
  invite_expires_at: optionalTimestamp, reset_expires_at: optionalTimestamp,
})
const counts = shape({ total: integer, ACTIVE: integer, PENDING: integer, DISABLED: integer })
const page = shape({ accounts: list(account), next_after: nullable(integer), counts })
const accountResult = shape({ account })
const issuedLink = shape({
  account,
  token: value => typeof value === 'string' && tokenPattern.test(value) ? value : invalid(),
  expires_at: timestamp,
})
const deletedAccount = shape({ deleted: trueFlag, id: integer, username: text })
const activatedAccount = shape({ activated: trueFlag })
const resetResult = shape({ reset: trueFlag })
export type ManagedAccount = Decoded<typeof account>
export type AccountCounts = Decoded<typeof counts>
export type AccountLink = Decoded<typeof issuedLink>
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
  // The API client rejects literal path traversal markers, including in queries.
  const query = params.toString().replace(/\.\./g, '%2E%2E')
  return page(await api.request(query ? `${endpoint}?${query}` : endpoint))
}

export async function issueAccount(username: string, note = '') {
  return issuedLink(await api.request(endpoint, { method: 'POST', body: note ? { username, note } : { username } }))
}

function postAccount(id: number, operation: string, body = {}) {
  return api.request(`${endpoint}${id}/${operation}/`, { method: 'POST', body })
}

export async function reissueAccount(id: number) {
  return issuedLink(await postAccount(id, 'reissue'))
}
export async function disableAccount(id: number) {
  return accountResult(await postAccount(id, 'disable')).account
}
export async function saveAccountNote(id: number, note: string) {
  return accountResult(await postAccount(id, 'note', { note })).account
}
export async function enableAccount(id: number) {
  return accountResult(await postAccount(id, 'enable')).account
}
export async function issuePasswordReset(id: number) {
  return issuedLink(await postAccount(id, 'reset-password'))
}
export async function deleteAccount(id: number, username: string) {
  const result = deletedAccount(await postAccount(id, 'delete', { username }))
  if (result.id !== id || result.username !== username) invalid()
}

export async function activateAccount(token: string, password: string) {
  activatedAccount(await api.request('/auth/activate/', { method: 'POST', body: { token, password } }))
}

export async function resetPassword(token: string, password: string) {
  resetResult(await api.request('/auth/reset-password/', { method: 'POST', body: { token, password } }))
}
