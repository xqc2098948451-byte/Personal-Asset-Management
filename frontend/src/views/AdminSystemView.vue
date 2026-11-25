<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { label } from '../features/read/format'
import { useResource } from '../features/read/resource'
import { adminHealthData, adminSettingsData, readSystem } from '../features/settings/contracts'
import { operationalReason, present, when } from '../features/settings/format'

const health = useResource(async () => readSystem(await api.request('/api/v1/system/health/'), adminHealthData))
const settings = useResource(async () => readSystem(await api.request('/api/v1/system/settings/'), adminSettingsData))
const healthData = health.value
const settingsData = settings.value
const jobVersions = computed(() => new Map(settingsData.value?.data_versions.job_config_versions.map(row => [row.job_key, row.version])))

async function refresh() {
  await Promise.all([health.refresh(), settings.refresh()])
}
</script>

<template>
  <div class="admin-system">
    <header class="monitor-header">
      <h1>系统监控</h1>
      <button type="button" :disabled="health.busy.value || settings.busy.value" @click="refresh">刷新状态</button>
    </header>

    <section class="common-card" aria-labelledby="admin-health-title">
      <div class="monitor-header">
        <h2 id="admin-health-title">运行概况</h2>
        <small v-if="health.receivedAt.value">上次读取 {{ when(health.receivedAt.value) }}</small>
      </div>
      <ResourceFeedback :busy="health.busy.value" :error="health.error.value" :has-value="!!healthData"
        :received-at="health.receivedAt.value" @retry="health.refresh" />
      <template v-if="healthData">
        <dl class="system-facts">
          <div>
            <dt>数据库</dt>
            <dd><strong>{{ label(healthData.database.status) }}</strong></dd>
            <dd v-if="healthData.database.reason">{{ operationalReason(healthData.database.reason) }}</dd>
            <dd>结构状态 {{ label(healthData.database.schema.status) }}</dd>
            <dd v-if="healthData.database.schema.reason">{{ operationalReason(healthData.database.schema.reason) }}</dd>
          </div>
          <div>
            <dt>调度器</dt>
            <dd><strong>{{ label(healthData.scheduler.status) }}</strong></dd>
            <dd v-if="healthData.scheduler.reason">{{ operationalReason(healthData.scheduler.reason) }}</dd>
            <dd>调度代次 {{ present(healthData.scheduler.generation) }}</dd>
            <dd v-if="healthData.scheduler.observed_at">最近心跳 {{ when(healthData.scheduler.observed_at) }}</dd>
            <dd v-if="healthData.scheduler.lease_expires_at">租约到期 {{ when(healthData.scheduler.lease_expires_at) }}</dd>
          </div>
        </dl>
        <h3>后台任务</h3>
        <p v-if="!healthData.collectors.jobs.length">当前没有已登记的后台任务。</p>
        <div v-else class="table-scroll">
          <table>
            <thead><tr>
              <th scope="col">任务</th><th scope="col">最近状态</th><th scope="col">最近尝试</th>
              <th scope="col">最近成功</th><th scope="col">配置版本</th>
            </tr></thead>
            <tbody>
              <tr v-for="job in healthData.collectors.jobs" :key="job.job_id">
                <th scope="row">{{ job.job_key }}</th>
                <td>{{ job.enabled ? label(job.status) : '已停用' }}
                  <small v-if="job.enabled && (job.error_category || job.reason)">{{ operationalReason(job.error_category ?? job.reason) }}</small>
                </td>
                <td>{{ when(job.last_attempt_at) }}</td><td>{{ when(job.last_success_at) }}</td>
                <td>{{ present(jobVersions.get(job.job_key)) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section class="common-card" aria-labelledby="admin-settings-title">
      <div class="monitor-header">
        <h2 id="admin-settings-title">运行配置</h2>
        <small v-if="settings.receivedAt.value">上次读取 {{ when(settings.receivedAt.value) }}</small>
      </div>
      <ResourceFeedback :busy="settings.busy.value" :error="settings.error.value" :has-value="!!settingsData"
        :received-at="settings.receivedAt.value" @retry="settings.refresh" />
      <dl v-if="settingsData" class="system-facts">
        <div><dt>系统数据代次</dt><dd><strong>{{ present(settingsData.data_versions.system_data_generation) }}</strong></dd></div>
        <div><dt>行情数据代次</dt><dd><strong>{{ present(settingsData.data_versions.market_data_generation) }}</strong></dd></div>
        <div>
          <dt>最近发布</dt><dd><strong>{{ present(settingsData.software_release.release_ref) }}</strong></dd>
          <dd v-if="settingsData.software_release.occurred_at">{{ when(settingsData.software_release.occurred_at) }}</dd>
        </div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.admin-system { display: grid; gap: 16px; min-width: 0; }
.monitor-header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }
h1, h2, h3, p, dl { margin: 0; }
h3 { font-size: 14px; }
section { display: grid; gap: 14px; }
small, dt { color: var(--pam-muted); font-size: 12px; }
.system-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr)); gap: 12px; }
.system-facts div { padding: 10px 12px; background: var(--pam-paper); border-radius: var(--pam-control-radius); min-width: 0; }
dd { margin: 3px 0 0; font-size: 13px; overflow-wrap: anywhere; }
dd strong { color: var(--pam-ink); font-size: 15px; }
table { margin: 0; min-width: 505px; }
td small { display: block; margin-top: 3px; }
@media (max-width: 650px) { section { padding: 14px; } }
</style>
