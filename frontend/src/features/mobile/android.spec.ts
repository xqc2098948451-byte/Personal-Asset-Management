import HighImpactDialog from '../manual/HighImpactDialog.vue'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import type { ConfirmationPreview } from '../manual/types'
import { mount } from '@vue/test-utils'
import CommandDrawer from '../commands/CommandDrawer.vue'
import { App } from '@capacitor/app'
import type { BackButtonListener } from '@capacitor/app'
import { Capacitor } from '@capacitor/core'
import type { PluginListenerHandle } from '@capacitor/core'
import { StatusBar, Style } from '@capacitor/status-bar'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h, KeepAlive, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { theme, toggleTheme } from '../theme/seasonal-theme'
import { installAndroidAdapters, registerOverlay, trackViewport } from './android'

vi.mock('@capacitor/app', () => ({ App: { addListener: vi.fn(), minimizeApp: vi.fn() } }))
vi.mock('@capacitor/core', () => ({ Capacitor: { isNativePlatform: vi.fn(), getPlatform: vi.fn() } }))
vi.mock('@capacitor/status-bar', () => ({
  StatusBar: { setStyle: vi.fn() },
  Style: { Light: 'LIGHT', Dark: 'DARK' },
}))

const component = { render: () => null }
let uninstall: (() => void) | undefined

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component },
      { path: '/overview', name: 'overview', component, meta: { requiresSession: true } },
      { path: '/cash', name: 'cash', component, meta: { requiresSession: true } },
    ],
  })
}

function useAndroid() {
  vi.mocked(Capacitor.isNativePlatform).mockReturnValue(true)
  vi.mocked(Capacitor.getPlatform).mockReturnValue('android')
  vi.mocked(StatusBar.setStyle).mockResolvedValue(undefined)
  vi.mocked(App.minimizeApp).mockResolvedValue(undefined)
  const remove = vi.fn().mockResolvedValue(undefined)
  let back!: BackButtonListener
  const addBackListener: (event: 'backButton', listener: BackButtonListener) => Promise<PluginListenerHandle> = App.addListener
  vi.mocked(addBackListener).mockImplementation((event, listener) => {
    expect(event).toBe('backButton')
    back = listener
    return Promise.resolve({ remove })
  })
  return { back: (canGoBack: boolean) => back({ canGoBack }), remove }
}

afterEach(() => {
  uninstall?.()
  uninstall = undefined
  if (theme.value === 'dark') toggleTheme()
  vi.resetAllMocks()
})

describe('Android UI adapters', () => {
  it('does not register native plugins on the Web', () => {
    vi.mocked(Capacitor.isNativePlatform).mockReturnValue(false)
    expect(installAndroidAdapters(makeRouter())).toBeUndefined()
    expect(StatusBar.setStyle).not.toHaveBeenCalled()
    expect(App.addListener).not.toHaveBeenCalled()
  })

  it('syncs the status bar theme and removes its listener when uninstalled', async () => {
    const { remove } = useAndroid()
    uninstall = installAndroidAdapters(makeRouter())
    expect(StatusBar.setStyle).toHaveBeenLastCalledWith({ style: Style.Light })
    toggleTheme()
    await nextTick()
    expect(StatusBar.setStyle).toHaveBeenLastCalledWith({ style: Style.Dark })
    uninstall?.()
    uninstall = undefined
    await nextTick()
    expect(remove).toHaveBeenCalledOnce()
    toggleTheme()
    await nextTick()
    expect(StatusBar.setStyle).toHaveBeenCalledTimes(2)
  })

  it('gives an open dialog the first back press and then navigates local history', async () => {
    const { back } = useAndroid()
    const router = makeRouter()
    await router.push('/cash')
    router.options.history.state.back = '/overview'
    const goBack = vi.spyOn(router, 'back').mockImplementation(() => {})
    uninstall = installAndroidAdapters(router)

    const dialog = document.createElement('dialog')
    dialog.setAttribute('open', '')
    const close = vi.fn()
    dialog.close = close
    dialog.addEventListener('cancel', event => event.preventDefault(), { once: true })
    document.body.append(dialog)
    try {
      back(true)
      expect(close).not.toHaveBeenCalled()
      expect(goBack).not.toHaveBeenCalled()
      back(true)
      expect(close).toHaveBeenCalledOnce()
    } finally { dialog.remove() }
    back(true)
    expect(goBack).toHaveBeenCalledOnce()
  })

  it('returns to the role home before minimizing when history points to login', async () => {
    const { back } = useAndroid()
    const router = makeRouter()
    await router.push('/cash')
    router.options.history.state.back = '/login'
    const goBack = vi.spyOn(router, 'back')
    const replace = vi.spyOn(router, 'replace')
    uninstall = installAndroidAdapters(router)
    back(true)
    expect(goBack).not.toHaveBeenCalled()
    expect(replace).toHaveBeenCalledWith({ name: 'overview' })
    expect(App.minimizeApp).not.toHaveBeenCalled()
    await replace.mock.results[0].value
    back(false)
    expect(App.minimizeApp).toHaveBeenCalledOnce()
  })
})

it('orders overlays and native dialogs by opening time and restores the previous trigger', () => {
  const { back } = useAndroid()
  uninstall = installAndroidAdapters(makeRouter())
  const parent = vi.fn()
  const first = registerOverlay(parent)
  const trigger = document.createElement('button')
  const native = document.createElement('dialog')
  document.body.append(native, trigger)
  trigger.focus()
  const second = registerOverlay(vi.fn())
  try {
    native.open = true
    native.close = vi.fn(() => { native.open = false })
    back(true)
    expect(native.close).toHaveBeenCalledOnce()
    expect(second.active()).toBe(true)
    trigger.blur()
    second.remove()
    expect(document.activeElement).toBe(trigger)
    expect(parent).not.toHaveBeenCalled()
    trigger.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    expect(parent).toHaveBeenCalledOnce()
  } finally {
    native.remove()
    trigger.remove()
    second.remove()
    first.remove()
  }
})

it('publishes the resized visual viewport and removes listeners on teardown', () => {
  const viewport = Object.assign(new EventTarget(), { height: 760, offsetTop: 0 })
  vi.stubGlobal('visualViewport', viewport)
  try {
    const stop = trackViewport()
    const height = () => document.documentElement.style.getPropertyValue('--pam-vvh')
    expect(height()).toBe('760px')
    viewport.height = 340
    viewport.dispatchEvent(new Event('resize'))
    expect(height()).toBe('340px')
    stop()
    viewport.dispatchEvent(new Event('resize'))
    expect(height()).toBe('')
  } finally { vi.unstubAllGlobals() }
})

it('centers the focused input when the IME pans without resizing', async () => {
  const viewport = Object.assign(new EventTarget(), { height: 600, offsetTop: 0 })
  vi.stubGlobal('visualViewport', viewport)
  const field = document.createElement('input')
  field.scrollIntoView = vi.fn()
  field.getBoundingClientRect = () => new DOMRect(0, 120, 100, 44)
  document.body.append(field)
  field.focus()
  const stop = trackViewport()
  const frame = () => new Promise(resolve => requestAnimationFrame(resolve))
  try {
    await frame()
    expect(field.scrollIntoView).not.toHaveBeenCalled()
    viewport.offsetTop = 160
    viewport.dispatchEvent(new Event('scroll'))
    await frame()
    expect(field.scrollIntoView).toHaveBeenCalledOnce()
    stop()
    viewport.dispatchEvent(new Event('scroll'))
    await frame()
    expect(field.scrollIntoView).toHaveBeenCalledOnce()
  } finally { stop(); field.remove(); vi.unstubAllGlobals() }
})

it('releases sheet focus, inert and Escape while cached and reactivates once', async () => {
  const visible = ref(true), close = vi.fn()
  const background = document.createElement('button')
  document.body.append(background)
  const sheet = { render: () => h(CommandDrawer, { mode: 'sheet', onClose: close }, () => h('button')) }
  const wrapper = mount({ render: () => h(KeepAlive, null, () => visible.value ? h(sheet) : null) }, { attachTo: document.body })
  const escape = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  try {
    await nextTick()
    expect(background.hasAttribute('inert')).toBe(true)
    visible.value = false
    await nextTick()
    expect(background.hasAttribute('inert')).toBe(false)
    background.focus()
    expect(document.activeElement).toBe(background)
    escape()
    expect(close).not.toHaveBeenCalled()
    visible.value = true
    await nextTick()
    expect(background.hasAttribute('inert')).toBe(true)
    escape()
    expect(close).toHaveBeenCalledOnce()
  } finally { wrapper.unmount(); background.remove() }
  expect(background.hasAttribute('inert')).toBe(false)
  escape()
  expect(close).toHaveBeenCalledOnce()
})

it('restores the manual drawer below its confirmation after a KeepAlive round trip', async () => {
  const visible = ref(true), cancel = vi.fn(), close = vi.fn()
  const page = { render: () => h(ManualConfirmationDrawer, {
    modelValue: true, module: 'cash', period: '2026-10', alternateTitle: '编辑',
    transport: { request: vi.fn() }, 'onUpdate:modelValue': close,
  }, { alternate: () => h(HighImpactDialog, {
    modelValue: true, preview: { high_impact: [] } as unknown as ConfirmationPreview, onCancel: cancel,
  }) }) }
  const wrapper = mount({ render: () => h(KeepAlive, null, () => visible.value ? h(page) : null) }, {
    global: { stubs: { ElDrawer: { template: '<div><slot /></div>' }, ElDialog: true } },
  })
  const escape = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  try {
    await nextTick()
    escape()
    expect(cancel).toHaveBeenCalledOnce()
    visible.value = false
    await nextTick()
    escape()
    expect(cancel).toHaveBeenCalledOnce()
    visible.value = true
    await nextTick()
    escape()
    expect(cancel).toHaveBeenCalledTimes(2)
  } finally { wrapper.unmount() }
  escape()
  expect(cancel).toHaveBeenCalledTimes(2)
  expect(close).not.toHaveBeenCalled()
})
