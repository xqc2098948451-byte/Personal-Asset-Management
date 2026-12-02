import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import AccountAdminView from '../../views/AccountAdminView.vue'
import type { ManagedAccount } from './contracts'

const endpoint = '/api/v1/admin/accounts/'
const expiresAt = '2099-12-01T00:00:00Z'
const token = 'a'.repeat(43)
const disabled: ManagedAccount = {
  id: 15, username: 'sample', status: 'DISABLED', note: '长期投资', has_asset_data: true,
  created_at: null, activated_at: null, last_login_at: null, invite_expires_at: null, reset_expires_at: null,
}
const active: ManagedAccount = { ...disabled, status: 'ACTIVE' }
const pending: ManagedAccount = { ...disabled, id: 16, username: 'pending', note: '', status: 'PENDING',
  has_asset_data: false, invite_expires_at: '2000-01-01T00:00:00Z' }
const counts = { total: 100, ACTIVE: 60, PENDING: 35, DISABLED: 5 }
enableAutoUnmount(afterEach)
afterEach(() => vi.unstubAllGlobals())

async function setup(accounts = [disabled, pending]) {
  const request = vi.spyOn(api, 'request').mockResolvedValueOnce({ accounts, counts, next_after: 16 })
  const wrapper = mount(AccountAdminView, { attachTo: document.body })
  const dialog = wrapper.get('dialog').element as HTMLDialogElement
  // jsdom exposes the open attribute but does not implement modal methods.
  dialog.showModal ??= () => { dialog.open = true }
  dialog.close ??= () => { dialog.open = false }
  await flushPromises()
  const button = (label: string) => wrapper.findAll('button').find(item => item.text() === label)!
  const click = async (label: string) => { await button(label).trigger('click'); await flushPromises() }
  const manage = async (username = disabled.username) => {
    await wrapper.get(`button[aria-label="管理 ${username}"]`).trigger('click')
    await flushPromises()
  }
  const kpis = () => wrapper.findAll('.stat-tiles button').map(item => item.text())
  return { wrapper, request, button, click, manage, kpis }
}

it('shows server counts without auto-pagination and searches Chinese notes', async () => {
  const { wrapper, request, kpis } = await setup()
  expect(request.mock.calls).toEqual([[endpoint]])
  expect(kpis()).toEqual(['总数100', '已激活60', '待激活35', '已停用5'])
  expect(wrapper.get('thead th').text()).toBe('账号')
  expect(wrapper.get('tbody th .account-note').text()).toBe('长期投资')
  expect(wrapper.text()).toContain('有资产记录')
  expect(wrapper.text()).toContain('空账号')
  expect(wrapper.text()).toContain('激活链接已过期')
  expect(wrapper.text()).not.toContain('用户名')
  request.mockResolvedValueOnce({ accounts: [disabled], counts, next_after: null })
  await wrapper.get('input[placeholder="搜索账号或备注"]').setValue(' 长期投资 ')
  await wrapper.get('.list-tools').trigger('submit')
  await flushPromises()
  expect(request).toHaveBeenLastCalledWith(`${endpoint}?q=${encodeURIComponent('长期投资')}`)
  expect(kpis()).toEqual(['总数100', '已激活60', '待激活35', '已停用5'])
})

it('opens an account with a note and shows the one-time activation link', async () => {
  const { wrapper, request, click, kpis } = await setup()
  await click('开通账号')
  const dialog = wrapper.get('dialog')
  expect(dialog.attributes('aria-label')).toBe('开通账号')
  expect(dialog.find('form h2').exists()).toBe(false)
  await wrapper.get('#managed-username').setValue('pending')
  const note = wrapper.get('#open-account-note')
  expect(note.attributes('maxlength')).toBe('120')
  await note.setValue(' 家庭投资 ')
  request.mockRejectedValueOnce(new ApiError(409, 'USERNAME_TAKEN'))
    .mockResolvedValueOnce({ account: { ...pending, id: 101, username: 'new-account', note: '家庭投资' }, token, expires_at: expiresAt })
  const form = wrapper.get('.open-account')
  await form.trigger('submit')
  await flushPromises()
  expect(wrapper.get('[role="alert"]').text()).toBe('该账号已被占用。')
  await wrapper.get('#managed-username').setValue('new-account')
  await form.trigger('submit')
  await flushPromises()
  expect(request).toHaveBeenLastCalledWith(endpoint, { method: 'POST', body: { username: 'new-account', note: '家庭投资' } })
  expect((wrapper.get('#account-link').element as HTMLInputElement).value).toBe(`${location.origin}/activate#token=${token}`)
  expect(kpis()).toEqual(['总数101', '已激活60', '待激活36', '已停用5'])
  await click('完成')
  expect(wrapper.find('#account-link').exists()).toBe(false)
})

it('edits a disabled account note, re-enables the account and issues and copies a reset link after confirmation', async () => {
  const { wrapper, request, click, manage, kpis } = await setup()
  const changed = { ...disabled, note: '更新备注' }
  request.mockResolvedValueOnce({ account: changed })
    .mockResolvedValueOnce({ account: { ...active, note: changed.note } })
    .mockResolvedValueOnce({ account: { ...active, note: changed.note, reset_expires_at: expiresAt }, token, expires_at: expiresAt })
  await manage()
  expect(wrapper.get('dialog').text()).toContain('重新启用后，可签发密码重置链接')
  await wrapper.get('#edit-account-note').setValue(changed.note)
  await wrapper.get('.note-form').trigger('submit')
  await flushPromises()
  expect(request).toHaveBeenLastCalledWith(`${endpoint}15/note/`, { method: 'POST', body: { note: changed.note } })
  expect(wrapper.get('tbody th .account-note').text()).toBe(changed.note)
  await click('重新启用账号')
  expect(request).toHaveBeenLastCalledWith(`${endpoint}15/enable/`, { method: 'POST', body: {} })
  expect(kpis()).toEqual(['总数100', '已激活61', '待激活35', '已停用4'])
  await click('签发密码重置链接')
  expect(request).toHaveBeenCalledTimes(3)
  expect(wrapper.get('dialog').text()).toContain('旧会话将失效')
  await wrapper.get('.dialog-form').trigger('submit')
  await flushPromises()
  expect(request).toHaveBeenLastCalledWith(`${endpoint}15/reset-password/`, { method: 'POST', body: {} })
  const link = `${location.origin}/reset-password#token=${token}`
  expect((wrapper.get('#account-link').element as HTMLInputElement).value).toBe(link)
  const writeText = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { clipboard: { writeText } })
  await click('复制链接')
  expect(writeText).toHaveBeenCalledWith(link)
  expect(wrapper.get('dialog').text()).toContain('密码重置链接已复制')
  await click('完成')
  expect(wrapper.text()).toContain('重置链接有效')
})

it('requires an exact delete confirmation and removes the row and updates counts after success', async () => {
  const { wrapper, request, button, click, manage, kpis } = await setup()
  await manage()
  await click('彻底删除账号')
  expect(wrapper.get('#delete-warning').text()).toContain('持仓、现金、定投和历史记录，且无法恢复')
  await wrapper.get('#delete-account-name').setValue('sample ')
  expect(button('确认彻底删除').attributes('disabled')).toBeDefined()
  expect(wrapper.get('.danger-zone .error-message').text()).toContain('不一致')
  await wrapper.get('.dialog-form').trigger('submit')
  expect(request).toHaveBeenCalledTimes(1)
  await wrapper.get('#delete-account-name').setValue(disabled.username)
  expect(button('确认彻底删除').attributes('disabled')).toBeUndefined()
  request.mockResolvedValueOnce({ deleted: true, id: disabled.id, username: disabled.username })
  await wrapper.get('.dialog-form').trigger('submit')
  await flushPromises()
  expect(request).toHaveBeenLastCalledWith(`${endpoint}15/delete/`, { method: 'POST', body: { username: disabled.username } })
  expect(wrapper.find('button[aria-label="管理 sample"]').exists()).toBe(false)
  expect(kpis()).toEqual(['总数99', '已激活60', '待激活35', '已停用4'])
  expect(wrapper.get('[role="status"]').text()).toContain('已彻底删除')
})
