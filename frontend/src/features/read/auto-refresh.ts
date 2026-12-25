import { onActivated, onBeforeUnmount, onDeactivated, onMounted, watch } from 'vue'
import { api } from '../../api/client'

/** Reads only. The view owns initial loading and any draft/preview exclusion. */
export function useAutoRefresh(refresh: () => Promise<unknown>, blocked: () => boolean, intervalMs = 60_000,
  failed: () => boolean = () => false, backoffFrom = 1) {
  const epoch = api.state.sessionEpoch
  let timer: ReturnType<typeof setTimeout> | undefined
  let disposed = false, running = false, lastAttempt = Date.now()
  let active = false, failures = 0, retryAt = 0
  const available = () => active && !disposed && api.state.sessionEpoch === epoch && api.state.authenticated !== false
    && document.visibilityState === 'visible' && navigator.onLine
  const editing = () => document.activeElement instanceof HTMLElement
    && (document.activeElement.matches('input,textarea,select') || document.activeElement.isContentEditable)
  function cancel() { if (timer !== undefined) clearTimeout(timer); timer = undefined }
  function schedule(delay = intervalMs) {
    cancel()
    if (available()) timer = setTimeout(() => { void update() }, delay)
  }
  async function update() {
    cancel()
    if (!available() || running) return
    if (blocked() || editing()) { schedule(); return }
    running = true
    try {
      await refresh()
      failures = failed() ? failures + 1 : 0
    } catch {
      failures++
    } finally {
      running = false
      lastAttempt = Date.now()
      const delay = intervalMs * 2 ** Math.min(Math.max(0, failures - backoffFrom + 1), 3)
      retryAt = failures ? Date.now() + delay : 0
      schedule(delay)
    }
  }
  function resume() {
    if (!available()) { cancel(); return }
    if (running) return
    if (retryAt > Date.now()) { schedule(retryAt - Date.now()); return }
    if (Date.now() - lastAttempt >= intervalMs) void update()
    else if (timer === undefined) schedule(Math.max(0, lastAttempt + intervalMs - Date.now()))
  }
  function activate() {
    if (active || disposed) return
    active = true
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('focus', resume)
    window.addEventListener('online', resume)
    window.addEventListener('offline', resume)
    resume()
  }
  function pause() {
    active = false
    cancel()
    document.removeEventListener('visibilitychange', resume)
    window.removeEventListener('focus', resume)
    window.removeEventListener('online', resume)
    window.removeEventListener('offline', resume)
  }
  watch(() => [api.state.sessionEpoch, api.state.authenticated], () => {
    if (api.state.sessionEpoch !== epoch || api.state.authenticated === false) { disposed = true; pause() }
  }, { flush: 'sync' })
  onMounted(activate)
  onActivated(activate)
  onDeactivated(pause)
  onBeforeUnmount(() => { disposed = true; pause() })
}
