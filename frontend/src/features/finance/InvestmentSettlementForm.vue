<script setup lang="ts">
import { computed, reactive, ref, watch, onBeforeUnmount } from 'vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { problem, useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { decimal, integer, invalid, json, list, nullable, oneOf, record, shape, text } from '../read/decode'
import { amount as display, chinaToday, isExactZero } from '../read/format'
import { parseMinor } from './contracts'
import { readCashAccounts } from '../cash/accounts'
import { pendingBuyKey, type BuyEntry } from '../manual/entry'
import '../manual/manual.css'

const props = defineProps<{ module: 'equity' | 'gold' | 'bond'; transport: ReadTransport; closeHolding?: string; reduceHolding?: string; purchase?: BuyEntry }>()
const emit = defineEmits<{ saved: [id: string, generation: number]; busyChange: [busy: boolean] }>()
const today = chinaToday()
const saleHolding = props.closeHolding ?? props.reduceHolding
const purchase = props.purchase
const accountTrade = !!(saleHolding || purchase)
const saleLabel = props.closeHolding ? '清仓' : '减仓'
const destinationKey = purchase ? 'buy_from' : props.closeHolding ? 'close_to' : 'reduce_to'
const destinationDecoder = shape({ position_id: text, revision_id: text, name: nullable(text), cash_before: decimal, cash_after: decimal })
const context = useResource(async () => {
  const [result, cashResult] = await Promise.all([
    props.transport.request(`/api/v1/manual-confirmations/context/?module=${props.module}&period=${today.slice(0, 7)}`),
    accountTrade ? readCashAccounts(props.transport) : null,
  ])
  const value = record(record(result).data)
  if (value.module !== props.module || value.schema_version !== 1) return invalid()
  const generation = integer(value.data_generation)
  if (cashResult && cashResult.generation !== generation) throw new ApiError(409, 'STALE_GENERATION')
  const accounts = cashResult?.accounts ?? []
  return { generation, accounts, holdings: list((value: unknown) => {
    const row = record(value)
    const quantity = accountTrade ? record(props.module === 'bond' ? record(row.quantity).face_amount : row.units) : null
    if (quantity && (quantity.unit !== (props.module === 'bond' ? 'CNY' : 'fund_units') || quantity.scale !== (props.module === 'bond' ? 2 : 6))) return invalid()
    return { id: text(row.holding_id), code: text(row.fund_code ?? row.bond_code), archived: row.archived === true,
      quantity: quantity ? decimal(quantity.value) : null,
      cost: purchase ? decimal(record(row.total_cost).value) : null,
      inTransit: accountTrade && props.module !== 'bond' && row.in_transit != null && record(row.in_transit).kind !== 'NONE' }
  })(value.holdings) }
})
const holdings = computed(() => context.value.value?.holdings.filter(row => !row.archived) ?? [])
const accounts = computed(() => context.value.value?.accounts ?? [])
const summaryDecoder = shape({ kind: oneOf('BUY', 'SELL', 'COUPON', 'REDEMPTION'), amount: decimal,
  cash_before: decimal, cash_after: decimal, removed_cost: decimal, realized_pl: decimal, interest: decimal, quantity_delta: decimal,
  close_to: value => value == null ? null : destinationDecoder(value),
  reduce_to: value => value == null ? null : destinationDecoder(value),
  buy_from: value => value == null ? null : destinationDecoder(value) })
const objectJson = (value: unknown): Record<string, unknown> => record(json(value))
const previewDecoder = shape({ candidate: objectJson, base_revisions: objectJson, base_generation: integer, preview_id: text,
  content_hash: text, preview_binding: text, challenge: nullable(text),
  abandonment_proof: value => value === undefined ? null : text(value),
  change_summary: shape({ cash_settlement: summaryDecoder }) })
type Preview = ReturnType<typeof previewDecoder>
type Pending = { key: string; body: Record<string, unknown>; preview: string; hash: string; proof: string | null }
type Draft = { kind: string; holding: string; code: string; bucket: string; day: string; units: string; amount: string;
  destination: string; binding: Preview | null; pending: Pending | null }
const memoryKey = purchase ? pendingBuyKey(props.module) : `investment-${props.closeHolding ? 'close' : props.reduceHolding ? 'reduce' : 'settlement'}:${props.module}`
const draftKey = purchase ? `${memoryKey}:${purchase.holding ?? 'new'}` : saleHolding ? `${memoryKey}:${saleHolding}` : memoryKey
const stored = draftMemory.get(draftKey) as Draft | undefined
const form = reactive(stored ?? {
  kind: saleHolding ? 'SELL' : 'BUY', holding: saleHolding ?? purchase?.holding ?? '', code: purchase?.code ?? '', bucket: purchase?.bucket ?? 'sp500',
  day: saleHolding ? today : purchase?.day ?? (purchase ? today : ''), units: purchase?.units ?? '', amount: purchase?.amount ?? '', destination: '', binding: null, pending: null,
})
if (accountTrade && !form.pending) form.binding = null
draftMemory.set(draftKey, form)
const selected = computed(() => holdings.value.find(row => row.id === form.holding))
const busy = ref(false), error = ref(''), saved = ref('')
watch(busy, value => emit('busyChange', value), { flush: 'sync' })
let alive=true
onBeforeUnmount(()=>{alive=false})
watch(()=>api.state.sessionEpoch,()=>{form.binding=null;form.amount='';form.units='';form.code='';form.holding='';form.destination='';form.day='';saved.value='';error.value='登录状态已变化，请重新读取。'},{flush:'sync'})
const summary = computed(() => form.binding?.change_summary.cash_settlement)
const receiptDestination = computed(() => summary.value?.[destinationKey])
watch(() => [form.kind, form.holding, form.code, form.bucket, form.day, form.units, form.amount, form.destination, props.purchase?.account], () => {
  if (!form.pending) form.binding = null
  saved.value = ''
})
const messages: Record<string, string> = {
  CASH_BASELINE_UNSET: '请先在现金页面校对可用余额。', INSUFFICIENT_SETTLEMENT_CASH: '可用现金不足，不能确认这笔买入。',
  CASH_PENDING_RECONCILIATION_REQUIRED: '该基金仍有模拟定投待校对，请先关联实际持仓或取消模拟，避免重复扣款。',
  CASHFLOW_DATE_BEFORE_LATEST: '结算日期早于最近现金记录，请核对日期。', SETTLEMENT_DATE_IN_FUTURE: '实际结算日期不能晚于北京时间当天。',
  SETTLEMENT_BOND_LOTS_MISMATCH: '购买批次与实际交易不一致，请重新生成预览。', SELL_EXCEEDS_HOLDING: '卖出份额超过当前持仓。',
  BOND_FACE_MINOR_PRECISION: '债券卖出份额最多填写四位小数。',
  INVALID_REDUCTION_QUANTITY: '减仓份额必须大于零且小于当前持仓。全部卖出请使用清仓操作。',
  HOLDING_NOT_CLEARED: '当前持仓与预览不一致，请读取最新资料。',
  HOLDING_UNAVAILABLE_FOR_SETTLEMENT: '当前持仓已变化，请刷新页面核对。',
  SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE: '所选现金账户已变化，请重新选择。',
  HOLDING_PENDING_SETTLEMENT: '该基金还有尚未核验的模拟扣款，请先处理。',
  SETTLEMENT_PENDING_POSITION: '该持仓还有在途金额或份额，请先校对。',
  HOLDING_ACTIVE_INDEPENDENT_PLAN: '请先停用或删除该基金仍在运行的独立定投计划。',
  STALE_GENERATION: '账户已发生变化，已读取最新资料，请重新预览。', INVALID_RESPONSE: '预览内容与本次输入不一致，未允许提交。',
}
function explanation(cause: unknown) { return cause instanceof ApiError ? messages[cause.code] ?? problem(cause) : problem(cause) }
function canonical(value: string) {
  if (!/^(?:0|[1-9]\d*)(?:\.\d+)?$/.test(value)) return invalid()
  return value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value
}
function quantityScaled(value: string, scale: number) {
  const [whole, fraction = ''] = canonical(value).split('.')
  if (fraction.length > scale) return invalid()
  return BigInt(whole! + fraction.padEnd(scale, '0'))
}
const remainingScale = props.module === 'bond' ? 2 : 6
async function preview() {
  if (busy.value || form.pending) return
  error.value = ''; form.binding = null
  if (saleHolding) {
    if (!form.day || !form.amount || !form.destination || (props.reduceHolding && !form.units)) {
      error.value = '请填完整成交资料，并选择资金去向。'
      return
    }
  } else if (!form.day || !form.amount || form.kind !== 'COUPON' && !form.units || !form.holding && (form.kind !== 'BUY' || !form.code)) {
    error.value = '请选择持仓，并填写实际结算日期、份额和实付/实收总额。'; return
  }
  busy.value = true
  const epoch=api.state.sessionEpoch
  try {
    if (!context.value.value) { await context.refresh(); if (!context.value.value) throw new ApiError(0, 'INVALID_RESPONSE') }
    const close = !!props.closeHolding
    const position = accountTrade ? selected.value : undefined
    const destination = accountTrade ? accounts.value.find(row => row.id === (purchase ? props.purchase?.account : form.destination)) : undefined
    if (saleHolding && (!position?.quantity || position.inTransit || isExactZero(position.quantity) || !destination || BigInt(parseMinor(form.amount)) <= 0n)) return invalid()
    if (purchase && (!destination || (form.holding && !position))) throw new ApiError(409, 'SETTLEMENT_CASH_ACCOUNT_UNAVAILABLE')
    let expectedQuantity = close
      ? quantityScaled(position!.quantity!, remainingScale)
      : quantityScaled(form.kind === 'COUPON' ? '0' : form.units, 6)
    if (!close && props.module === 'bond') {
      if (expectedQuantity % 100n) throw new ApiError(400, 'BOND_FACE_MINOR_PRECISION')
      expectedQuantity /= 100n
    }
    if (props.reduceHolding && (expectedQuantity <= 0n || expectedQuantity >= quantityScaled(position!.quantity!, remainingScale))) {
      throw new ApiError(400, 'INVALID_REDUCTION_QUANTITY')
    }
    if (form.kind === 'SELL' || form.kind === 'REDEMPTION') expectedQuantity = -expectedQuantity
    const response = record(await props.transport.request('/api/v1/investments/preview/', { method: 'POST', body: {
      module: props.module, holding_id: form.holding || null, instrument_code: form.holding ? null : form.code,
      bucket: !form.holding && props.module === 'equity' ? form.bucket : null, kind: close ? 'CLOSE' : props.reduceHolding ? 'REDUCE' : form.kind, as_of: form.day,
      quantity: close ? null : { value: form.kind === 'COUPON' ? '0' : form.units, unit: props.module === 'bond' ? 'bond_units' : 'fund_units', scale: 6 },
      amount: { value: form.amount, unit: 'CNY', scale: 2 }, base_generation: context.value.value!.generation,
      ...(destination ? { cash_position_id: destination.id } : {}),
    } }))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const result = previewDecoder(response.data), candidate = record(result.candidate), settlement = record(candidate.cash_settlement)
    const paid = record(settlement.amount)
    const changes = list(record)(candidate.changes)
    if (changes.length !== 1) return invalid()
    const change = changes[0]!
    if (form.holding ? change.holding_id !== form.holding || change.operation !== 'REVISE'
      : change.operation !== 'CREATE' || (change.fund_code ?? change.bond_code) !== form.code
        || (purchase && props.module === 'equity' && change.bucket !== form.bucket)) return invalid()
    if (result.change_summary.cash_settlement.quantity_delta !== expectedQuantity.toString()) return invalid()
    const changeSummary = result.change_summary.cash_settlement
    for (const key of ['close_to', 'reduce_to', 'buy_from'] as const) {
      if ((!destination || key !== destinationKey) && (settlement[key] || changeSummary[key])) return invalid()
    }
    if (destination) {
      const receiver = record(settlement[destinationKey])
      const proof = changeSummary[destinationKey]
      const remaining = record(props.module === 'bond' ? record(change.quantity).face_amount : change.units)
      const cashDelta = BigInt(parseMinor(form.amount)) * (purchase ? -1n : 1n)
      if (!proof || receiver.position_id !== destination.id || receiver.revision_id !== destination.revision
        || proof.position_id !== destination.id || proof.revision_id !== destination.revision || proof.name !== (destination.name || '未命名存放位置')
        || remaining.scale !== remainingScale || remaining.unit !== (props.module === 'bond' ? 'CNY' : 'fund_units')
        || quantityScaled(decimal(remaining.value), remainingScale) !== quantityScaled(position?.quantity ?? '0', remainingScale) + expectedQuantity
        || (close && !isExactZero(decimal(record(change.total_cost).value)))
        || (purchase && BigInt(parseMinor(decimal(record(change.total_cost).value))) !== BigInt(parseMinor(position?.cost ?? '0')) - cashDelta)
        || BigInt(parseMinor(proof.cash_before)) !== BigInt(parseMinor(destination.balance))
        || BigInt(parseMinor(proof.cash_after)) - BigInt(parseMinor(proof.cash_before)) !== cashDelta
        || BigInt(parseMinor(changeSummary.cash_after)) - BigInt(parseMinor(changeSummary.cash_before)) !== cashDelta) return invalid()
    }
    if (candidate.module !== props.module || candidate.as_of !== form.day || settlement.kind !== form.kind
      || paid.unit !== 'CNY' || paid.scale !== 2 || decimal(paid.value) !== canonical(form.amount)
      || result.base_generation !== context.value.value!.generation || result.change_summary.cash_settlement.kind !== form.kind
      || result.change_summary.cash_settlement.amount !== canonical(form.amount)) return invalid()
    form.binding = result
  } catch (cause) { if(alive&&epoch===api.state.sessionEpoch){error.value = explanation(cause); await context.refresh()} }
  finally { busy.value = false }
}
function checkReceipt(value: Record<string, unknown>, pending: Pending) {
  if (!accountTrade) return
  const settlement = record(record(pending.body.candidate).cash_settlement)
  const destination = record(settlement[destinationKey])
  const proof = record(value[purchase ? 'purchase_debit' : props.closeHolding ? 'full_close' : 'reduction'])
  if (proof.cash_position_id !== destination.position_id || !text(proof.cash_revision_id) || (props.closeHolding && !text(proof.archive_revision_id))
    || BigInt(parseMinor(decimal(proof.cash_after))) - BigInt(parseMinor(decimal(proof.cash_before)))
      !== BigInt(parseMinor(decimal(record(settlement.amount).value))) * (purchase ? -1n : 1n)) return invalid()
}
function clearPurchasePending() {
  if (purchase) draftMemory.delete(memoryKey)
}
function complete(id: string) {
  const pending = form.pending!
  const generation = integer(pending.body.base_generation) + 1
  unresolvedMutations.delete(pending.key)
  clearPurchasePending()
  if (purchase) draftMemory.delete(draftKey)
  form.pending = null; form.binding = null; form.amount = ''; form.units = ''
  saved.value = '持仓与现金已一起结算，新的估值批次发布后更新页面。'
  emit('saved', id, generation)
  if (!purchase) void context.refresh()
}
async function commit() {
  if (busy.value || !form.binding || form.pending) return
  const epoch=api.state.sessionEpoch
  const binding = form.binding
  const body = Object.fromEntries(['candidate', 'base_revisions', 'base_generation', 'preview_id', 'content_hash', 'preview_binding', 'challenge']
    .map(key => [key, binding[key as keyof Preview]]))
  const pending = { key: `investment:${crypto.randomUUID()}`, body, preview: binding.preview_id,
    hash: binding.content_hash, proof: binding.abandonment_proof }
  form.pending = pending
  // Keep the pending transaction discoverable from the holdings page after dismissal.
  if (saleHolding) draftMemory.set(memoryKey, form)
  if (props.purchase) draftMemory.set(memoryKey, { holding: form.holding || undefined, account: props.purchase.account })
  unresolvedMutations.add(pending.key); busy.value = true; error.value = ''
  try {
    const response = record(await props.transport.request('/api/v1/manual-confirmations/commit/', {
      method: 'POST', body: pending.body, idempotencyKey: pending.key,
    }))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const receipt=record(response.data)
    if (!text(receipt.id)||receipt.preview_id!==pending.preview||receipt.content_hash!==pending.hash) return invalid()
    checkReceipt(receipt, pending)
    complete(text(receipt.id))
  } catch (cause) {
    if(!alive||epoch!==api.state.sessionEpoch)return
    if (cause instanceof ApiError && cause.status >= 400 && cause.status < 500) {
      unresolvedMutations.delete(pending.key); clearPurchasePending(); form.pending = null; form.binding = null; await context.refresh()
    }
    error.value = form.pending ? '结算结果尚未确认，请查询原操作结果；不会重新生成交易或重复扣款。' : explanation(cause)
  } finally { busy.value = false }
}
function abandoned(){
 if(form.pending)unresolvedMutations.delete(form.pending.key)
 clearPurchasePending()
 form.pending=null;form.binding=null;error.value='';saved.value='原请求已安全撤回，现金和持仓未改变。';void context.refresh()
}
async function abandon(){
 if(busy.value||!form.pending)return
 const pending=form.pending,epoch=api.state.sessionEpoch;busy.value=true
 try{
  const body = { preview_id: pending.preview, content_hash: pending.hash, base_generation: pending.body.base_generation,
    ...(pending.proof ? { proof_token: pending.proof } : {}) }
  const receipt=record(record(await props.transport.request('/api/v1/investments/abandon/',{method:'POST',body,idempotencyKey:`abandon:${pending.preview}`})).data)
  if(!alive||epoch!==api.state.sessionEpoch)return
  if(!text(receipt.id)||receipt.preview_id!==pending.preview||receipt.content_hash!==pending.hash)return invalid()
  if(receipt.lookup==='FOUND'){
    if (accountTrade) {
      const found = await lookupReceipt(pending)
      if(!alive||epoch!==api.state.sessionEpoch)return
      const rows = list(record)(found.records)
      if (found.lookup !== 'FOUND' || rows.length !== 1 || rows[0]!.preview_id !== pending.preview
        || rows[0]!.content_hash !== pending.hash) return invalid()
      checkReceipt(rows[0]!, pending)
    }
    complete(text(receipt.id))
  }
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
  checkReceipt(receipt, pending)
  complete(text(receipt.id))
 }catch{if(alive&&epoch===api.state.sessionEpoch)error.value='原请求结果仍需核对；原幂等键和请求保持，请查询回执或安全撤回。'}
 finally{busy.value=false}
}
async function lookupReceipt(pending: Pending) {
  return record(record(await props.transport.request(`/api/v1/investments/settlements/?preview_id=${encodeURIComponent(pending.preview)}`)).data)
}
async function resolve() {
  if (busy.value || !form.pending) return
  const pending = form.pending
  busy.value = true
  const epoch=api.state.sessionEpoch
  try {
    const data = await lookupReceipt(pending)
    if(!alive||epoch!==api.state.sessionEpoch)return
    const records = list(record)(data.records)
    if (data.lookup === 'FOUND' && records.length === 1 && records[0]!.preview_id === pending.preview && records[0]!.content_hash === pending.hash) {
      checkReceipt(records[0]!, pending)
      error.value = ''; complete(typeof records[0]!.id === 'string' ? records[0]!.id : pending.preview)
    } else if(data.lookup==='ABANDONED'){
      const proof=record(data.resolution)
      if(text(proof.id)&&proof.preview_id===pending.preview&&proof.content_hash===pending.hash)abandoned()
      else return invalid()
    } else error.value = '尚未取得原操作回执；可按原请求重试，或使用安全撤回取得终结凭据。'
  } catch (cause) { if(alive&&epoch===api.state.sessionEpoch)error.value = explanation(cause) }
  finally { busy.value = false }
}
</script>

<template><component :is="accountTrade ? 'section' : 'details'" :class="saleHolding ? 'asset-form-panel' : purchase ? undefined : 'common-card'">
  <template v-if="saleHolding">
    <p v-if="selected"><strong>{{ selected.code }}</strong> · {{ module === 'bond' ? display(selected.quantity, 'CNY', 2) + ' 面额' : display(selected.quantity, 'fund_units') }}</p>
    <p class="read-note">请按实际成交填写扣除费用后的到账金额。确认后，系统将该笔款项计入所选现金账户{{ closeHolding ? '并归档持仓' : '，并更新剩余持仓' }}。</p>
    <p v-if="context.value.value && !accounts.length" class="read-note">请先在现金页添加并校对收款账户。</p>
    <p v-if="context.value.value && (!selected || isExactZero(selected.quantity)) && !form.pending" class="read-note">这只持仓已变更，请刷新列表。</p>
    <p v-else-if="selected?.inTransit && !form.pending" class="read-note">当前持仓还有在途金额或份额，请先校对。</p>
  </template>
  <template v-else-if="!purchase">
    <summary>交易结算</summary>
    <p class="read-note">填写实际成交或债券回款的最终实付、实收总额。部分卖出按份额比例移出成本。</p>
  </template>
  <p v-if="context.error.value" role="alert">账户资料读取失败。
    <button type="button" :disabled="context.busy.value" @click="context.refresh()">重试读取</button>
  </p>
  <form @submit.prevent="preview"><fieldset :disabled="busy || !!form.pending" class="asset-form-fields field-grid">
    <template v-if="!accountTrade"><label>结算类型<select v-model="form.kind" aria-label="投资结算类型"><option value="BUY">买入</option><option value="SELL">卖出</option><template v-if="module === 'bond'"><option value="COUPON">票息到账</option><option value="REDEMPTION">本金兑付到账</option></template></select></label>
    <label>持仓<select v-model="form.holding" aria-label="交易持仓"><option value="" :disabled="form.kind !== 'BUY'">新增持仓</option><option v-for="row in holdings" :key="row.id" :value="row.id">{{ row.code }}</option></select></label>
    </template>
    <p v-if="purchase && form.holding && selected" class="manual-note">加仓 · {{ selected.code }}</p>
    <template v-if="!saleHolding">
    <label v-if="!form.holding">代码<input v-model.trim="form.code" aria-label="交易代码" :placeholder="module === 'bond' ? '如 019749' : '如 050025'" maxlength="32" :required="!!purchase" /></label>
    <label v-if="!form.holding && module === 'equity'">权益桶<select v-model="form.bucket"><option value="sp500">标普500</option><option value="nasdaq100">纳斯达克100</option><option value="china_low_vol_dividend">A股红利</option></select></label>
    </template>
    <label>{{ saleHolding ? '实际到账日期' : '实际结算日期' }}<input v-model="form.day" type="date" aria-label="投资结算日期" :max="today" required /></label>
    <label v-if="!closeHolding && form.kind !== 'COUPON'">{{ reduceHolding ? '卖出份额' : '成交份额' }}{{ module === 'bond' ? '（每份面值100元）' : '' }}<input v-model.trim="form.units" inputmode="decimal" aria-label="交易份额" placeholder="如 100.00" :required="!!purchase" /></label>
    <label v-if="saleHolding">净到账金额（元）<input v-model.trim="form.amount" inputmode="decimal" aria-label="净到账金额（元）" placeholder="如 10125.00" required /></label>
    <label v-else>{{ purchase ? '实付总额（元）' : '实付或实收总额（元）' }}<input v-model.trim="form.amount" inputmode="decimal" :aria-label="purchase ? '实付总额（元）' : '实付或实收总额（元）'" placeholder="如 10125.00" :required="!!purchase" /></label>
    <label v-if="saleHolding">资金去向<select v-model="form.destination" aria-label="资金去向" required>
      <option value="" disabled>请选择收款账户</option>
      <option v-for="(row, index) in accounts" :key="row.id" :value="row.id">{{ row.name || '现金账户 ' + (index + 1) }} · {{ display(row.balance, 'CNY', 2) }}</option>
    </select></label>
    <button class="manual-primary asset-form-submit" type="submit" :disabled="(!!saleHolding && (!accounts.length || !selected || selected.inTransit || isExactZero(selected.quantity))) || (!!purchase && (!context.value.value || !!context.error.value))">{{ saleHolding ? '预览' + saleLabel : purchase ? '预览买入' : '预览结算' }}</button>
  </fieldset></form>
  <div v-if="summary && !form.pending" class="read-notice"><p>现金余额：{{ display(summary.cash_before, 'CNY', 2) }} → {{ display(summary.cash_after, 'CNY', 2) }}</p>
    <p v-if="receiptDestination">{{ purchase ? '扣款账户' : '收款账户' }} {{ receiptDestination.name || '所选现金账户' }} · {{ display(receiptDestination.cash_before, 'CNY', 2) }} → {{ display(receiptDestination.cash_after, 'CNY', 2) }}</p>
    <template v-if="saleHolding">
      <p><template v-if="reduceHolding">卖出 {{ form.units }} 份 · </template>净到账 {{ display(summary.amount, 'CNY', 2) }}</p>
      <small>请核对所选账户的现有余额，确认这笔到账需要入账。<template v-if="closeHolding && module !== 'bond'">关联定投计划会随清仓停止。</template></small>
    </template>
    <p v-else>{{ form.holding ? holdings.find(row => row.id === form.holding)?.code : form.code }} · {{ form.day }} · {{ form.kind === 'BUY' ? '买入' : form.kind === 'SELL' ? '卖出' : form.kind === 'COUPON' ? '票息到账' : '本金兑付' }}<template v-if="form.kind !== 'COUPON'"> {{ form.units }}份</template></p>
    <p v-if="!purchase">移出成本 {{ display(summary.removed_cost, 'CNY', 2) }} · 已实现盈亏
      <span class="realized-pl" :class="{ positive: Number(summary.realized_pl) > 0, negative: Number(summary.realized_pl) < 0 }">{{ display(summary.realized_pl, 'CNY', 2) }}</span>
      · 票息 {{ display(summary.interest, 'CNY', 2) }}</p>
    <button class="manual-primary" data-investment-commit type="button" :disabled="busy" @click="commit">{{ saleHolding ? '确认' + saleLabel + '并转入现金账户' : purchase ? '确认买入并扣款' : '确认持仓与现金一起结算' }}</button>
  </div>
  <button v-if="form.pending" data-investment-resolve type="button" :disabled="busy" @click="resolve">查询原结算结果</button>
  <button v-if="form.pending" data-investment-retry type="button" :disabled="busy" @click="retry">按原请求重试（不会新增交易）</button>
  <p v-if="form.pending" class="read-note">安全撤回会先检查是否已成交；已成交保持不动，尚未成交时才阻止迟到请求继续执行。</p>
  <button v-if="form.pending" data-investment-abandon type="button" :disabled="busy" @click="abandon">安全撤回尚未确认的请求</button>
  <p v-if="error" role="alert">{{ error }}</p><p v-if="saved" role="status">{{ saved }}</p>
</component></template>
<style scoped>
.realized-pl { color: var(--pam-ink); }
.realized-pl.positive { color: var(--pam-success); }
.realized-pl.negative { color: var(--pam-danger); }
</style>
