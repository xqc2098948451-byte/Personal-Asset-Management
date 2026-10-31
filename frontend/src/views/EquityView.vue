<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import RunContext from '../features/read/RunContext.vue'
import RiskSummary from '../features/read/RiskSummary.vue'
import FindingsTable from '../features/read/FindingsTable.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { equityData, eligibility, availability, businessState, candidateNavReason } from '../features/equity/contracts'
import { filterPool, readPool } from '../features/equity/pool'
import { readEnvelope, sameRun } from '../features/read/contracts'
import { amount, explain, label, reason } from '../features/read/format'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/equity/'), 'asset-read-v1', equityData))
const bucket = ref('sp500'), offset = ref(0), purchaseStatus = ref('ALL'), limitInfo = ref('ALL')
const pool = useResource(() => readPool(client, bucket.value))
watch(bucket, () => { offset.value = 0; void pool.refresh() })
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
const poolProblem = computed(() => { if (!value.value || !pool.value.value) return ''; try { sameRun(value.value, pool.value.value); return '' } catch (cause) { return problem(cause) } })
const poolValue = computed(() => poolProblem.value ? null : pool.value.value)
const filteredMembers = computed(() => filterPool(poolValue.value?.data.members ?? [], purchaseStatus.value, limitInfo.value))
const visibleMembers = computed(() => filteredMembers.value.slice(offset.value, offset.value + 50))
watch([purchaseStatus, limitInfo], () => { offset.value = 0 })
watch(filteredMembers, members => { if (poolValue.value && offset.value >= members.length) offset.value = 0 })
function move(direction: number) { offset.value += direction * 50 }
function clearFilters() { purchaseStatus.value = 'ALL'; limitInfo.value = 'ALL' }
async function refresh() { await Promise.all([page.refresh(), pool.refresh()]) }
useAutoRefresh(refresh, () => page.busy.value || pool.busy.value)
</script>
<template><div class="read-page">
  <ManualControls ref="manual" module="equity" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data"><RunContext :context="value" />
    <section class="common-card"><h2>总览</h2><div class="metric-grid"><MetricValue label="股票市值" :metric="data.market_value" /><MetricValue label="总成本" :metric="data.total_cost" /><MetricValue label="浮动盈亏" :metric="data.unrealized_pl" /></div>
      <div class="metric-grid"><MetricValue label="浮动收益率" :metric="data.unrealized_return" /><MetricValue label="占投资资产比例" :metric="data.current_weight" /><div><h3>股票目标区间</h3><p>{{ explain(data.target_range, 'fraction') }}</p></div></div>
      <div class="table-scroll" tabindex="0" aria-label="权益战略桶"><table><caption>权益内部配置 · 分母为权益资产</caption><thead><tr><th>战略桶</th><th>当前比例</th><th>目标区间</th><th>偏离 / 距目标</th></tr></thead><tbody>
        <tr v-for="name in ['sp500', 'nasdaq100', 'china_low_vol_dividend']" :key="name"><th scope="row">{{ label(name) }}</th><td>{{ amount(data.bucket_weights[name]?.value, 'fraction') }}</td><td>{{ data.target_ranges[name] ? explain(data.target_ranges[name]!, 'fraction') : '未提供' }}</td><td>{{ amount(data.deviations.find(row => row.scope === name)?.deviation, 'fraction') }}<small>{{ reason(data.deviations.find(row => row.scope === name)?.reason) }}</small></td></tr>
      </tbody></table></div><p class="read-note">指数参考：{{ reason(data.index_data.reason) }}。中国低波红利仅跟踪当前基金。</p>
    </section>
    <section class="common-card"><h2>持仓基金</h2><HoldingsTable :rows="data.holdings" @archive="manual?.archive($event)" /></section>
    <section class="common-card"><h2>定投状态</h2><DcaTable :rows="data.dca_plans" :holdings="data.holdings" /></section>
    <section class="common-card"><h2>基金池</h2><p class="read-note">官方直销资格、V1 规则默认与当前申购约束属于不同证据层级。限购可申购不等于暂停；官网未见限制公告不等于官网当前正面确认。</p>
      <label>指数范围 <select v-model="bucket" aria-label="基金池指数范围" :disabled="pool.busy.value"><option value="sp500">S&P 500</option><option value="nasdaq100">Nasdaq 100</option></select></label>
      <ResourceFeedback :busy="pool.busy.value" :error="pool.error.value || poolProblem" :has-value="!!poolValue" :received-at="pool.receivedAt.value" @retry="pool.refresh" />
      <template v-if="poolValue"><p>当前资料：{{ label(poolValue.selectedBucket) }} · {{ poolValue.data.coverage.complete ? '已核验本次官方快照覆盖' : '覆盖不完整或不可评估' }}</p>
        <p class="read-note">快照版本 {{ poolValue.data.snapshot_version ?? '未提供' }} · 发布日 {{ poolValue.data.publication_version_date ?? '未提供' }} · 评估截止 {{ poolValue.data.assessment_cutoff ?? '未提供' }}。池评估时间未持久化；来源资料创建于 {{ poolValue.data.source_snapshot_created_at ?? '未提供' }}，申购约束检查时间逐份额显示。</p>
        <p class="read-note">约束批次 {{ poolValue.data.constraint_source?.snapshot_version ?? '未提供' }} · {{ poolValue.data.constraint_source?.coverage === 'COMPLETE' ? '本次约束覆盖已核验' : '约束覆盖部分可用或未核验' }}。该状态不替代份额池的覆盖。</p>
        <p class="read-notice">基金池与当前行情为独立来源资料，不是估值输入或买入建议。当前申购证据日期逐份额显示。</p>
        <div class="read-actions" role="group" aria-label="基金池筛选">
          <label>申购状态 <select v-model="purchaseStatus" aria-label="基金池申购状态" :disabled="pool.busy.value">
            <option value="ALL">全部状态</option><option value="OPEN">正常申购</option><option value="LIMITED">限额申购</option><option value="SUSPENDED">暂停申购</option><option value="UNKNOWN">未知 / 未提供</option>
          </select></label>
          <label>限额信息 <select v-model="limitInfo" aria-label="基金池限额信息" :disabled="pool.busy.value">
            <option value="ALL">全部限额</option><option value="PROVIDED">已提供限额</option><option value="NOT_PROVIDED">未提供限额</option>
          </select></label>
          <button type="button" :disabled="purchaseStatus === 'ALL' && limitInfo === 'ALL'" @click="clearFilters">清除筛选</button>
          <span role="status" aria-live="polite">筛选结果 {{ filteredMembers.length }} / {{ poolValue.data.members.length }} 份额</span>
        </div>
        <p v-if="!poolValue.data.members.length" class="read-empty">当前范围暂无可展示份额，覆盖状态保持原值。</p>
        <p v-else-if="!filteredMembers.length" class="read-empty">当前筛选条件下暂无份额，可清除筛选后查看全部。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="官方直销份额池"><table class="pool-table"><thead><tr><th>份额代码</th><th>管理人 / 份额</th><th>业务可购状态</th><th>官方直销资格</th><th>当前可申购证据</th><th>当前申购状态 / 限额</th><th>候选净值 / 业务日</th><th>证据与检查日期</th><th>估值输入关系</th></tr></thead><tbody>
          <tr v-for="row in visibleMembers" :key="row.share_code"><th scope="row">{{ row.share_code }}<small>主基金 {{ row.parent_code }}</small></th><td>{{ row.manager_name }}<small>{{ row.share_class }} / {{ row.currency }}</small></td><td>{{ businessState(row.business_state) }}</td><td>{{ eligibility(row) }}<small v-if="row.policy_id">规则 {{ row.policy_version }} · 生效 {{ row.policy_effective_date }}</small></td><td>{{ availability(row) }}</td>
            <td>{{ label(row.purchase_status) }}<small>{{ row.limit_text === null ? '限额未提供' : `${row.limit_text} ${row.limit_unit ?? ''}` }}</small><small v-if="row.purchase_status === null">{{ reason(row.purchase_status_reason) }}</small></td>
            <td>{{ row.candidate_nav?.value ?? '未提供' }}<small>{{ row.candidate_nav?.currency ?? row.currency }} · {{ row.candidate_nav?.as_of_date ?? '业务日未提供' }}</small><small>抓取 {{ row.candidate_nav?.fetched_at ?? '未提供' }}</small><small v-if="row.candidate_nav?.reason">{{ candidateNavReason(row.candidate_nav.reason) }}</small></td>
            <td>来源 {{ row.source_date ?? '未提供' }}<small>生效 {{ row.effective_date ?? '未提供' }}</small><small>检查 {{ row.checked_at ?? '未提供' }}</small><small>直销资格文件日期 {{ poolValue.data.official_dates.find(item => item.share_code === row.share_code && item.field_group === 'DIRECT_SALES_ELIGIBILITY')?.document_date ?? '未提供' }}</small><small>最后官方正面申购证据日期未单独提供</small></td><td>{{ row.valuation_input_binding.purchase_constraint_used_in_current_run ? '该约束已用于当前估值' : '该约束未用于当前估值' }}<small>{{ row.candidate_nav?.used_in_current_run ? '该净值已用于当前估值' : '该净值未用于当前估值' }}</small><small>份额池未作为估值输入捕获</small></td></tr>
        </tbody></table></div><div v-if="filteredMembers.length" class="read-actions"><button type="button" :disabled="pool.busy.value || offset === 0" @click="move(-1)">上一页</button><span>第 {{ Math.floor(offset / 50) + 1 }} 页 · 共 {{ filteredMembers.length }} 份额</span><button type="button" :disabled="pool.busy.value || offset + 50 >= filteredMembers.length" @click="move(1)">下一页</button></div>
      </template>
    </section>
    <section class="common-card"><h2>执行约束</h2><p class="read-note">申购约束只影响执行状态，不改变战略目标或生成交易。待分配资金仍计为现金。</p>
      <div class="table-scroll" tabindex="0" aria-label="当前计划约束"><table><thead><tr><th>基金</th><th>执行状态</th><th>限额 / 渠道</th><th>原因</th></tr></thead><tbody><tr v-for="row in data.execution_constraints" :key="row.code"><th scope="row">{{ row.code }}</th><td>{{ label(row.state) }}</td><td>{{ row.limit_text ?? '未提供' }} {{ row.limit_unit }}<small>{{ label(row.channel) }}</small></td><td>{{ reason(row.reason) }}</td></tr></tbody></table></div>
      <p v-if="!data.pending_allocation.length">暂无待分配现金事实。</p><ul v-else><li v-for="row in data.pending_allocation" :key="row.holding_id">待分配现金 {{ amount(row.amount) }} · 计划用途 {{ label(row.intended_asset) }} · 事实日期 {{ row.as_of_date }}</li></ul>
    </section>
    <section class="common-card"><h2>风险分析</h2><RiskSummary :summary="data" :date="value.valuation_date" /><FindingsTable :rows="data.known_findings" title="已知风险" /><FindingsTable :rows="data.unknown_rules" title="未知规则" /></section>
  </template>
</div></template>
