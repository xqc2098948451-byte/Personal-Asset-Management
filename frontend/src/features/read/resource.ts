import { computed, onBeforeUnmount, onMounted, shallowRef, ref, watch } from 'vue'
import { api, ApiClient, ApiError } from '../../api/client'
import type { ManualTransport } from '../manual/types'
export type ReadTransport = ManualTransport
export function problem(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'READ_TIMEOUT') return '资料读取超时，请重试；已有内容保留。'
    if (['AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED'].includes(error.code)) return '登录已失效或没有访问权限，请重新登录。'
    if (error.code === 'INCONSISTENT_RUN') return '数据批次或策略不一致，请重新读取后查看。'
    if (error.code === 'CURRENT_ASSESSMENT_UNAVAILABLE') return '当前估值暂不可用，请重试读取；仍可通过录入入口提交事实。'
    if (error.code === 'INVALID_RESPONSE') return '返回数据不符合已发布合同，当前内容不可用。'
    return `服务暂时不可用（${error.code}），请稍后重试。`
  }
  return '网络或数据读取失败，请稍后重试。'
}
type CacheOptions = { key: string | (() => string); transport: ReadTransport; freshForMs?: number }
type Snapshot = { value: unknown; receivedAt: string; storedAt: number; version: string; error: string }
let caches = new WeakMap<ReadTransport, Map<string, Snapshot>>()
watch(() => [api.state.sessionEpoch, api.state.authenticated], () => { caches = new WeakMap() }, { flush: 'sync' })
const copy = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T
/** Opt-in caches contain decoded display DTOs only, never command/preview contexts. */
export function useResource<T>(loader: () => Promise<T>, cache?: CacheOptions,
  options?: { immediate?: boolean; retainErrorWhileRefreshing?: boolean }) {
  const value = shallowRef<T | null>(null), busy = ref(false), error = ref(''), receivedAt = ref<string | null>(null)
  let generation = 0, mounted = false
  const key = computed(() => typeof cache?.key === 'function' ? cache.key() : cache?.key ?? '')
  const version = () => `${api.state.sessionEpoch}:${cache?.transport instanceof ApiClient ? cache.transport.readVersion : ''}`
  function entries() {
    if (!cache) return null
    let values = caches.get(cache.transport)
    if (!values) { values = new Map(); caches.set(cache.transport, values) }
    return values
  }
  function snapshot() {
    const values = entries(), saved = values?.get(key.value)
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
  function readIfNeeded() {
    const saved = snapshot()
    if (!saved || saved.error || Date.now() - saved.storedAt >= (cache?.freshForMs ?? 30_000)) void refresh()
  }
  async function refresh() {
    const own = ++generation, session = api.state.sessionEpoch, requestedKey = key.value, requestedVersion = version()
    let invalidated = false
    busy.value = true
    if (!options?.retainErrorWhileRefreshing) error.value = ''
    try {
      const next = await loader()
      if (own !== generation || session !== api.state.sessionEpoch || requestedKey !== key.value) return
      if (requestedVersion !== version()) { invalidated = true; return }
      // Read contracts are JSON-only. Retain object identity on an unchanged
      // snapshot so mounted tables, chart tooltips and drafts stay undisturbed.
      if (JSON.stringify(value.value) !== JSON.stringify(next)) value.value = next
      receivedAt.value = new Date().toISOString()
      error.value = ''
      const values = entries()
      if (values && requestedKey) {
        values.delete(requestedKey)
        values.set(requestedKey, { value: copy(next), receivedAt: receivedAt.value, storedAt: Date.now(), version: requestedVersion, error: '' })
        while (values.size > 80) values.delete(values.keys().next().value!)
      }
    } catch (cause) {
      if (own === generation && session === api.state.sessionEpoch && requestedKey === key.value) {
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
  watch(key, () => { restore(); if (mounted) readIfNeeded() }, { flush: 'sync' })
  if (cache?.transport instanceof ApiClient) watch(() => (cache.transport as ApiClient).state.sessionEpoch, clear, { flush: 'sync' })
  onMounted(() => { mounted = true; if (options?.immediate !== false) readIfNeeded() })
  onBeforeUnmount(() => { generation++; value.value = null })
  return { value, busy, error, receivedAt, refresh }
}
