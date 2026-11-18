<script setup lang="ts">
import { computed, reactive, ref, watch, onBeforeUnmount } from 'vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { problem, useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { decimal, integer, invalid, json, list, nullable, oneOf, record, shape, text } from '../read/decode'
import { amount as display } from '../read/format'

const props = defineProps<{ module: 'equity' | 'gold' | 'bond'; transport: ReadTransport }>()
const emit = defineEmits<{ saved: [] }>()
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const context = useResource(async () => {
  const result = record(await props.transport.request(`/api/v1/manual-confirmations/context/?module=${props.module}&period=${today.slice(0, 7)}`))
  const value = record(result.data)
  if (value.module !== props.module || value.schema_version !== 1) return invalid()
  return { generation: integer(value.data_generation), holdings: list((value: unknown) => {
    const row = record(value)
    return { id: text(row.holding_id), code: text(row.fund_code ?? row.bond_code), archived: row.archived === true }
  })(value.holdings) }
})
const holdings = computed(() => context.value.value?.holdings.filter(row => !row.archived) ?? [])
const summaryDecoder = shape({ kind: oneOf('BUY', 'SELL', 'COUPON', 'REDEMPTION'), amount: decimal,
  cash_before: decimal, cash_after: decimal, removed_cost: decimal, realized_pl: decimal, interest: decimal, quantity_delta: decimal })
const objectJson = (value: unknown): Record<string, unknown> => record(json(value))
const previewDecoder = shape({ candidate: objectJson, base_revisions: objectJson, base_generation: integer, preview_id: text,
  content_hash: text, preview_binding: text, challenge: nullable(text), change_summary: shape({ cash_settlement: summaryDecoder }) })
type Preview = ReturnType<typeof previewDecoder>
type Pending = { key: string; body: Record<string, unknown>; preview: string; hash: string }
type Draft = { kind: string; holding: string; code: string; bucket: string; day: string; units: string; amount: string; binding: Preview | null; pending: Pending | null }
const memoryKey = `investment-settlement:${props.module}`
const form = reactive((draftMemory.get(memoryKey) as Draft | undefined) ?? {
  kind: 'BUY', holding: '', code: '', bucket: 'sp500', day: '', units: '', amount: '', binding: null, pending: null,
})
draftMemory.set(memoryKey, form)
const busy = ref(false), error = ref(''), saved = ref('')
let alive=true
onBeforeUnmount(()=>{alive=false})
watch(()=>api.state.sessionEpoch,()=>{form.binding=null;form.amount='';form.units='';form.code='';form.holding='';form.day='';saved.value='';error.value='登录状态已变化，请重新读取。'},{flush:'sync'})
const summary = computed(() => form.binding?.change_summary.cash_settlement)
watch(() => [form.kind, form.holding, form.code, form.bucket, form.day, form.units, form.amount], () => {
  if (!form.pending) form.binding = null
  saved.value = ''
})
const messages: Record<string, string> = {
  CASH_BASELINE_UNSET: '请先在现金页面校对可用余额。', INSUFFICIENT_SETTLEMENT_CASH: '可用现金不足，不能确认这笔买入。',
  CASH_PENDING_RECONCILIATION_REQUIRED: '该基金仍有模拟定投待校对，请先关联实际持仓或取消模拟，避免重复扣款。',
  CASHFLOW_DATE_BEFORE_LATEST: '结算日期早于最近现金记录，请核对日期。', SETTLEMENT_DATE_IN_FUTURE: '实际结算日期不能晚于北京时间当天。',
  SETTLEMENT_BOND_LOTS_MISMATCH: '购买批次与实际交易不一致，请重新生成预览。', SELL_EXCEEDS_HOLDING: '卖出份额超过当前持仓。',
  STALE_GENERATION: '账户已发生变化，已读取最新资料，请重新预览。', INVALID_RESPONSE: '预览内容与本次输入不一致，未允许提交。',
}
function explanation(cause: unknown) { return cause instanceof ApiError ? messages[cause.code] ?? problem(cause) : problem(cause) }
function canonical(value: string) {
  if (!/^(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value)) return invalid()
  return value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value
}
async function preview() {
  if (busy.value || form.pending) return
  error.value = ''; form.binding = null
  if (!form.day || !form.amount || form.kind !== 'COUPON' && !form.units || !form.holding && (form.kind !== 'BUY' || !form.code)) {
    error.value = '请选择持仓，并填写实际结算日期、份额和实付/实收总额。'; return
  }
  busy.value = true
  const epoch=api.state.sessionEpoch
  try {
    if (!context.value.value) { await context.refresh(); if (!context.value.value) throw new ApiError(0, 'INVALID_RESPONSE') }
    const response = record(await props.transport.request('/api/v1/investments/preview/', { method: 'POST', body: {
      module: props.module, holding_id: form.holding || null, instrument_code: form.holding ? null : form.code,
      bucket: !form.holding && props.module === 'equity' ? form.bucket : null, kind: form.kind, as_of: form.day,
      quantity: { value: form.kind === 'COUPON' ? '0' : form.units, unit: props.module === 'bond' ? 'bond_units' : 'fund_units', scale: 6 },
      amount: { value: form.amount, unit: 'CNY', scale: 2 }, base_generation: context.value.value!.generation,
    } }))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const result = previewDecoder(response.data), candidate = record(result.candidate), settlement = record(candidate.cash_settlement)
    const paid = record(settlement.amount)
    const changes = list(record)(candidate.changes)
    if (changes.length !== 1) return invalid()
    const change = changes[0]!
    if (form.holding ? change.holding_id !== form.holding || change.operation !== 'REVISE'
      : change.operation !== 'CREATE' || (change.fund_code ?? change.bond_code) !== form.code) return invalid()
    const rawUnits = canonical(form.kind === 'COUPON' ? '0' : form.units).split('.')
    if ((rawUnits[1]?.length ?? 0) > 6) return invalid()
    let expectedQuantity = BigInt(rawUnits[0]! + (rawUnits[1] ?? '').padEnd(6, '0'))
    if (props.module === 'bond') { if (expectedQuantity % 100n) return invalid(); expectedQuantity /= 100n }
    if (form.kind === 'SELL' || form.kind === 'REDEMPTION') expectedQuantity = -expectedQuantity
    if (result.change_summary.cash_settlement.quantity_delta !== expectedQuantity.toString()) return invalid()
    if (candidate.module !== props.module || candidate.as_of !== form.day || settlement.kind !== form.kind
      || paid.unit !== 'CNY' || paid.scale !== 2 || decimal(paid.value) !== canonical(form.amount)
      || result.base_generation !== context.value.value!.generation || result.change_summary.cash_settlement.kind !== form.kind
      || result.change_summary.cash_settlement.amount !== canonical(form.amount)) return invalid()
    form.binding = result
  } catch (cause) { if(alive&&epoch===api.state.sessionEpoch){error.value = explanation(cause); await context.refresh()} }
  finally { busy.value = false }
}
function complete() {
  if (form.pending) unresolvedMutations.delete(form.pending.key)
  form.pending = null; form.binding = null; form.amount = ''; form.units = ''
  saved.value = '持仓与现金已一起结算，新的估值批次发布后更新页面。'
  emit('saved'); void context.refresh()
}
async function commit() {
  if (busy.value || !form.binding || form.pending) return
  const epoch=api.state.sessionEpoch
  const binding = form.binding
  const body = Object.fromEntries(['candidate', 'base_revisions', 'base_generation', 'preview_id', 'content_hash', 'preview_binding', 'challenge']
    .map(key => [key, binding[key as keyof Preview]]))
  const pending = { key: `investment:${crypto.randomUUID()}`, body, preview: binding.preview_id, hash: binding.content_hash }
  form.pending = pending; unresolvedMutations.add(pending.key); busy.value = true; error.value = ''
  try {
    const response = record(await props.transport.request('/api/v1/manual-confirmations/commit/', {
      method: 'POST', body: pending.body, idempotencyKey: pending.key,
    }))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const receipt=record(response.data)
    if (!text(receipt.id)||receipt.preview_id!==pending.preview||receipt.content_hash!==pending.hash) return invalid()
    complete()
  } catch (cause) {
    if(!alive||epoch!==api.state.sessionEpoch)return
    if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500) {
      unresolvedMutations.delete(pending.key); form.pending = null; form.binding = null; await context.refresh()
    }
    error.value = form.pending ? '结算结果尚未确认，请查询原操作结果；不会重新生成交易或重复扣款。' : explanation(cause)
  } finally { busy.value = false }
}
function abandoned(){
 if(form.pending)unresolvedMutations.delete(form.pending.key)
 form.pending=null;form.binding=null;error.value='';saved.value='原请求已安全撤回，现金和持仓未改变。';void context.refresh()
}
async function abandon(){
 if(busy.value||!form.pending)return
 const pending=form.pending,epoch=api.state.sessionEpoch;busy.value=true
 try{
  const receipt=record(record(await props.transport.request('/api/v1/investments/abandon/',{method:'POST',body:{preview_id:pending.preview,content_hash:pending.hash,base_generation:pending.body.base_generation},idempotencyKey:`abandon:${pending.preview}`})).data)
  if(!alive||epoch!==api.state.sessionEpoch)return
  if(!text(receipt.id)||receipt.preview_id!==pending.preview||receipt.content_hash!==pending.hash)return invalid()
  if(receipt.lookup==='FOUND')complete()
  else if(receipt.lookup==='ABANDONED')abandoned()
  else return invalid()
 }catch{if(alive&&epoch===api.state.sessionEpoch)error.value='尚未取得成功或撤回凭据；保留原请求，请核对服务器状态。'}
 finally{busy.value=false}
}
async function retry(){
 if(busy.value||!form.pending)return
 const pending=form.pending,epoch=api.state.sessionEpoch;busy.value=true
 try{
  const receipt=record(record(await props.transport.request('/api/v1/manual-confirmations/commit/',{method:'POST',body:pending.body,idempotencyKey:pending.key})).data)
  if(!alive||epoch!==api.state.sessionEpoch)return
  if(!text(receipt.id)||receipt.preview_id!==pending.preview||receipt.content_hash!==pending.hash)return invalid()
  complete()
 }catch{if(alive&&epoch===api.state.sessionEpoch)error.value='原请求结果仍需核对；原幂等键和请求保持，请查询回执或安全撤回。'}
 finally{busy.value=false}
}
async function resolve() {
  if (busy.value || !form.pending) return
  const pending = form.pending
  busy.value = true
  const epoch=api.state.sessionEpoch
  try {
    const response = record(await props.transport.request(`/api/v1/investments/settlements/?preview_id=${encodeURIComponent(pending.preview)}`))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const data = record(response.data)
    const records = list((value: unknown) => shape({ preview_id: text, content_hash: text })(value))(data.records)
    if (data.lookup === 'FOUND' && records.length === 1 && records[0]!.preview_id === pending.preview && records[0]!.content_hash === pending.hash) {
      error.value = ''; complete()
    } else if(data.lookup==='ABANDONED'){
      const proof=record(data.resolution)
      if(text(proof.id)&&proof.preview_id===pending.preview&&proof.content_hash===pending.hash)abandoned()
      else return invalid()
    } else error.value = '尚未取得原操作回执；可按原请求重试，或使用安全撤回取得终结凭据。'
  } catch (cause) { if(alive&&epoch===api.state.sessionEpoch)error.value = explanation(cause) }
  finally { busy.value = false }
}
</script>

<template><details class="common-card"><summary>交易结算</summary>
  <p class="read-note">实际买卖或债券回款使用此处；单纯校对仍用“修改”。确认后同时更新持仓和现金，不是模拟试算。</p>
  <p class="read-note">买卖报价已含交易费用，填写最终实付/实收总额；部分卖出按份额比例移出成本，回收本金不当作投资利润。</p>
  <p v-if="context.error.value" role="alert">{{ context.error.value }}</p>
  <form @submit.prevent="preview"><fieldset :disabled="busy || !!form.pending" class="field-grid">
    <label>结算类型<select v-model="form.kind" aria-label="投资结算类型"><option value="BUY">买入</option><option value="SELL">卖出</option><template v-if="module === 'bond'"><option value="COUPON">票息到账</option><option value="REDEMPTION">本金兑付到账</option></template></select></label>
    <label>持仓<select v-model="form.holding" aria-label="交易持仓"><option value="" :disabled="form.kind !== 'BUY'">新增持仓</option><option v-for="row in holdings" :key="row.id" :value="row.id">{{ row.code }}</option></select></label>
    <label v-if="!form.holding">代码<input v-model="form.code" aria-label="交易代码" maxlength="32" /></label>
    <label v-if="!form.holding && module === 'equity'">权益桶<select v-model="form.bucket"><option value="sp500">标普500</option><option value="nasdaq100">纳斯达克100</option><option value="china_low_vol_dividend">中国低波红利</option></select></label>
    <label>实际结算日期<input v-model="form.day" type="date" aria-label="投资结算日期" /></label>
    <label v-if="form.kind !== 'COUPON'">{{ module === 'bond' ? '成交份额（每份面值100元）' : '成交份额' }}<input v-model="form.units" inputmode="decimal" aria-label="交易份额" /></label>
    <label>实付或实收总额（元）<input v-model="form.amount" inputmode="decimal" aria-label="实付或实收总额（元）" /></label>
    <button type="submit">预览结算</button>
  </fieldset></form>
  <div v-if="summary && !form.pending" class="read-notice"><p>现金余额：{{ display(summary.cash_before, 'CNY', 2) }} → {{ display(summary.cash_after, 'CNY', 2) }}</p>
    <p>{{ form.holding ? holdings.find(row => row.id === form.holding)?.code : form.code }} · {{ form.day }} · {{ form.kind === 'BUY' ? '买入' : form.kind === 'SELL' ? '卖出' : form.kind === 'COUPON' ? '票息到账' : '本金兑付' }}<template v-if="form.kind !== 'COUPON'"> {{ form.units }}份</template></p>
    <p>移出成本 {{ display(summary.removed_cost, 'CNY', 2) }} · 已实现盈亏 {{ display(summary.realized_pl, 'CNY', 2) }} · 票息 {{ display(summary.interest, 'CNY', 2) }}</p>
    <button data-investment-commit type="button" :disabled="busy" @click="commit">确认持仓与现金一起结算</button>
  </div>
  <button v-if="form.pending" data-investment-resolve type="button" :disabled="busy" @click="resolve">查询原结算结果</button>
  <button v-if="form.pending" data-investment-retry type="button" :disabled="busy" @click="retry">按原请求重试（不会新增交易）</button>
  <p v-if="form.pending" class="read-note">安全撤回会先检查是否已成交；已成交保持不动，尚未成交时才阻止迟到请求继续执行。</p>
  <button v-if="form.pending" data-investment-abandon type="button" :disabled="busy" @click="abandon">安全撤回尚未确认的请求</button>
  <p v-if="error" role="alert">{{ error }}</p><p v-if="saved" role="status">{{ saved }}</p>
</details></template>
