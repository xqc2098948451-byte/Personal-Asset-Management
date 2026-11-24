<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { day, integer, record, text } from '../read/decode'
import { problem, useResource, type ReadTransport } from '../read/resource'
import InstallmentEditor from './InstallmentEditor.vue'
import { normalizedFinancialPayload, verifySavedFinancialPayload, newState, parseMinor, payloadDecoder, showMinor, type Debt } from './contracts'

const props = defineProps<{ transport: ReadTransport; collapsible?: boolean }>()
const emit = defineEmits<{ saved: [] }>()
type Payload = ReturnType<typeof payloadDecoder>
type Intent = { key: string; body: { payload: Payload; base_revision: string | null; base_generation: number } }
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const memoryKey = 'finance-liabilities-pending'
let original = structuredClone(draftMemory.get(memoryKey) ?? null) as Intent | null
let alive = true
if (original) unresolvedMutations.add(`finance-liabilities:${original.key}`)

function editable(payload: Payload) {
  return {
    as_of: payload.as_of, liabilities_confirmed: payload.liabilities_confirmed,
    include_cash: payload.include_cash, include_bonds: payload.include_bonds,
    liabilities: payload.liabilities.map(({ principal_minor, payment_minor, ...debt }) => ({
      ...debt, principal: principal_minor === null ? '' : showMinor(principal_minor),
      payment: debt.schedule || !BigInt(payment_minor) ? '' : showMinor(payment_minor),
    })),
  }
}
const baseline = ref(original?.body.payload ?? newState(today))
const draft = ref(editable(baseline.value))
const base = ref(original?.body.base_revision ?? null)
let generation = original?.body.base_generation ?? 0
const pendingSchedules = reactive(new Set<string>())
const dirty = computed(() => pendingSchedules.size > 0 || JSON.stringify(draft.value) !== JSON.stringify(editable(baseline.value)))
const accepted = ref(false), busy = ref(false), uncertain = ref(!!original), conflict = ref(false), message = ref('')
const expanded = ref(!!original)
const fields = ref<HTMLFieldSetElement | null>(null)

function decode(value: unknown) {
  const row = record(value)
  return { id: text(row.id), payload: payloadDecoder(row.payload), content_hash: text(row.content_hash), base_generation: integer(row.base_generation) }
}
const page = useResource(async () => {
  const result = record(await props.transport.request('/api/v1/finance/state/'))
  return { row: result.data === null ? null : decode(result.data), generation: integer(result.data_generation) }
})
const locked = computed(() => busy.value || uncertain.value || page.busy.value || !page.value.value || !!page.error.value)
const collapsedStatus = computed(() => {
  if (busy.value) return '正在保存预测设置…'
  if (uncertain.value) return '保存结果待核对，请展开后按原请求重试。'
  if (page.error.value) return '负债设置读取失败，请展开后重试。'
  return message.value || (dirty.value ? '有未保存草稿。' : '')
})
watch(() => page.value.value, value => {
  if (!value || dirty.value || uncertain.value || conflict.value) return
  generation = value.generation
  base.value = value.row?.id ?? null
  baseline.value = value.row?.payload ?? newState(today)
  draft.value = editable(baseline.value)
})
watch(() => api.state.sessionEpoch, () => {
  if (original && !draftMemory.has(memoryKey)) unresolvedMutations.delete(`finance-liabilities:${original.key}`)
  original = null
  baseline.value = newState(today)
  draft.value = editable(baseline.value)
  pendingSchedules.clear()
  base.value = null
  generation = 0
  accepted.value = uncertain.value = conflict.value = false
  message.value = '登录状态已变化，请重新读取。'
}, { flush: 'sync' })
onBeforeUnmount(() => { alive = false })

function changed() { accepted.value = false; message.value = '' }
async function add() {
  if (locked.value || draft.value.liabilities.length >= 50) return
  draft.value.liabilities.push({ id: crypto.randomUUID(), name: '', principal: '', payment: '', first_due: today, count: 1, paid_count: 0 })
  changed()
  await nextTick()
  fields.value?.querySelectorAll<HTMLInputElement>('[data-debt-name]').item(draft.value.liabilities.length - 1)?.focus()
}
function remove(index: number) {
  const [debt] = draft.value.liabilities.splice(index, 1)
  if (debt) pendingSchedules.delete(debt.id)
  changed()
}
type DraftDebt = ReturnType<typeof editable>['liabilities'][number]
function setSchedule(debt: DraftDebt, value: Debt['schedule']) {
  if (value) { debt.schedule = value; debt.payment = '' }
  else delete debt.schedule
  changed()
}
function amountError(raw: string, required = false) {
  if (!raw.trim()) return required ? '请输入每期应还本息。' : ''
  try {
    const value = parseMinor(raw.trim())
    return required && BigInt(value) === 0n ? '每期应还本息须大于零。' : ''
  }
  catch (error) { return error instanceof Error ? error.message : '请核对金额。' }
}
const validation = computed(() => {
  try { day(draft.value.as_of) } catch { return '请填写有效的资料日期。' }
  if (draft.value.as_of > today) return '资料日期不能晚于北京时间今天。'
  if (base.value && baseline.value.as_of <= today && draft.value.as_of < baseline.value.as_of) return '资料日期不能早于当前已保存设置。'
  for (const [index, debt] of draft.value.liabilities.entries()) {
    const label = `第 ${index + 1} 笔负债`
    if (!debt.name.trim()) return label + '需要填写名称。'
    const principal = amountError(debt.principal)
    if (principal) return label + '的未偿本金有误。' + principal
    try { day(debt.first_due) } catch { return label + '需要填写有效的首期应还日期。' }
    if (!Number.isInteger(debt.count) || debt.count < 1 || debt.count > 600) return label + '的总期数须为 1 至 600。'
    if (!Number.isInteger(debt.paid_count) || debt.paid_count < 0 || debt.paid_count > debt.count) return label + '的已支付期数须在 0 和总期数之间。'
    if (pendingSchedules.has(debt.id)) return label + '需要重新预览逐期本息。'
    if (!debt.schedule) {
      const payment = amountError(debt.payment, true)
      if (payment) return label + '：' + payment
    }
  }
  return draft.value.liabilities.length && !draft.value.liabilities_confirmed ? '请核对全部负债并勾选确认。' : ''
})
const canConfirm = computed(() => !locked.value && !conflict.value && dirty.value && !validation.value)
async function rebase() {
  if (original || busy.value) return
  const epoch = api.state.sessionEpoch
  await page.refresh()
  if (!alive || epoch !== api.state.sessionEpoch) return
  const current = page.value.value
  if (!current || page.error.value) { message.value = '未能刷新版本，草稿已保留。'; return }
  // The editable fields stay in the draft; income and expense fields come from the latest revision.
  baseline.value = current.row?.payload ?? newState(today)
  base.value = current.row?.id ?? null
  generation = current.generation
  conflict.value = accepted.value = false
  message.value = dirty.value ? '基线已刷新，请核对草稿后重新确认。' : '当前版本已包含这些设置。'
}
async function save() {
  if (!accepted.value || !canConfirm.value) return
  const liabilities = draft.value.liabilities.map(({ principal, payment, ...debt }) => ({
    ...debt, principal_minor: principal.trim() ? parseMinor(principal.trim()) : null,
    payment_minor: debt.schedule ? 0 : parseMinor(payment.trim()),
  }))
  const payload = normalizedFinancialPayload({ ...baseline.value, ...draft.value, liabilities })
  await send({ key: crypto.randomUUID(), body: { payload, base_revision: base.value, base_generation: generation } })
}
async function send(intent: Intent) {
  if (busy.value) return
  busy.value = uncertain.value = true
  message.value = ''
  const epoch = api.state.sessionEpoch
  original = intent
  draftMemory.set(memoryKey, structuredClone(intent))
  unresolvedMutations.add(`finance-liabilities:${intent.key}`)
  try {
    const result = record(await props.transport.request('/api/v1/finance/state/', {
      method: 'POST', body: structuredClone(intent.body), idempotencyKey: intent.key,
    }))
    if (!alive || epoch !== api.state.sessionEpoch) return
    const saved = decode(result.data)
    await verifySavedFinancialPayload(intent.body.payload, saved, () => props.transport.request('/api/v1/finance/state/'))
    if (!alive || epoch !== api.state.sessionEpoch) return
    generation = integer(result.data_generation)
    base.value = saved.id
    baseline.value = saved.payload
    draft.value = editable(saved.payload)
    original = null
    uncertain.value = accepted.value = false
    draftMemory.delete(memoryKey)
    unresolvedMutations.delete(`finance-liabilities:${intent.key}`)
    message.value = '预测设置已保存，偿债覆盖将在下一估值批次更新。'
    emit('saved')
  } catch (cause) {
    if (!alive || epoch !== api.state.sessionEpoch) return
    accepted.value = false
    if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500 && cause.code !== 'INVALID_RESPONSE' && cause.code !== 'IDEMPOTENCY_CONFLICT') {
      original = null
      draftMemory.delete(memoryKey)
      unresolvedMutations.delete(`finance-liabilities:${intent.key}`)
      uncertain.value = false
      conflict.value = cause.status === 409
      message.value = conflict.value ? '资料版本已变化，请刷新基线并核对保留的草稿。' : '输入未通过校验，草稿已保留。请核对资料日期及合同还款计划。'
    } else {
      message.value = problem(cause) + ' 保存结果待核对，请按原请求重试。'
    }
  } finally { busy.value = false }
}
</script>
<template>
  <section class="liability-editor" :class="{ 'liability-disclosure': collapsible }" aria-labelledby="liability-editor-heading">
    <h2 id="liability-editor-heading">
      <button v-if="collapsible" type="button" class="settings-toggle" :aria-expanded="expanded" aria-controls="liability-settings-fields" @click="expanded = !expanded">
        <span>负债明细与偿债预测设置</span>
      </button>
      <template v-else>负债明细与偿债预测设置</template>
    </h2>
    <p v-if="collapsible && !expanded && collapsedStatus" class="settings-status" role="status">{{ collapsedStatus }}</p>
    <div v-show="!collapsible || expanded" id="liability-settings-fields" class="settings-body">
      <p v-if="page.error.value" role="alert">{{ page.error.value }} <button type="button" @click="page.refresh">重新读取</button></p>
      <p v-else-if="page.busy.value && !page.value.value" role="status">正在读取负债设置…</p>
      <fieldset ref="fields" :disabled="locked" @input="changed" @change="changed">
        <div class="liability-bar settings-toolbar">
          <label class="debt-field">资料日期<input v-model="draft.as_of" type="date" :max="today"></label>
          <button type="button" data-add-debt :disabled="draft.liabilities.length >= 50" @click="add">添加负债</button>
        </div>
        <p v-if="baseline.as_of > today && draft.as_of && draft.as_of <= today && baseline.expense_budget && baseline.expense_budget.month > draft.as_of.slice(0, 7)" class="read-note">
          纠正日期后，将沿用该日期已有的当月固定支出预算。没有当月预算时，固定支出将待确认。原预算保留在历史修订中。
        </p>
        <p v-if="!draft.liabilities.length && page.value.value" class="read-note">
          {{ draft.liabilities_confirmed ? '已核对，当前无负债。' : '负债尚未设置或核对，净资产和偿债覆盖使用待核验状态。' }}
        </p>
        <article v-for="(debt,index) in draft.liabilities" :key="debt.id" class="debt-item" :aria-labelledby="'heading-' + debt.id">
          <header class="liability-bar"><h3 :id="'heading-' + debt.id">负债 {{ index + 1 }}</h3>
            <button type="button" :aria-label="'移除负债 ' + (debt.name || index + 1)" @click="remove(index)">移除</button></header>
          <div class="debt-fields">
            <label class="debt-field">名称<input v-model="debt.name" data-debt-name maxlength="80"></label>
            <label class="debt-field">未偿本金（元）<input v-model="debt.principal" inputmode="decimal" placeholder="待核验"></label>
          </div>
          <div class="debt-fields">
            <label class="debt-field">首期应还日期<input v-model="debt.first_due" type="date"></label>
            <label class="debt-field">总期数<input v-model.number="debt.count" type="number" min="1" max="600"></label>
            <label class="debt-field">已支付期数<input v-model.number="debt.paid_count" type="number" min="0" :max="debt.count"></label>
          </div>
          <InstallmentEditor :debt="debt" :principal="debt.principal" :transport="transport"
            @schedule="setSchedule(debt,$event)" @pending="$event ? pendingSchedules.add(debt.id) : pendingSchedules.delete(debt.id)">
            <label class="debt-field">每期应还本息（元）<input v-model="debt.payment" inputmode="decimal"></label>
          </InstallmentEditor>
        </article>
        <div class="settings-checks">
          <fieldset class="debt-checks"><legend>负债核对</legend>
            <label><input v-model="draft.liabilities_confirmed" data-test="debts-confirmed" type="checkbox">已核对全部负债（无负债时也需明确勾选）</label>
            <p class="read-note">未偿本金用于计算净资产。请按合同核对已支付期数和每期应还本息。</p>
          </fieldset>
          <fieldset class="debt-checks"><legend>偿债资金来源</legend>
            <div class="source-options">
              <label><input v-model="draft.include_cash" type="checkbox">使用现金余额与预计工资</label>
              <label><input v-model="draft.include_bonds" type="checkbox">使用债券自然票息与到期回款</label>
            </div>
            <p class="read-note">股票和黄金不计入偿债资金。保存预测设置不会生成实际收支流水。</p>
          </fieldset>
        </div>
      </fieldset>
      <div class="save-actions">
        <label><input v-model="accepted" data-test="accept-finance" type="checkbox" :disabled="!canConfirm">确认保存这些预测假设</label>
        <button data-test="save-finance" type="button" :disabled="!canConfirm || !accepted" @click="save">保存预测设置</button>
        <button v-if="conflict" data-test="rebase-finance" type="button" :disabled="busy || page.busy.value" @click="rebase">刷新基线并保留草稿</button>
        <button v-if="uncertain && original" data-test="retry-finance" type="button" :disabled="busy" @click="send(original)">按原请求重试</button>
      </div>
      <p v-if="message" role="status">{{ message }}</p>
      <p v-else-if="dirty" role="status" class="read-note">{{ busy ? '正在保存…' : validation || '草稿尚未保存。' }}</p>
    </div>
  </section>
</template>
<style scoped src="./liability-editor.css"></style>
