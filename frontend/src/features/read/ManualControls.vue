<script setup lang="ts">
import { ref } from 'vue'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import { chinaToday } from './format'
import { isBusinessDate, isBusinessPeriod } from '../manual/protocol-time'
import type { ManualModule, ManualTransport } from '../manual/types'
defineProps<{ module: ManualModule; transport: ManualTransport }>()
defineEmits<{ saved: [id: string] }>()
const asOf = ref(chinaToday()), period = ref(asOf.value.slice(0, 7)), open = ref(false), archiveId = ref<string>(), error = ref('')
function start(id?: string) {
  error.value = ''
  if (!isBusinessDate(asOf.value) || !isBusinessPeriod(period.value)) { error.value = '请填写有效的确认月份和事实日期。'; return }
  archiveId.value = id; open.value = true
}
defineExpose({ archive: (id: string) => start(id) })
</script>
<template><div class="manual-controls"><div class="read-actions">
  <label>确认月份 <input v-model="period" aria-label="确认月份" type="month" :disabled="open"></label>
  <label>事实日期 <input v-model="asOf" aria-label="事实日期" type="date" :disabled="open"></label>
  <button type="button" @click="start()">人工确认</button>
  </div><p v-if="error" role="alert">{{ error }}</p>
  <ManualConfirmationDrawer v-model="open" :module="module" :period="period" :as-of="asOf" :archive-holding-id="archiveId" :transport="transport"
    @saved="$emit('saved', $event)" @archive-request="start($event)" />
</div></template>
