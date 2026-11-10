import { onBeforeUnmount, onMounted, watch } from 'vue'
import { api } from '../../api/client'

/** Reads only. The view owns initial loading and any draft/preview exclusion. */
export function useAutoRefresh(refresh: () => Promise<unknown>, blocked: () => boolean, intervalMs = 60_000) {
  const epoch = api.state.sessionEpoch
  let timer: ReturnType<typeof setTimeout> | undefined
  let disposed = false, running = false, lastAttempt = Date.now()
  const available = () => !disposed && api.state.sessionEpoch === epoch && api.state.authenticated !== false
    && document.visibilityState === 'visible' && navigator.onLine
  const editing = () => document.activeElement instanceof HTMLElement
    && (document.activeElement.matches('input,textarea,select') || document.activeElement.isContentEditable)
  function cancel() { if (timer !== undefined) clearTimeout(timer); timer = undefined }
  function schedule() {
    cancel()
    if (available()) timer = setTimeout(() => { void update() }, intervalMs)
  }
  async function update() {
    cancel()
    if (!available() || running) return
    if (blocked() || editing()) { schedule(); return }
    running = true; lastAttempt = Date.now()
    try { await refresh() }
    finally { running = false; schedule() }
  }
  function resume() {
    if (!available()) { cancel(); return }
    if (running) return
    if (Date.now() - lastAttempt >= 5_000) void update()
    else schedule()
  }
  watch(() => [api.state.sessionEpoch, api.state.authenticated], () => {
    if (api.state.sessionEpoch !== epoch || api.state.authenticated === false) { disposed = true; cancel() }
  }, { flush: 'sync' })
  onMounted(() => {
    schedule()
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('focus', resume)
    window.addEventListener('online', resume)
    window.addEventListener('offline', resume)
  })
  onBeforeUnmount(() => {
    disposed = true; cancel()
    document.removeEventListener('visibilitychange', resume)
    window.removeEventListener('focus', resume)
    window.removeEventListener('online', resume)
    window.removeEventListener('offline', resume)
  })
}
