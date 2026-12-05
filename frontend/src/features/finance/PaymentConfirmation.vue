<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { day, integer, invalid, nullable, record, text } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { formatError } from '../read/error-messages'
import CashAccountSelect from '../cash/CashAccountSelect.vue'
import { readCashAccounts, useCashAccounts } from '../cash/accounts'
import { parseMinor, readMinor, showMinor } from './contracts'

type Payment =
  | { kind: 'salary' }
  | { kind: 'fixed'; id: string }
  | { kind: 'debt'; id: string; index: number; scheduledPrincipal?: number | string; requiresPrincipal: boolean }
type Intent = { key: string; body: {
  as_of_date: string; base_revision: string; base_generation: number
  amount: { value: string; unit: 'CNY'; scale: 2 }
  cash_revision_id?: string; cash_position_id?: string
  expense_id?: string; settled?: boolean; debt_id?: string; installment_index?: number; principal_minor?: number | string
} }
const props = defineProps<{
  payment: Payment; transport: ReadTransport; base: string; date: string; account: string | null
  suggested: string; subject?: string; disabled?: boolean
}>()
const emit = defineEmits<{ saved: [generation: number | undefined, status: string]; reload: []; active: [active: boolean] }>()
const settings = {
  salary: { path: '/api/v1/cash/salary/credit/', label: '确认本月工资入账', success: '本月工资已登记入账。' },
  fixed: { path: '/api/v1/finance/expenses/settle/', label: '登记本期付款', success: '本期支出付款已登记。' },
  debt: { path: '/api/v1/finance/liabilities/repay/', label: '确认本期还款', success: '本期还款已登记。' },
}
const config = computed(() => settings[props.payment.kind])
const cacheKey = computed(() => 'cash-payment:' + ('id' in props.payment ? props.payment.kind + ':' + props.payment.id : props.date.slice(0, 7)))
const pending = ref<Intent | null>(null)
const open = ref(false), busy = ref(false), message = ref(''), failed = ref(false)
const amount = ref(''), actualDate = ref(''), principal = ref(''), selectedAccount = ref<string | null>(null), settled = ref(true)
const zeroInstallment = computed(() => debt.value?.scheduledPrincipal !== undefined && /^0(?:\.0+)?$/.test(props.suggested))
const completedBase = ref('')
const accounts = useCashAccounts(props.transport, false)
const debt = computed(() => props.payment.kind === 'debt' ? props.payment : null)
const salary = computed(() => props.payment.kind === 'salary')
let alive = true
onBeforeUnmount(() => { alive = false })
watch(cacheKey, key => {
  pending.value = (draftMemory.get(key) as Intent | undefined) ?? null
  open.value = !!pending.value
  if (pending.value) {
    amount.value = pending.value.body.amount.value
    actualDate.value = pending.value.body.as_of_date
    message.value = '付款结果待确认，请按原请求重试。'
  }
}, { immediate: true })
watch(open, value => emit('active', value), { immediate: true })
watch(() => api.state.sessionEpoch, () => {
  pending.value = null
  open.value = false
  amount.value = actualDate.value = principal.value = ''
  selectedAccount.value = null
  message.value = ''
}, { flush: 'sync' })
function start() {
  if (props.disabled || busy.value) return
  amount.value = props.suggested
  actualDate.value = props.date
  principal.value = ''
  selectedAccount.value = props.account
  settled.value = true
  message.value = ''
  open.value = true
  if (!salary.value) void accounts.refresh()
}

const alreadyRecorded: Record<string, string> = {
  SALARY_ALREADY_RECORDED: settings.salary.success,
  SALARY_ALREADY_INCLUDED: '本月工资已计入余额。',
  FIXED_EXPENSE_ALREADY_SETTLED: '本期支出已结清。',
  PAYMENT_ALREADY_RECORDED: '本期付款已登记。',
}
const stale = new Set(['STALE_FINANCIAL_REVISION', 'STALE_GENERATION', 'STALE_REVISION', 'LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE'])
function complete(key: string, status: string, generation?: number) {
  clear(key)
  completedBase.value = props.base
  message.value = status
  failed.value = false
  open.value = false
  emit('saved', generation, status)
}
function clear(key: string) {
  if (pending.value) unresolvedMutations.delete(pending.value.key)
  pending.value = null
  draftMemory.delete(key)
}
async function submit() {
  if (busy.value || (!pending.value && props.disabled)) return
  const epoch = api.state.sessionEpoch, key = cacheKey.value
  const current = () => alive && epoch === api.state.sessionEpoch && key === cacheKey.value
  busy.value = true
  failed.value = false
  message.value = ''
  try {
    let intent = pending.value
    if (!intent) {
      let paid: number | string, principalMinor: number | string | undefined
      const { base, payment, account } = props
      const earliest = payment.kind === 'debt' ? '' : props.date.slice(0, 7) + '-01'
      let paymentDate: string
      try {
        paymentDate = day(actualDate.value)
        if (paymentDate > props.date || paymentDate < earliest) throw new Error()
      } catch {
        failed.value = true
        message.value = '请核对记账日期。'
        return
      }
      try {
        paid = parseMinor(amount.value.trim())
        if (BigInt(paid) < 0n || (BigInt(paid) === 0n && debt.value?.scheduledPrincipal === undefined)) throw new Error()
        if (debt.value) {
          principalMinor = debt.value.scheduledPrincipal ?? (debt.value.requiresPrincipal ? parseMinor(principal.value.trim()) : undefined)
          if (principalMinor !== undefined && BigInt(principalMinor) > BigInt(paid)) throw new Error()
        }
      } catch {
        failed.value = true
        message.value = debt.value ? '请核对实际金额。本期本金须介于零与实付金额之间。' : '请填写大于零、精确到分的实际金额。'
        return
      }
      const position = BigInt(paid) === 0n ? null : selectedAccount.value ?? account
      if (salary.value && !position) throw new ApiError(409, 'SALARY_CASH_ACCOUNT_REQUIRED')
      const [finance, cash] = await Promise.all([
        props.transport.request('/api/v1/finance/state/').then(record),
        position ? readCashAccounts(props.transport) : null,
      ])
      if (!current()) return
      const generation = integer(finance.data_generation)
      if (!finance.data || record(finance.data).id !== base || props.base !== base)
        throw new ApiError(409, 'STALE_FINANCIAL_REVISION')
      if (cash && cash.generation !== generation) throw new ApiError(409, 'STALE_GENERATION')
      const target = cash?.accounts.find(row => row.id === position)
      if (position && !target) throw new ApiError(409, 'SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE')
      const body: Intent['body'] = { as_of_date: paymentDate, base_revision: base, base_generation: generation,
        amount: { value: showMinor(paid), unit: 'CNY', scale: 2 } }
      if (target) body.cash_revision_id = target.revision
      if (target && payment.kind !== 'salary' && target.id !== account) body.cash_position_id = target.id
      if (payment.kind === 'fixed') Object.assign(body, { expense_id: payment.id, settled: settled.value })
      if (payment.kind === 'debt') Object.assign(body, { debt_id: payment.id, installment_index: payment.index,
        ...(principalMinor === undefined ? {} : { principal_minor: principalMinor }) })
      intent = { key: crypto.randomUUID(), body }
      draftMemory.set(key, intent)
      unresolvedMutations.add(intent.key)
      pending.value = intent
    }
    const response = record(await props.transport.request(config.value.path, {
      method: 'POST', body: intent.body, idempotencyKey: intent.key,
    }))
    if (!current()) return
    const receipt = record(response.data), body = intent.body
    const cashRevision = nullable(text)(receipt.cash_position_revision_id)
    const generation = integer(receipt.generation)
    if (!text(receipt.id) || !text(receipt.financial_revision_id) || receipt.as_of_date !== body.as_of_date ||
      receipt.kind !== (salary.value ? 'SALARY' : 'EXPENSE') ||
      BigInt(readMinor(receipt.amount_minor)) !== BigInt(parseMinor(body.amount.value)) ||
      generation !== body.base_generation + 1 || integer(response.data_generation) !== generation ||
      !!cashRevision !== !!body.cash_revision_id) return invalid()
    complete(key, config.value.success, generation)
  } catch (cause) {
    if (!current()) return
    if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500 &&
      !['IDEMPOTENCY_CONFLICT', 'INVALID_RESPONSE'].includes(cause.code)) {
      const previous = alreadyRecorded[cause.code]
      if (previous) { complete(key, cause.details ? formatError(cause) : previous); return }
      clear(key)
      if (stale.has(cause.code)) {
        message.value = formatError(cause, cause.code === 'LIABILITY_INSTALLMENT_OUT_OF_SEQUENCE'
          ? undefined : '请核对最新资料后重新确认')
        open.value = false
        emit('reload')
      } else message.value = formatError(cause)
    } else message.value = formatError(cause, pending.value ? '付款结果待确认，请按原请求重试' : '请重新读取付款资料后重试')
    failed.value = true
  } finally { busy.value = false }
}
</script>

<template>
  <div class="payment-confirmation">
    <button v-if="!open" data-open-payment type="button" :disabled="disabled || completedBase === base" @click="start">{{ zeroInstallment ? '确认零金额期次' : config.label }}</button>
    <form v-else @submit.prevent="submit">
      <fieldset v-if="!pending" class="asset-form-fields" :aria-label="config.label" :disabled="busy || disabled">
        <label>{{ salary ? '入账日期' : '付款日期' }}
          <input v-model="actualDate" type="date" :max="date" :min="debt ? undefined : date.slice(0, 7) + '-01'" required>
        </label>
        <label>{{ salary ? '实际入账金额（元）' : '实际支付金额（元）' }}
          <input v-model="amount" name="payment-amount" inputmode="decimal" required :readonly="debt?.scheduledPrincipal !== undefined">
        </label>
        <label v-if="debt?.requiresPrincipal && debt.scheduledPrincipal === undefined">本期归还本金（元）
          <input v-model="principal" inputmode="decimal" required>
        </label>
        <CashAccountSelect v-if="!salary && !zeroInstallment" v-model="selectedAccount" label="本次扣款现金账户"
          :empty="account ? '使用绑定账户' : '不从现金账户扣款'" :accounts="accounts.value.value?.accounts ?? []" />
        <label v-if="payment.kind === 'fixed'" class="payment-settled"><input v-model="settled" type="checkbox">结清本期</label>
        <p v-if="!salary && accounts.error.value" role="status">现金账户读取失败。<button type="button" @click="accounts.refresh()">重试读取</button></p>
      </fieldset>
      <small v-if="!pending && (subject || debt)">{{ subject }}<template v-if="debt">第 {{ debt.index }} 期<template v-if="zeroInstallment"> · 本期应付 0.00 元</template><template v-else-if="!selectedAccount && !account"> · 登记支出流水</template></template></small>
      <p v-if="!pending && debt" class="read-note">若本期还款已通过固定支出记账，请直接更新已支付期数和未偿本金。</p>
      <div class="asset-form-actions">
        <button type="submit" class="manual-primary" :disabled="busy || (!pending && disabled)">{{ pending ? '按原请求重试' : zeroInstallment ? '确认零金额期次' : config.label === '登记本期付款' ? '确认本期付款' : config.label }}</button>
        <button v-if="!pending" type="button" :disabled="busy" @click="open = false">取消</button>
      </div>
    </form>
    <p v-if="message" :role="failed ? 'alert' : 'status'">{{ message }}</p>
  </div>
</template>

<style scoped>
.payment-confirmation { margin-block: 8px; }
.payment-confirmation .payment-settled { display: flex; align-items: center; }
.payment-confirmation small { color: var(--pam-muted); }
.payment-confirmation .asset-form-actions { margin-top: 8px; }
</style>
