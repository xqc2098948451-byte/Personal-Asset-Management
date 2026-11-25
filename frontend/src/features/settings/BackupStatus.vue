<script setup lang="ts">
import { computed } from 'vue'
import type { Health } from './contracts'
import { when } from './format'

const props = defineProps<{ health?: Health | null; formal?: boolean }>()
const backup = computed(() => props.health?.backup_restore.last_backup)
const recovery = computed(() => props.health?.backup_restore.restore_test)
const inspection = computed(() => {
  const observation = props.health?.runtime_observation
  return observation && !observation.reason ? observation : null
})
const daily = computed(() => inspection.value?.backup?.daily_status)
const restore = computed(() => inspection.value?.backup?.restore_status)
const backupResults = { FAILED: '备份失败', RUNNING: '备份中', READY: '已有本机备份' }
const restoreResults = { FAILED: '恢复测试失败', RUNNING: '验证中', PASS: '本机恢复已验证' }
const backupLabel = computed(() => {
  if (daily.value === 'FAILED') return '本轮备份失败'
  if (daily.value === 'OVERDUE') return '本轮备份已逾期'
  if (daily.value && daily.value !== 'CURRENT') return '本轮备份待核实'
  if (daily.value === 'CURRENT') return '本轮已备份'
  return backup.value ? backupResults[backup.value.status] : '待核实'
})
const restoreLabel = computed(() => {
  if (restore.value === 'FAILED') return '恢复测试失败'
  if (restore.value === 'OVERDUE_IDENTITY_REQUIRED') return '恢复验证已逾期'
  if (restore.value === 'DUE_IDENTITY_REQUIRED') return '恢复验证待执行'
  if (restore.value && restore.value !== 'VERIFIED') return '恢复验证待核实'
  if (restore.value === 'VERIFIED') return '本机恢复已验证'
  return recovery.value ? restoreResults[recovery.value.status] : '待核实'
})
</script>
<template>
  <section class="backup-section" aria-labelledby="backup-title" data-backup>
    <h2 id="backup-title">数据备份</h2>
    <p v-if="formal" class="read-note">正式例行备份与恢复回执尚未接入监控。</p>
    <dl v-if="formal" class="backup-facts">
      <div><dt>正式定时备份</dt><dd>待核验</dd></div>
      <div><dt>最近例行恢复验证</dt><dd>待核验</dd></div>
      <div><dt>本轮独立副本</dt><dd>待核验</dd></div>
    </dl>
    <dl v-else class="backup-facts">
      <div><dt>本机备份</dt>
        <dd>{{ backupLabel }}</dd>
        <dd class="note" v-if="backup">最近备份记录 {{ when(backup.finished_at ?? backup.started_at) }} · {{ backupResults[backup.status] }}</dd>
        <dd class="note" v-else-if="daily">最近检查 {{ when(inspection?.sampled_at) }}</dd>
      </div>
      <div><dt>本机恢复验证</dt>
        <dd>{{ restoreLabel }}</dd>
        <dd class="note" v-if="recovery">最近测试记录 {{ when(recovery.finished_at ?? recovery.started_at) }} · {{ restoreResults[recovery.status] }}</dd>
        <dd class="note" v-if="inspection?.backup?.last_encrypted_restore_at">最近加密恢复验证 {{ when(inspection.backup.last_encrypted_restore_at) }}</dd>
      </div>
      <div><dt>独立副本</dt><dd>{{ backup?.independent_copy === 'NOT_DELIVERED' ? '尚未交付' : '尚无交付凭证' }}</dd>
        <dd class="note">本机以外保存的备份</dd>
      </div>
    </dl>
  </section>
</template>
<style scoped>
.backup-section { margin-top:18px; padding:18px 0; border-top:1px solid var(--pam-border); }
h2 { margin:0 0 14px; font-size:16px; font-weight:650; }
.backup-facts { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); margin:0; }
.backup-facts div { padding:0 16px; border-left:1px solid var(--pam-border); }
.backup-facts div:first-child { padding-left:0; border:0; }
dt, .note { font-size:12px; color:var(--pam-muted); }
dd { margin:4px 0 0; font-weight:600; }.note { font-weight:400; }
@media(max-width:650px) {
  .backup-facts { grid-template-columns:1fr; gap:12px; }
  .backup-facts div { padding:0 0 10px; border:0; border-bottom:1px solid var(--pam-border); }
}
</style>
