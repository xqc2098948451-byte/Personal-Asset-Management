<script setup lang="ts">
import { computed } from 'vue'
import type { AdminHealth, Health } from './contracts'
import { when } from './format'

const props = defineProps<{ health?: Health | null; formal?: boolean; formalEvidence?: AdminHealth['formal_backup'] }>()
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
const routineLabels = { PENDING: '待核实', UNKNOWN: '待核实', VERIFIED: '已核实', FAILED: '失败', OVERDUE: '已逾期',
  PREVIOUS_VERIFIED: '上次已核实' }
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
  <section class="backup-section" :class="{ 'common-card backup-card': formal }" aria-labelledby="backup-title" data-backup>
    <h2 id="backup-title">数据备份</h2>
    <dl v-if="formal" class="backup-facts">
      <div v-for="(title, key) in { daily: '本机备份', restore: '本机恢复验证', independent: '独立副本' }" :key="key">
        <dt>{{ title }}</dt>
        <dd class="routine-reading">
          <span class="status-badge" :data-state="formalEvidence?.[key].status ?? 'PENDING'">{{ routineLabels[formalEvidence?.[key].status ?? 'PENDING'] }}</span>
          <time v-if="formalEvidence?.[key].checked_at" class="note" :datetime="formalEvidence[key].checked_at"
            :title="when(formalEvidence[key].checked_at)">{{ when(formalEvidence[key].checked_at).slice(0, 19) }}</time>
          <span v-else class="note">暂无回执</span>
        </dd>
      </div>
    </dl>
    <p v-if="formal && formalEvidence?.initial.status === 'VERIFIED'" class="note initial-evidence">
      <strong>上线前基线核验</strong>
      独立密文取回及 PostgreSQL 原生恢复已核验 {{ when(formalEvidence.initial.restored_at) }}，
      覆盖 {{ formalEvidence.initial.restored_tables }} 张表和 {{ formalEvidence.initial.database_guards }} 项守卫。
    </p>
    <dl v-if="!formal" class="backup-facts">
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
.backup-section.backup-card {
  margin: 0;
  padding: 16px clamp(12px, 2vw, 20px);
  border: 1px solid var(--pam-border-soft);
  border-radius: var(--pam-radius);
  background: var(--pam-surface);
  background: color-mix(in srgb, var(--pam-surface) 84%, transparent);
  backdrop-filter: blur(6px);
}
h2 { margin:0 0 14px; font-size:16px; font-weight:650; }
.backup-facts { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); margin:0; }
.backup-facts div { padding:0 16px; border-left:1px solid var(--pam-border); }
.backup-facts div:first-child { padding-left:0; border:0; }
dt, .note { font-size:12px; color:var(--pam-muted); }
dd { margin:4px 0 0; font-weight:600; }.note { font-weight:400; }
.backup-card .backup-facts div { min-width: 0; }
.routine-reading { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 6px; }
.routine-reading .status-badge { padding: 2px 6px; }
.routine-reading .note { white-space: nowrap; font-size: 11px; }
.backup-card [data-state="VERIFIED"] { background: var(--pam-success-soft); border-color: var(--pam-success-border); color: var(--pam-success); }
.backup-card [data-state="OVERDUE"] { background: var(--pam-warning-soft); border-color: var(--pam-warning-border); color: var(--pam-warning); }
.backup-card [data-state="FAILED"] { background: var(--pam-danger-soft); border-color: var(--pam-danger-border); color: var(--pam-danger); }
.backup-card .note { font-variant-numeric: tabular-nums; }
.initial-evidence { margin: 12px 0 0; padding: 9px 12px; background: var(--pam-paper); color: var(--pam-ink); border-inline-start: 2px solid var(--pam-border); }
.initial-evidence strong { margin-inline-end: 6px; }
@media(max-width:820px) {
  .backup-card .backup-facts { grid-template-columns: 1fr; gap: 8px; }
  .backup-card .backup-facts > div { padding: 0 0 8px; border: 0; border-bottom: 1px solid var(--pam-border-soft); }
}
@media(max-width:650px) {
  .backup-facts { grid-template-columns:1fr; gap:12px; }
  .backup-facts div { padding:0 0 10px; border:0; border-bottom:1px solid var(--pam-border); }
}
</style>
