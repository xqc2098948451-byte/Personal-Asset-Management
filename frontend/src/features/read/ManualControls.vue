<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import InvestmentSettlementForm from '../finance/InvestmentSettlementForm.vue'
import ManualConfirmationDrawer from '../manual/ManualConfirmationDrawer.vue'
import { chinaToday, isExactZero } from './format'
import type { Holding } from './assets'
import { isBusinessDate, isBusinessPeriod } from '../manual/protocol-time'
import type { ManualAction, ManualModule, ManualTransport } from '../manual/types'
import type { PendingManualOperation } from '../manual/state'
import { pendingBuyKey, type BuyEntry } from '../manual/entry'
import { rememberReceipt, usePendingReceipts } from './pending-receipts'
import type { CapturedAssessment, FactReceipt } from './pending-receipts'
const props = defineProps<{ module: ManualModule; transport: ManualTransport; contextual?: boolean; assessment?: CapturedAssessment | null }>()
const emit = defineEmits<{ saved: [id: string, generation?: number] }>()
const asOf = ref(chinaToday()), period = ref(asOf.value.slice(0, 7)), open = ref(false)
type SaleMode = 'close' | 'reduce'
type HoldingOperation = 'edit' | 'archive' | SaleMode
const sale = ref<{ mode: SaleMode; id: string } | null>(null)
const managedHolding = ref<Holding | null>(null)
let managedEditDate: { period: string; asOf: string } | undefined
const saleBusy = ref(false)
const holdingOperation = computed<HoldingOperation>(() => sale.value?.mode ?? (archiveId.value ? 'archive' : 'edit'))
const operations = computed<HoldingOperation[]>(() => {
  const row = managedHolding.value
  if (!row) return []
  const bond = row.module === 'bond'
  const quantity = bond ? row.face_amount : row.units
  const canArchive = isExactZero(quantity) && isExactZero(row.total_cost) &&
    (bond || (row.pending_fields.amount === null && row.pending_fields.units === null))
  if (canArchive) return ['edit', 'archive']
  return quantity !== null && !isExactZero(quantity) ? ['edit', 'reduce', 'close'] : ['edit']
})
const operationLabel = (operation: HoldingOperation) => ({
  edit: props.module === 'bond' ? '修改' : '校对', archive: '归档', reduce: '减仓', close: '清仓并删除',
})[operation]
const unfinishedSale = computed(() => {
  if (!unresolvedMutations.size) return undefined
  for (const mode of ['close', 'reduce'] as const) {
    const draft = draftMemory.get(`investment-${mode}:${props.module}`) as {
      pending?: { body: { candidate?: { changes?: Array<{ holding_id?: string }> } } }
    } | undefined
    const id = draft?.pending?.body.candidate?.changes?.[0]?.holding_id
    if (id) return { mode, id }
  }
  return undefined
})
const unfinishedBuy = computed(() => unresolvedMutations.size ? draftMemory.get(pendingBuyKey(props.module)) as BuyEntry | undefined : undefined)
const saleLabel = (mode: SaleMode) => mode === 'close' ? '清仓' : '减仓'
const closeNotice = ref('')
const archiveId = ref<string>(), initialAction = ref<ManualAction>(), error = ref('')
let openingEpoch = api.state.sessionEpoch
const pendingReceipts = usePendingReceipts(() => props.module, () => props.assessment)
function recorded(receipt: FactReceipt) { rememberReceipt(receipt, openingEpoch) }
function start(action?: ManualAction, id?: string, resume = false) {
  const purchase = unfinishedBuy.value
  if (purchase) {
    action = purchase.holding ? { kind: 'holding-edit', holdingId: purchase.holding } : { kind: 'holding-add' }
    id = undefined
  }
  error.value = ''
  if (props.contextual && !resume && (id || action?.kind === 'dca-remove')) {
    asOf.value = chinaToday()
    period.value = asOf.value.slice(0, 7)
  }
  if (!isBusinessDate(asOf.value) || !isBusinessPeriod(period.value)) { error.value = '请填写有效的确认月份和事实日期。'; return }
  openingEpoch = api.state.sessionEpoch
  sale.value = null; initialAction.value = action; archiveId.value = id; open.value = true
}
function resumePending(operation: PendingManualOperation) {
  managedHolding.value = null
  const { period: pendingPeriod, asOf: pendingDate, ...action } = operation
  period.value = pendingPeriod
  asOf.value = pendingDate
  if (action.kind === 'archive') start(undefined, action.holdingId, true)
  else if (action.kind === 'confirmation') start(undefined, undefined, true)
  else start(action, undefined, true)
}
function saleSettled() {
  const completed = sale.value
  if (!completed) return
  open.value = false
  closeNotice.value = `${saleLabel(completed.mode)}款已计入所选现金账户。持仓列表将在下一估值批次更新。`
  emit('saved', completed.id)
}
function buySettled(id: string, generation: number) {
  closeNotice.value = '买入已确认，款项已从所选现金账户扣除。'
  emit('saved', id, generation)
}
function clearManagement() {
  managedHolding.value = null
  managedEditDate = undefined
  sale.value = null
  saleBusy.value = false
}
function startSale(mode: SaleMode, id: string) {
  closeNotice.value = ''
  error.value = ''
  const pending = unfinishedSale.value
  if (pending && managedHolding.value) return
  if (!pending && [...draftMemory].some(([key, value]) =>
    (key.startsWith(`manual:${props.module}:`) || key.startsWith('manual:cash:'))
    && (value as { pending?: unknown })?.pending)) {
    error.value = '请先在持仓页或现金页查询此前的人工确认结果，再登记卖出。'
    return
  }
  sale.value = pending ?? { mode, id }
  open.value = true
}
function manageHolding(row: Holding) {
  managedHolding.value = row
  managedEditDate = undefined
  start({ kind: 'holding-edit', holdingId: row.holding_id })
}
function selectOperation(operation: HoldingOperation) {
  const row = managedHolding.value
  if (!row || holdingOperation.value === operation) return
  if (operation === 'edit') {
    if (managedEditDate) { period.value = managedEditDate.period; asOf.value = managedEditDate.asOf }
    start({ kind: 'holding-edit', holdingId: row.holding_id })
  } else if (operation === 'archive') {
    managedEditDate = { period: period.value, asOf: asOf.value }
    start(undefined, row.holding_id)
  } else startSale(operation, row.holding_id)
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
  manageHolding,
  addDca: () => start({ kind: 'dca-add' }),
  editDca: (id: string) => start({ kind: 'dca-edit', holdingId: id }),
  removeDca: (planId: string) => start({ kind: 'dca-remove', planId }),
  archive: (id: string) => start(undefined, id),
})
</script>
<template><div class="manual-controls"><div v-if="!contextual" class="read-actions">
  <label>确认月份 <input v-model="period" aria-label="确认月份" type="month" :disabled="open"></label>
  <label>事实日期 <input v-model="asOf" aria-label="事实日期" type="date" :disabled="open"></label>
  <button type="button" @click="start()">人工确认</button>
  </div><p v-if="error && !managedHolding" role="alert">{{ error }}</p>
  <section v-for="receipt in pendingReceipts" :key="receipt.id" data-pending-receipt role="status" class="read-notice">
    <strong>{{ receipt.description }}：已录入，待估值更新。</strong>
    <p>{{ receipt.period }} · 事实截至 {{ receipt.as_of_date }} · 回执 {{ receipt.id }}</p>
    <p>列表与指标仍按已发布估值展示；包含本次事实的新估值发布后，此提示自动撤下。</p>
  </section>
  <p v-if="closeNotice" role="status" class="read-notice">{{ closeNotice }}</p>
  <button v-if="unfinishedSale" type="button" @click="startSale(unfinishedSale.mode, unfinishedSale.id)">查询未确认的{{ saleLabel(unfinishedSale.mode) }}结果</button>
  <button v-if="unfinishedBuy" type="button" @click="start()">查询未确认的买入结果</button>
  <ManualConfirmationDrawer v-model="open" :module="module" :period="period" :as-of="asOf" :initial-action="initialAction"
    :archive-holding-id="archiveId" :show-period-selector="contextual" :transport="transport" @update:period="changePeriod"
    :alternate-title="sale ? operationLabel(sale.mode) : undefined" :alternate-busy="saleBusy"
    @closed="clearManagement" @recorded="recorded" @saved="$emit('saved', $event)" @purchased="buySettled"
    @archive-request="start(undefined, $event)" @resume-pending="resumePending">
    <template #actions="{ disabled }">
      <div v-if="managedHolding && (operations.length > 1 || error)" class="holding-operation">
        <div v-if="operations.length > 1" role="group" aria-label="持仓操作">
          <button v-for="operation in operations" :key="operation" type="button"
            :aria-pressed="holdingOperation === operation"
            :disabled="disabled || (!!unfinishedSale && (!!sale || operation === 'reduce' || operation === 'close'))"
            @click="selectOperation(operation)">{{ operationLabel(operation) }}</button>
        </div>
        <p v-if="unfinishedSale && !sale && operations.includes('reduce')" class="manual-note">请先在持仓页查询未确认的卖出结果，再登记新的卖出。</p>
        <p v-if="error" class="manual-message" role="alert">{{ error }}</p>
      </div>
    </template>
    <template #alternate>
      <InvestmentSettlementForm v-if="module !== 'cash' && sale" :key="sale.mode + ':' + sale.id"
        :module="module" :transport="transport" :close-holding="sale.mode === 'close' ? sale.id : undefined"
        :reduce-holding="sale.mode === 'reduce' ? sale.id : undefined" @busy-change="saleBusy = $event" @saved="saleSettled" />
    </template>
  </ManualConfirmationDrawer>
</div></template>
<style scoped>
[data-pending-receipt]{overflow-wrap:anywhere}[data-pending-receipt] p{margin:6px 0 0}
.holding-operation { display: grid; gap: 8px; margin-bottom: 14px; }
.holding-operation [role='group'] { display: flex; flex-wrap: wrap; gap: 6px; }
.holding-operation button { min-height: 34px; padding: 4px 10px; }
.holding-operation button[aria-pressed='true'] { background: var(--pam-inset); border-color: var(--pam-accent-border); color: var(--pam-link); font-weight: 650; }
</style>
