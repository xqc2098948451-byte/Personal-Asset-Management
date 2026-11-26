<script setup lang="ts">
import { computed } from 'vue'
import type { AdminHealth, AdminSettings } from './contracts'
import { when } from './format'

const props = defineProps<{ health: AdminHealth | null; settings: AdminSettings | null; now: number }>()
const runtime = computed(() => props.health?.formal_runtime)
const business = computed(() => props.health?.formal_business)
const storage = computed(() => props.health?.storage)
const retention = computed(() => props.health?.retention_maintenance)
const retentionVersion = computed(() => props.settings?.retention_policy?.config?.version.replace(/^([0-9]+)$/, 'v$1'))
const release = computed(() => props.settings?.software_release)
const releaseTrace = computed(() => release.value?.release_ref?.replace(/^([0-9a-f]{8})(?:[0-9a-f]{32}|[0-9a-f]{56})$/i, '$1'))
const unitLabels = {
  'pam-formal-web.service': 'Web 服务', 'pam-formal-https.service': 'HTTPS 入口',
  'pam-formal-db.service': '数据库服务', 'pam-formal-scheduler.service': '调度服务',
}
const unitStates = { active: '运行中', inactive: '未运行', failed: '故障', activating: '启动中', deactivating: '停止中' }
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 })
const size = (bytes: number | null | undefined) => bytes == null ? '—' : number.format(bytes / 2 ** 30) + ' GiB'
const serviceLabel = (state: keyof typeof unitStates | null | undefined) => state ? unitStates[state] : '待核实'
const cohortLabel = (count: number | null) => count == null ? '汇总样本不足' : count + ' 个账户'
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
    level: hoursLeft <= 7 * 24 ? 'warn' : 'normal',
  }
})

function resource(label: string, remainderLabel: string, free?: number | null, total?: number | null) {
  const usage = free != null && total && free <= total ? Math.round((1 - free / total) * 1000) / 10 : null
  const level = usage != null && usage >= 90 ? 'danger' : usage != null && usage >= 75 ? 'warn' : 'normal'
  return { label, remainderLabel, free, total, usage, level }
}

const resources = computed(() => [
  resource('内存使用率', '可用 / 总量', runtime.value?.memory_available_bytes, runtime.value?.memory_total_bytes),
  resource('磁盘使用率', '数据库文件系统余量 / 总量', runtime.value?.disk_free_bytes, runtime.value?.disk_total_bytes),
])
</script>

<template>
  <div class="formal-operations common-card">
    <h2><a href="#formal-core-services">运行与运维详情</a></h2>
    <section aria-labelledby="formal-core-services">
      <h3 id="formal-core-services">核心服务与主机水位</h3>
      <section aria-labelledby="formal-inspection">
        <header class="inspection-heading">
          <h4 id="formal-inspection">独立巡检</h4>
          <small>最近采样 {{ when(runtime?.sampled_at) }}</small>
        </header>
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
            <dt>TLS 证书到期（北京时间）</dt>
            <dd v-if="remaining && runtime?.tls_not_after">
              <span class="tls-expiry" :data-level="remaining.level">{{ remaining.label }}</span>
              <small><time :datetime="runtime.tls_not_after">{{ compactTime(runtime.tls_not_after) }}</time></small>
            </dd>
            <dd v-else>待核实</dd>
          </div>
          <div>
            <dt>正式存储守卫</dt>
            <dd><span class="status-badge" :data-state="runtime?.storage_guard">{{ serviceLabel(runtime?.storage_guard) }}</span></dd>
          </div>
          <div>
            <dt>保护性停止</dt>
            <dd><span class="status-badge" :data-state="runtime?.stop_requested == null ? null : runtime.stop_requested ? 'failed' : 'active'">
              {{ runtime?.stop_requested == null ? '待核实' : runtime.stop_requested ? '已请求' : '未请求' }}
            </span></dd>
          </div>
        </dl>
        <dl class="host-usage">
          <div v-for="{ label, remainderLabel, free, total, usage, level } in resources" :key="label">
            <dt>{{ label }}</dt>
            <dd class="usage-value">{{ usage == null ? '待核实' : usage + '%' }}</dd>
            <dd v-if="usage != null" class="usage-bar"><progress :aria-label="label" :value="usage" :data-level="level" max="100"></progress></dd>
            <dd class="usage-detail"><small>{{ remainderLabel }} {{ size(free) }} / {{ size(total) }}</small></dd>
          </div>
        </dl>
      </section>
    </section>
    <section aria-labelledby="formal-maintenance">
      <h3 id="formal-maintenance">存储、留存与发布</h3>
      <dl class="facts facts-four">
        <div>
          <dt>数据库占用</dt><dd>{{ size(storage?.database_bytes ?? health?.database.database_bytes) }}</dd>
        </div>
        <div>
          <dt>已登记原件</dt><dd>{{ storage ? storage.managed_body_count + ' 份 · ' + size(storage.managed_body_bytes) : '待核实' }}</dd>
        </div>
        <div>
          <dt>留存策略</dt><dd>{{ retentionVersion ?? '暂无正式记录' }}
            <small>最近留存任务 {{ when(retention?.last_run?.finished_at) }}</small></dd>
        </div>
        <div>
          <dt>最近发布</dt><dd>
            <span>{{ release?.app_version ?? release?.release_ref ?? '暂无正式记录' }}</span>
            <small v-if="release?.app_version && releaseTrace">{{ releaseTrace }}</small>
            <small v-if="release?.occurred_at"><time :datetime="release.occurred_at">{{ when(release.occurred_at) }}</time></small>
            <small>最近维护或恢复 {{ when(health?.maintenance?.occurred_at) }}</small></dd>
        </div>
      </dl>
    </section>
    <section aria-labelledby="formal-business">
      <h3 id="formal-business">业务检查汇总</h3>
      <dl v-if="business" class="facts facts-five">
        <div><dt>已取得估值评估</dt><dd>{{ business.assessed }} / {{ business.accounts }} 个启用账户</dd></div>
        <div><dt>债券久期待核对</dt><dd :class="{ 'business-gap': (business.bond_duration ?? 0) > 0 }">{{ cohortLabel(business.bond_duration) }}</dd></div>
        <div><dt>债券收益率待核对</dt><dd :class="{ 'business-gap': (business.bond_ytm ?? 0) > 0 }">{{ cohortLabel(business.bond_ytm) }}</dd></div>
        <div><dt>基金申购规则待核对</dt><dd :class="{ 'business-gap': (business.purchase_execution ?? 0) > 0 }">{{ cohortLabel(business.purchase_execution) }}</dd></div>
        <div><dt>{{ business.snapshot_period }} 月末快照缺项</dt>
          <dd :class="{ 'business-gap': business.snapshot_due && (business.snapshot_missing ?? 0) > 0 }">{{ business.snapshot_due ? cohortLabel(business.snapshot_missing) : '尚无对应正式作业回执' }}</dd></div>
      </dl>
      <p v-else class="read-note">业务汇总待核验。</p>
    </section>
  </div>
</template>

<style scoped>
.formal-operations { margin: 0; padding: 14px 0 0; }
h2 { margin: 0 0 10px; font-size: 16px; font-weight: 650; }
h2 a { color: var(--pam-ink); text-decoration: underline; text-decoration-color: var(--pam-border); text-underline-offset: 3px; }
.formal-operations > section { padding-block: 12px; border-top: 1px solid var(--pam-border); }
h3 { margin: 0 0 8px; font-size: 14px; }
.inspection-heading { display: flex; align-items: baseline; flex-wrap: wrap; gap: 2px 10px; margin-bottom: 8px; }
h4 { margin: 0; font-size: 12px; font-weight: 600; color: var(--pam-muted); }
dl { margin: 0; }
.facts { display: grid; }
.facts-four { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.facts-five { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.facts > div { min-width: 0; padding: 6px 10px; border-inline-start: 1px solid var(--pam-border-soft); }
.facts > div:first-child { padding-inline-start: 0; border-inline-start: 0; }
.units { background: var(--pam-paper); }
.units > div:first-child { padding-inline-start: 10px; }
.runtime-facts { margin-top: 6px; }
dt, small { font-size: 12px; color: var(--pam-muted); }
dd { margin: 3px 0 0; overflow-wrap: anywhere; font-weight: 550; font-variant-numeric: tabular-nums; }
small { display: block; font-weight: 400; }
.status-badge { padding: 2px 6px; }
.status-badge[data-state="active"] { background: var(--pam-success-soft); border-color: var(--pam-success-border); color: var(--pam-success); }
.status-badge:is([data-state="activating"], [data-state="deactivating"]) { background: var(--pam-warning-soft); border-color: var(--pam-warning-border); color: var(--pam-warning); }
.status-badge:is([data-state="inactive"], [data-state="failed"]) { background: var(--pam-danger-soft); border-color: var(--pam-danger-border); color: var(--pam-danger); }
.tls-expiry[data-level="danger"] { color: var(--pam-danger); }
.tls-expiry[data-level="warn"], .business-gap { color: var(--pam-warning); }
.business-gap { font-weight: 650; }
.host-usage { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 20px; margin-top: 8px; }
.host-usage > div { display: grid; grid-template-columns: 1fr auto; align-items: baseline; border-top: 1px solid var(--pam-border-soft); }
.usage-bar, .usage-detail { grid-column: 1 / -1; }
progress { --usage-fill: var(--pam-success); display: block; width: 100%; height: 5px; appearance: none; border: 0; background: var(--pam-inset); }
progress[data-level="warn"] { --usage-fill: var(--pam-warning); }
progress[data-level="danger"] { --usage-fill: var(--pam-danger); }
progress::-webkit-progress-bar { background: var(--pam-inset); }
progress::-webkit-progress-value { background: var(--usage-fill); }
progress::-moz-progress-bar { background: var(--usage-fill); }
@media (max-width: 650px) {
  .facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .facts > div { padding-inline: 8px; }
  .facts > div:nth-child(odd) { padding-inline-start: 0; border-inline-start: 0; }
  .units > div:nth-child(odd) { padding-inline-start: 8px; }
  .facts > div:nth-child(n+3) { border-top: 1px solid var(--pam-border-soft); }
  .host-usage { grid-template-columns: 1fr; }
}
</style>
