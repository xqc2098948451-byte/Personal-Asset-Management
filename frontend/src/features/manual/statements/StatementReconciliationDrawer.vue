<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { ApiError, type ApiClient, type StatementChannel } from '../../../api/client'
import type { Holding } from '../../read/assets'
import { decodeStatementPreview, type StatementData } from './contracts'
import { confirmations, counters, message, modes, money, statuses, warningText } from './format'
import StatementTransactions from './StatementTransactions.vue'
import './statement.css'

const props = defineProps<{
  module: 'equity' | 'gold'
  client: Pick<ApiClient, 'uploadPdf' | 'state'>
  holdings: readonly Holding[]
  onManageHolding: (row: Holding) => void
}>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const picker = ref<HTMLInputElement>()
const channel = ref<StatementChannel>('PDF_UPLOAD')
const data = shallowRef<StatementData>()
const busy = ref(false)
const error = ref('')
let sequence = 0

function reset() {
  sequence++
  if (picker.value) picker.value.value = ''
  data.value = undefined
  error.value = ''
  busy.value = false
}
function close() {
  reset()
  dialog.value?.close()
  emit('close')
}
onMounted(() => dialog.value?.showModal())
onBeforeUnmount(reset)
watch(() => [props.client.state.accountId, props.client.state.sessionEpoch, props.module], close, { flush: 'sync' })
watch(channel, reset, { flush: 'sync' })

async function upload() {
  const file = picker.value?.files?.[0]
  if (!file || busy.value) return
  reset()
  const current = sequence
  busy.value = true
  try {
    const response = await props.client.uploadPdf('/api/v1/fund-statements/preview/', file, { channel: channel.value })
    if (current !== sequence) return
    const result = decodeStatementPreview(response)
    if (result.data.channel !== channel.value) throw new ApiError(0, 'INVALID_RESPONSE')
    data.value = result.data
  } catch (reason) {
    if (current === sequence) error.value = message(reason instanceof ApiError ? reason.code : '')
  } finally {
    if (current === sequence) busy.value = false
  }
}
const names = computed(() => {
  const map = new Map<string, string>()
  for (const row of data.value?.agency_groups ?? []) if (row.fund_name) map.set(row.fund_key, row.fund_name)
  return map
})
const agencies = computed(() => {
  const map = new Map<string, StatementData['agency_groups']>()
  for (const row of data.value?.agency_groups ?? []) {
    if (!row.holdings.length) continue
    const groups = map.get(row.fund_key) ?? []
    groups.push(row)
    map.set(row.fund_key, groups)
  }
  return map
})
const holdingsById = computed(() => new Map(props.holdings.filter(row => !row.archived && row.module === props.module)
  .map(row => [row.holding_id, row])))
function target(row: StatementData['holding_comparison'][number]) {
  return row.pam_module === props.module && row.holding_id ? holdingsById.value.get(row.holding_id) : undefined
}
function manage(row: StatementData['holding_comparison'][number]) {
  const holding = target(row)
  if (!holding) return
  close()
  props.onManageHolding(holding)
}
</script>

<template>
  <dialog class="statement-drawer pam-overlay pam-overlay--lg" ref="dialog" aria-label="官方对账单" @cancel.prevent="close" @click.self="close">
    <span class="pam-overlay__grabber" aria-hidden="true"></span>
      <header class="pam-overlay__header">
        <h2 class="pam-overlay__title">官方对账单</h2>
        <button type="button" aria-label="关闭官方对账单" @click="close">关闭</button>
      </header>
      <div class="content pam-overlay__body">
        <p>仅作只读核对，不写入账本或扣款记录；不含总成本与浮盈亏，关闭后不留存原文件</p>
        <div class="upload">
          <div role="radiogroup" aria-label="下载渠道">
            <label><input v-model="channel" type="radio" value="PDF_UPLOAD" :disabled="busy">邮件下载 PDF</label>
            <label><input v-model="channel" type="radio" value="WECHAT_DOWNLOAD" :disabled="busy">微信下载 PDF</label>
          </div>
          <label class="picker">
            {{ busy ? '正在核对…' : '选择 PDF / CSV 并核对' }}
            <input ref="picker" type="file" accept="application/pdf,.pdf,text/csv,.csv" aria-label="选择 PDF / CSV 并核对"
              :disabled="busy" @change="upload">
          </label>
        </div>
        <p role="status">{{ busy ? '正在解析对账单，请稍候。' : '支持易方达官方文字版 PDF 及通用标准 CSV（UTF-8），最大 10 MiB。' }}</p>
        <details>
          <summary>标准 CSV v1 表头模板</summary>
          <p>业务分类填写持仓、交易或分红。保留全部列，基金代码保留前导零。</p>
          <code>业务分类,基金代码,基金名称,销售机构,确认日期,业务类型,确认结果,确认金额,手续费,确认份额,单位净值,参考市值</code>
        </details>
        <p v-if="error" role="alert">{{ error }}</p>
        <template v-if="data">
          <section aria-label="核对总览">
            <h3>核对总览</h3>
            <p>{{ data.period_start }} 至 {{ data.period_end }} · 解析器 {{ data.parser_id === 'efund_pdf_v1' ? '易方达 PDF v1' : data.parser_id === 'generic_csv_v1' ? '标准 CSV v1' : data.parser_id }}</p>
            <dl class="counts">
              <div v-for="(label, key) in counters" :key="key">
                <dt>{{ label }}</dt><dd>{{ data.summary[key] }}</dd>
              </div>
            </dl>
            <p v-if="data.reported_totals">账单合计 · 参考市值 {{ money(data.reported_totals.market_value) }}
              <span v-if="data.reported_totals.shares !== null"> · {{ data.reported_totals.shares }} 份</span>
            </p>
            <ul v-if="data.warnings.length" aria-label="解析提示">
              <li v-for="(warning, index) in data.warnings" :key="index">{{ warningText(warning, names) }}</li>
            </ul>
          </section>
          <section aria-label="持仓份额与参考市值对比">
            <h3>持仓份额与参考市值对比</h3>
            <p v-if="!data.holding_comparison.length">本期没有可核对的持仓。</p>
            <article v-for="row in data.holding_comparison" :key="row.fund_key">
              <div class="line">
                <strong>{{ row.fund_name ?? row.fund_key }} <small v-if="row.fund_name">{{ row.fund_key }}</small></strong>
                <span class="badge" :data-status="row.status">{{ statuses[row.status] }}</span>
              </div>
              <table :aria-label="(row.fund_name ?? row.fund_key) + '持仓对比'">
                <thead><tr><th>来源</th><th>份额</th><th>参考市值</th></tr></thead>
                <tbody>
                  <tr><th scope="row">官方汇总</th><td>{{ row.statement_units ?? '—' }}</td><td>{{ money(row.statement_market_value) }}</td></tr>
                  <tr v-for="group in agencies.get(row.fund_key)" :key="group.sales_agency">
                    <th scope="row">{{ group.agency_label ?? data.agency_labels[group.sales_agency] ?? '未知渠道' }}</th>
                    <td>{{ group.shares ?? '—' }}</td><td>{{ money(group.market_value) }}</td>
                  </tr>
                  <tr><th scope="row">系统记录</th><td>{{ row.pam_units ?? '—' }}</td><td>{{ money(row.pam_market_value) }}</td></tr>
                </tbody>
              </table>
              <p v-if="row.pam_as_of">系统资料日 {{ row.pam_as_of }} · 估值日 {{ row.pam_valuation_date ?? '暂无' }}</p>
              <p v-if="row.cost_basis_flag">{{ message(row.cost_basis_flag) }}</p>
              <button v-if="target(row)" type="button" @click="manage(row)">去持仓核对并补录成本</button>
            </article>
          </section>
          <StatementTransactions :data="data" :names="names" />
          <section aria-label="分红再投明细">
            <h3>分红再投明细</h3>
            <p>红利再投增加份额，但不计为外部现金流入。</p>
            <p v-if="!data.dividend_diffs.length">本期没有分红记录。</p>
            <article v-for="(row, index) in data.dividend_diffs" :key="index">
              <strong>{{ names.get(row.fund_key) ?? row.fund_key }} · {{ modes[row.mode] }}</strong>
              <p>{{ row.confirm_date }} · {{ data.agency_labels[row.sales_agency] ?? '未知渠道' }} · {{ confirmations[row.confirm_status] }}</p>
              <div>{{ row.shares }} 份 · {{ money(row.amount) }}</div>
              <p v-if="row.already_reflected_note">该笔分红可能已计入持仓份额，请勿重复补录。</p>
            </article>
          </section>
        </template>
      </div>
  </dialog>
</template>
