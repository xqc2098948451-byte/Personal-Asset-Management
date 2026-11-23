<script setup lang="ts">
import { ref } from 'vue'
import { api, draftMemory } from '../../api/client'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import { chinaToday } from './format'
import { isBusinessDate, isBusinessPeriod } from '../manual/protocol-time'
import type { ManualAction, ManualModule, ManualTransport } from '../manual/types'
import type { PendingManualOperation } from '../manual/state'
import { rememberReceipt, usePendingReceipts } from './pending-receipts'
import type { CapturedAssessment, FactReceipt } from './pending-receipts'
const props = defineProps<{ module: ManualModule; transport: ManualTransport; contextual?: boolean; assessment?: CapturedAssessment | null }>()
defineEmits<{ saved: [id: string] }>()
const asOf = ref(chinaToday()), period = ref(asOf.value.slice(0, 7)), open = ref(false)
const archiveId = ref<string>(), initialAction = ref<ManualAction>(), error = ref('')
let openingEpoch = api.state.sessionEpoch
const pendingReceipts = usePendingReceipts(() => props.module, () => props.assessment)
function recorded(receipt: FactReceipt) { rememberReceipt(receipt, openingEpoch) }
function start(action?: ManualAction, id?: string) {
  error.value = ''
  if (!isBusinessDate(asOf.value) || !isBusinessPeriod(period.value)) { error.value = '请填写有效的确认月份和事实日期。'; return }
  openingEpoch = api.state.sessionEpoch
  initialAction.value = action; archiveId.value = id; open.value = true
}
function resumePending(operation: PendingManualOperation) {
  if (operation.kind === 'archive') start(undefined, operation.holdingId)
  else if (operation.kind === 'confirmation') start()
  else start(operation)
}
function changePeriod(value: string) {
  if (!isBusinessPeriod(value)) return
  period.value = value
  asOf.value = value === chinaToday().slice(0, 7) ? chinaToday() : `${value}-01`
}
defineExpose({
  addHolding: () => {
    if (props.contextual && props.module === 'cash') {
      const unfinished = [...draftMemory].find(([key, value]) => key.startsWith('manual:cash:')
        && (value as { pending?: unknown })?.pending)
      const today = chinaToday()
      period.value = unfinished?.[0].split(':')[2] ?? today.slice(0, 7)
      asOf.value = period.value === today.slice(0, 7) ? today : period.value + '-01'
    }
    start({ kind: 'holding-add' })
  },
  editHolding: (id: string) => start({ kind: 'holding-edit', holdingId: id }),
  addDca: () => start({ kind: 'dca-add' }),
  editDca: (id: string) => start({ kind: 'dca-edit', holdingId: id }),
  archive: (id: string) => start(undefined, id),
})
</script>
<template><div class="manual-controls"><div v-if="!contextual" class="read-actions">
  <label>确认月份 <input v-model="period" aria-label="确认月份" type="month" :disabled="open"></label>
  <label>事实日期 <input v-model="asOf" aria-label="事实日期" type="date" :disabled="open"></label>
  <button type="button" @click="start()">人工确认</button>
  </div><p v-if="error" role="alert">{{ error }}</p>
  <section v-for="receipt in pendingReceipts" :key="receipt.id" data-pending-receipt role="status" class="read-notice">
    <strong>{{ receipt.description }}：已录入，待估值更新。</strong>
    <p>{{ receipt.period }} · 事实截至 {{ receipt.as_of_date }} · 回执 {{ receipt.id }}</p>
    <p>列表与指标仍按已发布估值展示；包含本次事实的新估值发布后，此提示自动撤下。</p>
  </section>
  <ManualConfirmationDrawer v-model="open" :module="module" :period="period" :as-of="asOf" :initial-action="initialAction"
    :archive-holding-id="archiveId" :show-period-selector="contextual" :transport="transport" @update:period="changePeriod"
    @recorded="recorded" @saved="$emit('saved', $event)" @archive-request="start(undefined, $event)" @resume-pending="resumePending" />
</div></template>
<style scoped>[data-pending-receipt]{overflow-wrap:anywhere}[data-pending-receipt] p{margin:6px 0 0}</style>
