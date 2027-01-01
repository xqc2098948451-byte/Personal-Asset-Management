<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { DcaEdit, ManualTransport } from './types'
import { copy } from './types'
import { decodeProductSummary } from '../fund-fees/contracts'
import { quotePurchase } from './purchase'
const props = defineProps<{ plan: DcaEdit; code: string; transport: ManualTransport }>()
const emit = defineEmits<{ edited: [] }>()
const reading = ref(false), problem = ref('')
const terms = computed(() => props.plan.purchase_terms)
const quote = computed(() => quotePurchase(props.plan.amount.value, terms.value))
let requestKey = 0
function channel(event: Event) {
  const selected = (event.target as HTMLSelectElement).value, plan = props.plan
  if (selected === 'MANAGER_OWN_DIRECT') plan.purchase_terms = { schema_version: 1, channel: selected, fee_amount: '0' }
  else if (selected === 'OTHER') plan.purchase_terms = { schema_version: 1, channel: selected, channel_name: '', discount: '1' }
  else delete plan.purchase_terms
  emit('edited')
}
async function readSummary() {
  const key = ++requestKey, code = props.code, target = terms.value
  problem.value = ''; reading.value = false
  if (target?.channel !== 'OTHER') return
  if (target.official_summary?.code === code) return // The saved document is immutable history.
  if (target.official_summary) { delete target.official_summary; emit('edited') }
  if (!/^\d{6}$/.test(code)) { problem.value = '请输入六位基金份额代码，以读取官方资料。'; return }
  reading.value = true
  try {
    const data = decodeProductSummary(await props.transport.request(`/api/v1/fund-product-summary/?code=${encodeURIComponent(code)}`), code)
    if (key !== requestKey || props.code !== code || terms.value !== target) return
    if (!data.summary || !data.summary.subscription.length || data.issue && data.issue !== 'EID_PRODUCT_SUMMARY_SEED_ONLY') {
      problem.value = '该份额的官方申购费资料尚未核实，无法计算；草稿已保留。'
      return
    }
    target.official_summary = copy(data.summary); emit('edited')
  } catch {
    if (key === requestKey) problem.value = '读取官方申购费资料失败，无法计算；草稿已保留，可重试。'
  } finally { if (key === requestKey) reading.value = false }
}
watch(() => [props.code, terms.value?.channel] as const, readSummary, { immediate: true })
onBeforeUnmount(() => { requestKey++ })
</script>
<template>
  <label class="kv-row">申购渠道<select :value="terms?.channel ?? ''" aria-label="申购渠道" @change="channel">
    <option v-if="!terms" value="">未知（保留旧记录）</option>
    <option value="MANAGER_OWN_DIRECT">基金公司官方直销</option><option value="OTHER">其他渠道</option>
  </select></label>
  <label class="kv-row" v-if="terms?.channel === 'MANAGER_OWN_DIRECT'">申购费用（元 / 笔）
    <input v-model="terms.fee_amount" aria-label="申购费用（元 / 笔）" placeholder="如 0.15" inputmode="decimal" required @input="emit('edited')">
  </label>
  <template v-else-if="terms?.channel === 'OTHER'">
    <label class="kv-row">渠道名称<input v-model="terms.channel_name" aria-label="渠道名称" maxlength="80" placeholder="如支付宝、银行" required @input="emit('edited')"></label>
    <label class="kv-row">渠道折扣（折）<input v-model="terms.discount" aria-label="渠道折扣（折）" placeholder="1 折填 1，原价填 10" inputmode="decimal" required @input="emit('edited')"></label>
    <p class="manual-note">按含费申购金额匹配官方费率档位，1 折为标准费率的 10%。</p>
    <p v-if="reading" role="status" class="manual-note">正在读取该份额的官方申购费资料…</p>
    <p v-else-if="problem" role="status" class="manual-entry-error">{{ problem }} <button type="button" @click="readSummary">重试读取官方资料</button></p>
  </template>
  <p v-if="!terms" class="manual-note">渠道和申购费用未知，保留旧记录；选择渠道后再确认费用。</p>
  <p v-else-if="plan.amount.value && 'fee' in quote" class="manual-purchase-quote">实际申购费 <strong>{{ quote.fee }} 元</strong> · 净申购金额 <strong>{{ quote.net }} 元</strong></p>
  <p v-else-if="plan.amount.value && !reading && !problem && 'error' in quote" class="manual-entry-error" role="status">{{ quote.error }}</p>
  <p v-if="terms" class="manual-note">计划金额含申购费，基金净值已计入运作费用。</p>
</template>
