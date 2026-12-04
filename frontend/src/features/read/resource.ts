import { computed, onActivated, onBeforeUnmount, onMounted, shallowRef, ref, watch } from 'vue'
import { api, ApiClient } from '../../api/client'
import type { ManualTransport } from '../manual/types'
import { formatError } from './error-messages'
export type ReadTransport = ManualTransport
export function problem(error: unknown): string {
  return formatError(error)
}
type CacheOptions = { key: string | (() => string); transport: ReadTransport; freshForMs?: number; coalesce?: boolean }
type Snapshot = { value: unknown; receivedAt: string; storedAt: number; version: string; error: string }
type PendingRead = { promise: Promise<unknown>; shared: boolean }
type TransportCache = { snapshots: Map<string, Snapshot>; pending: Map<string, PendingRead> }
let caches = new WeakMap<ReadTransport, TransportCache>()
watch(() => [api.state.sessionEpoch, api.state.authenticated], () => { caches = new WeakMap() }, { flush: 'sync' })
const copy = <T>(value: T): T => typeof structuredClone === 'function' ? structuredClone(value) : JSON.parse(JSON.stringify(value)) as T

function coalesceRead<T>(pending: TransportCache['pending'], key: string, version: string, loader: () => Promise<T>) {
  const id = JSON.stringify([key, version])
  const existing = pending.get(id)
  if (existing) {
    existing.shared = true
    return existing
  }
  const request: PendingRead = {
    promise: loader().finally(() => { pending.delete(id) }),
    shared: false,
  }
  pending.set(id, request)
  return request
}

/** Opt-in caches contain decoded display DTOs only, never command/preview contexts. */
export function useResource<T>(loader: () => Promise<T>, cache?: CacheOptions,
  options?: { immediate?: boolean; retainErrorWhileRefreshing?: boolean; refreshOnKeyChange?: boolean }) {
  const value = shallowRef<T | null>(null), busy = ref(false), error = ref(''), receivedAt = ref<string | null>(null)
  let generation = 0, mounted = false
  const key = computed(() => typeof cache?.key === 'function' ? cache.key() : cache?.key ?? '')
  const version = () => `${api.state.sessionEpoch}:${cache?.transport instanceof ApiClient ? cache.transport.readVersion : ''}`
  function transportCache() {
    if (!cache) return null
    let values = caches.get(cache.transport)
    if (!values) {
      values = { snapshots: new Map(), pending: new Map() }
      caches.set(cache.transport, values)
    }
    return values
  }
  function snapshot() {
    const values = transportCache()?.snapshots, saved = values?.get(key.value)
    if (saved && (saved.version !== version() || Date.now() - saved.storedAt >= 300_000)) {
      values?.delete(key.value); return undefined
    }
    return saved
  }
  function restore() {
    generation++; busy.value = false
    const saved = snapshot()
    value.value = saved ? copy(saved.value) as T : null
    receivedAt.value = saved?.receivedAt ?? null; error.value = saved?.error ?? ''
    return saved
  }
  function ensure() {
    const saved = snapshot()
    if (!saved || saved.error || Date.now() - saved.storedAt >= (cache?.freshForMs ?? 30_000)) return refresh()
  }
  async function refresh() {
    const own = ++generation, session = api.state.sessionEpoch, requestedKey = key.value, requestedVersion = version()
    const sessionCache = caches, currentCache = transportCache()
    const isCurrent = () => own === generation && session === api.state.sessionEpoch && requestedKey === key.value
      && (!cache || sessionCache === caches)
    let invalidated = false
    busy.value = true
    if (!options?.retainErrorWhileRefreshing) error.value = ''
    try {
      const request = currentCache && requestedKey && cache?.coalesce !== false
        ? coalesceRead(currentCache.pending, requestedKey, requestedVersion, loader) : null
      const result = request ? await request.promise as T : await loader()
      if (!isCurrent()) return
      if (requestedVersion !== version()) { invalidated = true; return }
      const next = request?.shared ? copy(result) : result
      // Read contracts are JSON-only. Retain object identity on an unchanged
      // snapshot so mounted tables, chart tooltips and drafts stay undisturbed.
      if (value.value === null || JSON.stringify(value.value) !== JSON.stringify(next)) value.value = next
      receivedAt.value = new Date().toISOString()
      error.value = ''
      const values = currentCache?.snapshots
      if (values && requestedKey) {
        values.delete(requestedKey)
        values.set(requestedKey, { value: copy(next), receivedAt: receivedAt.value, storedAt: Date.now(), version: requestedVersion, error: '' })
        while (values.size > 80) values.delete(values.keys().next().value!)
      }
    } catch (cause) {
      if (isCurrent()) {
        if (requestedVersion !== version()) invalidated = true
        else {
          error.value = problem(cause)
          const saved = snapshot(); if (saved) saved.error = error.value
        }
      }
    } finally {
      if (own === generation) {
        busy.value = false
        // A write superseded this display read. Fetch its new version instead
        // of leaving a first visit silently empty; never retry the write.
        if (invalidated && mounted) void refresh()
      }
    }
  }
  const clear = () => { generation++; value.value = null; receivedAt.value = null; busy.value = false; error.value = '登录状态已变化，请重新登录后读取。' }
  watch(() => api.state.sessionEpoch, clear, { flush: 'sync' })
  watch(() => api.state.authenticated, state => { if (state === false) clear() }, { flush: 'sync' })
  restore()
  watch(key, () => { restore(); if (mounted && options?.refreshOnKeyChange !== false) void ensure() }, { flush: 'sync' })
  if (cache?.transport instanceof ApiClient) watch(() => (cache.transport as ApiClient).state.sessionEpoch, clear, { flush: 'sync' })
  onMounted(() => { mounted = true; if (options?.immediate !== false) void ensure() })
  onActivated(() => { if (mounted && options?.immediate !== false) void ensure() })
  onBeforeUnmount(() => { generation++; value.value = null })
  return { value, busy, error, receivedAt, refresh, ensure }
}
