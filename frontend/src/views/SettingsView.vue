<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { label } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import OperationalState from '../features/settings/OperationalState.vue'
import PolicyFacts from '../features/settings/PolicyFacts.vue'
import FundChecks from '../features/settings/FundChecks.vue'
import CalendarStatus from '../features/settings/CalendarStatus.vue'
import { calendarReason } from '../features/settings/calendar'
import type { CalendarMonitorState } from '../features/settings/calendar'
import { healthData, settingsData, readSystem } from '../features/settings/contracts'
import { groupIssues, currentIssues } from '../features/settings/monitoring'
import type { MonitorIssue } from '../features/settings/monitoring'
import { readEnvelope } from '../features/read/contracts'
import { currentData } from '../features/risk/contracts'
import { present, yes, when, kind, operationalLabel, operationalReason } from '../features/settings/format'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const fundChecks = ref<InstanceType<typeof FundChecks> | null>(null)
const calendarStatus = ref<InstanceType<typeof CalendarStatus> | null>(null)
const health = useResource(async () => readSystem(await client.request('/api/v1/system/health/'), healthData))
const settings = useResource(async () => readSystem(await client.request('/api/v1/system/settings/'), settingsData))
const risk = useResource(async () => readEnvelope(await client.request('/api/v1/risk/'), 'risk-goal-read-v1', currentData))
const h = computed(() => health.value.value), s = computed(() => settings.value.value)
const calendarState = ref<CalendarMonitorState>({ status: 'UNKNOWN', reason: 'CALENDAR_STATUS_UNAVAILABLE', checkedAt: null })
const issues = computed(() => {
  const rows = currentIssues(h.value, risk.value.value?.data ?? null, health.receivedAt.value, s.value)
  const state = calendarState.value
  if (state.status === 'ACTIVE') return rows
  const section = state.status === 'DISABLED' ? 'disabled' : state.status === 'PARTIAL' ? 'pending' : 'runtime'
  if (rows.some(row => row.section === section && row.detail === state.reason
    && (row.source === '交易日历' || row.source.includes('calendar-refresh')))) return rows
  const issue: MonitorIssue = { id: 'calendar-update', category: '运行服务', source: '交易日历', section,
    status: state.status === 'DISABLED' ? '未启用' : state.status === 'PARTIAL' ? '待配置' : state.status === 'DEGRADED' ? '异常' : '无法判断',
    detail: state.reason, checkedAt: state.checkedAt, businessDate: null }
  return [...rows, issue]
})
const issueReason = (item: MonitorIssue) => item.id === 'calendar-update' ? calendarReason(item.detail ?? '') : operationalReason(item.detail)
const issueSections = computed(() => [
  { key: 'runtime', name: '当前运行问题', note: '仅列实际运行故障与无法验证的运行状态；按业务来源汇总。' },
  { key: 'data', name: '数据与估值待核对', note: '保留新鲜度、业务输入与估值证据缺口，业务日期沿用原始事实。' },
  { key: 'pending', name: '待配置与待交付', note: '保留必要配置、人工确认和交付事项，独立副本未交付仍需跟进。' },
  { key: 'disabled', name: '未启用与已关闭', note: '依据明确的关闭或未启用记录展示。' },
].map(section => ({ ...section, rows: issues.value.filter(item => item.section === section.key),
  groups: groupIssues(issues.value.filter(item => item.section === section.key)) })))
const runtimeIssues = computed(() => issues.value.filter(item => item.section === 'runtime'))
const badCount = computed(() => runtimeIssues.value.filter(item => item.status === '异常').length)
const unknownCount = computed(() => runtimeIssues.value.filter(item => item.status === '无法判断').length)
const run = computed(() => h.value?.retention_maintenance.last_run)
const countFields = [{ key: 'candidates', name: '候选记录', unit: '条' }, { key: 'deleted_observations', name: '已提交删除观测', unit: '条' },
  { key: 'pruned_bodies', name: '已提交清理原文', unit: '份' }, { key: 'pruned_bytes', name: '已提交清理原文大小', unit: '字节' },
  { key: 'protected', name: '受保护记录', unit: '条' }, { key: 'skipped', name: '跳过记录', unit: '条' }] as const
const modules = ['equity', 'bond', 'gold', 'cash'] as const
async function refresh() { await Promise.allSettled([health.refresh(), settings.refresh(), risk.refresh(), fundChecks.value?.refresh()]) }
async function recheck() { await Promise.allSettled([refresh(), calendarStatus.value?.refresh()]) }
useAutoRefresh(refresh, () => health.busy.value || settings.busy.value || risk.busy.value)
</script>
<template>
  <div class="read-page settings-page">
    <div aria-label="系统健康读取反馈"><ResourceFeedback :busy="health.busy.value" :error="health.error.value" :has-value="!!h" :received-at="health.receivedAt.value" @retry="health.refresh" /></div>
    <div aria-label="允许设置读取反馈"><ResourceFeedback :busy="settings.busy.value" :error="settings.error.value" :has-value="!!s" :received-at="settings.receivedAt.value" @retry="settings.refresh" /></div>
    <section class="common-card monitor-summary"><div class="read-card-heading"><h2>系统监控</h2><button type="button" :disabled="health.busy.value || settings.busy.value || risk.busy.value" @click="recheck">重新检查</button></div>
      <p v-if="!h" role="status">系统健康资料暂不可用，当前状态无法判断。</p>
      <template v-else><div class="monitor-stats"><div><span>运行状态</span><strong>{{ badCount ? '存在异常' : unknownCount ? '部分未知' : '正常' }}</strong></div>
        <div><span>运行异常</span><strong>{{ badCount }}</strong></div><div><span>无法判断</span><strong>{{ unknownCount }}</strong></div>
        <div><span>数据与估值待核对</span><strong>{{ issues.filter(item => item.section === 'data').length + (risk.value.value ? 0 : 1) }}</strong></div>
        <div><span>待配置与待交付</span><strong>{{ issues.filter(item => item.section === 'pending').length }}</strong></div>
        <div><span>最近检查</span><strong>{{ when(health.receivedAt.value) }}</strong></div></div>
        <p v-if="!risk.value.value" class="read-note">风险与估值问题资料暂不可用，相关检查结果保留未知。<button type="button" @click="risk.refresh">重试读取</button></p>
      </template>
    </section>
    <section v-if="h?.collectors.lanes" class="common-card"><h2>独立采集计划</h2>
      <p class="read-note">检查时间与来源业务日期分别记录；未变化时保留原资料，失败等待下一计划轮次。</p>
      <div class="table-scroll" tabindex="0" aria-label="独立采集计划"><table><thead><tr><th>项目</th><th>本轮结果</th><th>最近检查</th><th>来源业务日期</th><th>下一计划</th></tr></thead><tbody>
        <tr v-for="lane in h.collectors.lanes" :key="lane.lane"><th scope="row">{{ lane.name }}</th><td>{{ ({ PENDING: '等待首次执行', RUNNING: '检查中', CHANGED: '数据已更新', UNCHANGED: '已检查，未变化', FAILED: '检查失败', UNKNOWN: '结果待核实' })[lane.status] }}<small v-if="lane.reason">{{ operationalReason(lane.reason) }}</small></td><td>{{ when(lane.checked_at) }}</td><td>{{ present(lane.business_date) }}</td><td>{{ when(lane.next_slot) }}</td></tr>
      </tbody></table></div>
    </section>
    <FundChecks ref="fundChecks" :transport="client" />
    <section v-for="section in issueSections" :key="section.key" class="common-card monitor-issues" :aria-label="section.name"><h2>{{ section.name }} · {{ section.rows.length }} 项</h2><p class="read-note">{{ section.note }}</p>
      <p v-if="h && risk.value.value && !section.rows.length" class="read-empty">当前此组没有待处理事项。</p>
      <p v-else-if="!h" class="read-empty">系统健康读取失败，无法确认当前问题清单。</p>
      <div v-for="group in section.groups" :key="group.day" class="monitor-day"><h3>{{ group.day }}</h3>
        <div v-for="category in group.categories" :key="category.name" class="monitor-category">
          <details v-if="category.name === '数据源'" class="monitor-source-group"><summary><strong>数据源事项</strong> · {{ category.rows.length }} 项</summary>
            <div class="table-scroll" tabindex="0" :aria-label="`${group.day} 数据源问题`"><table><thead><tr><th>状态</th><th>数据源</th><th>原因</th><th>最近有效业务日期</th></tr></thead><tbody>
              <tr v-for="item in category.rows" :key="item.id"><td><span class="status-badge" :data-state="item.status === '异常' ? 'RED' : 'NOT_EVALUATED'">{{ item.status }}</span></td><th scope="row">{{ item.source }}</th><td>{{ issueReason(item) }}</td><td>{{ present(item.businessDate) }}</td></tr>
            </tbody></table></div></details>
          <template v-else><h4>{{ category.name }} · {{ category.rows.length }} 项</h4><div class="table-scroll" tabindex="0" :aria-label="`${group.day} ${category.name}`"><table><thead><tr><th>状态</th><th>项目</th><th>原因</th><th>最近有效业务日期</th></tr></thead><tbody>
            <tr v-for="item in category.rows" :key="item.id"><td><span class="status-badge" :data-state="item.status === '异常' ? 'RED' : 'NOT_EVALUATED'">{{ item.status }}</span></td><th scope="row">{{ item.source }}</th><td>{{ issueReason(item) }}</td><td>{{ present(item.businessDate) }}</td></tr>
          </tbody></table></div></template>
        </div>
      </div>
    </section>
    <p class="read-note">以下为按需展开的运行记录与技术依据。</p>
    <CalendarStatus ref="calendarStatus" :transport="client" @status-change="calendarState = $event" />
    <details class="common-card collapsible-section"><summary><h2>系统健康</h2></summary><p class="read-note">运维状态独立于投资风险与金融数据状态，各项日期沿用对应业务证据。</p>
      <template v-if="h"><div class="health-grid"><article data-system="database"><h3>数据库</h3><OperationalState :status="h.database.status" :reason="h.database.reason" />
        <dl class="fact-list"><dt>数据库大小</dt><dd>{{ present(h.database.database_bytes, '字节') }}</dd><dt>写入探测耗时</dt><dd>{{ present(h.database.write_elapsed_ms, '毫秒') }}</dd></dl>
        <h4>结构与迁移</h4><OperationalState :status="h.database.schema.status" :reason="h.database.schema.reason" /><dl class="fact-list"><dt>应用结构版本</dt><dd>{{ present(h.database.schema.application_schema_version) }}</dd><dt>市场迁移完成</dt><dd>{{ yes(h.database.schema.market_migration_complete) }}</dd></dl></article>
        <article data-system="scheduler"><h3>调度器</h3><OperationalState :status="h.scheduler.status" :reason="h.scheduler.reason" /><dl class="fact-list"><dt>租约代次</dt><dd>{{ present(h.scheduler.generation) }}</dd><dt>租约到期</dt><dd>{{ when(h.scheduler.lease_expires_at) }}</dd><dt>租约心跳</dt><dd>{{ when(h.scheduler.heartbeat_at) }}</dd><dt>已观察心跳</dt><dd>{{ when(h.scheduler.observed_at) }}</dd><dt>心跳时限</dt><dd>{{ h.scheduler.heartbeat_deadline_seconds }} 秒</dd></dl></article>
      </div><h3>采集作业</h3><div v-if="h.collectors.jobs.length" class="table-scroll" tabindex="0" aria-label="采集作业"><table><caption>实际执行记录与成功业务日期</caption><thead><tr><th>作业 / 启用</th><th>状态 / 结果</th><th>尝试 / 成功时间</th><th>计划槽位</th><th>成功业务日期</th><th>结构验证 / 错误</th></tr></thead><tbody><tr v-for="job in h.collectors.jobs" :key="job.job_id"><th scope="row">{{ job.job_key }}<small>启用：{{ yes(job.enabled) }}</small></th><td><OperationalState :status="job.status" :reason="job.reason" /><small>最近结果：{{ label(job.last_outcome) }}</small></td><td>{{ when(job.last_attempt_at) }}<small>最近成功：{{ when(job.last_success_at) }}</small></td><td>{{ when(job.scheduled_slot) }}</td><td>{{ present(job.last_success_data_date) }}</td><td>{{ operationalLabel(job.schema_validation_status) }}<small>{{ job.error_category ? operationalReason(job.error_category) : '无错误记录' }}</small><details v-if="job.error_category"><summary>技术错误</summary>{{ job.error_category }}</details></td></tr></tbody></table></div><p v-else class="read-empty">尚无采集作业记录。</p></template>
      <p v-else-if="!health.busy.value" class="read-empty">系统健康资料不可用。</p>
    </details>
    <details class="common-card collapsible-section"><summary><h2>数据源状态</h2></summary>
      <template v-if="h"><h3>行情刷新</h3><OperationalState :status="h.market_refresh.status" :reason="h.market_refresh.reason" /><p>最后成功业务日期：{{ present(h.market_refresh.last_success_data_date) }}</p>
        <p class="read-note">业务日期表示已接纳数据；传输、解析与访问时间分别保留，不据此改写行情日期。来源验证状态与许可证明分别判断，当前接口未提供许可证明。</p>
        <article v-if="h.collectors.weighted_yield" data-yield-health class="source-entry"><h3>收盘收益率曲线</h3>
          <OperationalState :status="h.collectors.weighted_yield.status" :reason="h.collectors.weighted_yield.reason" />
          <dl class="fact-list"><dt>来源标识</dt><dd>{{ h.collectors.weighted_yield.source_key }}</dd>
            <dt>最近尝试时间 / 结果</dt><dd>{{ when(h.collectors.weighted_yield.last_attempt_at) }} / {{ label(h.collectors.weighted_yield.last_outcome) }}</dd>
            <dt>本次请求凭证数</dt><dd>{{ present(h.collectors.weighted_yield.request_count, '次') }}</dd>
            <dt>最后成功业务日期</dt><dd>{{ present(h.collectors.weighted_yield.business_date) }}</dd>
            <dt>最近成功时间</dt><dd>{{ when(h.collectors.weighted_yield.last_success_at) }}</dd></dl>
          <p class="read-note">独立记录最近采集结果与请求凭证；检查时间不表示来源更新，保留旧业务日期不代表今日新鲜。</p>
        </article>
        <template v-if="h.collectors.confirmed_collection"><h3>已确认来源采集</h3>
          <OperationalState :status="h.collectors.confirmed_collection.status" :reason="h.collectors.confirmed_collection.reason" />
          <p class="read-note">批准范围与本次实际结果分开；请求数不等于份额数。检查时间不改写来源业务日期，作业成功时间也不表示来源更新。封存资料、复核未变化与新发布分别显示。</p>
          <div v-if="h.collectors.confirmed_collection.sources.length" class="table-scroll" tabindex="0" aria-label="已确认来源采集覆盖"><table><thead><tr><th>来源 / 批准范围</th><th>实际启用</th><th>采集状态 / 结果</th><th>实际尝试 / 检查 / 抓取</th><th>来源业务日期</th><th>本次覆盖 / 请求 / 发布</th><th>批准采集计划</th></tr></thead><tbody>
            <tr v-for="source in h.collectors.confirmed_collection.sources" :key="source.source_id"><th scope="row">{{ source.source_id }}<small>{{ operationalLabel(source.scope) }}</small><small v-if="source.expected_count !== null">批准 {{ source.expected_count }} 个代码 / 份额</small></th>
              <td>{{ yes(source.enabled) }}<small>{{ when(source.enabled_at) }}</small></td>
              <td><OperationalState :status="source.status" :reason="source.reason" /><small>{{ operationalLabel(source.last_outcome) }}</small></td>
              <td>{{ when(source.last_attempt_at) }}<small>检查 {{ when(source.checked_at) }}</small><small>抓取 {{ when(source.captured_at) }}</small></td>
              <td>{{ source.business_dates.join('、') || '未提供' }}</td>
              <td>代码 / 份额结果 {{ present(source.item_count, '项') }}<small v-if="source.counts">请求 {{ source.counts.requested }} / 收到 {{ source.counts.received }} / 发布计数 {{ source.counts.published }} / 失败 {{ source.counts.failed }}</small><small v-else>请求计数未提供</small><small>发布引用 {{ present(source.publication_count, '项') }}</small><small v-for="(count, outcome) in source.item_status_counts" :key="outcome">{{ operationalLabel(outcome) }}：{{ count }}</small></td>
              <td v-if="source.active_start">{{ source.active_start }} ～ {{ source.active_end }}<small>{{ source.timezone }} · 每 {{ present(source.min_interval_seconds, '秒') }}</small><small>每日最多 {{ present(source.max_opportunities_per_day, '次') }}；更低限额与退避优先</small></td><td v-else>未准入实时采集</td>
            </tr>
          </tbody></table></div>
        </template>
        <article v-for="source in h.collectors.sources" :key="source.source_id" class="source-entry"><h3>{{ operationalLabel(source.identifier) }} · {{ source.version }}</h3><OperationalState :status="source.status" :reason="source.reason" />
          <dl class="fact-list"><dt>来源标识</dt><dd>{{ source.source_id }}</dd><dt>启用</dt><dd>{{ yes(source.enabled) }}<small v-if="source.enabled_reason">{{ operationalReason(source.enabled_reason) }}</small></dd>
            <dt>最近尝试时间</dt><dd>{{ when(source.last_attempt_at) }}</dd><dt>最近结果 / 错误</dt><dd>{{ operationalLabel(source.last_outcome) }} / {{ source.error_category ? operationalReason(source.error_category) : '无错误记录' }}</dd>
            <dt>证据类型 / 范围</dt><dd>{{ present(source.evidence_kind) }} / {{ operationalLabel(source.evidence_scope) }}</dd><dt>结构验证状态</dt><dd>{{ operationalLabel(source.schema_validation_status) }}</dd><dt>最后成功业务日期</dt><dd>{{ present(source.last_success_data_date) }}</dd></dl>
          <dl v-if="source.collection_source_id === 'EID_PRODUCT_SUMMARIES'" class="fact-list"><dt>最近检查时间</dt><dd>{{ when(source.checked_at) }}</dd><dt>最近原文抓取时间</dt><dd>{{ when(source.captured_at) }}</dd></dl>
          <details v-if="source.items?.some(item => item.status !== 'HEALTHY')"><summary>官方资料待核对事项（{{ source.items.filter(item => item.status !== 'HEALTHY').length }}）</summary>
            <div class="table-scroll"><table><thead><tr><th>基金份额</th><th>核实状态</th><th>公告日期</th><th>原文抓取时间</th><th>自动检查时间</th><th>资料核对日期</th></tr></thead><tbody>
              <tr v-for="item in source.items.filter(item => item.status !== 'HEALTHY')" :key="item.code"><th scope="row">{{ item.code }}</th><td><OperationalState :status="item.status" :reason="item.reason" /><small v-for="issue in item.issues?.filter(issue => issue !== item.reason)" :key="issue">{{ operationalReason(issue) }}</small></td><td>{{ present(item.publication_date) }}</td><td>{{ when(item.captured_at) }}</td><td>{{ when(item.checked_at) }}</td><td>{{ present(item.verified_on) }}</td></tr>
            </tbody></table></div>
          </details>
          <details><summary>来源验证记录</summary><dl v-if="source.validation_record" class="fact-list"><dt>记录标识 / 时间</dt><dd>{{ source.validation_record.record_id }} / {{ when(source.validation_record.recorded_at) }}</dd><dt>访问成功 / 解析成功</dt><dd>{{ yes(source.validation_record.access_success) }} / {{ yes(source.validation_record.parse_success) }}</dd><dt>验证状态 / 新业务日期</dt><dd>{{ operationalLabel(source.validation_record.validation_status) }} / {{ present(source.validation_record.new_data_date) }}</dd></dl><p v-else>尚无来源验证记录。</p><p>技术校验状态：{{ source.schema_validation_status }}；证据范围：{{ source.evidence_scope ?? '未提供' }}</p></details>
        </article><p v-if="!h.collectors.sources.length" class="read-empty">尚无数据源记录。</p>
      </template>
      <template v-if="s"><details><summary>来源刷新策略与版本化验证</summary><div v-if="s.source_refresh_policies.length" class="table-scroll" tabindex="0" aria-label="来源刷新策略"><table><thead><tr><th>策略 / 版本</th><th>启用</th><th>时间窗口 / 时区</th><th>最小间隔</th><th>每日机会上限</th></tr></thead><tbody><tr v-for="policy in s.source_refresh_policies" :key="policy.policy_id"><th scope="row">{{ policy.policy_id }} · {{ policy.version }}</th><td>{{ yes(policy.enabled) }}</td><td>{{ policy.active_start }} ～ {{ policy.active_end }}<small>{{ policy.timezone }}</small></td><td>{{ policy.min_interval_seconds }} 秒</td><td>{{ policy.max_opportunities_per_day }} 次</td></tr></tbody></table></div><p v-else>尚无来源刷新策略。</p>
        <ul v-if="s.source_validation.length"><li v-for="source in s.source_validation" :key="source.source_id">{{ source.identifier }} · {{ source.version }}：{{ operationalLabel(source.validation_status) }}</li></ul><p v-else>尚无版本化验证状态。</p></details></template>
    </details>
    <details class="common-card collapsible-section"><summary><h2>人工确认状态</h2></summary><template v-if="h"><div class="table-scroll" tabindex="0" aria-label="各模块人工确认"><table><caption>每个模块的独立月度确认事实</caption><thead><tr><th>模块</th><th>状态</th><th>月份 / 业务日期</th><th>确认时间</th><th>来源</th></tr></thead><tbody><tr v-for="module in modules" :key="module"><th scope="row">{{ module === 'cash' ? '现金' : label(module) }}</th><td><OperationalState :status="h.account_confirmations[module].status" :reason="h.account_confirmations[module].reason" /></td><td>{{ present(h.account_confirmations[module].period) }} / {{ present(h.account_confirmations[module].as_of_date) }}</td><td>{{ when(h.account_confirmations[module].confirmed_at) }}</td><td>{{ operationalLabel(h.account_confirmations[module].source_kind) }}<small>{{ present(h.account_confirmations[module].confirmation_id) }}</small></td></tr></tbody></table></div>
      <h3>月度快照</h3><OperationalState :status="h.snapshot.status" :reason="h.snapshot.reason" /><dl class="fact-list"><dt>月份 / 期末</dt><dd>{{ present(h.snapshot.period) }} / {{ present(h.snapshot.period_end) }}</dd><dt>捕获时间</dt><dd>{{ when(h.snapshot.captured_at) }}</dd><dt>覆盖 / 快照标识</dt><dd>{{ operationalLabel(h.snapshot.coverage_status) }} / {{ present(h.snapshot.snapshot_id) }}</dd><dt>历史策略 / 估值批次</dt><dd>{{ present(h.snapshot.strategy_version_id) }} / {{ present(h.snapshot.valuation_run_id) }}</dd></dl></template></details>
    <details class="common-card collapsible-section"><summary><h2>维护与备份</h2></summary>
      <template v-if="h"><div class="health-grid"><article><h3>最近明确维护记录</h3><OperationalState :status="h.maintenance.status" :reason="h.maintenance.reason" /><dl class="fact-list"><dt>事件</dt><dd>{{ operationalLabel(h.maintenance.event) }}</dd><dt>发生时间</dt><dd>{{ when(h.maintenance.occurred_at) }}</dd><dt>发布引用</dt><dd>{{ present(h.maintenance.release_ref) }}</dd></dl></article>
        <article><h3>备份与恢复状态</h3><OperationalState :status="h.backup_restore.provider_status" :reason="h.backup_restore.provider_reason" /><dl class="fact-list"><dt>最近备份</dt><dd v-if="h.backup_restore.last_backup">{{ h.backup_restore.last_backup.backup_id }} · {{ operationalLabel(h.backup_restore.last_backup.status) }} · {{ operationalLabel(h.backup_restore.last_backup.copy_scope) }}<small>{{ when(h.backup_restore.last_backup.finished_at) }} · 加密副本：{{ yes(h.backup_restore.last_backup.encrypted) }}</small></dd><dd v-else>未提供</dd><dt>恢复验证</dt><dd v-if="h.backup_restore.restore_test">{{ h.backup_restore.restore_test.test_id }} · {{ operationalLabel(h.backup_restore.restore_test.status) }}<small>{{ when(h.backup_restore.restore_test.finished_at) }}</small></dd><dd v-else>未提供</dd></dl><p class="read-note">本地包与本地恢复只证明阶段能力；独立故障域副本尚未交付。</p></article></div>
        <h3>数据留存运行</h3><OperationalState :status="h.retention_maintenance.status" :reason="h.retention_maintenance.reason" /><p class="read-note">以下仅显示运行已实际提交的计数；未提供的计数保留未知。</p>
        <dl class="fact-list"><template v-for="field in countFields" :key="field.key"><dt>{{ field.name }}</dt><dd :data-retention-count="field.key">{{ present(h.retention_maintenance.counts[field.key], field.unit) }}</dd></template></dl>
        <template v-if="run"><h4>最近运行及冻结策略</h4><OperationalState :status="run.status" :reason="run.error_category" /><dl class="fact-list"><dt>运行标识 / 计划槽位</dt><dd>{{ run.run_id }} / {{ when(run.scheduled_slot) }}</dd><dt>实际开始 / 完成时间</dt><dd>{{ when(run.started_at) }} / {{ when(run.finished_at) }}</dd><dt>冻结策略标识 / 版本</dt><dd>{{ present(run.policy_id) }} / {{ present(run.policy_version) }}</dd><dt>冻结运行起点</dt><dd>{{ when(run.run_started_at) }}</dd><dt>失败原因</dt><dd>{{ run.failure_reason ? operationalReason(run.failure_reason) : '无失败原因记录' }}</dd><dt>运行启用证据</dt><dd>{{ yes(run.enabled) }}</dd></dl>
          <h4>冻结截止日期</h4><dl v-if="run.cutoffs && Object.keys(run.cutoffs).length" class="fact-list"><template v-for="(date, category) in run.cutoffs" :key="category"><dt>{{ kind(category) }}</dt><dd>{{ date }}</dd></template></dl><p v-else>截止日期未提供。</p>
          <h4>检查点</h4><dl class="fact-list"><dt>阶段 / 待处理原文</dt><dd>{{ run.checkpoint_summary.phase === 'observation' ? '观测' : run.checkpoint_summary.phase === 'body' ? '原文' : run.checkpoint_summary.phase === 'complete' ? '完成' : '未提供' }} / {{ yes(run.checkpoint_summary.pending_body) }}</dd><dt>检查点原因</dt><dd>{{ operationalReason(run.checkpoint_summary.reason) }}</dd></dl>
          <h4>受保护与跳过原因</h4><dl v-if="run.protected_skipped_reasons && Object.keys(run.protected_skipped_reasons).length" class="fact-list"><template v-for="(count, code) in run.protected_skipped_reasons" :key="code"><dt>{{ operationalReason(code) }}</dt><dd>{{ present(count, '条') }}<details><summary>技术原因</summary>{{ code }}</details></dd></template></dl><p v-else>原因计数未提供。</p></template><p v-else class="read-empty">尚无留存运行记录；实际删除和检查点均未知。</p>
        <PolicyFacts :policy="h.retention_maintenance.current_policy" title="健康读取时的当前留存策略" />
        <h3>存储与最早保留日期</h3><OperationalState :status="h.storage.database_status" /><dl class="fact-list"><dt>数据库大小</dt><dd>{{ present(h.storage.database_bytes, '字节') }}</dd><dt>受管原文数量 / 大小</dt><dd>{{ h.storage.managed_body_count }} 份 / {{ h.storage.managed_body_bytes }} 字节</dd><dt>大小口径</dt><dd>以保留中与清理中的原文记录大小计算，不代表磁盘实时扫描。<details><summary>技术口径</summary>{{ h.storage.body_usage_basis }}</details></dd></dl>
        <div class="table-scroll" tabindex="0" aria-label="原文存储状态"><table><thead><tr><th>原文状态</th><th>数量</th><th>记录大小</th></tr></thead><tbody><tr v-for="(state, code) in h.storage.body_states" :key="code"><th scope="row">{{ operationalLabel(code) }}<details><summary>技术状态</summary>{{ code }}</details></th><td>{{ state?.count }} 份</td><td>{{ present(state?.recorded_bytes, '字节') }}</td></tr></tbody></table></div>
        <div class="table-scroll" tabindex="0" aria-label="各类最早保留日期"><table><thead><tr><th>类别</th><th>状态 / 原因</th><th>最早保留日期</th></tr></thead><tbody><tr v-for="(entry, category) in h.storage.oldest_retained_dates" :key="category"><th scope="row">{{ kind(category) }}</th><td><OperationalState v-if="entry" :status="entry.status" :reason="entry.reason" /></td><td>{{ present(entry?.oldest_retained_date) }}</td></tr></tbody></table></div>
      </template>
      <template v-if="s"><h3>允许展示的系统配置</h3><PolicyFacts :policy="s.retention_policy" title="设置读取时的当前留存策略" /><p class="read-note">当前配置与历史运行冻结配置分别展示；设置页仅提供读取。</p>
        <h4>留存作业配置</h4><OperationalState :status="s.retention_job.status" :reason="s.retention_job.reason" /><dl class="fact-list"><dt>作业启用 / 配置版本</dt><dd>{{ yes(s.retention_job.enabled) }} / {{ present(s.retention_job.config_version) }}</dd><dt>间隔 / 错过槽位策略</dt><dd>{{ present(s.retention_job.interval_seconds, '秒') }} / {{ operationalLabel(s.retention_job.missed_policy) }}</dd><dt>宽限 / 最大尝试</dt><dd>{{ present(s.retention_job.misfire_grace_seconds, '秒') }} / {{ present(s.retention_job.max_attempts, '次') }}</dd><dt>清理启用</dt><dd>{{ yes(s.retention_job.config?.cleanup_enabled) }}</dd><dt>批量上限 / 运行预算</dt><dd>{{ present(s.retention_job.config?.batch_size, '条') }} / {{ present(s.retention_job.config?.runtime_budget_seconds, '秒') }}</dd></dl>
        <h4>软件发布</h4><OperationalState :status="s.software_release.status" :reason="s.software_release.reason" /><dl class="fact-list"><dt>明确发布事件 / 引用</dt><dd>{{ operationalLabel(s.software_release.event) }} / {{ present(s.software_release.release_ref) }}</dd><dt>发布时间</dt><dd>{{ when(s.software_release.occurred_at) }}</dd></dl>
        <details><summary>数据版本、作业版本与 API 合同</summary><dl class="fact-list"><dt>系统 / 市场 / 保护代次</dt><dd>{{ present(s.data_versions.system_data_generation) }} / {{ present(s.data_versions.market_data_generation) }} / {{ present(s.data_versions.market_protection_generation) }}</dd><dt>留存策略版本</dt><dd>{{ present(s.data_versions.retention_policy_version) }}</dd><dt>API 合同</dt><dd>{{ s.api_schemas.join('、') || '未提供' }}</dd></dl><ul><li v-for="job in s.data_versions.job_config_versions" :key="job.job_key">{{ job.job_key }}：配置版本 {{ job.version }}</li></ul><dl class="fact-list"><template v-for="(version, app) in s.data_versions.applied_migrations" :key="app"><dt>{{ app }}</dt><dd>{{ version }}</dd></template></dl></details>
      </template>
    </details>
  </div>
</template>
<style scoped>
.monitor-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.monitor-stats > div { border: 1px solid var(--pam-border); border-radius: 6px; padding: 16px; min-width: 0; }
.monitor-stats span { display: block; color: var(--pam-muted); margin-bottom: 10px; }
.monitor-stats strong { display: block; overflow-wrap: anywhere; font-size: 20px; }
.monitor-day { border-top: 1px solid var(--pam-border); margin-top: 20px; padding-top: 8px; }
.monitor-category { margin: 16px 0; }
.monitor-category table { min-width: 580px; }
.monitor-source-group > summary { cursor: pointer; padding: 10px 0; }
.health-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 26px; }
.source-entry { padding: 14px 0; border-top: 1px solid var(--pam-border); }
.settings-page small { display: block; overflow-wrap: anywhere; }
.settings-page dd { overflow-wrap: anywhere; }
.settings-page h3 { font-size: 15px; color: var(--pam-ink); margin-top: 24px; }
.settings-page h4 { font-size: 13px; color: var(--pam-muted); }
.settings-page table { min-width: 540px; }
@media (max-width: 900px) { .health-grid { grid-template-columns: minmax(0, 1fr); gap: 4px; } .monitor-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
