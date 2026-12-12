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

type Layer = { close: () => void; native?: HTMLDialogElement }
const layers: Layer[] = []
let observer: MutationObserver | undefined
let clients = 0

function trackDialog(native: HTMLDialogElement) {
  if (!native.open || !native.isConnected || layers.some(item => item.native === native)) return
  layers.push({ native, close() {
    if (native.dispatchEvent(new Event('cancel', { cancelable: true }))) native.close()
  } })
}

function syncDialogs(records: MutationRecord[]) {
  for (const record of records) {
    if (record.target instanceof HTMLDialogElement) trackDialog(record.target)
    record.addedNodes.forEach(node => {
      if (node instanceof HTMLDialogElement) trackDialog(node)
      else if (node instanceof Element) node.querySelectorAll<HTMLDialogElement>('dialog[open]').forEach(trackDialog)
    })
  }
  for (const layer of [...layers]) {
    if (layer.native && (!layer.native.open || !layer.native.isConnected)) layers.splice(layers.indexOf(layer), 1)
  }
}

function topLayer() {
  syncDialogs(observer?.takeRecords() ?? [])
  return layers.at(-1)
}

function handleModalBack() {
  const layer = topLayer()
  if (!layer) return false
  layer.close()
  return true
}

function escape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.isComposing || !topLayer()) return
  event.preventDefault()
  event.stopImmediatePropagation()
  if (!event.repeat) handleModalBack()
}

function listenForLayers() {
  if (++clients === 1) {
    window.addEventListener('keydown', escape, true)
    observer = new MutationObserver(syncDialogs)
    observer.observe(document.body, { subtree: true, childList: true, attributeFilter: ['open'] })
    document.querySelectorAll<HTMLDialogElement>('dialog[open]').forEach(trackDialog)
  }
  return () => {
    if (--clients) return
    observer?.disconnect()
    observer = undefined
    layers.length = 0
    window.removeEventListener('keydown', escape, true)
  }
}

export function registerOverlay(close: () => void) {
  const stop = listenForLayers()
  const previous = topLayer()
  const opener = document.activeElement
  const layer = { close }
  layers.push(layer)
  return {
    active: () => topLayer() === layer,
    remove() {
      if (!layers.includes(layer)) return
      const active = topLayer() === layer
      layers.splice(layers.indexOf(layer), 1)
      stop()
      if (active && topLayer() === previous && opener instanceof HTMLElement && opener.isConnected) {
        opener.focus({ preventScroll: true })
      }
    },
  }
}

export function trackViewport() {
  if (!window.visualViewport) return () => {}
  const viewport = window.visualViewport
  const root = document.documentElement
  let frame = 0
  function resize() {
    root.style.setProperty('--pam-vvh', viewport.height + 'px')
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(() => {
      const field = document.activeElement
      if (!(field instanceof HTMLElement && field.matches('input,select,textarea,[contenteditable]'))) return
      const rect = field.getBoundingClientRect()
      if (rect.bottom > viewport.offsetTop + viewport.height - 88 || rect.top < viewport.offsetTop + 44) {
        field.scrollIntoView?.({ block: 'center', inline: 'nearest' })
      }
    })
  }
  resize()
  viewport.addEventListener('resize', resize)
  viewport.addEventListener('scroll', resize)
  document.addEventListener('focusin', resize)
  return () => {
    cancelAnimationFrame(frame)
    viewport.removeEventListener('resize', resize)
    viewport.removeEventListener('scroll', resize)
    document.removeEventListener('focusin', resize)
    root.style.removeProperty('--pam-vvh')
  }
}

export function installAndroidAdapters(router: Router): (() => void) | undefined {
  if (!isAndroid()) return

  const stopLayers = listenForLayers()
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
    stopLayers()
    stopTheme()
    void listener.then(handle => handle?.remove()).catch(() => {})
  }
}
