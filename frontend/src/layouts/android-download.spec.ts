import { App } from '@capacitor/app'
import { Capacitor, CapacitorHttp, type HttpResponse } from '@capacitor/core'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, onTestFinished, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { api, ApiError } from '../api/client'
import LoginView from '../views/LoginView.vue'
import AppShell from './AppShell.vue'

vi.mock('@capacitor/app', () => ({ App: { getInfo: vi.fn() } }))
const lifecycle = vi.hoisted(() => vi.fn())
const appUpdatePlugin = vi.hoisted(() => ({ addListener: vi.fn(), cancelDownload: vi.fn(), downloadAndInstall: vi.fn() }))
vi.mock('@capacitor/core', async (importOriginal) => ({
  ...await importOriginal<typeof import('@capacitor/core')>(),
  Capacitor: { isNativePlatform: vi.fn(), getPlatform: vi.fn() },
  CapacitorHttp: { request: vi.fn() },
  registerPlugin: vi.fn((name: string) => name === 'AppUpdate' ? {
    ...appUpdatePlugin,
    addListener: (event: string, callback: unknown) => event === 'progress'
      ? appUpdatePlugin.addListener(event, callback) : lifecycle(event, callback),
  } : {}),
}))

const origin = 'https://pam.example.test'
const apkPath = '/downloads/pam-android-latest.apk'
const blank = { render: () => null }
const legacySavedLoginKey = 'pam.saved_login'
const savedUsernameKey = 'pam.saved_username'
const credentials = { username: 'test-account', password: 'test-password' }

function reply(versionCode: number, metadata = {}): HttpResponse {
  return { status: 200, data: { versionCode, ...metadata }, headers: {}, url: `${origin}/downloads/version.json` }
}

async function mountView(view: typeof AppShell | typeof LoginView) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: blank }],
  })
  await router.push('/overview')
  const wrapper = mount(view, { attachTo: document.body, global: { plugins: [router] } })
  onTestFinished(() => wrapper.unmount())
  return wrapper
}

function useAndroid() {
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true)
  vi.mocked(Capacitor.getPlatform).mockReturnValue('android')
}

beforeEach(() => {
  vi.stubEnv('VITE_API_ORIGIN', origin)
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false)
  vi.mocked(Capacitor.getPlatform).mockReturnValue('web')
  vi.mocked(App.getInfo).mockResolvedValue({ id: 'com.personalassetmanagement.app', name: 'PAM', version: '1.0', build: '9' })
  vi.mocked(CapacitorHttp.request).mockReset().mockResolvedValue(reply(9))
  appUpdatePlugin.cancelDownload.mockReset().mockResolvedValue(undefined)
  lifecycle.mockReset().mockImplementation(() => Promise.resolve({ remove: vi.fn().mockResolvedValue(undefined) }))
  appUpdatePlugin.addListener.mockReset()
  appUpdatePlugin.downloadAndInstall.mockReset()
})

afterEach(() => {
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  localStorage.removeItem(legacySavedLoginKey)
  localStorage.removeItem(savedUsernameKey)
})

it('reveals the Web login download below the form when expanded', async () => {
  const view = await mountView(LoginView)
  const details = view.get('form + details')
  expect(details.get('summary').text()).toBe('下载 Android 应用')
  expect(details.attributes('open')).toBeUndefined()
  expect(view.find('a[download]').exists()).toBe(false)

  details.element.setAttribute('open', '')
  await details.trigger('toggle')
  expect(view.get('a[download]').attributes('href')).toBe(window.location.origin + apkPath)
})

it('hides the download entry on mobile Web', async () => {
  vi.stubGlobal('matchMedia', vi.fn().mockReturnValue({
    matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn(),
  }))
  const view = await mountView(LoginView)
  expect(view.find('.login-download').exists()).toBe(false)
})

it('remembers only the Android username by default after successful login and scrubs legacy password records', async () => {
  useAndroid()
  localStorage.setItem(legacySavedLoginKey, JSON.stringify(credentials))
  const login = vi.spyOn(api, 'login').mockResolvedValue(undefined)
  const view = await mountView(LoginView)
  expect(localStorage.getItem(legacySavedLoginKey)).toBeNull()
  expect(view.get<HTMLInputElement>('#password').element.value).toBe('')
  expect(view.get<HTMLInputElement>('input[type="checkbox"]').element.checked).toBe(true)
  await view.get('#username').setValue(credentials.username)
  await view.get('#password').setValue(credentials.password)
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(login).toHaveBeenCalledWith(credentials.username, credentials.password)
  expect(localStorage.getItem(savedUsernameKey)).toBe(credentials.username)
  expect(localStorage.getItem(legacySavedLoginKey)).toBeNull()
})

it('restores saved username on mount without password and clears it after signing in unchecked', async () => {
  localStorage.setItem(savedUsernameKey, credentials.username)
  const login = vi.spyOn(api, 'login').mockResolvedValue(undefined)
  const view = await mountView(LoginView)
  expect(view.get<HTMLInputElement>('#username').element.value).toBe(credentials.username)
  expect(view.get<HTMLInputElement>('#password').element.value).toBe('')
  const remember = view.get<HTMLInputElement>('input[type="checkbox"]')
  expect(remember.element.checked).toBe(true)
  await view.get('#password').setValue(credentials.password)
  await remember.setValue(false)
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(login).toHaveBeenCalledWith(credentials.username, credentials.password)
  expect(localStorage.getItem(savedUsernameKey)).toBeNull()
})

it('scrubs legacy saved credentials on mount and leaves remember disabled on Web', async () => {
  localStorage.setItem(legacySavedLoginKey, JSON.stringify(credentials))
  const view = await mountView(LoginView)
  expect(localStorage.getItem(legacySavedLoginKey)).toBeNull()
  expect(view.get<HTMLInputElement>('#username').element.value).toBe('')
  expect(view.get<HTMLInputElement>('#password').element.value).toBe('')
  expect(view.get<HTMLInputElement>('input[type="checkbox"]').element.checked).toBe(false)
})

it('does not overwrite remembered username when login fails', async () => {
  localStorage.setItem(savedUsernameKey, credentials.username)
  const login = vi.spyOn(api, 'login').mockRejectedValue(new ApiError(403, 'INVALID_CREDENTIALS'))
  const view = await mountView(LoginView)
  await view.get('#username').setValue('other-account')
  await view.get('#password').setValue('invalid-password')
  await view.get('form').trigger('submit')
  await flushPromises()
  expect(login).toHaveBeenCalledWith('other-account', 'invalid-password')
  expect(view.get('[role="alert"]').text()).toBe('账户或密码不正确。')
  expect(localStorage.getItem(savedUsernameKey)).toBe(credentials.username)
})

it('offers a direct theme toggle and logout in the Web More sheet without Android actions', async () => {
  const view = await mountView(AppShell)
  expect(view.find('.sidebar-footer button[aria-label="下载 Android 应用"]').exists()).toBe(false)

  const more = view.get('.mobile-tab[aria-haspopup="dialog"]')
  const moreButton = more.element as HTMLButtonElement
  moreButton.focus()
  await more.trigger('click')
  const sheet = view.get('[role="dialog"][aria-label="更多"]')
  expect(sheet.find('.mobile-more-header').exists()).toBe(false)
  expect(sheet.get('.mobile-more-handle').attributes('aria-hidden')).toBe('true')
  expect(sheet.text()).not.toContain('下载 Android 应用')
  expect(sheet.text()).not.toContain('检查更新')
  expect(sheet.text()).toContain('退出登录')
  expect(sheet.find('details:not(.tab-editor)').exists()).toBe(false)
  expect(sheet.find('.tab-editor').exists()).toBe(true)
  const appearance = sheet.get('button[aria-label="深色模式"]')
  const wasDark = appearance.attributes('aria-pressed') === 'true'
  expect(appearance.text()).toContain('外观')
  expect(appearance.text()).toContain(wasDark ? '深色' : '浅色')
  try {
    await appearance.trigger('click')
    expect(appearance.attributes('aria-pressed')).toBe(String(!wasDark))
    expect(appearance.text()).toContain(wasDark ? '浅色' : '深色')
  } finally {
    await appearance.trigger('click')
  }

  await sheet.trigger('keydown', { key: 'Escape' })
  expect(view.find('[role="dialog"][aria-label="更多"]').exists()).toBe(false)
  expect(document.activeElement).toBe(moreButton)

  await more.trigger('click')
  const backdrop = view.get('.mobile-more-backdrop').element
  backdrop.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, detail: 1 }))
  backdrop.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 1 }))
  await flushPromises()
  expect(view.find('[role="dialog"][aria-label="更多"]').exists()).toBe(false)
  expect(document.activeElement).toBe(moreButton)
  expect(CapacitorHttp.request).not.toHaveBeenCalled()
})

it('toggles the sidebar from its header button, blank area and keyboard', async () => {
  localStorage.removeItem('pam-sidebar-collapsed')
  onTestFinished(() => localStorage.removeItem('pam-sidebar-collapsed'))
  const view = await mountView(AppShell)
  const sidebar = view.get('.sidebar')
  const toggle = sidebar.get('.sidebar-header button.sidebar-toggle')
  expect(toggle.attributes('aria-expanded')).toBe('true')

  await toggle.trigger('click')
  expect(view.classes()).toContain('sidebar-collapsed')
  expect(toggle.attributes('aria-expanded')).toBe('false')
  await toggle.trigger('click')
  expect(view.classes()).not.toContain('sidebar-collapsed')
  expect(toggle.attributes('aria-expanded')).toBe('true')

  await sidebar.trigger('click')
  expect(view.classes()).toContain('sidebar-collapsed')
  expect(localStorage.getItem('pam-sidebar-collapsed')).toBe('true')

  const sidebarElement = sidebar.element as HTMLElement
  sidebarElement.focus()
  expect(document.activeElement).toBe(sidebarElement)
  await sidebar.trigger('keydown', { key: 'Enter' })
  expect(view.classes()).not.toContain('sidebar-collapsed')

  await sidebar.get('.appearance-button').trigger('keydown', { key: ' ' })
  expect(view.classes()).not.toContain('sidebar-collapsed')
  await sidebar.trigger('keydown', { key: ' ' })
  expect(view.classes()).toContain('sidebar-collapsed')
})

it('hides Web download entries on Android and offers a dismissible startup update', async () => {
  useAndroid()
  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(10))
  const login = await mountView(LoginView)
  expect(login.find('details').exists()).toBe(false)
  const shell = await mountView(AppShell)
  await flushPromises()

  expect(shell.find('.sidebar-footer button[aria-label="下载 Android 应用"]').exists()).toBe(false)
  const update = shell.get('[role="dialog"][aria-label="发现 Android 更新"]')
  expect(update.find('a').exists()).toBe(false)
  expect(update.get('[role="alert"]').text()).toContain('缺少有效的 SHA-256 摘要')
  expect(update.text()).toContain('重新检查更新')
  expect(update.text()).not.toContain('下载并安装')
  await update.get('button').trigger('click')
  expect(shell.find('[role="dialog"]').exists()).toBe(false)
  await shell.get('.mobile-tab[aria-haspopup="dialog"]').trigger('click')
  const more = shell.get('[role="dialog"][aria-label="更多"]')
  expect(more.find('button[aria-label="下载 Android 应用"]').exists()).toBe(false)
  expect(more.findAll('button').some(button => button.text() === '检查更新')).toBe(true)
})

it('shows release notes and native progress and requires a fresh check after a checksum error', async () => {
  useAndroid()
  const sha256 = 'ab'.repeat(32)
  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(10, { versionName: '1.2.0', sha256, notes: '更新说明\n修复详情' }))
  const remove = vi.fn().mockResolvedValue(undefined)
  appUpdatePlugin.addListener.mockResolvedValueOnce({ remove })
  let rejectDownload!: (reason: unknown) => void
  appUpdatePlugin.downloadAndInstall.mockReturnValueOnce(new Promise<void>((_resolve, reject) => { rejectDownload = reject }))
  const view = await mountView(AppShell)
  await flushPromises()

  const sheet = view.get('[role="dialog"][aria-label="发现 Android 更新"]')
  expect(sheet.text()).toContain('1.2.0 (10)')
  expect(sheet.text()).toContain('修复详情')
  expect(sheet.text()).toContain('SHA-256 abababababab')
  const install = sheet.get<HTMLButtonElement>('button.update-install')
  expect(install.classes()).toContain('action-primary')
  expect(install.text()).toBe('下载并安装')
  await install.trigger('click')
  await flushPromises()
  expect(install.element.disabled).toBe(true)
  expect(sheet.get('progress').attributes('value')).toBeUndefined()
  expect(appUpdatePlugin.downloadAndInstall).toHaveBeenCalledWith({ url: origin + apkPath, sha256, versionCode: 10 })

  appUpdatePlugin.addListener.mock.calls[0]![1]({ downloadedBytes: 25, totalBytes: 100 })
  await flushPromises()
  expect(sheet.get('progress').attributes('value')).toBe('25')
  expect(sheet.get('[role="status"]').text()).toContain('25%')
  await sheet.trigger('keydown', { key: 'Escape' })
  expect(view.find('[role="dialog"][aria-label="发现 Android 更新"]').exists()).toBe(true)

  rejectDownload({ code: 'CHECKSUM_MISMATCH' })
  await flushPromises()
  expect(sheet.get('[role="alert"]').text()).toContain('SHA-256')
  expect(sheet.find('a').exists()).toBe(false)
  expect(sheet.find('button.update-install').exists()).toBe(false)
  expect(remove).toHaveBeenCalledOnce()

  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(11, { sha256 }))
  await sheet.findAll('button').find(button => button.text() === '重新检查更新')!.trigger('click')
  await flushPromises()
  expect(sheet.find('[role="alert"]').exists()).toBe(false)
  expect(sheet.get('a').attributes('href')).toBe(origin + apkPath)
  expect(sheet.get<HTMLButtonElement>('button.update-install').element.disabled).toBe(false)
})

it('keeps the direct link after a permission prompt and reports when the installer opens on retry', async () => {
  useAndroid()
  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(10, { sha256: 'ab'.repeat(32) }))
  const remove = vi.fn().mockResolvedValue(undefined)
  appUpdatePlugin.addListener.mockResolvedValue({ remove })
  appUpdatePlugin.downloadAndInstall.mockRejectedValueOnce({ code: 'INSTALL_PERMISSION_REQUIRED' }).mockResolvedValueOnce(undefined)
  const view = await mountView(AppShell)
  await flushPromises()

  const sheet = view.get('[role="dialog"][aria-label="发现 Android 更新"]')
  const install = sheet.get('button.update-install')
  await install.trigger('click')
  await flushPromises()
  expect(sheet.get('[role="alert"]').text()).toContain('系统设置')
  lifecycle.mock.calls.find(([event]) => event === 'permissionReturned')![1]({ granted: true })
  await flushPromises()
  expect(sheet.text()).toContain('已允许安装')
  expect(sheet.get('a').attributes('href')).toBe(origin + apkPath)

  await install.trigger('click')
  await flushPromises()
  expect(sheet.find('[role="alert"]').exists()).toBe(false)
  expect(sheet.find('.update-install, a').exists()).toBe(false)
  expect(sheet.get('[role="status"]').text()).toContain('已打开系统安装界面')
  expect(remove).toHaveBeenCalledTimes(2)
  lifecycle.mock.calls.find(([event]) => event === 'installerReturned')![1]()
  await flushPromises()
  expect(sheet.text()).toContain('已从系统安装界面返回')
  expect(sheet.find('.update-install').exists()).toBe(true)
})

it('keeps startup errors quiet and reports manual results in the More sheet', async () => {
  useAndroid()
  vi.mocked(CapacitorHttp.request).mockRejectedValueOnce(new Error('Offline'))
  const view = await mountView(AppShell)
  await flushPromises()
  expect(view.find('[role="dialog"]').exists()).toBe(false)

  await view.get('.mobile-tab[aria-haspopup="dialog"]').trigger('click')
  const more = view.get('[role="dialog"][aria-label="更多"]')
  const check = () => more.findAll('button').find(button => button.text() === '检查更新')!
  vi.mocked(CapacitorHttp.request).mockRejectedValueOnce(new Error('Offline'))
  await check().trigger('click')
  await flushPromises()
  expect(more.get('[role="status"]').text()).toContain('无法检查更新')

  await check().trigger('click')
  await flushPromises()
  expect(more.get('[role="status"]').text()).toContain('已是最新版本')

  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(11))
  await check().trigger('click')
  await flushPromises()
  expect(view.find('[role="dialog"][aria-label="更多"]').exists()).toBe(false)
  expect(view.get('[role="dialog"][aria-label="发现 Android 更新"]').text()).toContain('11')
})

it('reports unknown length in MB and waits for native cancellation before allowing retry', async () => {
  useAndroid()
  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(10, { sha256: 'ab'.repeat(32) }))
  const remove = vi.fn().mockResolvedValue(undefined)
  appUpdatePlugin.addListener.mockResolvedValueOnce({ remove })
  let reject!: (error: unknown) => void
  appUpdatePlugin.downloadAndInstall.mockReturnValueOnce(new Promise<void>((_, fail) => { reject = fail }))
  const view = await mountView(AppShell)
  await flushPromises()
  await view.get('.update-install').trigger('click')
  await flushPromises()
  appUpdatePlugin.addListener.mock.calls[0]![1]({ downloadedBytes: 1572864 })
  await flushPromises()
  expect(view.get('.update-progress').text()).toContain('1.50 MB')
  expect(view.get('progress').attributes('value')).toBeUndefined()
  await view.get('.update-actions button').trigger('click')
  expect(appUpdatePlugin.cancelDownload).toHaveBeenCalledOnce()
  expect(view.get<HTMLButtonElement>('.update-install').element.disabled).toBe(true)
  reject({ code: 'DOWNLOAD_CANCELLED' })
  await flushPromises()
  expect(remove).toHaveBeenCalledOnce()
  expect(view.text()).toContain('已取消下载')
  expect(view.get<HTMLButtonElement>('.update-install').element.disabled).toBe(false)
})

it.each(['unmount', 'account', 'logout'])('detaches an active download on %s', async reason => {
  useAndroid()
  const original = { ...api.state }
  api.state.authenticated = true
  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(10, { sha256: 'ab'.repeat(32) }))
  const remove = vi.fn().mockResolvedValue(undefined)
  appUpdatePlugin.addListener.mockResolvedValueOnce({ remove })
  let finish!: () => void
  appUpdatePlugin.downloadAndInstall.mockReturnValueOnce(new Promise<void>(resolve => { finish = resolve }))
  const view = await mountView(AppShell)
  try {
    await flushPromises()
    await view.get('.update-install').trigger('click')
    await flushPromises()
    if (reason === 'unmount') view.unmount()
    else if (reason === 'account') api.state.accountId = 987
    else api.state.authenticated = false
    expect(appUpdatePlugin.cancelDownload).toHaveBeenCalledOnce()
    expect(remove).toHaveBeenCalledOnce()
    finish()
    await flushPromises()
    if (reason !== 'unmount') expect(view.text()).not.toContain('已打开系统安装界面')
  } finally { Object.assign(api.state, original) }
})

it('allows retry when the native cancellation call fails', async () => {
  useAndroid()
  vi.mocked(CapacitorHttp.request).mockResolvedValueOnce(reply(10, { sha256: 'ab'.repeat(32) }))
  appUpdatePlugin.addListener.mockResolvedValueOnce({ remove: vi.fn().mockResolvedValue(undefined) })
  appUpdatePlugin.cancelDownload.mockRejectedValueOnce(new Error('bridge unavailable'))
  let finish!: () => void
  appUpdatePlugin.downloadAndInstall.mockReturnValueOnce(new Promise<void>(resolve => { finish = resolve }))
  const view = await mountView(AppShell)
  await flushPromises()
  await view.get('.update-install').trigger('click')
  await flushPromises()
  const cancel = view.get('.update-actions button')
  await cancel.trigger('click')
  await flushPromises()
  expect(view.text()).toContain('暂时无法取消')
  await cancel.trigger('click')
  expect(appUpdatePlugin.cancelDownload).toHaveBeenCalledTimes(2)
  finish()
  await flushPromises()
})
