import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, shallowRef, ref, watch } from 'vue'
import { api, ApiClient } from '../../api/client'
import type { ManualTransport } from '../manual/types'
import { formatError } from './error-messages'
import { readQueryClient } from './query-client'
export type ReadTransport = ManualTransport
export function problem(error: unknown): string {
  return formatError(error)
}
type CacheOptions<T> = { restorePublic?: () => Promise<T | undefined>; key: string | (() => string); transport: ReadTransport; freshForMs?: number; coalesce?: boolean }
type Snapshot<T> = { value: T; receivedAt: string }
const transports = new WeakMap<ReadTransport, number>()
let transportSequence = 0, requestSequence = 0, sessionVersion = 0
function transportId(transport: ReadTransport) {
  const existing = transports.get(transport)
  if (existing !== undefined) return existing
  const identity = ++transportSequence
  transports.set(transport, identity)
  return identity
}
watch(() => [api.state.sessionEpoch, api.state.authenticated], () => {
  sessionVersion++
  readQueryClient.clear()
}, { flush: 'sync' })
const copy = <T>(value: T): T => typeof structuredClone === 'function' ? structuredClone(value) : JSON.parse(JSON.stringify(value)) as T

function equalJson(left: unknown, right: unknown): boolean {
  if (left === right) return true
  if (!left || !right || typeof left !== 'object' || typeof right !== 'object') return false
  if (Array.isArray(left)) return Array.isArray(right) && left.length === right.length
    && left.every((item, i) => equalJson(item, right[i]))
  if (Array.isArray(right)) return false
  const keys = Object.keys(left)
  return keys.length === Object.keys(right).length && keys.every(key =>
    Object.hasOwn(right, key) && equalJson((left as Record<string, unknown>)[key], (right as Record<string, unknown>)[key]))
}

function pruneSnapshots(transport: number) {
  const entries = readQueryClient.getQueryCache().findAll({ queryKey: ['display', transport] })
    .filter(entry => entry.state.fetchStatus === 'idle')
    .sort((a, b) => a.state.dataUpdatedAt - b.state.dataUpdatedAt)
  for (const entry of entries.slice(0, Math.max(0, entries.length - 80))) {
    readQueryClient.removeQueries({ queryKey: entry.queryKey, exact: true })
  }
}

/** Opt-in caches contain decoded display DTOs only, never command/preview contexts. */
export function useResource<T>(loader: () => Promise<T>, cache?: CacheOptions<T>,
  options?: { immediate?: boolean; retainErrorWhileRefreshing?: boolean; refreshOnKeyChange?: boolean }) {
  const value = shallowRef<T | null>(null), busy = ref(false), error = ref(''), receivedAt = ref<string | null>(null)
  let generation = 0, active = false
  const key = computed(() => typeof cache?.key === 'function' ? cache.key() : cache?.key ?? '')
  const version = () => `${api.state.sessionEpoch}:${cache?.transport instanceof ApiClient ? cache.transport.readVersion : ''}`
  const queryKey = (name = key.value, revision = version()) => cache && name
    ? ['display', transportId(cache.transport), name, sessionVersion, revision] as const : null
  function snapshot() {
    const identity = queryKey()
    const saved = identity && readQueryClient.getQueryState<Snapshot<T>>(identity)
    if (saved && Date.now() - saved.dataUpdatedAt < 300_000) return saved
  }
  function restore() {
    generation++; busy.value = false
    const saved = snapshot()
    value.value = saved?.data ? copy(saved.data.value) : null
    receivedAt.value = saved?.data?.receivedAt ?? null; error.value = saved?.error ? problem(saved.error) : ''
    return saved
  }
  function ensure() {
    const saved = snapshot()
    if (!saved?.data || saved.error || Date.now() - saved.dataUpdatedAt >= (cache?.freshForMs ?? 30_000)) return refresh()
  }
  async function refresh() {
    const own = ++generation, session = sessionVersion, requestedKey = key.value, requestedVersion = version()
    const identity = queryKey(requestedKey, requestedVersion)
    const isCurrent = () => own === generation && session === sessionVersion && requestedKey === key.value
    let invalidated = false
    busy.value = true
    if (!options?.retainErrorWhileRefreshing) error.value = ''
    try {
      // Disk never satisfies a refresh. A late read cannot overwrite a network response.
      if (value.value === null && cache?.restorePublic) {
        void cache.restorePublic().then(saved => {
          if (saved !== undefined && isCurrent() && busy.value && requestedVersion === version()
            && value.value === null) value.value = saved
        }).catch(() => undefined)
      }
      const shared = identity && cache?.coalesce !== false
      const result = await readQueryClient.fetchQuery({
        queryKey: shared ? identity : ['uncached', ++requestSequence],
        queryFn: async () => ({ value: await loader(), receivedAt: new Date().toISOString() }),
        gcTime: shared ? 300_000 : 0,
        staleTime: 0,
        structuralSharing: false,
      })
      if (!isCurrent()) return
      if (requestedVersion !== version()) { invalidated = true; return }
      // Read contracts are JSON-only. Retain object identity on an unchanged
      // snapshot so mounted tables, chart tooltips and drafts stay undisturbed.
      if (!equalJson(value.value, result.value)) value.value = identity ? copy(result.value) : result.value
      receivedAt.value = result.receivedAt
      error.value = ''
      if (identity && !shared) readQueryClient.setQueryData(identity, result)
      if (identity) pruneSnapshots(identity[1])
    } catch (cause) {
      if (isCurrent()) {
        if (requestedVersion !== version()) invalidated = true
        else {
          error.value = problem(cause)
        }
      }
    } finally {
      if (own === generation) {
        busy.value = false
        // A write superseded this display read. Fetch its new version instead
        // of leaving a first visit silently empty; never retry the write.
        if (invalidated && active) void refresh()
      }
    }
  }
  const clear = () => { generation++; value.value = null; receivedAt.value = null; busy.value = false; error.value = '登录状态已变化，请重新登录后读取。' }
  watch(() => api.state.sessionEpoch, clear, { flush: 'sync' })
  watch(() => api.state.authenticated, state => { if (state === false) clear() }, { flush: 'sync' })
  restore()
  watch(key, () => { restore(); if (active && options?.refreshOnKeyChange !== false) void ensure() }, { flush: 'sync' })
  if (cache?.transport instanceof ApiClient) watch(() => (cache.transport as ApiClient).state.sessionEpoch, clear, { flush: 'sync' })
  function activate() {
    if (active) return
    active = true
    if (options?.immediate !== false) void ensure()
  }
  onMounted(activate)
  onActivated(activate)
  onDeactivated(() => { active = false })
  onBeforeUnmount(() => { active = false; generation++; value.value = null })
  return { value, busy, error, receivedAt, refresh, ensure }
}
