<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { problem, useResource } from '../read/resource'
import { label } from '../read/format'
import type { ReadTransport } from '../read/resource'
import { cashCommandContext } from './contracts'
import '../manual/manual.css'

const props = defineProps<{ transport: ReadTransport }>()
const emit = defineEmits<{ saved: [] }>()
const commands = useResource(async () => cashCommandContext(await props.transport.request('/api/v1/cash/command-context/')))
const current = computed(() => commands.value.value)
const generation = ref<number | null>(null)
const configured = computed(() => current.value?.data.configured ?? false)
const plans = computed(() => current.value?.data.available_plans ?? [])
const enabledPlanIds = computed(() => current.value?.data.enabled_plan_ids ?? [])
const pendingIds = computed(() => current.value?.data.pending_simulation_ids ?? [])
type Pending = { key: string; body: Record<string, unknown>; uncertain?: boolean }
type Draft = { kind: string; day: string; amount: string; label: string; simulation: string; actual: string; plan: string; pending: Pending | null }
const memoryKey = 'cashflow-simulation-v2'
const form = reactive((draftMemory.get(memoryKey) as Draft | undefined) ?? {
  kind: 'SIMULATION_PLAN', day: new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date()), amount: '', label: '', simulation: '', actual: '', plan: '', pending: null,
})
draftMemory.set(memoryKey, form)
const busy = ref(false), error = ref(''), saved = ref('')
watch(current, value => {
  generation.value = value?.data_generation ?? null
  if (value?.data.configured && form.kind === 'BASELINE' && !form.day && !form.amount && !form.pending) form.kind = 'BALANCE_CHECK'
})
const planKind = computed(() => ['SIMULATION_PLAN', 'DISABLE_SIMULATION_PLAN', 'SIMULATED_INVESTMENT'].includes(form.kind))
const terminal = computed(() => ['RECONCILE_INVESTMENT', 'CANCEL_SIMULATION'].includes(form.kind))
const derivedAmount = computed(() => planKind.value || terminal.value)
async function submit() {
  if (busy.value || commands.busy.value || (!form.pending && (generation.value === null || !!commands.error.value))) return
  error.value = ''; saved.value = ''
  if (!form.pending) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(form.day) || (!derivedAmount.value && !/^(?:0|[1-9]\d*)(?:\.\d{1,2})?$/.test(form.amount))) {
      error.value = '请填写明确业务日期和精确到分的金额。'; return
    }
    if ((planKind.value && !plans.value.some(plan => plan.plan_id === form.plan))
        || (form.kind === 'SIMULATED_INVESTMENT' && (!configured.value || !enabledPlanIds.value.includes(form.plan)))
        || (terminal.value && (!pendingIds.value.includes(form.simulation) || form.kind === 'RECONCILE_INVESTMENT' && !form.actual))) {
      error.value = '模拟计划或对应的实际持仓确认尚未完整配置。'; return
    }
    const key = `cashflow:${crypto.randomUUID()}`
    form.pending = { key, body: { kind: form.kind, as_of_date: form.day,
      amount: derivedAmount.value ? null : { value: form.amount, unit: 'CNY', scale: 2 }, label: form.label || null,
      simulation_id: terminal.value ? form.simulation : null,
      actual_revision_id: form.kind === 'RECONCILE_INVESTMENT' ? form.actual : null,
      plan_id: planKind.value ? form.plan : null,
      base_generation: generation.value, idempotency_key: key } }
    unresolvedMutations.add(key)
  }
  const request = form.pending
  busy.value = true
  try {
    const result = await props.transport.request<{ schema_version: string; data: { id: string; kind: string }; data_generation: number }>(
      '/api/v1/cash/events/', { method: 'POST', body: request.body, idempotencyKey: request.key })
    if (result.schema_version !== 'cashflow-command-v1' || !result.data.id || result.data.kind !== request.body.kind
        || !Number.isSafeInteger(result.data_generation)) throw new ApiError(0, 'INVALID_RESPONSE')
    generation.value = result.data_generation
    unresolvedMutations.delete(request.key); form.pending = null; form.amount = ''; form.label = ''
    if (request.body.kind === 'BASELINE') form.kind = 'BALANCE_CHECK'
    await commands.refresh()
    saved.value = '已记录，新的余额与收支将在估值批次发布后显示。'; emit('saved')
  } catch (cause) {
    const rejected = cause instanceof ApiError && cause.status >= 400 && cause.status < 500
      && !['AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED', 'CSRF_FAILED', 'INVALID_RESPONSE'].includes(cause.code)
      && cause.status !== 429
    // A transport or authentication error cannot resolve an earlier attempt.
    // A stale generation returned by the ledger follows its exact-key lookup.
    if (rejected && (!request.uncertain || cause.code === 'STALE_GENERATION')) {
      unresolvedMutations.delete(request.key); form.pending = null
      if (cause.code === 'STALE_GENERATION') await commands.refresh()
    } else request.uncertain = true
    error.value = cause instanceof ApiError && cause.code === 'CASH_PENDING_RECONCILIATION_REQUIRED'
      ? '请先逐笔关联已确认的实际投资，或撤销未发生的模拟扣款，再校对现金余额。'
      : cause instanceof ApiError && cause.code === 'CASHFLOW_DATE_IN_FUTURE' ? '业务日期不能晚于北京时间当天。'
      : problem(cause) + (form.pending ? ' 原请求已保留，可用同一编号重试。' : '')
  } finally { busy.value = false }
}
</script>

<template>
  <section class="common-card manual-form-panel"><h2>定投模拟与实际关联</h2>
    <p class="read-note">模拟扣款使用既有定投计划与基金开放日历；实际到账与余额请在账户明细中校对。</p>
    <p v-if="commands.error.value" role="alert">现金录入资料读取失败：{{ commands.error.value }}</p>
    <button data-cash-context-refresh type="button" :disabled="busy || commands.busy.value" @click="commands.refresh">{{ commands.busy.value ? '正在读取录入资料' : '重新读取录入资料' }}</button>
    <form aria-label="定投模拟与关联" @submit.prevent="submit">
      <fieldset class="manual-fields" :disabled="busy || commands.busy.value || !!form.pending"><legend>新增不可变记录</legend>
        <label>记录类型<select v-model="form.kind" aria-label="现金记录类型">
          <option value="SIMULATION_PLAN" :disabled="!plans.length">启用既有定投计划的模拟扣款</option>
          <option value="DISABLE_SIMULATION_PLAN" :disabled="!enabledPlanIds.length">停用计划的模拟扣款</option>
          <option value="SIMULATED_INVESTMENT" :disabled="!configured || !enabledPlanIds.length">按既有计划记录一次模拟</option>
          <option value="RECONCILE_INVESTMENT" :disabled="!pendingIds.length">关联已确认实际投资</option>
          <option value="CANCEL_SIMULATION" :disabled="!pendingIds.length">撤销未发生的模拟扣款</option>
        </select></label>
        <label>业务日期<input v-model="form.day" type="date" aria-label="业务日期" required></label>
        <label v-if="planKind">既有定投计划<select v-model="form.plan" aria-label="既有定投计划" required><option value="" disabled>请选择已确认计划</option><option v-for="plan in plans" :key="plan.plan_id" :value="plan.plan_id">{{ plan.fund_code || plan.plan_id }} · {{ plan.amount }} 元 · {{ label(plan.frequency_kind) }}</option></select></label>

        <template v-if="terminal">
          <label>待确认模拟记录<select v-model="form.simulation" aria-label="待确认模拟记录" required><option value="" disabled>请选择</option><option v-for="id in pendingIds" :key="id" :value="id">{{ id }}</option></select></label>
          <label v-if="form.kind === 'RECONCILE_INVESTMENT'">实际持仓修订编号<input v-model="form.actual" aria-label="实际持仓修订编号" placeholder="粘贴已确认的持仓修订编号" required></label>
        </template>
        <label>备注<input v-model="form.label" aria-label="现金记录备注" placeholder="例如：补记银行到账" maxlength="160"></label>
      </fieldset>
      <p class="read-note">模拟金额与频率来自已确认的定投计划，未启用时不扣款。模拟扣款同时保留等额投资在途，不生成真实份额。校对前须逐笔关联实际投资或撤销未发生的模拟；撤销返还原额并冲减当月支出，原记录保持不变。</p>
      <button class="manual-primary" type="submit" :disabled="busy || commands.busy.value || (!form.pending && (generation === null || !!commands.error.value))">{{ busy ? '正在记录' : form.pending ? '重试原请求' : '确认记录' }}</button>
      <p v-if="error" role="alert">{{ error }}</p><p v-if="saved" role="status">{{ saved }}</p>
    </form>
  </section>
</template>
