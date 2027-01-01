<script setup lang="ts">
import { App } from '@capacitor/app'
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef } from 'vue'
import CommandDrawer from '../commands/CommandDrawer.vue'
import { isAndroid } from '../mobile/android'
import { integer, invalid, record } from '../read/decode'
import { useResource, type ReadTransport } from '../read/resource'
import { privacyMode, useAmountReveal } from '../theme/privacy'
import { calibrationContext } from './contracts'
import { calibrationDraft, ensureCaptureSession } from './capture-session'
import {
  clearCaptureDraft, disableAccessibilityService, getCaptureDraft, getEnvironmentStatus,
  openAccessibilitySettings, openAppDetailsSettings, requestAddTile, startCaptureSession,
  type CaptureDraft, type CaptureEnvironment,
} from '../mobile/asset-capture'
import { buildCalibrationHandoff, calibrationBasis, reviewRows, validBalance, type ImportedBalances } from './scheme-a-sync'
import '../manual/manual.css'

const props = defineProps<{ transport: ReadTransport }>()
const emit = defineEmits<{ close: []; add: []; apply: [balances: ImportedBalances] }>()
const { masked, revealed, hide, displayMoney, leave } = useAmountReveal()
const context = useResource(async () => {
  const result = record(await props.transport.request('/api/v1/cash/calibration-context/'))
  const positions = calibrationContext(result.data).cash_positions.filter(p => p.cash_kind !== 'FIXED_EXPENSE')
  if (positions.some(p => p.amount.unit !== 'CNY' || p.amount.scale !== 2 || !p.position_id)
    || new Set(positions.map(p => p.position_id)).size !== positions.length) return invalid()
  return { generation: integer(result.data_generation), positions }
})
const environment = shallowRef<CaptureEnvironment>()
const draft = shallowRef<CaptureDraft>()
const edits = reactive(new Map<string, string>())
const busy = ref(false), error = ref(''), listenerError = ref(false)
const stopped = ref(false)
const review = computed(() => reviewRows(context.value.value?.positions ?? [], draft.value))
const amounts = computed(() => buildCalibrationHandoff(review.value, edits))
const previous = calibrationDraft()
const locked = computed(() => previous?.pending || previous?.needsRebase
  || (previous?.dirty && previous.generation !== context.value.value?.generation))
const flags = {
  MASKED_AMOUNTS_DETECTED: '检测到隐藏金额，请显示金额后重采。',
  PARTIAL_CLIPPED: '页面内容被截断，请完整显示卡片后重采。',
  OTHER_SALES_CHANNEL: '其他销售渠道的基金已跳过。',
  INCOMPLETE: '数据不完整，请核对缺项。', AMOUNT_OVERFLOW: '金额超出范围，请人工核对。',
  UNSTABLE_PAGE: '页面未稳定，请稍后再采。', WRONG_WINDOW: '请切回目标应用后重采。',
  READ_FAILED: '读取失败，请重新采数。',
}

let disposed = false
let resumePending = false
async function run(action: () => Promise<unknown>, failure: string) {
  if (busy.value || disposed) return
  busy.value = true
  error.value = ''
  try { await action() } catch { error.value = failure }
  finally {
    busy.value = false
    if (resumePending && !disposed) {
      resumePending = false
      refresh()
    }
  }
}
async function readDraft() {
  await ensureCaptureSession()
  if (disposed) return
  const latest = await getCaptureDraft()
  if (disposed) return
  // Disabling the service clears the native store. Keep the reviewed copy in this drawer only.
  if (latest.active || !stopped.value) draft.value = latest
  if (latest.active) stopped.value = false
}
function refresh() {
  void run(async () => {
    environment.value = undefined
    try { await readDraft() }
    catch (cause) { draft.value = undefined; throw cause }
    finally { if (!disposed) environment.value = await getEnvironmentStatus() }
  }, '无法读取采数草稿或环境，请核对应用版本和无障碍设置后重试。')
}
function start() {
  void run(async () => {
    await ensureCaptureSession()
    if (disposed) return
    await startCaptureSession()
    draft.value = undefined
    stopped.value = false
    await readDraft()
    if (!disposed) environment.value = await getEnvironmentStatus()
  }, '无法开启采数或读取草稿，请检查无障碍连接后刷新。')
}
function disable() {
  void run(async () => {
    try { await readDraft() }
    catch { draft.value = undefined; error.value = '关闭前未能读取草稿，请手动核对余额。' }
    if (disposed) return
    environment.value = undefined
    await disableAccessibilityService()
    stopped.value = true
    environment.value = await getEnvironmentStatus()
    if (environment.value.accessibilityConnected) error.value = '仍处于连接状态，请先在系统设置中关闭。'
  }, '未能确认无障碍已关闭，请在系统设置中核实后再打开招行。')
}
function apply() {
  const value = amounts.value, current = context.value.value
  if (!value || !current || locked.value || context.error.value || masked.value) return
  const balances = { revisionKey: crypto.randomUUID(), amounts: value,
    basis: calibrationBasis(current.generation, current.positions) }
  void run(async () => {
    await clearCaptureDraft()
    if (disposed) return
    hide()
    emit('apply', balances)
  }, '清除原生草稿失败，尚未填入，请重试。')
}

let listener: ReturnType<typeof App.addListener> | undefined
onMounted(() => {
  if (!isAndroid()) return
  listener = App.addListener('appStateChange', ({ isActive }) => {
    if (!isActive) { hide(); return }
    if (busy.value) resumePending = true
    else refresh()
  })
  void listener.catch(() => { listenerError.value = true })
  refresh()
})
onBeforeUnmount(() => {
  disposed = true
  void listener?.then(handle => handle.remove()).catch(() => {})
  edits.clear()
  draft.value = undefined
})
</script>

<template>
  <CommandDrawer mode="sheet" class="asset-form-sheet capture-sheet pam-overlay--md" backdrop-class="capture-backdrop"
    title="手机自动采数校对" :busy="busy" @close="emit('close')">
    <span class="pam-overlay__grabber" aria-hidden="true"></span>
    <header class="pam-overlay__header"><h2 class="pam-overlay__title">手机自动采数校对</h2><button type="button" :disabled="busy" @click="emit('close')">关闭</button></header>
    <div class="asset-form-panel pam-overlay__body" @focusout="leave">
      <p>无障碍{{ !environment ? '状态待核实' : environment.accessibilityConnected ? '已连接' : '未连接' }} ·
        {{ !stopped && draft?.active ? '采数中' : '未在采数' }}</p>
      <div class="controls">
        <button type="button" :disabled="busy" @click="run(openAppDetailsSettings, '无法打开应用详情。')">HyperOS 3 应用详情</button>
        <button type="button" :disabled="busy" @click="run(openAccessibilitySettings, '无法打开无障碍设置。')">无障碍设置</button>
        <button v-if="environment?.canRequestAddTile" type="button" :disabled="busy" @click="run(requestAddTile, '请在快捷设置中手动添加。')">添加快捷设置磁贴</button>
      </div>
      <p class="note">开启后，切换到各应用，在余额页点悬浮按钮采数，再返回核对。打开招行前请先关闭无障碍。</p>
      <div class="controls">
        <button type="button" :disabled="busy || !environment?.accessibilityConnected || (!stopped && draft?.active)" @click="start">开启本次采数</button>
        <button type="button" :disabled="busy" @click="refresh">刷新草稿</button>
        <button type="button" class="manual-primary stop" :disabled="busy" @click="disable">关闭无障碍（可安全开招行）</button>
      </div>
      <p v-if="stopped && environment?.accessibilityConnected === false" role="status">无障碍已断开，采数副本仅保留在当前窗口。</p>
      <p v-if="listenerError" role="alert">自动刷新不可用，请手动刷新草稿。</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-for="flag in draft?.flags" :key="flag" role="alert">{{ flags[flag] }}</p>
      <p v-if="context.busy.value">正在读取现金账户…</p>
      <p v-if="context.error.value" role="alert">{{ context.error.value }}
        <button type="button" @click="context.refresh()">重试读取账户</button>
      </p>
      <template v-if="context.value.value">
        <p v-if="locked" role="alert">已有待核对的请求或资料版本已变化。请先在余额校对中处理。</p>
        <p v-else-if="previous?.dirty" role="status">填入将替换未保存的账户金额，请重新确认日期和工资状态。</p>
        <p v-if="review.missingMorgan" role="alert">请先在“添加账户”中单独添加或核实摩根天添盈E（000857）现金账户，再进行校对。
          <button type="button" :disabled="busy" @click="emit('add')">添加账户</button>
        </p>
        <button v-if="privacyMode" type="button" :aria-pressed="revealed" @click="revealed = !revealed">{{ revealed ? '隐藏金额' : '临时显示金额' }}</button>
        <p class="note">所有金额以元计。未采到的账户请手填或逐项沿用账面。手填值优先于后续采数。</p>
        <section v-for="row in review.rows" :key="row.source ?? 'extra:' + row.position?.position_id" class="channel">
          <header><strong>{{ row.title }}</strong><small>{{ row.manual ? '手填' : row.capture ? '已采' : '未采到' }}</small></header>
          <template v-if="row.capture">
            <div>采数 {{ displayMoney(row.capture.amount) }}
              <small v-for="part in row.capture.breakdown" :key="part.label"> · {{ part.label }} {{ displayMoney(part.amount) }}</small>
            </div>
            <div v-if="row.capture.inTransit" role="alert">有在途或确认中款项，请核实实际可用余额。</div>
          </template>
          <div v-if="!row.position" class="note">{{ row.ambiguous ? '匹配多个账户，请在下方分别填写。' : '未匹配现金账户，不会填入此渠道。' }}</div>
          <template v-else>
            <div class="note">{{ row.position.storage_label || '未命名存放位置' }} · 账面 {{ displayMoney(row.position.amount.value) }}</div>
            <div v-if="masked">****</div>
            <div v-else class="manual-fields controls">
              <input :aria-label="(row.position.storage_label || row.title) + '实际余额（元）'" inputmode="decimal" autocomplete="off"
                :data-capture-id="row.position.position_id" :disabled="busy" placeholder="填写实际余额"
                :value="edits.get(row.position.position_id) ?? row.capture?.amount ?? ''"
                @input="edits.set(row.position.position_id, ($event.target as HTMLInputElement).value)">
              <button type="button" :disabled="busy || !validBalance(row.position.amount.value)" @click="edits.set(row.position.position_id, row.position.amount.value)">沿用账面</button>
              <button v-if="row.capture && edits.has(row.position.position_id)" type="button" :disabled="busy" @click="edits.delete(row.position.position_id)">使用采数</button>
            </div>
            <small v-if="edits.has(row.position.position_id) && !validBalance(edits.get(row.position.position_id) ?? '')" role="alert">请输入非负有效金额，最多两位小数。</small>
          </template>
        </section>
        <details v-if="draft?.fundPreviews.length">
          <summary>基金预览（只读，不计入现金）</summary>
          <p v-for="fund in draft.fundPreviews" :key="fund.source + fund.code">
            {{ fund.source }} · {{ fund.code }} · 市值 {{ displayMoney(fund.marketValue) }}
            · {{ fund.cumulativeOnly ? '累计' : '持仓' }}收益 {{ fund.holdingProfit === null ? '未知' : displayMoney(fund.holdingProfit) }}
            <span v-if="fund.unitNav"> · 净值 {{ displayMoney(fund.unitNav) }} {{ fund.navDate }}</span>
            <strong v-if="fund.inTransit"> · 在途</strong>
          </p>
        </details>
        <div class="asset-form-actions pam-overlay__footer pam-overlay__actions">
          <button type="button" class="manual-primary pam-btn pam-btn--primary" :disabled="busy || !!locked || !amounts || masked" @click="apply">填入余额校对</button>
          <small>仍需确认工资状态并手动提交</small>
        </div>
      </template>
    </div>
  </CommandDrawer>
</template>

<style scoped>
header, .controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
header { justify-content: space-between; }
h2 { font-size: 18px; margin: 0; }
button { min-height: 40px; }
button:not(.manual-primary) { border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); padding: 6px 10px; background: var(--pam-inset); color: var(--pam-link); }
.stop { width: 100%; }
.channel { padding-block: 12px; border-top: 1px solid var(--pam-border); font-variant-numeric: tabular-nums; }
.note, small { color: var(--pam-muted); font-size: 13px; }
[role=alert] { color: var(--pam-danger); }
.manual-fields { margin-top: 6px; }
.manual-fields input { flex: 1 1 120px; }
</style>
