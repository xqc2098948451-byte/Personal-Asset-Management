<script setup lang="ts">
import LedgerExport from '../features/history/LedgerExport.vue'
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { useHistoryCorrections } from '../features/history/useHistoryCorrections'
import { api } from '../api/client'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import { amount, explain, label, reason } from '../features/read/format'
import MonthlyIndex from '../features/history/MonthlyIndex.vue'
import PeriodReport from '../features/history/PeriodReport.vue'
import HistorySnapshot from '../features/history/HistorySnapshot.vue'
import { readDetail, readIndex } from '../features/history/contracts'
import type { HistoryItem, Mode } from '../features/history/contracts'
import { itemTitle, months, reportOf, reportPeriodTitle } from '../features/history/presentation'

const exportDialog = ref<HTMLDialogElement>()
const exportOpen = ref(false)
async function openExport() {
  exportOpen.value = true
  await nextTick()
  exportDialog.value?.showModal()
}
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const category = ref('MONTHLY'), offset = ref(0), chainOffset = ref(0), selected = shallowRef<HistoryItem | null>(null), mode = ref<Mode>('ORIGINAL')
const categoryParam = computed(() => category.value === 'MONTHLY' ? 'SNAPSHOT' :
  category.value === 'SEMIANNUAL' ? 'SEMI_ANNUAL' : 'ANNUAL')
const catalog = useResource(async () => readIndex(await client.request(`/api/v1/history/?limit=50&offset=${offset.value}&category=${categoryParam.value}`)),
  { key: () => `history:catalog:${categoryParam.value}:${offset.value}`, transport: client }, { refreshOnKeyChange: false })
const route = (item: HistoryItem) => `/api/v1/history/${item.artifact_kind === 'SNAPSHOT' ? 'snapshots' : 'reports'}/${item.artifact_id}/`
const detail = useResource(async () => {
  const item = selected.value, viewMode = mode.value, ownOffset = chainOffset.value
  if (!item) return null
  return readDetail(await client.request(`${route(item)}?mode=${viewMode}&review=1&amendment_limit=50&amendment_offset=${ownOffset}`), item, viewMode, ownOffset)
}, { key: () => selected.value ? `history:detail:${route(selected.value)}:${mode.value}:${chainOffset.value}` : '', transport: client },
{ immediate: false, refreshOnKeyChange: false })
const data = computed(() => { const value = detail.value.value; return value && selected.value?.artifact_id === value.artifact_id && selected.value.artifact_kind === value.artifact_kind && value.mode === mode.value && value.amendment_pagination.offset === chainOffset.value ? value : null })
const items = computed(() => (catalog.value.value?.data.filter(item => category.value === 'MONTHLY' ? item.artifact_kind === 'SNAPSHOT' : item.report_kind === category.value) ?? [])
  .sort((a,b) => (b.period ?? b.report_end_period ?? '').localeCompare(a.period ?? a.report_end_period ?? '')))
const reportHost = ref<HTMLElement>()
const technicalOpen = ref(false)
function rememberDisclosure(event: Event) {
  technicalOpen.value = (event.currentTarget as HTMLDetailsElement).open
}
async function refocus(selector: string) {
  await nextTick()
  reportHost.value?.querySelector<HTMLButtonElement>(selector)?.focus()
}
function periodTitle(item: HistoryItem) {
  if (!item.report_end_period || !item.report_start_period) return itemTitle(item)
  return reportPeriodTitle(item.report_kind!, item.report_start_period, item.report_end_period)
}
function reportTitle(item: HistoryItem) {
  if (item.artifact_kind === 'SNAPSHOT') return `${item.period} · 月度报告`
  return `${item.report_start_period} 至 ${item.report_end_period} · ${item.report_kind === 'ANNUAL' ? '年度报告' : '半年度报告'}`
}
function focusReport() {
  reportHost.value?.focus()
}
function choosePeriod(event: Event) {
  const item = items.value.find(row => row.artifact_id === (event.target as HTMLSelectElement).value)
  if (item) void select(item)
}
const assetNames = { equity: '股票基金', bond: '债券', gold: '黄金基金', cash: '现金余额' }
function changeTone(value: string | null) {
  const sign = Math.sign(Number(value))
  return sign === 1 ? 'positive' : sign === -1 ? 'negative' : undefined
}
const movementNames: Record<string,string> = { SALARY: '工资到账', INCOME: '其他收入', EXPENSE: '实际支出', INVESTMENT_BUY: '投资买入', INVESTMENT_SELL: '投资卖出', BOND_COUPON: '债券票息', BOND_REDEMPTION: '债券还本' }
const report = computed(() => reportOf(data.value)), snapshots = computed(() => data.value ? months(data.value) : [])
const {
  fieldOptions, changeEntity, correctionRows, amendmentIds, correctionReason, requiresRecompute, includeNew, confirmed,
  preview, previewRequest, mutationBusy, mutationError, message, pending, locked, formLocked,
  requestValid, hasEditDraft, restoredTarget, discardEditDraft, draftKey, makePreview, submit,
  editPreview, deselect, bindTarget, switchMode, flushEditDraft,
} = useHistoryCorrections({ client, selected, mode, category, offset, chainOffset, technicalOpen, data, detail, route })
let browsingCatalog = false
function selectCategory(next: string) {
  if (locked.value || category.value === next) return
  browsingCatalog = true
  category.value = next; deselect()
  offset.value = 0
  void catalog.ensure()
}
watch(items, rows => {
  const first = rows[0]
  if (first && !selected.value && !locked.value) void select(first, false)
}, { immediate: true })
async function select(item: HistoryItem, focus = true) {
  if (locked.value) return
  flushEditDraft()
  if (!selected.value || draftKey(selected.value) !== draftKey(item)) {
    bindTarget(item, focus || browsingCatalog)
    await detail.ensure()
  }
  if (focus && selected.value?.artifact_id === item.artifact_id) {
    await nextTick()
    focusReport()
  }
}
async function selectMode(next: Mode) { if (locked.value || next === mode.value) return; switchMode(next); await detail.ensure(); await refocus('[data-view-mode="' + next + '"]') }
async function page(next: number) {
  if (locked.value) return
  deselect()
  offset.value = next
  await catalog.ensure()
}
async function chainPage(next: number) {
  if (locked.value) return
  flushEditDraft()
  const forward = next > chainOffset.value
  chainOffset.value = next
  await detail.ensure()
  const more = next + 50 < (data.value?.amendment_pagination.count ?? 0)
  await refocus('[aria-label="' + (forward && more || !forward && !next ? '下一页更正链' : '上一页更正链') + '"]:not(:disabled)')
}
async function refresh() { if (locked.value) return; flushEditDraft(); editPreview(); await catalog.refresh(); if (selected.value) await detail.refresh() }
useAutoRefresh(refresh, () => locked.value || hasEditDraft.value || preview.value !== null || catalog.busy.value || detail.busy.value, 60_000,
  () => !!(catalog.error.value || (selected.value && detail.error.value)))
</script>
<template>
  <div class="read-page history-page">
    <header class="archive-header bento-card">
      <h1 class="archive-heading">历史报告</h1>
      <div class="history-controls" role="group" aria-label="历史类别"><button v-for="item in [{ key: 'MONTHLY', title: '月度报告' }, { key: 'SEMIANNUAL', title: '半年度报告' }, { key: 'ANNUAL', title: '年度报告' }]" :key="item.key" type="button" :data-history-kind="item.key" :aria-pressed="category === item.key" :disabled="locked" @click="selectCategory(item.key)">{{ item.title }}</button></div>
      <button type="button" aria-haspopup="dialog" @click="openExport">导出账本</button>
      <dialog v-if="exportOpen" ref="exportDialog" @close="exportOpen = false" class="export-drawer pam-overlay pam-overlay--sm" aria-label="导出账本">
        <span class="pam-overlay__grabber" aria-hidden="true"></span>
        <div class="pam-overlay__body"><LedgerExport :client="client" /></div>
        <footer class="pam-overlay__footer pam-overlay__actions"><button class="pam-btn" type="button" @click="exportDialog?.close()">关闭</button></footer>
      </dialog>
    </header>
    <div v-if="hasEditDraft && !pending" class="read-notice" role="status"><p v-if="restoredTarget">已恢复未提交更正草稿：{{ itemTitle(restoredTarget) }}。{{ data ? '已重新核对相同原件、类型及历史策略；请重新预览后确认。' : '正在重新核对原件、类型及历史策略；核对成功前不能预览或提交。' }}</p><p v-else>未提交更正草稿仅保存在当前标签页内存，离开页面或会话失效后可恢复。预览与确认信息不会随草稿保存。</p><button type="button" data-discard-draft :disabled="locked" @click="discardEditDraft">放弃更正草稿</button></div>
    <div v-if="pending" class="read-notice" role="status"><strong>提交结果尚未确认</strong><p>目标：{{ itemTitle(pending.selected) }}。原请求与幂等标识仅保留在当前标签页内存；在结果明确前暂停编辑、切换与刷新。请保持当前标签页。</p><button type="button" data-exact-retry :disabled="mutationBusy || api.state.authenticated === false" @click="submit(true)">{{ mutationBusy ? '正在提交…' : '使用原请求重试' }}</button></div>
    <p v-if="message" role="status" class="read-notice">{{ message }}</p><p v-if="mutationError" role="alert" class="error-message">{{ mutationError }}</p>
    <ResourceFeedback :busy="catalog.busy.value" :error="catalog.error.value" :has-value="!!catalog.value.value" :received-at="catalog.receivedAt.value" @retry="refresh" />
    <section v-if="catalog.value.value" class="archive-index bento-card">
      <div v-if="category !== 'MONTHLY' && items.length" class="archive-period-picker">
        <select aria-label="报告期" :value="selected?.artifact_id ?? items[0]?.artifact_id" :disabled="locked" @change="choosePeriod">
          <option v-for="item in items" :key="item.artifact_id" :value="item.artifact_id">{{ periodTitle(item) }}</option>
        </select>
        <button type="button" :data-artifact="selected?.artifact_id" :disabled="!selected" @click="focusReport()">跳至报告</button>
      </div>
      <MonthlyIndex :active="selected?.artifact_id" v-if="category === 'MONTHLY' && items.length" :items="items" :transport="client" :disabled="locked || detail.busy.value" @select="select"/>
      <p v-if="!items.length" class="read-empty">{{ catalog.value.value.pagination.count ? '当前索引页暂无此类记录，可翻页查看。' : '暂无历史记录。' }}</p>
      <div v-if="offset || catalog.value.value.pagination.count > 50" class="history-controls"><button type="button" aria-label="上一页历史索引" :disabled="locked || catalog.busy.value || offset === 0" @click="page(Math.max(0, offset - 50))">上一页</button><span>共 {{ catalog.value.value.pagination.count }} 份 · 第 {{ offset / 50 + 1 }} / {{ Math.ceil(catalog.value.value.pagination.count / 50) }} 页</span><button type="button" aria-label="下一页历史索引" :disabled="locked || catalog.busy.value || offset + 50 >= catalog.value.value.pagination.count" @click="page(offset + 50)">下一页</button></div>
    </section>
    <section v-if="selected" :key="draftKey(selected)" ref="reportHost" class="report-host bento-card" tabindex="-1" aria-labelledby="history-report-title">
      <div class="report-content">
      <h2 v-if="data?.integrity_status !== 'VALID'" id="history-report-title" class="report-title">{{ reportTitle(selected) }}</h2>
      <ResourceFeedback :busy="detail.busy.value" :error="detail.error.value" :has-value="!!data" :received-at="detail.receivedAt.value" @retry="refresh" />
      <template v-if="data">
        <template v-if="data.integrity_status === 'VALID'">
          <PeriodReport :key="data.effective_hash ?? data.artifact_id" :detail="data">
            <template #title><h2 id="history-report-title" class="report-title">{{ reportTitle(selected) }}</h2></template>
            <template v-if="data.review" #changes>
        <div class="table-scroll"><table class="asset-changes blotter-tbl"><thead><tr><th>资产</th><th class="numeric">期初（元）</th><th class="numeric">期末（元）</th><th class="numeric">变动（元）</th><th>战略配置 / 目标</th><th>期末评价</th></tr></thead>
        <tbody class="hair-list"><tr class="ledger-row" v-for="asset in data.review.assets" :key="asset.scope"><th>{{ assetNames[asset.scope] }}</th><td class="numeric"><span class="change-label" aria-hidden="true">期初（元）</span>{{ amount(asset.opening, 'CNY', 2) }}</td><td class="numeric"><span class="change-label" aria-hidden="true">期末（元）</span>{{ amount(asset.closing, 'CNY', 2) }}</td><td class="numeric asset-change" :class="changeTone(asset.change)"><span class="change-label" aria-hidden="true">变动（元）</span>{{ amount(asset.change, 'CNY', 2) }}</td><td><span class="change-label" aria-hidden="true">战略配置 / 目标</span>{{ amount(asset.strategy_weight, 'fraction', 2) }} / {{ asset.target ? explain(asset.target, 'fraction', 2) : '未提供' }}</td><td><span class="change-label" aria-hidden="true">期末评价</span>{{ asset.status === 'GREEN' && mode === 'CURRENT_CORRECTED_VIEW' && !data.calculation_reproduced ? '未重算' : label(asset.status) }}</td></tr></tbody></table></div>
            </template>
          </PeriodReport>
        </template>
        <p v-else role="alert">原件或更正链未通过完整性验证，无法展示历史金融资料。</p>
        <div class="history-workbench">
        <button v-if="data.integrity_status === 'VALID'" type="button" :aria-pressed="!technicalOpen" @click="technicalOpen = false">分类变动</button>
        <details class="technical-details" :open="technicalOpen" @toggle="rememberDisclosure"><summary>原件核验与更正</summary>
        <p>历史报告按当期冻结依据展示，不回填当前压力情景或期后披露。</p>
        <div class="history-controls" role="group" aria-label="历史视图"><button v-for="viewMode in (['ORIGINAL', 'CURRENT_CORRECTED_VIEW'] as const)" :key="viewMode" type="button" :data-view-mode="viewMode" :aria-pressed="mode === viewMode" :disabled="locked || detail.busy.value" @click="selectMode(viewMode)">{{ viewMode === 'ORIGINAL' ? '原件' : '已更正视图' }}</button></div>
        <p v-if="mode === 'CURRENT_CORRECTED_VIEW'" class="read-note">{{ data.calculation_reproduced ? '已用冻结输入与更正事实重算估值。' : '原估值结果未重算。' }}</p>
        <section v-if="data.review && data.integrity_status === 'VALID'" class="bento-card report-detail-card"><h2>{{ itemTitle(selected) }} · 分类资产变化</h2>
        <p>期初 {{ data.review.opening_date ?? data.review.opening_period + ' 原件缺失或无同月估值' }} · 期末 {{ data.review.closing_date ?? data.review.closing_period + ' 估值待核对' }}</p>
        <dl class="report-totals"><div v-for="(value,key) in data.review.totals" :key="key"><dt>{{ key === 'net' ? '期末净资产' : '期末总资产' }}</dt><dd>{{ amount(value.closing, 'CNY', 2) }}<small>较期初 <span class="asset-change" :class="changeTone(value.change)">{{ amount(value.change, 'CNY', 2) }}</span></small></dd></div></dl>
        <details><summary>期末负债明细</summary><div v-if="data.review.liabilities?.length" class="table-scroll"><table><thead><tr><th>负债</th><th>未偿本金</th><th>首期还款日</th><th>已还 / 总期数</th></tr></thead><tbody><tr v-for="(debt,index) in data.review.liabilities" :key="index"><th>{{ debt.name }}</th><td>{{ amount(debt.principal,'CNY',2) }}</td><td>{{ debt.first_due }}</td><td>{{ debt.paid }} / {{ debt.periods }}</td></tr></tbody></table></div><p v-else>{{ data.review.liabilities ? '已确认无负债。' : '本期原件未确认负债。' }}</p></details>
        <h3>资金变动</h3><p class="read-note">从 {{ data.review.movement_after }} 日终至 {{ data.review.closing_date ?? '期末' }}，按已确认的现金流水汇总。</p>
        <ul v-if="data.review.cash_movements && Object.keys(data.review.cash_movements).length"><li v-for="(value,key) in data.review.cash_movements" :key="key">{{ movementNames[key] ?? key }} · {{ amount(value, 'CNY', 2) }}</li></ul><p v-else>{{ data.review.cash_movements ? '期间无已记录的实际收付。' : '当期缺少冻结流水。' }}</p><p>余额变动待核对差额 {{ amount(data.review.unexplained_cash_change, 'CNY', 2) }}</p>
      </section>
        <section class="bento-card report-detail-card"><h2>{{ itemTitle(selected) }} · {{ mode === 'ORIGINAL' ? '原件' : '已更正视图' }}</h2>
        <dl class="fact-list"><dt>原件哈希</dt><dd>{{ data.original_hash }}</dd><dt>当前视图哈希</dt><dd data-effective-hash>{{ data.effective_hash ?? '不可用' }}</dd><dt>原件完整性</dt><dd>{{ data.integrity_status === 'VALID' ? '有效' : `异常：${data.integrity_reason}` }}</dd><dt>精确重放</dt><dd>{{ label(data.replay_availability) }}</dd><dt>证据文件</dt><dd>{{ data.evidence_availability === 'NOT_REQUIRED' ? '无需原始证据文件' : label(data.evidence_availability) }}</dd></dl>
        <p class="read-note">完整性、精确重放和证据文件可用性分别报告；证据不可用不等于历史原件失效。</p><p v-if="data.correction_scope" class="read-notice">{{ data.calculation_reproduced ? '估值指标已重算。' : '已应用明确可验证来源的更正。' }}</p>
        <details><summary>原始历史策略绑定</summary><dl v-for="(binding, period) in data.strategy_bindings" :key="period" class="fact-list"><dt>{{ period }} 历史策略</dt><dd>{{ binding?.id ?? '未绑定' }}<small>{{ binding?.content_hash }}</small><small>创建 {{ binding?.created_at ?? '未提供' }} · 生效 {{ binding?.effective_at ?? '未提供' }} · 激活 {{ binding?.activated_at ?? '未提供' }}</small></dd></dl></details>
      </section>
      <section v-if="data.integrity_status !== 'VALID'" class="bento-card report-detail-card"><h2>历史内容不可用</h2><p role="alert">原件或更正链未通过完整性验证，无法作为可靠历史金融资料展示。</p></section>
      <template v-else><section v-if="report" class="bento-card report-detail-card"><h2>报告覆盖与月度来源</h2><p>应有 {{ report.expected_snapshot_count }} 月，已保存 {{ report.present_snapshot_count }} 月。{{ report.coverage_status === 'COMPLETE' ? '覆盖完整' : '部分覆盖' }}</p><p>缺月：{{ report.missing_periods.join('、') || '无' }}</p><p>历史覆盖不足月份：{{ report.incomplete_snapshot_periods.join('、') || '无' }}</p><p>{{ report.reasons.map(reason).join('；') }}</p>
        <div class="table-scroll" tabindex="0" aria-label="月度原件来源"><table><caption>月度原件来源与明确更正</caption><thead><tr><th>月份</th><th>原快照 / 原哈希</th><th>采用的更正</th></tr></thead><tbody><tr v-for="month in report.expected_periods" :key="month"><th scope="row">{{ month }}</th><td>{{ report.periods[month]?.snapshot_id ?? '缺月' }}<small>{{ report.periods[month]?.snapshot_payload_hash }}</small></td><td>{{ report.periods[month]?.snapshot_amendment_id ?? '未采用更正' }}<small>{{ report.periods[month]?.snapshot_amendment_hash }}</small></td></tr></tbody></table></div></section>
        <section class="bento-card report-detail-card"><h2>历史金融数据与风险</h2><template v-for="row in snapshots" :key="row.period"><HistorySnapshot v-if="row.snapshot" :snapshot="row.snapshot" /><p v-else class="read-notice">{{ row.period }}：缺月，无历史快照；图表保留空段。</p></template></section>
      </template>
      <section class="bento-card report-detail-card"><h2>更正链</h2><p class="read-note">按链顺序保留更正时间、原因、前后哈希及更正运行来源。查看原件仍可追溯更正链。当前读取合同提供更正运行与来源清单哈希，未提供逐项更正输入的修订 ID；本次创建的来源可在确认前的预览中核对。</p><ol v-if="data.amendment_chain.length" :start="data.amendment_pagination.offset + 1"><li v-for="entry in data.amendment_chain" :key="entry.id"><strong>{{ entry.corrected_at }}</strong> · {{ entry.reason || '未填写原因' }}<dl class="fact-list"><dt>更正 ID</dt><dd>{{ entry.id }}</dd><dt>上次更正</dt><dd>{{ entry.previous_amendment_id ?? '从原件开始' }}</dd><dt>更正运行来源</dt><dd>{{ entry.correction_run_id }}</dd><dt>前值哈希</dt><dd>{{ entry.original_value_hash }}</dd><dt>更正值哈希</dt><dd>{{ entry.corrected_payload_hash }}</dd><dt>来源清单哈希</dt><dd>{{ entry.manifest_hash }}</dd></dl></li></ol><p v-else class="read-empty">当前链页暂无更正。</p>
        <div class="history-controls"><button type="button" aria-label="上一页更正链" :disabled="locked || detail.busy.value || chainOffset === 0" @click="chainPage(Math.max(0, chainOffset - 50))">上一页</button><span>共 {{ data.amendment_pagination.count }} 次 · 第 {{ chainOffset / 50 + 1 }} / {{ Math.max(1, Math.ceil(data.amendment_pagination.count / 50)) }} 页</span><button type="button" aria-label="下一页更正链" :disabled="locked || detail.busy.value || chainOffset + 50 >= data.amendment_pagination.count" @click="chainPage(chainOffset + 50)">下一页</button></div>
      </section>
      <section v-if="data.integrity_status === 'VALID'" class="bento-card report-detail-card" aria-label="创建历史更正"><p class="read-note">先选择可验证来源并预览，再明确确认；保存创建新的更正记录。不会删除原件或使用当前策略重判。</p>
        <form @submit.prevent="makePreview"><fieldset :disabled="formLocked" :aria-label="selected.artifact_kind === 'SNAPSHOT' ? '已接受的历史账户事实修订' : '已保存的月度快照更正'">
          <template v-if="selected.artifact_kind === 'SNAPSHOT'"><p>输入已通过人工确认的修订 ID；修订必须属于相同账户、历史日期与业务上下文。服务端验证来源，无直接金额写入。</p><div v-for="(row, index) in correctionRows" :key="index" class="correction-row"><label>来源类型<select v-model="row.entity_type" @change="changeEntity(row)" :name="`entity-${index}`"><option value="cash_position">现金账户事实</option><option value="holding">基金持仓事实</option><option value="bond_holding">债券持仓事实</option><option value="dca_plan">定投计划事实</option></select></label><label>已接受修订 ID<input v-model="row.revision_id" :name="`revision-${index}`" placeholder="粘贴已接受的修订 UUID" maxlength="36" autocomplete="off" spellcheck="false" required /></label><label>更正字段 <small>请核对同日修订中的{{ Object.values(fieldOptions[row.entity_type]).join('或') }}</small><select v-model="row.field" :name="`field-${index}`"><option v-for="(label, field) in fieldOptions[row.entity_type]" :key="field" :value="field">{{ label }}</option></select></label><button type="button" :disabled="correctionRows.length === 1" @click="correctionRows.splice(index, 1)">移除来源 {{ index + 1 }}</button></div><button type="button" :disabled="correctionRows.length >= 32" @click="correctionRows.push({ entity_type: 'cash_position', revision_id: '', field: 'amount_minor' })">添加修订来源</button></template>
          <template v-else><p>仅引用已保存的月度快照更正 ID（最多十二份、同月一份）；这不会自动采用随后产生的其他更正。</p><label v-for="(_, index) in amendmentIds" :key="index">月度快照更正 ID {{ index + 1 }}<input v-model="amendmentIds[index]" :name="`snapshot-amendment-${index}`" placeholder="粘贴已保存的月度更正 UUID" maxlength="36" autocomplete="off" spellcheck="false" /></label><button type="button" :disabled="amendmentIds.length >= 12" @click="amendmentIds.push('')">添加月度更正来源</button><label><input v-model="includeNew" type="checkbox" name="include-new-snapshots" />明确纳入报告缺月中新到达的原始快照</label></template>
          <label>更正原因（选填，最多 512 字）<textarea v-model="correctionReason" name="correction-reason" placeholder="例如：补录已确认的月末持仓修订" maxlength="512" rows="2" /></label><label><input v-model="requiresRecompute" type="checkbox" name="requires-recompute" />用冻结的估值输入重算指标</label>
        </fieldset><button type="submit" class="action-primary" data-preview :disabled="formLocked || !requestValid || detail.busy.value">{{ mutationBusy ? '正在处理…' : '预览更正' }}</button></form>
        <div v-if="preview" class="correction-preview"><h3>更正预览 · {{ preview.status === 'READY' ? '待明确确认' : '无法重算' }}</h3><p v-if="preview.status === 'RECOMPUTE_UNAVAILABLE'" role="alert">服务端无法重算历史，本预览不可提交。</p><p>{{ preview.calculation_reproduced ? '预览已用冻结输入与更正事实重算指标。' : '预览使用明确可验证的更正来源。' }}</p><dl class="fact-list"><dt>更正时间</dt><dd>{{ preview.corrected_at }}</dd><dt>来源</dt><dd v-if="previewRequest && 'corrections' in previewRequest"><span v-for="(row, index) in previewRequest.corrections" :key="index">已接受修订 {{ row.revision_id }} · {{ row.entity_type }} / {{ row.field }}</span></dd><dd v-else-if="previewRequest && 'snapshot_amendment_ids' in previewRequest">月度更正 {{ previewRequest.snapshot_amendment_ids.join('、') || '无' }} · 纳入缺月新原件：{{ previewRequest.include_new_snapshots ? '是' : '否' }}</dd><dt>原因</dt><dd>{{ preview.reason || '未填写' }}</dd><dt>基准更正</dt><dd>{{ preview.base_latest_amendment_id ?? '原件' }}</dd><dt>基准视图哈希</dt><dd>{{ preview.original_effective_view_hash }}</dd><dt>更正后哈希</dt><dd>{{ preview.corrected_payload_hash }}</dd><dt>预览有效至</dt><dd>{{ preview.challenge_expires_at }}</dd></dl>
          <details><summary>预览来源与历史版本依据</summary><p>预览哈希 {{ preview.preview_hash }}</p><p>来源清单哈希 {{ preview.manifest_hash }}</p><p>更正输入哈希 {{ preview.correction_input_hash }}</p><p>更正合同 {{ preview.correction_version }} / {{ preview.original_schema_version }}</p><p>原历史策略版本仍绑定于上方历史策略清单。</p></details>
          <label><input v-model="confirmed" type="checkbox" name="confirm-correction" :disabled="locked || preview.status !== 'READY'" />我已核对上述来源和影响，明确确认创建新更正记录</label><div class="history-controls"><button type="button" class="action-primary" data-commit :disabled="locked || !confirmed || preview.status !== 'READY'" @click="submit(false)">确认保存更正</button><button type="button" :disabled="locked" @click="editPreview">返回编辑</button></div>
        </div>
      </section></details>
        </div></template>
      </div>
    </section>
  </div>
</template>
<style scoped>
.history-page { display: grid; grid-template-columns: minmax(0, 1fr); justify-items: start; gap: 14px; font-size: 14px; }
.archive-header { width:100%; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; }
.archive-heading { margin: 0; font-size: clamp(20px, 2vw, 23px); }
.archive-header > button { background: var(--pam-glass); color: var(--pam-link); border-color: var(--pam-accent-border); }
.archive-index { width: 100%; padding: clamp(12px, 2vw, 22px); }
.archive-period-picker, .history-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.history-controls { margin-block: 12px; }
.history-controls[aria-label="历史类别"] { margin: 0; gap: 4px; }
button { border-radius: var(--pam-pill-radius); }
.history-controls[role="group"] { width: fit-content; flex-wrap: nowrap; }
@media (max-width: 360px) {
  .history-page .history-controls[role="group"] > button { padding-inline: 6px; }
}
.archive-period-picker select { width: auto; min-width: 0; min-height: 40px; }
.report-host { width: 100%; min-width: 0; padding: 0; background: var(--pam-surface); }
.report-content { padding: 16px 20px; overflow-wrap: anywhere; }
.report-content .report-title { margin: 0; font-size: 18px; }
.technical-details { margin: 18px 0 0; padding-top: 14px; border-top: 1px solid var(--pam-border-soft); }
.technical-details > summary { color: var(--pam-link); font-size: 14px; font-weight: 650; }
.report-detail-card { margin-top: 12px; padding: clamp(12px, 2vw, 18px); box-shadow: none; }
.report-totals { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.report-totals > div { padding: 10px 12px; border-radius: var(--pam-control-radius); background: var(--pam-glass-inset); }
.report-totals dt, .report-totals small { color: var(--pam-muted); font-size: 12px; }
.report-totals dd { margin: 0; color: var(--pam-ink); font-size: 19px; font-weight: 650; }
.report-totals small .asset-change { display: inline; }
.asset-changes .numeric { text-align: right; }
.asset-change.positive { color: var(--pam-success); }
.asset-change.negative { color: var(--pam-danger); }
small, dd span { display: block; }
fieldset { min-width: 0; margin: 0 0 12px; padding: 0; border: 0; }
label { display: block; min-width: 0; margin-block: 8px; }
input:not([type="checkbox"]), textarea { display: block; width: 100%; max-width: 640px; }
.correction-row select { display: block; width: 100%; }
input[type="checkbox"] { margin-right: 6px; }
:is(input, select, textarea):focus { border-color: var(--pam-focus); outline: 2px solid var(--pam-focus); outline-offset: 2px; }
.correction-row { display: grid; grid-template-columns: minmax(100px, 1fr) minmax(150px, 2fr) minmax(100px, 1fr) auto; align-items: end; gap: 10px; }
.correction-row button { margin-bottom: 8px; }
.correction-preview { margin-top: 14px; padding: 12px; border-radius: var(--pam-control-radius); background: var(--pam-glass-inset); }
@media (max-width: 650px) {
  .report-content { padding: 10px; }
  .report-content .fact-list { grid-template-columns: minmax(0, 1fr); gap: 3px; }
  .report-content .fact-list dd { margin-bottom: 8px; }
  .correction-row { grid-template-columns: minmax(0, 1fr); gap: 0; }
  .correction-row button { justify-self: start; }
  .history-controls button, .archive-period-picker :is(button, select) { min-height: 44px; }
  .archive-period-picker select { flex: 1 1 100%; }
  .report-totals { grid-template-columns: minmax(0, 1fr); }
}

.archive-heading, .history-page :deep(h3) { font-family: var(--pam-heading-font); }
.change-label { display: none; }
.asset-changes.blotter-tbl { width:100%; border-collapse:collapse; }
.asset-changes.blotter-tbl :is(td,th) { font-size:12px; padding:7px 4px; white-space:normal; }
.asset-changes.blotter-tbl .numeric { font:14px var(--pam-numeric-font); }
@media(max-width:759px) {
  .asset-changes.blotter-tbl { display:block; min-width:0; }
  .asset-changes thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .asset-changes tbody { display:grid; gap:0; }
  .asset-changes tbody tr { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:4px; padding:8px 0; border-bottom:1px solid var(--pam-border-soft); }
  .asset-changes tbody td:nth-child(5) { grid-area:1/2; }
  .asset-changes tbody td:nth-child(4) { grid-area:2/3; }
  .asset-changes tbody td:nth-child(6) { grid-area:1/3; }
  .asset-changes tbody td:nth-child(2) { grid-area:2/1; }
  .asset-changes tbody td:nth-child(3) { grid-area:2/2; }
  .asset-changes tbody :is(th,td) { padding: 4px 0; border: 0; white-space: normal; }
  .asset-changes tbody td { text-align:right; }
  .change-label { display:block; color:var(--pam-muted); font:12px var(--pam-meta-font); }
}

.history-page { gap: 12px; font-size: 12.5px; }
.history-page .bento-card { border-radius: 12px; }
.archive-header { padding: 12px 18px; justify-content: start; }
.archive-header > button { margin-left: auto; }
.archive-index { padding: 8px 18px; }
.history-page .history-controls[role=group] { padding: 3px; border-radius: 24px; background: var(--pam-glass-inset); border: 1px solid var(--pam-border-soft); }
.history-controls[role=group] > button { font-size: 12px; padding: 5px 10px; background: transparent; color: var(--pam-muted); border: 0; }
#main-content .history-controls[role=group] > button[aria-pressed=true] { background: var(--pam-surface); color: var(--pam-ink); box-shadow: 0 1px 3px rgb(15 23 42 / 12%); }
.technical-details > summary { cursor: pointer; color: var(--pam-ink); }
@media(max-width:650px) {
  .archive-header, .archive-index { padding: 8px 10px; gap: 6px; }
  .archive-heading { font-size: 17px; }
  .archive-header .history-controls { order: 1; width: 100%; }
  .archive-header .history-controls button { flex: 1; padding: 5px 2px; }
}

.report-content { display:flex; flex-direction:column; }
.report-content :deep(.period-report) { display:contents; }
.history-workbench { position:relative; border-block:1px solid var(--pam-border-soft); }
.history-workbench > button { position:absolute; top:0; left:0; }
.history-workbench > button, .history-workbench summary:first-child { font:500 14px/22px var(--pam-body-font); }
.history-workbench > button, .history-workbench .technical-details > summary {
  width:fit-content; padding:9px 12px; background:none; border:0; border-radius:0; list-style:none;
}
.history-workbench .technical-details { margin:0; padding:0; border:0; }
.history-workbench button + .technical-details > summary { margin-left:90px; }
.history-workbench > button[aria-pressed=true], .history-workbench .technical-details[open] > summary {
  border-bottom:2px solid var(--pam-accent); color:var(--pam-accent);
}
.report-content:has(.technical-details[open]) :deep(.period-analysis) { display:none; }
</style>
