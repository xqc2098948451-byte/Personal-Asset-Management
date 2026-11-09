import { computed, shallowReactive, watch } from 'vue'
import { api } from '../../api/client'
import type { ManualModule } from '../manual/types'

export type FactReceipt = { id: string; module: ManualModule; period: string; as_of_date: string;
  published_generation: number; description: string }
/** This is the generation of a persisted ValuationRun, never a live system/context generation. */
export type CapturedAssessment = { run_id: string; data_generation: number }
const receipts = shallowReactive(new Map<string, FactReceipt>())
watch(() => api.state.sessionEpoch, () => receipts.clear(), { flush: 'sync' })
watch(() => api.state.authenticated, state => { if (state === false) receipts.clear() }, { flush: 'sync' })

export function rememberReceipt(receipt: FactReceipt, sessionEpoch = api.state.sessionEpoch) {
  if (sessionEpoch !== api.state.sessionEpoch || api.state.authenticated === false) return
  receipts.set(receipt.id, { ...receipt })
}

export function usePendingReceipts(module: () => ManualModule, assessment: () => CapturedAssessment | null | undefined) {
  // Asset read envelopes bind data_generation to the immutable capture. A context
  // GET's current generation says nothing about which facts the old run contains.
  watch([assessment, () => receipts.size], ([capture]) => {
    if (!capture?.run_id || !Number.isSafeInteger(capture.data_generation)) return
    for (const [id, receipt] of receipts) {
      if (receipt.module === module() && capture.data_generation >= receipt.published_generation) receipts.delete(id)
    }
  }, { immediate: true })
  return computed(() => [...receipts.values()].filter(receipt => receipt.module === module()))
}
