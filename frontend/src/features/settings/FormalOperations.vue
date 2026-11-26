<script setup lang="ts">
import { computed } from 'vue'
import type { AdminHealth, AdminSettings } from './contracts'
import { when } from './format'

const props = defineProps<{ health: AdminHealth | null; settings: AdminSettings | null }>()
const runtime = computed(() => props.health?.formal_runtime)
const business = computed(() => props.health?.formal_business)
const storage = computed(() => props.health?.storage)
const retention = computed(() => props.health?.retention_maintenance)
const unitLabels = {
  'pam-formal-web.service': 'Web 服务', 'pam-formal-https.service': 'HTTPS 入口',
  'pam-formal-db.service': '数据库服务', 'pam-formal-scheduler.service': '调度服务',
}
const unitStates = { active: '运行中', inactive: '未运行', failed: '故障', activating: '启动中', deactivating: '停止中' }
const size = (bytes: number | null | undefined) => bytes == null ? '待核实'
  : new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 }).format(bytes / 2 ** 30) + ' GiB'
const serviceLabel = (state: keyof typeof unitStates | null | undefined) => state ? unitStates[state] : '待核实'
const cohortLabel = (count: number | null) => count == null ? '汇总样本不足' : count + ' 个账户'
</script>

<template>
  <details class="formal-operations common-card">
    <summary>运行与运维详情</summary>
    <section aria-labelledby="formal-inspection">
      <h3 id="formal-inspection">独立巡检</h3>
      <dl>
        <dt>最近采样</dt><dd>{{ when(runtime?.sampled_at) }}</dd>
        <dt>HTTPS 健康检查</dt><dd>{{ runtime?.https_reachable == null ? '待核实' : runtime.https_reachable ? '通过' : '失败' }}</dd>
        <dt>证书到期</dt><dd>{{ when(runtime?.tls_not_after) }}</dd>
        <template v-for="(title, key) in unitLabels" :key="key">
          <dt>{{ title }}</dt><dd>{{ serviceLabel(runtime?.units[key]) }}</dd>
        </template>
        <dt>主机可用内存 / 总内存</dt>
        <dd>{{ size(runtime?.memory_available_bytes) }} / {{ size(runtime?.memory_total_bytes) }}</dd>
        <dt>数据库所在文件系统余量 / 总量</dt>
        <dd>{{ size(runtime?.disk_free_bytes) }} / {{ size(runtime?.disk_total_bytes) }}</dd>
        <dt>正式存储守卫</dt><dd>{{ serviceLabel(runtime?.storage_guard) }}</dd>
        <dt>保护性停止</dt><dd>{{ runtime?.stop_requested == null ? '待核实' : runtime.stop_requested ? '已请求' : '未请求' }}</dd>
      </dl>
    </section>
    <section aria-labelledby="formal-maintenance">
      <h3 id="formal-maintenance">存储、留存与发布</h3>
      <dl>
        <dt>数据库占用</dt><dd>{{ size(storage?.database_bytes ?? health?.database.database_bytes) }}</dd>
        <dt>已登记原件</dt><dd>{{ storage ? storage.managed_body_count + ' 份 · ' + size(storage.managed_body_bytes) : '待核实' }}</dd>
        <dt>留存策略</dt><dd>{{ settings?.retention_policy?.config?.version ?? '暂无正式记录' }}</dd>
        <dt>最近留存任务</dt><dd>{{ when(retention?.last_run?.finished_at) }}</dd>
        <dt>最近发布</dt><dd>{{ settings?.software_release.release_ref ?? '暂无正式记录' }}
          <small v-if="settings?.software_release.occurred_at">{{ when(settings.software_release.occurred_at) }}</small></dd>
        <dt>最近维护或恢复记录</dt><dd>{{ when(health?.maintenance?.occurred_at) }}</dd>
      </dl>
    </section>
    <section aria-labelledby="formal-business">
      <h3 id="formal-business">业务检查汇总</h3>
      <dl v-if="business">
        <dt>已取得估值评估</dt><dd>{{ business.assessed }} / {{ business.accounts }} 个启用账户</dd>
        <dt>债券久期待核对</dt><dd>{{ cohortLabel(business.bond_duration) }}</dd>
        <dt>债券收益率待核对</dt><dd>{{ cohortLabel(business.bond_ytm) }}</dd>
        <dt>基金申购规则待核对</dt><dd>{{ cohortLabel(business.purchase_execution) }}</dd>
        <dt>{{ business.snapshot_period }} 月末快照缺项</dt>
        <dd>{{ business.snapshot_due ? cohortLabel(business.snapshot_missing) : '尚无对应正式作业回执' }}</dd>
      </dl>
      <p v-else class="read-note">业务汇总待核验。</p>
    </section>
  </details>
</template>

<style scoped>
.formal-operations { margin: 0; padding: 14px 0 0; }
summary { color: var(--pam-link); font-size: 14px; font-weight: 650; }
summary::marker { color: var(--pam-accent); }
section { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--pam-border-soft); }
.formal-operations h3 { margin: 0 0 8px; font-size: 14px; }
dl { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 0 15px; margin: 0; }
dt, dd { padding-block: 5px; border-top: 1px solid var(--pam-border-soft); }
dt { color: var(--pam-muted); }
dd { margin: 0; overflow-wrap: anywhere; font-weight: 550; font-variant-numeric: tabular-nums; }
small { display: block; font-weight: 400; color: var(--pam-muted); }
</style>
