import { onBeforeUnmount, watch } from 'vue'
import { api, ApiClient } from '../../api/client'
import type { ReadTransport } from './resource'

const followUps = [1500, 2500, 5000] as const

/** Poll the published snapshot after a successful save. Each read settles before the next. */
export function usePostSaveRefresh(refresh: () => Promise<unknown>, getGeneration: () => number | undefined,
  transport: ReadTransport) {
  const session = transport instanceof ApiClient ? transport.state : api.state
  let timer: ReturnType<typeof setTimeout> | undefined
  let active: { baseline: number | undefined; minimumGeneration?: number } | undefined
  let disposed = false

  function cancel() {
    clearTimeout(timer)
    active = undefined
  }
  function dispose() {
    disposed = true
    cancel()
  }
  watch(() => [api.state.sessionEpoch, api.state.authenticated === false, session.sessionEpoch, session.authenticated === false],
    dispose, { flush: 'sync' })
  onBeforeUnmount(dispose)

  function advanced(cycle: NonNullable<typeof active>, generation: number | undefined) {
    if (generation === undefined) return false
    if (cycle.minimumGeneration !== undefined) return generation >= cycle.minimumGeneration
    return cycle.baseline !== undefined && generation > cycle.baseline
  }
  watch(getGeneration, generation => {
    if (active && advanced(active, generation)) cancel()
  }, { flush: 'sync' })

  return function refreshAfterSave(baseline = getGeneration(), minimumGeneration?: number) {
    cancel()
    if (disposed || api.state.authenticated === false || session.authenticated === false) return
    const cycle = { baseline, minimumGeneration }
    active = cycle
    const started = Date.now()

    async function attempt(retry: number) {
      try { await refresh() } catch { /* The owning read handles its error state. */ }
      if (active !== cycle) return
      const generation = getGeneration()
      const delay = followUps[retry]
      if (advanced(cycle, generation) || delay === undefined) { cancel(); return }
      // The first readable snapshot supplies a comparison point if the page had none at save time.
      cycle.baseline ??= generation
      timer = setTimeout(() => { void attempt(retry + 1) }, Math.max(0, started + delay - Date.now()))
    }

    void attempt(0)
  }
}
