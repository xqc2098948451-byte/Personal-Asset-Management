<script setup lang="ts">
import { ref } from 'vue'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import { chinaToday } from './format'
import { isBusinessDate, isBusinessPeriod } from '../manual/protocol-time'
import type { ManualAction, ManualModule, ManualTransport } from '../manual/types'
import type { PendingManualOperation } from '../manual/state'
defineProps<{ module: ManualModule; transport: ManualTransport; contextual?: boolean }>()
defineEmits<{ saved: [id: string] }>()
const asOf = ref(chinaToday()), period = ref(asOf.value.slice(0, 7)), open = ref(false)
const archiveId = ref<string>(), initialAction = ref<ManualAction>(), error = ref('')
function start(action?: ManualAction, id?: string) {
  error.value = ''
  if (!isBusinessDate(asOf.value) || !isBusinessPeriod(period.value)) { error.value = '请填写有效的确认月份和事实日期。'; return }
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
  addHolding: () => start({ kind: 'holding-add' }),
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
  <ManualConfirmationDrawer v-model="open" :module="module" :period="period" :as-of="asOf" :initial-action="initialAction"
    :archive-holding-id="archiveId" :show-period-selector="contextual" :transport="transport" @update:period="changePeriod"
    @saved="$emit('saved', $event)" @archive-request="start(undefined, $event)" @resume-pending="resumePending" />
</div></template>
