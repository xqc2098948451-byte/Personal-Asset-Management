import { describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { activateAccount, deleteAccount, disableAccount, enableAccount, issueAccount, issuePasswordReset,
  listAccounts, reissueAccount, resetPassword, saveAccountNote, tokenFromHash } from './contracts'

const token = 'a'.repeat(43)
const expiresAt = '2026-12-01T00:00:00.123456+00:00'
const account = {
  id: 15, username: 'sample', status: 'ACTIVE', note: '家庭投资', has_asset_data: true,
  created_at: null, activated_at: null, last_login_at: null, invite_expires_at: null, reset_expires_at: expiresAt,
}
const counts = { total: 20, ACTIVE: 10, PENDING: 6, DISABLED: 4 }
const endpoint = '/api/v1/admin/accounts/'
const filters = { query: '家庭 投资..', status: 'ACTIVE' } as const

describe('managed account API contracts', () => {
  it('decodes the account, counts and cursor and encodes the search', async () => {
    const request = vi.spyOn(api, 'request').mockResolvedValue({
      accounts: [{ ...account, extra: 'discarded' }], counts: { ...counts, extra: 5 }, next_after: 15,
    })
    await expect(listAccounts(0, filters)).resolves.toEqual({ accounts: [account], counts, next_after: 15 })
    expect(request).toHaveBeenCalledWith(`${endpoint}?q=%E5%AE%B6%E5%BA%AD+%E6%8A%95%E8%B5%84%2E%2E&status=ACTIVE&after=0`)
  })

  it.each([
    { counts: undefined }, { counts: { ...counts, PENDING: -1 } }, { next_after: '15' },
    { accounts: [{ ...account, note: null }] }, { accounts: [{ ...account, note: '字'.repeat(121) }] },
    { accounts: [{ ...account, has_asset_data: 1 }] },
    { accounts: [{ ...account, reset_expires_at: 'yesterday' }] }, { accounts: [{ ...account, reset_expires_at: undefined }] },
  ])('rejects malformed page fields %#', async overrides => {
    vi.spyOn(api, 'request').mockResolvedValue({ accounts: [account], counts, next_after: null, ...overrides })
    await expect(listAccounts(null, filters)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('decodes one-time links and sends the requested operation bodies', async () => {
    const link = { account, token, expires_at: expiresAt }
    const request = vi.spyOn(api, 'request').mockResolvedValue({ ...link, extra: null })
    await expect(issueAccount(account.username, account.note)).resolves.toEqual(link)
    await expect(reissueAccount(15)).resolves.toEqual(link)
    await expect(issuePasswordReset(15)).resolves.toEqual(link)
    expect(request.mock.calls).toEqual([
      [endpoint, { method: 'POST', body: { username: account.username, note: account.note } }],
      [`${endpoint}15/reissue/`, { method: 'POST', body: {} }],
      [`${endpoint}15/reset-password/`, { method: 'POST', body: {} }],
    ])
    request.mockResolvedValueOnce({ ...link, token: 'invalid' }).mockResolvedValueOnce({ ...link, expires_at: null })
    await expect(issuePasswordReset(15)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    await expect(issuePasswordReset(15)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    expect(tokenFromHash(`#token=${token}`)).toBe(token)
    expect(tokenFromHash(`#token=${token}&x=1`)).toBeNull()
  })

  it('decodes note, disable and enable responses and validates the deletion acknowledgement', async () => {
    const request = vi.spyOn(api, 'request').mockResolvedValue({ account })
    await expect(saveAccountNote(15, '')).resolves.toEqual(account)
    await expect(disableAccount(15)).resolves.toEqual(account)
    await expect(enableAccount(15)).resolves.toEqual(account)
    request.mockResolvedValueOnce({ deleted: true, id: 15, username: 'sample' })
    await expect(deleteAccount(15, 'sample')).resolves.toBeUndefined()
    expect(request.mock.calls).toEqual([
      [`${endpoint}15/note/`, { method: 'POST', body: { note: '' } }],
      [`${endpoint}15/disable/`, { method: 'POST', body: {} }],
      [`${endpoint}15/enable/`, { method: 'POST', body: {} }],
      [`${endpoint}15/delete/`, { method: 'POST', body: { username: 'sample' } }],
    ])
    request.mockResolvedValueOnce({}).mockResolvedValueOnce({ deleted: false, id: 15, username: 'sample' })
      .mockResolvedValueOnce({ deleted: true, id: 16, username: 'sample' })
      .mockResolvedValueOnce({ deleted: true, id: 15, username: 'other' })
    await expect(enableAccount(15)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    for (let i = 0; i < 3; i++) await expect(deleteAccount(15, 'sample')).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
  })

  it('accepts only a true success flag on the public endpoints', async () => {
    const password = 'synthetic-password'
    const request = vi.spyOn(api, 'request').mockResolvedValueOnce({ activated: true })
      .mockResolvedValueOnce({ reset: true }).mockResolvedValueOnce({ reset: 'true' })
    await expect(activateAccount(token, password)).resolves.toBeUndefined()
    await expect(resetPassword(token, password)).resolves.toBeUndefined()
    await expect(resetPassword(token, password)).rejects.toMatchObject({ code: 'INVALID_RESPONSE' })
    expect(request.mock.calls.slice(0, 2)).toEqual([
      ['/auth/activate/', { method: 'POST', body: { token, password } }],
      ['/auth/reset-password/', { method: 'POST', body: { token, password } }],
    ])
  })
})
