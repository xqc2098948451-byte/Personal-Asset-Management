import { computed, ref } from 'vue'
import { useAutoRefresh } from './auto-refresh'
import { readEnvelope } from './contracts'
import type { Decoder } from './decode'
import { useFundEvidence } from './fund-evidence'
import { usePostSaveRefresh } from './post-save-refresh'
import { useResource, type ReadTransport } from './resource'

export const fundTabs = [{ value: 'holdings', name: '持仓' }, { value: 'dca', name: '定投计划' }, { value: 'pool', name: '基金池' }] as const

export function useFundWorkspace<T>(client: ReadTransport, module: 'equity' | 'gold', decode: Decoder<T>, refreshPool?: () => Promise<unknown> | undefined) {
  const tab = ref('holdings')
  const page = useResource(async () => readEnvelope(await client.request(`/api/v1/${module}/`), 'asset-read-v1', decode),
    { key: `${module}:overview`, transport: client })
  const value = page.value, data = computed(() => value.value?.data)
  const { refresh: refreshEvidence, ...evidence } = useFundEvidence(client, value)
  async function refresh() { await Promise.all([page.refresh(), refreshEvidence(), refreshPool?.()]) }
  const refreshAfterSave = usePostSaveRefresh(refresh, () => value.value?.data_generation, client)
  useAutoRefresh(refresh, () => page.busy.value, 60_000,
    () => !!(page.error.value || evidence.checkView.value.error || evidence.riskError.value))
  return { tab, page, value, data, refresh, refreshAfterSave, ...evidence }
}
