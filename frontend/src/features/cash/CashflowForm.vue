<script setup lang="ts">
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api, ApiError } from '../../api/client'
import { holdingFundName } from '../equity/fund-names'
import { showMinor } from '../finance/contracts'
import { useAutoRefresh } from '../read/auto-refresh'
import { label } from '../read/format'
import { problem, useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { dcaBindingResult, dcaDeductions, dcaReversalResult } from './contracts'

const props = defineProps<{ transport: ReadTransport }>()
const emit = defineEmits<{ saved: [] }>()
const path = '/api/v1/cash/dca-deductions/'
const ledger = useResource(async () => dcaDeductions(await props.transport.request(path)).data)
const { value: data, busy: loading, error: readError } = ledger
const edits = reactive(new Map<string, string>())
const pending = ref(false), status = ref(''), writeError = ref('')
let alive = true
onBeforeUnmount(() => { alive = false })
watch(() => api.state.sessionEpoch, () => {
  edits.clear()
  status.value = ''
  writeError.value = ''
}, { flush: 'sync' })
useAutoRefresh(ledger.refresh, () => loading.value || pending.value)

const frequencies = { DAILY: '每日（自然日）', WORKDAY: '每个申购开放日', WEEKLY: '每周', MONTHLY: '每月' }
const states = { PENDING_NAV: '待净值确认', CONFIRMED: '已确认份额', REVERSED: '已撤销', SKIPPED: '已跳过' }
const skipReasons = { DCA_PURCHASE_SUSPENDED: '基金暂停申购', DCA_PURCHASE_LIMIT_EXCEEDED: '每期金额超过申购限额' }
const errors: Record<string, string> = {
  NOT_FOUND: '计划、账户或扣款记录已变化，请重试读取。',
  DCA_CASH_ACCOUNT_UNAVAILABLE: '该扣款账户已停用，请选择其他账户。',
  DCA_DEDUCTION_NOT_REVERSIBLE: '该笔扣款已无法撤销，请重试读取。',
}
function fundTitle(code: string) {
  const name = holdingFundName(code)
  return name === '名称未提供' ? code : name
}

function units(micro: string) {
  const negative = micro.startsWith('-')
  const digits = (negative ? micro.slice(1) : micro).padStart(7, '0')
  const fraction = digits.slice(-6).replace(/0+$/, '')
  return (negative ? '-' : '') + digits.slice(0, -6) + (fraction ? '.' + fraction : '')
}

async function change(action: () => Promise<() => string>) {
  if (loading.value || readError.value || pending.value) return
  const epoch = api.state.sessionEpoch
  const current = () => alive && epoch === api.state.sessionEpoch
  pending.value = true
  status.value = ''
  writeError.value = ''
  try {
    const accept = await action()
    if (!current()) return
    status.value = accept()
    emit('saved')
  } catch (error) {
    if (!current()) return
    writeError.value = error instanceof ApiError && errors[error.code]
      ? errors[error.code] : problem(error)
  } finally {
    if (current()) await ledger.refresh()
    pending.value = false
  }
}

function saveBinding(planId: string, selected: string) {
  const account = selected || null
  void change(async () => {
    const { data: result } = dcaBindingResult(await props.transport.request('/api/v1/cash/dca-bindings/', {
      method: 'POST', body: { plan_id: planId, cash_position_id: account },
    }))
    if (result.plan_id !== planId || result.cash_position_id !== account) throw new ApiError(0, 'INVALID_RESPONSE')
    return () => {
      const current = data.value!
      data.value = { ...current, plans: current.plans.map(plan => plan.plan_id === planId
        ? { ...plan, cash_position_id: account } : plan) }
      edits.delete(planId)
      return account ? '已保存扣款账户。' : '已解绑扣款账户。'
    }
  })
}

function reverse(id: string) {
  void change(async () => {
    const { data: result } = dcaReversalResult(await props.transport.request(path + id + '/reverse/', { method: 'POST' }))
    if (result.id !== id || result.status !== 'REVERSED' || result.reversible) throw new ApiError(0, 'INVALID_RESPONSE')
    return () => {
      const current = data.value!
      data.value = { ...current, records: current.records.map(row => row.id === id ? result : row) }
      return '已撤销扣款。'
    }
  })
}
</script>

<template>
  <section class="deduction-manager" aria-label="定投扣款管理">
    <p v-if="loading && !data" class="read-note" role="status">正在读取定投扣款…</p>
    <p v-if="readError" class="read-note" role="alert">定投扣款读取失败。{{ readError }}
      <button type="button" :disabled="loading || pending" @click="ledger.refresh">重试读取</button>
    </p>
    <p v-if="writeError" class="deduction-error" role="alert">{{ writeError }}</p>
    <p v-if="status" class="deduction-success" role="status">{{ status }}</p>

    <h3 id="dca-bindings-title">定投扣款账户绑定</h3>
    <p v-if="data && !data.plans.length" class="read-empty">暂无生效中的定投计划。</p>
    <div v-if="data?.plans.length" class="table-scroll" tabindex="0" aria-label="定投扣款账户绑定表">
      <table aria-labelledby="dca-bindings-title">
        <thead><tr><th scope="col">基金</th><th scope="col">频率</th><th scope="col" class="numeric">每期金额（元）</th>
          <th scope="col">扣款现金账户</th><th scope="col">操作</th></tr></thead>
        <tbody>
          <tr v-for="plan in data.plans" :key="plan.plan_id">
            <th scope="row">{{ fundTitle(plan.fund_code) }}</th>
            <td>{{ frequencies[plan.frequency_kind] }}</td>
            <td class="numeric">{{ showMinor(plan.amount_minor) }}</td>
            <td>
              <select :aria-label="fundTitle(plan.fund_code) + '扣款现金账户'"
                :value="edits.get(plan.plan_id) ?? plan.cash_position_id ?? ''" :disabled="pending || !!readError"
                @change="edits.set(plan.plan_id, ($event.target as HTMLSelectElement).value)">
                <option value="">不自动扣款</option>
                <option v-if="plan.cash_position_id && !data.cash_accounts.some(account => account.id === plan.cash_position_id)"
                  :value="plan.cash_position_id" disabled>原扣款账户不可用</option>
                <option v-for="account in data.cash_accounts" :key="account.id" :value="account.id">
                  {{ account.name === account.cash_kind ? label(account.cash_kind) : account.name }}
                </option>
              </select>
            </td>
            <td><button type="button" :disabled="pending || loading || !!readError || !edits.has(plan.plan_id) || edits.get(plan.plan_id) === (plan.cash_position_id ?? '')"
              @click="saveBinding(plan.plan_id, edits.get(plan.plan_id) ?? '')">保存</button></td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3 id="dca-records-title">近期定投扣款流水（近 30 天）</h3>
    <p v-if="data && !data.records.length" class="read-empty">近 30 天暂无定投扣款记录。</p>
    <div v-if="data?.records.length" class="table-scroll" tabindex="0" aria-label="定投扣款流水表">
      <table aria-labelledby="dca-records-title">
        <thead><tr><th scope="col">扣款日期</th><th scope="col">基金</th><th scope="col">扣款账户</th>
          <th scope="col" class="numeric">金额（元）</th><th scope="col">状态</th><th scope="col">操作</th></tr></thead>
        <tbody>
          <tr v-for="row in data.records" :key="row.id">
            <td><time :datetime="row.deduction_date">{{ row.deduction_date }}</time></td>
            <th scope="row">{{ fundTitle(row.fund_code) }}</th>
            <td>{{ row.cash_account_name }}</td>
            <td class="numeric">{{ showMinor(row.amount_minor) }}</td>
            <td>
              <span class="deduction-badge" :data-status="row.status">{{ states[row.status] }}</span>
              <small v-if="row.status === 'CONFIRMED' && row.confirmed_units_micro !== null && row.confirmation_nav_date">
                {{ units(row.confirmed_units_micro) }} 份 · 净值日 {{ row.confirmation_nav_date }}
              </small>
              <small v-if="row.status === 'SKIPPED' && row.skip_reason">
                {{ skipReasons[row.skip_reason as keyof typeof skipReasons] ?? row.skip_reason }}
              </small>
            </td>
            <td><button v-if="row.reversible" type="button" :disabled="pending || loading || !!readError" @click="reverse(row.id)">撤销</button><span v-else>—</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.deduction-manager { min-width: 0; font-variant-numeric: tabular-nums; }
h3 { margin: 1rem 0 .5rem; font-size: 1rem; }
td, th { overflow-wrap: anywhere; }
time, .numeric, .deduction-badge { white-space: nowrap; }
small { display: block; margin-top: .2rem; }
select, button { font: inherit; border-radius: 0; }
select { padding: 6px; max-width: 12rem; min-width: 8rem; border: 1px solid var(--pam-border); background: var(--pam-surface); color: var(--pam-ink); }
button { padding: 5px 10px; white-space: nowrap; }
select:focus-visible, button:focus-visible { border-color: var(--pam-ink); outline: 2px solid var(--pam-ink); outline-offset: 2px; }
.deduction-badge { display: inline-block; padding: 1px 6px; font-size: .8rem; background: var(--pam-surface); color: var(--pam-muted); border: 1px solid var(--pam-border); }
.deduction-badge[data-status="PENDING_NAV"] { color: var(--pam-warning); background: var(--pam-warning-soft); border-color: currentColor; }
.deduction-badge[data-status="CONFIRMED"] { color: var(--pam-success); background: var(--pam-success-soft); border-color: currentColor; }
.deduction-error { color: var(--pam-danger); }
.deduction-success { color: var(--pam-success); }
</style>
