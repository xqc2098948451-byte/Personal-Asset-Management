<script setup lang="ts">
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { record } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { installmentSchedule, parseMinor, showMinor, type Debt } from './contracts'

const props = defineProps<{ debt: Pick<Debt, 'schedule' | 'count' | 'first_due'> & Partial<Pick<Debt, 'paid_count'>>;
  principal: string; transport: ReadTransport }>()
const emit = defineEmits<{ schedule: [value: Debt['schedule']]; pending: [value: boolean] }>()
const saved = props.debt.schedule
const rule = ref<string>(saved?.rule ?? 'FIXED'), rate = ref(saved?.annual_rate ?? '0')
const opening = ref(saved ? showMinor(saved.opening_principal_minor) : '')
const rows = reactive((saved?.rule === 'CONTRACT' ? saved.rows : []).map(row => ({
  date: row.date, principal: showMinor(row.principal_minor), interest: showMinor(row.interest_minor),
})))
const frozen = ref(saved), busy = ref(false), message = ref('')
let generation = 0

function invalidate() {
  generation++
  frozen.value = undefined
  message.value = ''
  emit('pending', rule.value !== 'FIXED')
}
function resize() {
  const count = props.debt.count
  if (rule.value !== 'CONTRACT' || !Number.isInteger(count) || count < 1 || count > 600) return
  rows.splice(count)
  while (rows.length < count) rows.push({ date: '', principal: '', interest: '0' })
  rows[0]!.date = props.debt.first_due
}
watch(rule, () => {
  invalidate()
  if (rule.value === 'FIXED') { emit('schedule', undefined); return }
  if (!opening.value) opening.value = props.principal
  resize()
})
watch(() => [props.debt.first_due, props.debt.count], () => { invalidate(); resize() })
watch(() => [props.principal, props.debt.paid_count], invalidate)
onBeforeUnmount(() => { generation++ })
async function preview() {
  if (busy.value) return
  invalidate()
  const requestGeneration = generation
  busy.value = true
  try {
    const contract = rule.value === 'CONTRACT'
    const body = { rule: rule.value, opening_principal_minor: parseMinor(opening.value.trim()), annual_rate: contract ? null : rate.value.trim(),
      first_due: props.debt.first_due, count: props.debt.count,
      ...(props.principal.trim() ? { current_principal_minor: parseMinor(props.principal.trim()), paid_count: props.debt.paid_count ?? 0 } : {}),
      rows: contract ? rows.map(row => ({ date: row.date, principal_minor: parseMinor(row.principal.trim()), interest_minor: parseMinor(row.interest.trim()) })) : null }
    const response = record(await props.transport.request('/api/v1/finance/installments/preview/', { method: 'POST', body }))
    if (requestGeneration !== generation) return
    frozen.value = installmentSchedule(response.data)
    emit('schedule', frozen.value)
    emit('pending', false)
  } catch {
    if (requestGeneration === generation) message.value = '请核对日期、期数、金额和年利率后重新预览。'
  } finally { busy.value = false }
}
</script>
<template>
  <div class="installments">
    <div class="debt-fields">
      <label class="debt-field">还款方式<select v-model="rule" data-installment-rule>
        <option value="FIXED">一次性 / 固定每期本息</option><option value="LEVEL_PAYMENT">等额本息</option>
        <option value="LEVEL_PRINCIPAL">等额本金</option><option value="INTEREST_ONLY">按月付息到期还本</option>
        <option value="CONTRACT">合同逐期填写</option>
      </select></label>
      <slot v-if="rule === 'FIXED'" />
      <template v-else>
        <label class="debt-field">计划起始本金（元）<input v-model="opening" inputmode="decimal" placeholder="例如：100000.00" @input="invalidate"></label>
        <label v-if="rule !== 'CONTRACT'" class="debt-field">合同名义年利率（%）<input v-model="rate" inputmode="decimal" placeholder="例如：3.50" @input="invalidate"></label>
      </template>
    </div>
    <template v-if="rule !== 'FIXED'">
      <div v-if="rule === 'CONTRACT'" class="contract-rows">
        <fieldset v-for="(row,index) in rows" :key="index">
          <legend>第 {{ index + 1 }} 期</legend>
          <div class="debt-fields">
            <label class="debt-field">到期日<input v-model="row.date" type="date" :readonly="index === 0" @input="invalidate"></label>
            <label class="debt-field">本金（元）<input v-model="row.principal" inputmode="decimal" placeholder="填本期应还本金" @input="invalidate"></label>
            <label class="debt-field">利息（元）<input v-model="row.interest" inputmode="decimal" placeholder="填本期应还利息" @input="invalidate"></label>
          </div>
        </fieldset>
      </div>
      <button data-installment-preview type="button" :disabled="busy" @click="preview">{{ busy ? '正在预览…' : '预览逐期本息' }}</button>
      <p v-if="message" role="alert">{{ message }}</p>
      <div v-if="frozen" class="table-scroll" tabindex="0" aria-label="逐期本息预览">
        <table><thead><tr><th>到期日</th><th>本金（元）</th><th>利息（元）</th><th>应还（元）</th></tr></thead><tbody>
          <tr v-for="row in frozen.rows" :key="row.date"><th scope="row">{{ row.date }}</th><td>{{ showMinor(row.principal_minor) }}</td><td>{{ showMinor(row.interest_minor) }}</td><td>{{ showMinor(BigInt(row.principal_minor) + BigInt(row.interest_minor)) }}</td></tr>
        </tbody></table>
      </div>
    </template>
  </div>
</template>
