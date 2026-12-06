import { App } from '@capacitor/app'
import type { BackButtonListener } from '@capacitor/app'
import { Capacitor } from '@capacitor/core'
import type { PluginListenerHandle } from '@capacitor/core'
import { StatusBar, Style } from '@capacitor/status-bar'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { theme, toggleTheme } from '../theme/seasonal-theme'
import { installAndroidAdapters } from './android'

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
