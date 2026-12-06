import { App } from '@capacitor/app'
import { Capacitor } from '@capacitor/core'
import { StatusBar, Style } from '@capacitor/status-bar'
import { watch } from 'vue'
import type { Router } from 'vue-router'
import { theme } from '../theme/seasonal-theme'

export const androidApkPath = '/downloads/pam-android-latest.apk'

export function isAndroid() {
  return Capacitor.isNativePlatform() && Capacitor.getPlatform() === 'android'
}

function handleModalBack() {
  const dialog = Array.from(document.querySelectorAll<HTMLDialogElement>('dialog[open]')).at(-1)
  if (dialog) {
    if (dialog.dispatchEvent(new Event('cancel', { cancelable: true }))) dialog.close()
    return true
  }
  const overlay = Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"][aria-modal="true"]'))
    .find(element => element.getClientRects().length > 0)
  if (!overlay) return false
  const target = overlay.contains(document.activeElement) ? document.activeElement! : overlay
  target.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
  return true
}

export function installAndroidAdapters(router: Router): (() => void) | undefined {
  if (!isAndroid()) return

  const stopTheme = watch(theme, mode => {
    void StatusBar.setStyle({ style: mode === 'dark' ? Style.Dark : Style.Light }).catch(() => {})
  }, { immediate: true })
  const listener = App.addListener('backButton', ({ canGoBack }) => {
    if (handleModalBack()) return

    const route = router.currentRoute.value
    const back = router.options.history.state.back
    if (canGoBack && typeof back === 'string' && back.startsWith('/') && !back.startsWith('//')) {
      const previous = router.resolve(back)
      if (previous.matched.length && previous.meta.requiresSession === route.meta.requiresSession) {
        router.back()
        return
      }
    }
    if (route.meta.requiresSession) {
      const home = route.meta.requiresAdmin ? 'admin-accounts' : 'overview'
      if (route.name !== home) {
        void router.replace({ name: home }).catch(() => {})
        return
      }
    }
    void App.minimizeApp().catch(() => {})
  }).catch(() => undefined)

  return () => {
    stopTheme()
    void listener.then(handle => handle?.remove()).catch(() => {})
  }
}
