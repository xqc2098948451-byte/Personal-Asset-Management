<script setup lang="ts">
import { computed, ref } from 'vue'
import { bucketLabel, resourceSeries, type HostHistory } from './monitor-series'
import type { AdminHealth, AdminSettings } from './contracts'
import { operationalLabel, operationalReason, runtimeReasons, troubleshooting, when } from './format'

const props = defineProps<{ health: AdminHealth | null; settings: AdminSettings | null; now: number; history?: HostHistory }>()
const email = computed(() => props.health?.collectors.sources?.find(s => s.identifier === 'email_alerts'))
const runtime = computed(() => props.health?.formal_runtime)
const alerts = computed(() => runtimeReasons(runtime.value))
const business = computed(() => props.health?.formal_business)
const storage = computed(() => props.health?.storage)
const retention = computed(() => props.health?.retention_maintenance)
const retentionOpen = ref(false)
const retentionCode = computed(() => props.settings?.retention_policy?.config?.version)
const retentionVersion = computed(() => retentionCode.value === 'FORMAL-PUBLIC-COLLECTION-V1'
  ? '正式公共采集留存策略 v1' : retentionCode.value?.replace(/^([0-9]+)$/, 'v$1'))
const retentionFinishedAt = computed(() => retention.value?.last_run?.finished_at)
const retentionCounts = {
  candidates: '候选记录', deleted_observations: '已删除观测', pruned_bodies: '已清理原件',
  pruned_bytes: '已清理空间', protected: '受保护记录', skipped: '已跳过记录',
} as const
const retentionReasons = computed(() => {
  const run = retention.value?.last_run
  return [...new Set([retention.value?.reason, retention.value?.current_policy.reason,
    run?.reason, run?.failure_reason, run?.error_category].filter((value): value is string => !!value))]
})
const release = computed(() => props.settings?.software_release)
const releaseTrace = computed(() => release.value?.release_ref?.replace(/^([0-9a-f]{8})(?:[0-9a-f]{32}|[0-9a-f]{56})$/i, '$1'))
const maintenanceAt = computed(() => props.health?.maintenance?.occurred_at)
const sameReleaseAndMaintenance = computed(() => {
  const releasedAt = release.value?.occurred_at
  return !!releasedAt && !!maintenanceAt.value && Date.parse(releasedAt) === Date.parse(maintenanceAt.value)
})
const schedulerTimes = computed(() => {
  const scheduler = props.health?.scheduler
  const heartbeat = when(scheduler?.heartbeat_at, false)
  const lease = when(scheduler?.lease_expires_at, false)
  const sameDay = scheduler?.heartbeat_at && scheduler.lease_expires_at && heartbeat.slice(0, 10) === lease.slice(0, 10)
  return { heartbeat, lease: sameDay ? lease.slice(11) : lease }
})
const unitLabels = {
  'pam-formal-web.service': 'Web 服务', 'pam-formal-https.service': 'HTTPS 入口',
  'pam-formal-db.service': '数据库服务', 'pam-formal-scheduler.service': '调度服务',
}
const unitStates = { active: '运行中', inactive: '未运行', failed: '故障', activating: '启动中', deactivating: '停止中' }
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const size = (bytes: number | null | undefined) => bytes == null ? '—' : number.format(bytes / 2 ** 30) + ' GiB'
const metric = (value: number | null | undefined, unit = '') => value == null ? '未提供' : number.format(value) + unit
const serviceLabel = (state: keyof typeof unitStates | null | undefined) => state ? unitStates[state] : '待核实'
const cohortLabel = (count: number | null | undefined) => count === undefined ? '未提供' : count === null ? '暂不汇总' : count + ' 个账户'
const businessLabels = {
  bond_duration: '债券久期待核对', bond_ytm: '债券收益率待核对', purchase_execution: '基金申购规则待核对',
} as const
const auditLabels = {
  pending_accounts: '待激活账号', disabled_accounts: '已停用账号', accounts_changed_24h: '近 24 小时有管理事件的账号',
  account_cooldowns: '账号维度登录冷却', ip_cooldowns: '来源 IP 维度登录冷却',
} as const
const audit = computed(() => props.health?.security_audit)
const summaryExpanded = computed(() => [
  business.value?.bond_duration, business.value?.bond_ytm, business.value?.purchase_execution,
  business.value?.daily_snapshot?.missing, ...Object.values(audit.value ?? {}),
].some(value => value != null))
const cohortSuppressed = computed(() => {
  const value = business.value
  return value && ([value.bond_duration, value.bond_ytm, value.purchase_execution].includes(null) ||
    value.snapshot_due && value.snapshot_missing == null || value.daily_snapshot?.reason === 'PRIVACY_THRESHOLD')
})
const monthlySnapshot = computed(() => {
  const value = business.value
  return {
    label: value ? `${value.snapshot_period} 月末快照缺项` : '月末快照缺项',
    text: value && !value.snapshot_due ? '尚未到月末快照窗口，或本期作业尚无成功回执' : cohortLabel(value?.snapshot_missing),
    gap: !!value?.snapshot_due && (value.snapshot_missing ?? 0) > 0,
  }
})
const dailySnapshot = computed(() => {
  const value = business.value?.daily_snapshot
  if (!value) return { text: '未提供' }
  if (value.reason === 'PRIVACY_THRESHOLD') return { text: '暂不汇总' }
  if (value.reason === 'SNAPSHOT_SYNC_FAILED') return { text: operationalReason(value.reason), gap: true }
  const detail = value.reason === 'NO_CURRENT_ASSESSMENT' ? '尚无已发布估值'
    : value.missing == null ? '缺项暂不汇总' : `当前估值日期缺失 ${cohortLabel(value.missing)}`
  return { text: operationalLabel(value.status), detail, gap: (value.missing ?? 0) > 0 }
})
const compactTime = (value: string) => when(value).slice(0, 16)
const remaining = computed(() => {
  const expiry = runtime.value?.tls_not_after
  if (!expiry) return null
  const milliseconds = Date.parse(expiry) - props.now
  if (milliseconds <= 0) return { label: '已到期', level: 'danger' }
  const hoursLeft = milliseconds / 3_600_000
  const hours = Math.floor(hoursLeft)
  return {
    label: hours ? `剩余 ${Math.floor(hours / 24)} 天 ${hours % 24} 小时` : '剩余不足 1 小时',
    level: hoursLeft <= 48 ? 'warn' : 'normal',
  }
})

function resource(label: string, remainderLabel: string, free?: number | null, total?: number | null) {
  const usage = free != null && total && free <= total ? Math.round((1 - free / total) * 1000) / 10 : null
  const level = usage != null && usage >= 90 ? 'danger' : usage != null && usage >= 75 ? 'warn' : 'normal'
  return { label, remainderLabel, free, total, usage, level }
}

const trends = computed(() => {
  const data = props.history
  return data && Date.parse(data.end) - Date.parse(data.start) === 86400000
    ? [resourceSeries(data, 'memory_usage_pct'), resourceSeries(data, 'disk_usage_pct')] : []
})
const resources = computed(() => [
  resource('内存使用率', '可用 / 总量', runtime.value?.memory_available_bytes, runtime.value?.memory_total_bytes),
  resource('磁盘使用率', '数据库文件系统余量 / 总量', runtime.value?.disk_free_bytes, runtime.value?.disk_total_bytes),
])
</script>

<template>
  <div class="formal-operations common-card bento-card mtx-card">
    <section aria-labelledby="formal-core-services">
      <h3 id="formal-core-services">核心服务与主机水位</h3>
      <p v-if="email?.terminal_failures || email?.pending_count" role="alert">
        邮件告警 · 投递最终失败 {{ email.terminal_failures ?? 0 }} 条 · 待投递 {{ email.pending_count ?? 0 }} 条
      </p>
      <section aria-labelledby="formal-inspection">
        <header class="inspection-heading">
          <h4 id="formal-inspection">独立巡检</h4>
          <small>最近采样 {{ when(runtime?.sampled_at, false) }}<span v-if="runtime?.sampled_at" class="time-zone">（北京时间）</span></small>
        </header>
        <ul v-if="alerts.length" class="inspection-alerts">
          <li v-for="code in alerts" :key="code">
            <strong>{{ operationalReason(code) }}</strong> · {{ troubleshooting(code) }}
          </li>
        </ul>
        <dl class="facts facts-four units">
          <div v-for="(title, key) in unitLabels" :key="key">
            <dt :title="key">{{ title }}</dt>
            <dd><span class="status-badge" :data-state="runtime?.units[key]">{{ serviceLabel(runtime?.units[key]) }}</span></dd>
          </div>
        </dl>
        <dl class="facts facts-four runtime-facts">
          <div>
            <dt>HTTPS 健康检查</dt>
            <dd><span class="status-badge" :data-state="runtime?.https_reachable == null ? null : runtime.https_reachable ? 'active' : 'failed'">
              {{ runtime?.https_reachable == null ? '待核实' : runtime.https_reachable ? '通过' : '失败' }}
            </span></dd>
          </div>
          <div>
            <dt>TLS 证书到期<span class="time-zone">（北京时间）</span></dt>
            <dd v-if="remaining && runtime?.tls_not_after">
              <span class="tls-expiry" :data-level="remaining.level">{{ remaining.label }}</span>
              <small><time :datetime="runtime.tls_not_after">{{ compactTime(runtime.tls_not_after) }}</time></small>
            </dd>
            <dd v-else>待核实</dd>
          </div>
          <div>
            <dt>正式存储守卫</dt>
            <dd><span class="status-badge" :data-state="runtime?.storage_guard">{{ serviceLabel(runtime?.storage_guard) }}</span>
              <small v-if="runtime?.storage_guard_reason">{{ operationalReason(runtime.storage_guard_reason) }}</small></dd>
          </div>
          <div>
            <dt>保护性停止</dt>
            <dd><span class="status-badge" :data-state="runtime?.stop_requested == null ? null : runtime.stop_requested ? 'failed' : 'active'">
              {{ runtime?.stop_requested == null ? '待核实' : runtime.stop_requested ? '已请求' : '未请求' }}
            </span></dd>
          </div>
        </dl>
        <dl class="host-usage">
          <div v-for="({ label, remainderLabel, free, total, usage, level }, i) in resources" :key="label">
            <dt>{{ label }}</dt>
            <dd class="usage-value">{{ usage == null ? '待核实' : usage + '%' }}</dd>
            <dd v-if="usage != null" class="usage-bar"><progress :aria-label="label" :value="usage" :data-level="level" max="100"></progress></dd>
            <dd v-if="history && trends[i]" class="usage-detail">
              <svg class="spark" role="img" :aria-label="label + ' 24 小时趋势'">
                <svg viewBox="0 0 100 100" preserveAspectRatio="none"><path :d="trends[i].path" fill="none" stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke" /></svg>
                <circle v-for="dot in trends[i].dots" :key="dot.x" :cx="dot.x + '%'" :cy="dot.y + '%'" r="2.5" fill="currentColor" />
              </svg>
              <small>最近 24 小时主机水位（截至 {{ bucketLabel(history.end) }}）</small>
            </dd>
            <dd class="usage-detail"><small>{{ remainderLabel }} {{ size(free) }} / {{ size(total) }}</small></dd>
          </div>
        </dl>
      </section>
    </section>
    <section id="formal-system-evidence" aria-labelledby="formal-maintenance">
      <h3 id="formal-maintenance">运行、存储与发布</h3>
      <dl class="facts facts-four">
        <div><dt>数据库</dt><dd>
          <template v-if="health">
            结构 {{ operationalLabel(health.database.schema.status) }} · 占用 {{ size(storage?.database_bytes ?? health.database.database_bytes) }}
            <small>应用结构版本 {{ metric(health.database.schema.application_schema_version) }}
              · 行情迁移 {{ health.database.schema.market_migration_complete == null ? '待核验' : health.database.schema.market_migration_complete ? '已完成' : '未完成' }}</small>
            <small v-if="health.database.schema.reason" :title="health.database.schema.reason">{{ operationalReason(health.database.schema.reason) }}</small>
            <small>PostgreSQL 连接 · <template v-if="health.database.connections">总数 {{ metric(health.database.connections.total) }} · 活跃 {{ metric(health.database.connections.active) }} · 等待 {{ metric(health.database.connections.waiting) }}</template><template v-else>未提供</template>
              <span v-if="health.database.write_elapsed_ms != null"> · 数据库写入耗时 {{ metric(health.database.write_elapsed_ms, ' ms') }}</span>
            </small>
          </template>
          <template v-else>待核实</template>
        </dd></div>
        <div><dt>调度与接口</dt><dd>
          <template v-if="health">
            <details class="diagnostic-ids"><summary>调度技术信息</summary>租约代次 {{ metric(health.scheduler.generation) }}</details>
            <small>最近心跳 {{ schedulerTimes.heartbeat }} · 租约到期 {{ schedulerTimes.lease }}<span v-if="health.scheduler.heartbeat_at || health.scheduler.lease_expires_at" class="time-zone">（北京时间）</span></small>
            <small>健康接口读取耗时 {{ metric(health.api_health?.elapsed_ms, ' ms') }}<span v-if="health.api_health?.cache_hit != null"> · {{ health.api_health.cache_hit ? '命中缓存' : '实时采样' }}</span></small>
          </template>
          <template v-else>待核实</template>
        </dd></div>
        <div>
          <dt>{{ health ? '行情、原件与留存' : '留存策略' }}</dt><dd>
            <template v-if="health">
              <details class="diagnostic-ids"><summary>数据版本</summary>
                系统 {{ metric(settings?.data_versions.system_data_generation) }} · 行情 {{ metric(settings?.data_versions.market_data_generation) }}
              </details>
              <small>刷新状态 {{ operationalLabel(health.market_refresh?.status) }} · 最近接纳业务日期 {{ health.market_refresh?.last_success_data_date ?? '未提供' }}</small>
              <small v-if="health.market_refresh?.reason" :title="health.market_refresh.reason">{{ operationalReason(health.market_refresh.reason) }}</small>
              <small>已登记原件 {{ storage ? storage.managed_body_count + ' 份 · ' + size(storage.managed_body_bytes) : '待核实' }}</small>
            </template>
            <span :title="retentionCode">{{ retentionVersion ?? '暂无正式记录' }}</span>
            <button v-if="retention" class="retention-toggle" type="button" :aria-expanded="retentionOpen"
              :aria-controls="retentionOpen ? 'formal-retention-details' : undefined" @click="retentionOpen = !retentionOpen">留存明细</button>
            <small v-if="retentionFinishedAt">最近留存任务 · {{ operationalLabel(retention?.status) }} <time :datetime="retentionFinishedAt">{{ when(retentionFinishedAt, false) }}<span class="time-zone">（北京时间）</span></time></small>
            <small v-else-if="retention?.last_run?.status === 'RUNNING'">留存任务运行中</small>
            <small v-else-if="retention?.last_run?.status === 'QUEUED'">留存任务排队中</small>
            <small v-else>尚未触发清理</small></dd>
        </div>
        <div>
          <dt>{{ health ? '最近发布与维护' : '最近发布' }}</dt><dd>
            <span class="release-version">{{ release?.app_version ?? release?.release_ref ?? '暂无正式记录' }}</span>
            <small v-if="release?.app_version && releaseTrace" class="release-trace" :title="release.release_ref ?? undefined">{{ releaseTrace }}</small>
            <small v-if="release?.occurred_at"><time :datetime="release.occurred_at">{{ when(release.occurred_at, false) }}<span class="time-zone">（北京时间）</span></time><span v-if="sameReleaseAndMaintenance"> · 同为最近维护或恢复</span></small>
            <small v-if="!sameReleaseAndMaintenance">最近维护或恢复 {{ when(maintenanceAt, false) }}<span v-if="maintenanceAt" class="time-zone">（北京时间）</span></small></dd>
        </div>
      </dl>
      <div v-if="retention && retentionOpen" id="formal-retention-details" class="retention-details">
        <dl class="facts facts-four">
          <div v-for="(label, key) in retentionCounts" :key="key">
            <dt>{{ label }}</dt><dd>{{ metric(retention.counts[key], key === 'pruned_bytes' ? ' B' : '') }}</dd>
          </div>
        </dl>
        <ul v-if="retentionReasons.length || retention.last_run?.protected_skipped_reasons" class="retention-reasons">
          <li v-for="reason in retentionReasons" :key="reason" :title="reason">{{ operationalReason(reason) }}</li>
          <li v-for="(count, reason) in retention.last_run?.protected_skipped_reasons" :key="reason" :title="reason">
            {{ operationalReason(reason) }} · {{ metric(count) }}
          </li>
        </ul>
      </div>
    </section>
    <section aria-labelledby="formal-business">
      <h3 id="formal-business">业务与安全汇总</h3>
      <dl class="facts facts-three">
        <div><dt>已取得估值评估</dt><dd>
          {{ business ? `${business.assessed} / ${business.accounts} 个启用账户` : '待核验' }}
          <small v-if="cohortSuppressed">纳入汇总的启用账户数或分组人数低于阈值（隐私保护暂不汇总）。</small>
        </dd></div>
        <template v-if="summaryExpanded">
          <div v-for="(label, key) in businessLabels" :key="key">
            <dt>{{ label }}</dt><dd :class="{ 'business-gap': (business?.[key] ?? 0) > 0 }">{{ cohortLabel(business?.[key]) }}</dd>
          </div>
          <div><dt>{{ monthlySnapshot.label }}</dt><dd :class="{ 'business-gap': monthlySnapshot.gap }">{{ monthlySnapshot.text }}</dd></div>
          <div><dt>日资产快照</dt><dd :class="{ 'business-gap': dailySnapshot.gap }">{{ dailySnapshot.text }}<small v-if="dailySnapshot.detail">{{ dailySnapshot.detail }}</small></dd></div>
        </template>
        <template v-else>
          <div><dt>资产快照</dt><dd>
            <small :class="{ 'business-gap': monthlySnapshot.gap }">{{ monthlySnapshot.label }} · {{ monthlySnapshot.text }}</small>
            <small>日资产快照 · {{ dailySnapshot.text }}<template v-if="dailySnapshot.detail"> · {{ dailySnapshot.detail }}</template></small>
          </dd></div>
          <div><dt>安全审计汇总</dt><dd>{{ audit ? '暂不汇总' : '未提供' }}</dd></div>
        </template>
      </dl>
      <section v-if="summaryExpanded" class="security-audit" aria-labelledby="formal-security-audit">
        <h4 id="formal-security-audit">安全审计汇总</h4>
        <dl class="facts facts-five">
          <div v-for="(label, key) in auditLabels" :key="key">
            <dt>{{ label }}</dt><dd>{{ audit?.[key] === null ? '暂不汇总' : metric(audit?.[key]) }}</dd>
          </div>
        </dl>
      </section>
    </section>
  </div>
</template>

<style scoped>
.formal-operations {
  margin: 0;
  padding: 16px clamp(12px, 2vw, 20px) 4px;
  border: 1px solid var(--pam-border-soft);
}
h2 { margin: 0 0 10px; font-size: 16px; font-weight: 650; }
h2 a { color: var(--pam-ink); text-decoration: underline; text-decoration-color: var(--pam-border); text-underline-offset: 3px; }
.formal-operations > section { padding-block: 12px; border-top: 1px solid var(--pam-border-soft); }
.formal-operations > section:first-child { padding-top: 0; border-top: 0; }
.status-badge { border-radius: var(--pam-pill-radius); }
h3 { margin: 0 0 8px; font-size: 14px; }
.inspection-alerts { font-size: 13px; line-height: 1.7; padding: 10px 12px 10px 28px; background: var(--pam-warning-soft); border-radius: var(--pam-control-radius); overflow-wrap: anywhere; }
.inspection-heading { display: flex; align-items: baseline; flex-wrap: wrap; gap: 2px 10px; margin-bottom: 8px; }
h4 { margin: 0; font-size: 12px; font-weight: 600; color: var(--pam-muted); }
dl { margin: 0; }
.facts { display: grid; }
.facts-three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.facts-four { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.facts-five { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.facts > div { min-width: 0; padding: 6px 10px; border-inline-start: 1px solid var(--pam-border-soft); }
.facts > div:first-child { padding-inline-start: 0; border-inline-start: 0; }
@media (min-width: 651px) {
  .facts-three > div:nth-child(3n+1) { padding-inline-start: 0; border-inline-start: 0; }
  .facts-three > div:nth-child(n+4) { border-top: 1px solid var(--pam-border-soft); }
}
.security-audit { margin-top: 8px; }
.units { border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--bg-muted, var(--pam-inset)); }
.units > div:first-child { padding-inline-start: 10px; }
.runtime-facts { margin-top: 6px; }
.retention-details { margin-top: 8px; padding-top: 6px; border-top: 1px solid var(--pam-border-soft); }
.retention-toggle {
  margin-inline-start: 6px;
  padding: 2px 8px;
  border: 1px solid var(--pam-border-soft);
  border-radius: var(--pam-pill-radius);
  background: var(--pam-surface);
  color: var(--pam-link);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.retention-reasons { margin-block: 6px; padding-inline-start: 20px; font-size: 12px; overflow-wrap: anywhere; }
dt, small { font-size: 12px; color: var(--pam-muted); }
dd { margin: 3px 0 0; overflow-wrap: anywhere; font-weight: 550; font-variant-numeric: tabular-nums; }
small { display: block; font-weight: 400; }
.release-version { font-weight: 700; color: var(--pam-ink); }
.release-trace { display: inline; margin-inline-start: 6px; font-family: var(--pam-numeric-font); font-size: 12px; }
.time-zone { white-space: nowrap; }
.tls-expiry[data-level="danger"] { color: var(--pam-danger); }
.tls-expiry[data-level="warn"], .business-gap { color: var(--pam-warning); }
.business-gap { font-weight: 650; }
.host-usage { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 20px; margin-top: 8px; }
.host-usage > div { display: grid; grid-template-columns: 1fr auto; align-items: baseline; border-top: 1px solid var(--pam-border-soft); }
.spark { width: 100%; height: 34px; display: block; color: var(--pam-accent); }
.usage-bar, .usage-detail { grid-column: 1 / -1; }
progress { --usage-fill: var(--pam-success); display: block; width: 100%; height: 5px; appearance: none; border: 0; background: var(--pam-inset); }
progress[data-level="warn"] { --usage-fill: var(--pam-warning); }
progress[data-level="danger"] { --usage-fill: var(--pam-danger); }
progress::-webkit-progress-bar { background: var(--pam-inset); }
progress::-webkit-progress-value { background: var(--usage-fill); }
progress::-moz-progress-bar { background: var(--usage-fill); }
@media (max-width: 650px) {
  .time-zone { display: inline-block; }
  .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .facts > div { padding-inline: 8px; }
  .facts > div:nth-child(odd) { padding-inline-start: 0; border-inline-start: 0; }
  .units > div:nth-child(odd) { padding-inline-start: 8px; }
  .facts > div:nth-child(n+3) { border-top: 1px solid var(--pam-border-soft); }
  .host-usage { grid-template-columns: 1fr; }
}
</style>
