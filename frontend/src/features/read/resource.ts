import { onBeforeUnmount, onMounted, shallowRef, ref, watch } from 'vue'
import { api, ApiError } from '../../api/client'
import type { ManualTransport } from '../manual/types'
export type ReadTransport = ManualTransport
export function problem(error: unknown): string {
  if (error instanceof ApiError) {
    if (['AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED'].includes(error.code)) return '登录已失效或没有访问权限，请重新登录。'
    if (error.code === 'INCONSISTENT_RUN') return '数据批次或策略不一致，请重新读取后查看。'
    if (error.code === 'CURRENT_ASSESSMENT_UNAVAILABLE') return '当前估值暂不可用，请重试读取；仍可通过录入入口提交事实。'
    if (error.code === 'INVALID_RESPONSE') return '返回数据不符合已发布合同，当前内容不可用。'
    return `服务暂时不可用（${error.code}），请稍后重试。`
  }
  return '网络或数据读取失败，请稍后重试。'
}
/** Per-mount memory only; stale responses cannot cross refresh/unmount/session boundaries. */
export function useResource<T>(loader: () => Promise<T>) {
  const value = shallowRef<T | null>(null), busy = ref(false), error = ref(''), receivedAt = ref<string | null>(null)
  let generation = 0
  async function refresh() {
    const own = ++generation, session = api.state.sessionEpoch
    busy.value = true; error.value = ''
    try {
      const next = await loader()
      if (own !== generation || session !== api.state.sessionEpoch) return
      // Read contracts are JSON-only. Retain object identity on an unchanged
      // snapshot so mounted tables, chart tooltips and drafts stay undisturbed.
      if (JSON.stringify(value.value) !== JSON.stringify(next)) value.value = next
      receivedAt.value = new Date().toISOString()
    } catch (cause) {
      if (own === generation && session === api.state.sessionEpoch) error.value = problem(cause)
    } finally { if (own === generation) busy.value = false }
  }
  const clear = () => { generation++; value.value = null; receivedAt.value = null; busy.value = false; error.value = '登录状态已变化，请重新登录后读取。' }
  watch(() => api.state.sessionEpoch, clear, { flush: 'sync' })
  watch(() => api.state.authenticated, state => { if (state === false) clear() }, { flush: 'sync' })
  onMounted(refresh)
  onBeforeUnmount(() => { generation++; value.value = null })
  return { value, busy, error, receivedAt, refresh }
}
