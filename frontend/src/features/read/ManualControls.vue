<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDrawer } from 'element-plus'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import InvestmentSettlementForm from '../finance/InvestmentSettlementForm.vue'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import { chinaToday } from './format'
import { isBusinessDate, isBusinessPeriod } from '../manual/protocol-time'
import type { ManualAction, ManualModule, ManualTransport } from '../manual/types'
import type { PendingManualOperation } from '../manual/state'
import { rememberReceipt, usePendingReceipts } from './pending-receipts'
import type { CapturedAssessment, FactReceipt } from './pending-receipts'
const props = defineProps<{ module: ManualModule; transport: ManualTransport; contextual?: boolean; assessment?: CapturedAssessment | null }>()
const emit = defineEmits<{ saved: [id: string] }>()
const asOf = ref(chinaToday()), period = ref(asOf.value.slice(0, 7)), open = ref(false)
type SaleMode = 'close' | 'reduce'
const sale = ref<{ mode: SaleMode; id: string } | null>(null)
const saleForm = ref<InstanceType<typeof InvestmentSettlementForm>>()
let saleTrigger: HTMLElement | null = null
const unfinishedSale = computed(() => {
  if (!unresolvedMutations.size) return undefined
  for (const mode of ['close', 'reduce'] as const) {
    const draft = draftMemory.get(`investment-${mode}:${props.module}`) as {
      pending?: { body: { candidate?: { changes?: Array<{ holding_id?: string }> } } }
    } | undefined
    const id = draft?.pending?.body.candidate?.changes?.[0]?.holding_id
    if (id) return { mode, id }
  }
})
const saleLabel = (mode: SaleMode) => mode === 'close' ? '清仓' : '减仓'
const closeNotice = ref('')
const archiveId = ref<string>(), initialAction = ref<ManualAction>(), error = ref('')
let openingEpoch = api.state.sessionEpoch
const pendingReceipts = usePendingReceipts(() => props.module, () => props.assessment)
function recorded(receipt: FactReceipt) { rememberReceipt(receipt, openingEpoch) }
function start(action?: ManualAction, id?: string, resume = false) {
  error.value = ''
  if (props.contextual && !resume && (id || action?.kind === 'dca-remove')) {
    asOf.value = chinaToday()
    period.value = asOf.value.slice(0, 7)
  }
  if (!isBusinessDate(asOf.value) || !isBusinessPeriod(period.value)) { error.value = '请填写有效的确认月份和事实日期。'; return }
  openingEpoch = api.state.sessionEpoch
  initialAction.value = action; archiveId.value = id; open.value = true
}
function resumePending(operation: PendingManualOperation) {
  const { period: pendingPeriod, asOf: pendingDate, ...action } = operation
  period.value = pendingPeriod
  asOf.value = pendingDate
  if (action.kind === 'archive') start(undefined, action.holdingId, true)
  else if (action.kind === 'confirmation') start(undefined, undefined, true)
  else start(action, undefined, true)
}
function saleSettled() {
  const completed = sale.value
  dismissSale()
  if (!completed) return
  closeNotice.value = `${saleLabel(completed.mode)}款已计入所选现金账户。持仓列表将在下一估值批次更新。`
  emit('saved', completed.id)
}
function dismissSale() {
  sale.value = null
  if (saleTrigger?.isConnected) saleTrigger.focus({ preventScroll: true })
  saleTrigger = null
}
function startSale(mode: SaleMode, id: string) {
  closeNotice.value = ''
  error.value = ''
  const pending = unfinishedSale.value
  if (!pending && [...draftMemory].some(([key, value]) =>
    (key.startsWith(`manual:${props.module}:`) || key.startsWith('manual:cash:'))
    && (value as { pending?: unknown })?.pending)) {
    error.value = '请先在持仓页或现金页查询此前的人工确认结果，再登记卖出。'
    return
  }
  saleTrigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
  sale.value = pending ?? { mode, id }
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
  removeDca: (planId: string) => start({ kind: 'dca-remove', planId }),
  archive: (id: string) => start(undefined, id),
  closePosition: (id: string) => startSale('close', id),
  reducePosition: (id: string) => startSale('reduce', id),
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
  <p v-if="closeNotice" role="status" class="read-notice">{{ closeNotice }}</p>
  <button v-if="unfinishedSale" type="button" @click="startSale(unfinishedSale.mode, unfinishedSale.id)">查询未确认的{{ saleLabel(unfinishedSale.mode) }}结果</button>
  <ElDrawer v-if="module !== 'cash' && sale" :model-value="true" :title="sale.mode === 'close' ? '清仓并删除' : '减仓'" size="var(--asset-form-width)"
    class="manual-drawer compact-entry-drawer" modal-class="asset-form-backdrop" :with-header="false"
    :before-close="done => { if (!saleForm?.busy) done() }" @closed="dismissSale">
    <InvestmentSettlementForm ref="saleForm" :module="module" :transport="transport"
      :close-holding="sale.mode === 'close' ? sale.id : undefined" :reduce-holding="sale.mode === 'reduce' ? sale.id : undefined"
      @saved="saleSettled" />
  </ElDrawer>
  <ManualConfirmationDrawer v-model="open" :module="module" :period="period" :as-of="asOf" :initial-action="initialAction"
    :archive-holding-id="archiveId" :show-period-selector="contextual" :transport="transport" @update:period="changePeriod"
    @recorded="recorded" @saved="$emit('saved', $event)" @archive-request="start(undefined, $event)" @resume-pending="resumePending" />
</div></template>
<style scoped>[data-pending-receipt]{overflow-wrap:anywhere}[data-pending-receipt] p{margin:6px 0 0}</style>
