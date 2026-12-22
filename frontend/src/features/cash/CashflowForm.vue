<script setup lang="ts">
import { maskMoney } from '../theme/privacy'
import CommandDrawer from '../commands/CommandDrawer.vue'
import TableHead from '../../components/TableHead.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useCommandSession } from '../commands/session'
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
const allAccount = ref<string | null>(null)
const pending = ref(false), status = ref(''), writeError = ref('')
const disabled = computed(() => loading.value || pending.value || !!readError.value)
const canApplyAll = computed(() => !disabled.value && allAccount.value !== null
  && (allAccount.value === '' || data.value?.cash_accounts.some(account => account.id === allAccount.value)))
const changedPlans = computed(() => (data.value?.plans ?? []).filter(plan =>
  edits.has(plan.plan_id) && edits.get(plan.plan_id) !== (plan.cash_position_id ?? '')))
const datePages = computed(() => {
  const records = data.value?.records ?? []
  const groups = new Map<string, { date: string; rows: typeof records; pendingCount: number }>()
  for (const row of records) {
    const group = groups.get(row.deduction_date) ?? { date: row.deduction_date, rows: [], pendingCount: 0 }
    group.rows.push(row)
    if (row.status === 'PENDING_NAV') group.pendingCount++
    groups.set(row.deduction_date, group)
  }
  return [...groups.values()].sort((a, b) => b.date.localeCompare(a.date))
})
const selectedDate = ref('')
watch(datePages, pages => {
  if (!pages.some(page => page.date === selectedDate.value)) selectedDate.value = pages[0]?.date ?? ''
}, { immediate: true })
const dateIndex = computed(() => datePages.value.findIndex(page => page.date === selectedDate.value))
const selectedRows = computed(() => datePages.value[dateIndex.value]?.rows ?? [])
const pendingElsewhere = computed(() => datePages.value.reduce((count, page) =>
  count + (page.date === selectedDate.value ? 0 : page.pendingCount), 0))
function moveDate(offset: number) {
  const page = datePages.value[dateIndex.value + offset]
  if (page) selectedDate.value = page.date
}
function jumpToPendingDate() {
  const pages = datePages.value
  const index = dateIndex.value
  const hasPending = (page: typeof pages[number]) => page.pendingCount > 0
  const page = pages.slice(index + 1).find(hasPending) ?? pages.slice(0, index).find(hasPending)
  if (page) selectedDate.value = page.date
}
type Deduction = ReturnType<typeof dcaDeductions>['data']['records'][number]
const reversingRow = ref<Deduction | null>(null)
watch([selectedDate, data], () => { reversingRow.value = null })
const { capture } = useCommandSession()
watch(() => api.state.sessionEpoch, () => {
  reversingRow.value = null
  edits.clear()
  allAccount.value = null
  selectedDate.value = datePages.value[0]?.date ?? ''
  status.value = ''
  writeError.value = ''
}, { flush: 'sync' })
useAutoRefresh(ledger.refresh, () => loading.value || pending.value, 60_000, () => !!ledger.error.value)

const frequencies = { DAILY: '每日（自然日）', WORKDAY: '每个申购开放日', WEEKLY: '每周', MONTHLY: '每月' }
const states = { PENDING_NAV: '待净值确认', CONFIRMED: '已确认份额', REVERSED: '已撤销', SKIPPED: '已跳过' }
const skipReasons = { DCA_PURCHASE_SUSPENDED: '基金暂停申购', DCA_PURCHASE_LIMIT_EXCEEDED: '每期金额超过申购限额' }
const errors: Record<string, string> = {
  NOT_FOUND: '计划、账户或扣款记录已变化，请重试读取。',
  DCA_CASH_ACCOUNT_UNAVAILABLE: '该扣款账户已停用，请选择其他账户。',
  DCA_PURCHASE_TERMS_REQUIRED: '请先补充定投计划的申购费率，再绑定扣款账户。',
  DCA_BINDING_CONFLICT: '扣款账户绑定已变更，请核对最新账户后重新保存。',
  DCA_DEDUCTION_STATE_CONFLICT: '扣款状态已变更，请核对最新记录后再撤销。',
  DCA_DEDUCTION_NOT_REVERSIBLE: '该笔扣款已无法撤销，请重试读取。',
}
function fundTitle(code: string) {
  const name = holdingFundName(code)
  return name === '名称未提供' ? code : name
}

function units(micro: string) {
  const negative = micro.startsWith('-')
  const digits = (negative ? micro.slice(1) : micro).padStart(7, '0')
  const fraction = digits.slice(-6).replace(/0+$/, '').padEnd(2, '0')
  return (negative ? '-' : '') + digits.slice(0, -6) + '.' + fraction
}

function writeProblem(error: unknown) {
  return error instanceof ApiError ? errors[error.code] ?? problem(error) : problem(error)
}

async function change(action: (current: () => boolean) => Promise<() => string>) {
  if (disabled.value) return
  const current = capture()
  pending.value = true
  status.value = ''
  writeError.value = ''
  try {
    const accept = await action(current)
    if (!current()) return
    status.value = accept()
    if (status.value) emit('saved')
  } catch (error) {
    if (!current()) return
    writeError.value = writeProblem(error)
  } finally {
    if (current()) await ledger.refresh()
    pending.value = false
  }
}

function applyAll() {
  const account = allAccount.value
  if (!canApplyAll.value || account === null) return
  for (const plan of data.value?.plans ?? []) edits.set(plan.plan_id, account)
}

function saveBindings() {
  const changes = changedPlans.value.map(plan => ({
    plan, body: { plan_id: plan.plan_id, expected_cash_position_id: plan.cash_position_id ?? null, cash_position_id: edits.get(plan.plan_id) || null },
  }))
  if (!changes.length) return
  void change(async current => {
    const saved = new Map<string, string | null>()
    const failures: string[] = []
    for (const { plan, body } of changes) {
      if (!current()) break
      try {
        const { data: result } = dcaBindingResult(await props.transport.request('/api/v1/cash/dca-bindings/', { method: 'POST', body }))
        if (result.plan_id !== body.plan_id || result.cash_position_id !== body.cash_position_id) throw new ApiError(0, 'INVALID_RESPONSE')
        saved.set(result.plan_id, result.cash_position_id)
      } catch (error) {
        failures.push(`${fundTitle(plan.fund_code)}：${writeProblem(error)}`)
      }
    }
    return () => {
      if (failures.length) writeError.value = `${failures.length} 项保存失败。${failures.join(' ')}`
      if (!saved.size) return ''
      const snapshot = data.value!
      data.value = { ...snapshot, plans: snapshot.plans.map(plan => saved.has(plan.plan_id)
        ? { ...plan, cash_position_id: saved.get(plan.plan_id) ?? null } : plan) }
      for (const id of saved.keys()) edits.delete(id)
      return `已保存 ${saved.size} 项扣款账户绑定。`
    }
  })
}

function reverse() {
  const row = reversingRow.value
  if (!row || disabled.value) return
  const { id } = row
  reversingRow.value = null
  void change(async () => {
    const { data: result } = dcaReversalResult(await props.transport.request(path + id + '/reverse/', { method: 'POST', body: { expected_status: row.status } }))
    if (result.id !== id || result.status !== 'REVERSED' || result.reversible) throw new ApiError(0, 'INVALID_RESPONSE')
    return () => {
      const current = data.value!
      data.value = { ...current, records: current.records.map(row => row.id === id ? result : row) }
      return '已撤销扣款。'
    }
  })
}
const deductionColumns = [{ label: '扣款日期' }, { label: '基金' }, { label: '扣款账户' }, { label: '金额（元）', class: 'numeric' }, { label: '状态' }, { label: '操作' }]
</script>

<template>
  <CommandDrawer mode="inline" class="deduction-manager">
    <p v-if="loading && !data" class="read-note" role="status">正在读取定投扣款…</p>
    <p v-if="readError" class="read-note" role="alert">定投扣款读取失败。{{ readError }}
      <button type="button" :disabled="loading || pending" @click="ledger.refresh">重试读取</button>
    </p>
    <p v-if="writeError" class="deduction-error" role="alert">{{ writeError }}</p>
    <p v-if="status" class="deduction-success" role="status">{{ status }}</p>

    <p v-if="data && !data.plans.length" class="read-empty">暂无生效中的定投计划。</p>
    <div v-if="data?.plans.length" class="binding-actions">
      <label>全部设为
        <select v-model="allAccount" aria-label="全部设为" :disabled="disabled">
          <option :value="null" disabled>选择扣款账户</option>
          <option value="">不自动扣款</option>
          <option v-for="account in data.cash_accounts" :key="account.id" :value="account.id">
            {{ account.name === account.cash_kind ? label(account.cash_kind) : account.name }}
          </option>
        </select>
      </label>
      <button type="button" :disabled="!canApplyAll" @click="applyAll">应用到全部</button>
      <button type="button" class="binding-save" data-save-bindings :disabled="disabled || !changedPlans.length"
        @click="saveBindings">批量保存（已改 {{ changedPlans.length }} 项）</button>
    </div>
    <div v-if="data?.plans.length" class="table-scroll deduction-bindings" tabindex="0" aria-label="定投扣款账户绑定表">
      <table role="table" aria-label="定投扣款账户绑定">
        <thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">基金</th><th scope="col" role="columnheader">频率</th><th scope="col" role="columnheader" class="numeric">每期金额（元）</th>
          <th scope="col" role="columnheader">扣款现金账户</th></tr></thead>
        <tbody role="rowgroup">
          <tr v-for="plan in data.plans" :key="plan.plan_id" role="row">
            <th scope="row" role="rowheader">{{ fundTitle(plan.fund_code) }}</th>
            <td role="cell">{{ frequencies[plan.frequency_kind] }}</td>
            <td role="cell" class="numeric">{{ maskMoney(showMinor(plan.amount_minor)) }}<span class="binding-mobile-label" aria-hidden="true"> 元 / 期</span></td>
            <td role="cell" class="binding-account">
              <span class="binding-mobile-label" aria-hidden="true">扣款现金账户</span>
              <select :aria-label="fundTitle(plan.fund_code) + '扣款现金账户'"
                :value="edits.get(plan.plan_id) ?? plan.cash_position_id ?? ''" :disabled="disabled"
                @change="edits.set(plan.plan_id, ($event.target as HTMLSelectElement).value)">
                <option value="">不自动扣款</option>
                <option v-if="plan.cash_position_id && !data.cash_accounts.some(account => account.id === plan.cash_position_id)"
                  :value="plan.cash_position_id" disabled>原扣款账户不可用</option>
                <option v-for="account in data.cash_accounts" :key="account.id" :value="account.id">
                  {{ account.name === account.cash_kind ? label(account.cash_kind) : account.name }}
                </option>
              </select>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3 id="dca-records-title">近期定投扣款流水（近 30 天）</h3>
    <p v-if="data && !data.records.length" class="read-empty">近 30 天暂无定投扣款记录。</p>
    <p v-if="data?.records.length" id="dca-records-scope">待确认扣款超过 30 天仍会列出。</p>
    <nav v-if="datePages.length" class="deduction-pager" aria-label="定投扣款日期分页">
      <div class="deduction-date-controls">
        <button type="button" :disabled="dateIndex >= datePages.length - 1" @click="moveDate(1)">上一天</button>
        <select v-model="selectedDate" aria-label="扣款日期">
          <option v-for="page in datePages" :key="page.date" :value="page.date">
            {{ page.date }} · {{ page.rows.length }} 笔{{ page.pendingCount ? ' · 待确认' : '' }}
          </option>
        </select>
        <button type="button" :disabled="dateIndex <= 0" @click="moveDate(-1)">下一天</button>
      </div>
      <span aria-live="polite">第 {{ dateIndex + 1 }} / {{ datePages.length }} 天</span>
      <button v-if="pendingElsewhere" class="deduction-pending-jump" type="button"
        title="跳到其他待确认扣款日期" @click="jumpToPendingDate">另有 {{ pendingElsewhere }} 笔待净值确认</button>
    </nav>
    <div v-if="data?.records.length" class="table-scroll deduction-records" tabindex="0" aria-label="定投扣款流水表">
      <table role="table" aria-labelledby="dca-records-title" aria-describedby="dca-records-scope">
        <TableHead :columns="deductionColumns" explicit-roles />
        <tbody role="rowgroup">
          <tr v-for="row in selectedRows" :key="row.id" role="row">
            <td role="cell" class="deduction-date"><time :datetime="row.deduction_date">{{ row.deduction_date }}</time></td>
            <th scope="row" role="rowheader">{{ fundTitle(row.fund_code) }}</th>
            <td role="cell" class="deduction-account">{{ row.cash_account_name }}</td>
            <td role="cell" class="numeric">{{ maskMoney(showMinor(row.amount_minor)) }}<span class="binding-mobile-label" aria-hidden="true"> 元</span></td>
            <td role="cell">
              <span class="deduction-badge" :data-status="row.status">{{ states[row.status] }}</span>
              <small v-if="row.status === 'PENDING_NAV' && row.expected_confirmation_date">
                预计确认 <time :datetime="row.expected_confirmation_date">{{ row.expected_confirmation_date }}</time>
              </small>
              <small v-if="row.status === 'PENDING_NAV' && row.pending_reason === 'MISSING_PURCHASE_TERMS'">
                缺少申购费率，请补充计划费率后自动结算
              </small>
              <small v-if="row.status === 'CONFIRMED' && row.confirmed_units_micro !== null && row.confirmation_nav_date">
                {{ units(row.confirmed_units_micro) }} 份 · <template v-if="row.confirmed_date">
                  <time :datetime="row.confirmation_nav_date">{{ row.confirmation_nav_date }}</time> 净值 ·
                  <time :datetime="row.confirmed_date">{{ row.confirmed_date }}</time> 确认
                </template><template v-else>净值日 <time :datetime="row.confirmation_nav_date">{{ row.confirmation_nav_date }}</time></template>
              </small>
              <small v-if="row.status === 'SKIPPED' && row.skip_reason">
                {{ skipReasons[row.skip_reason as keyof typeof skipReasons] ?? row.skip_reason }}
              </small>
            </td>
            <td role="cell" class="deduction-action">
              <div v-if="reversingRow?.id === row.id" class="reverse-confirm">
                <p>{{ fundTitle(row.fund_code) }} · {{ row.deduction_date }} · {{ maskMoney(showMinor(row.amount_minor)) }} 元 · {{ row.cash_account_name }}</p>
                <p>{{ row.status === 'PENDING_NAV' ? '取消待确认申购，扣款退回原现金账户。' : '冲回已确认份额和对应成本，扣款退回原现金账户。' }}</p>
                <button type="button" :disabled="disabled" @click="reverse">确认撤销</button>
                <button type="button" @click="reversingRow = null">取消</button>
              </div>
              <button v-else-if="row.reversible" type="button" :disabled="disabled" @click="reversingRow = row">撤销</button>
              <span v-else>—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </CommandDrawer>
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
.binding-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px; }
.binding-actions label { display: inline-flex; align-items: center; gap: 6px; }
.binding-actions .binding-save { margin-inline-start: auto; background: var(--pam-ink); color: var(--pam-surface); }
.binding-actions button:disabled { opacity: .55; }
select:focus-visible, button:focus-visible { border-color: var(--pam-ink); outline: 2px solid var(--pam-ink); outline-offset: 2px; }
.deduction-badge { display: inline-block; padding: 1px 6px; font-size: .8rem; background: var(--pam-surface); color: var(--pam-muted); border: 1px solid var(--pam-border); }
.deduction-badge[data-status="PENDING_NAV"] { color: var(--pam-warning); background: var(--pam-warning-soft); border-color: currentColor; }
.deduction-badge[data-status="CONFIRMED"] { color: var(--pam-success); background: var(--pam-success-soft); border-color: currentColor; }
.reverse-confirm { white-space: normal; min-width: 12em; max-width: 24em; text-align: start; }
.deduction-error { color: var(--pam-danger); }
.deduction-success { color: var(--pam-success); }
.deduction-manager .table-scroll { max-width: 100%; overflow-x: auto; overscroll-behavior-inline: contain; }
.deduction-records table { min-width: 640px; }
.deduction-pager, .deduction-date-controls { display: flex; align-items: center; gap: 6px; min-width: 0; }
.deduction-pager { flex-wrap: wrap; margin-bottom: 8px; color: var(--pam-muted); font-size: .85rem; }
.deduction-date-controls { max-width: 100%; }
.deduction-date-controls select { min-width: 0; max-width: none; }
.deduction-date-controls button:disabled { opacity: .55; }
.deduction-pager .deduction-pending-jump {
  border: 1px solid var(--pam-border);
  border-radius: 999px;
  background: var(--pam-warning-soft);
  color: var(--pam-warning);
}
.binding-mobile-label { display: none; }
@media (max-width: 650px) {
  :is(.deduction-bindings, .deduction-records) :is(table, tbody) { display: block; margin: 0; }
  :is(.deduction-bindings, .deduction-records) table { min-width: 0; }
  :is(.deduction-bindings, .deduction-records) thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  :is(.deduction-bindings, .deduction-records) tbody tr {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 4px 10px;
    margin-bottom: 8px;
    padding: 10px;
    border: 1px solid var(--pam-border-soft);
    border-radius: var(--pam-control-radius);
    background: var(--pam-paper);
  }
  :is(.deduction-bindings, .deduction-records) tbody :is(th, td) { border: 0; padding: 0; font-size: 12px; }
  :is(.deduction-bindings, .deduction-records) tbody th { font-weight: 600; font-size: 12.5px; }
  .deduction-bindings tbody :is(th, .binding-account) { grid-column: 1 / -1; text-align: left; }
  .deduction-bindings .binding-account { max-width: none; }
  .deduction-bindings .numeric { text-align: right; white-space: normal; }
  .binding-account .binding-mobile-label { display: block; margin-block: 2px 4px; color: var(--pam-muted); }
  .numeric .binding-mobile-label { display: inline; }
  .binding-account select { width: 100%; min-width: 0; max-width: none; min-height: 38px; }
  .binding-actions .binding-save { margin-inline-start: 0; }
  .deduction-manager .deduction-records { overflow: visible; }
  .deduction-records tbody tr {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1fr) auto;
    align-items: baseline;
    gap: 4px 8px;
  }
  .deduction-records th { grid-area: 1 / 1 / 2 / 3; }
  .deduction-records .numeric { grid-area: 1 / 3 / 2 / 5; text-align: end; font-weight: 650; white-space: normal; }
  .deduction-records .deduction-date { grid-area: 2 / 1; }
  .deduction-records :is(.deduction-date, .deduction-account, .deduction-badge) { font-size: 11px; }
  .deduction-records :is(time, .deduction-badge) { white-space: normal; }
  .deduction-records .deduction-action:has(.reverse-confirm) { grid-column: 1 / -1; }
  .deduction-records .deduction-action { text-align: end; }
  .deduction-records .deduction-action button { min-height: 34px; padding-inline: 7px; }
}
</style>
