<script setup lang="ts">
import { computed } from 'vue'
import { snapshotCurrent, useSnapshotClock } from './display-snapshot'
import type { DisplaySnapshot } from './display-snapshot'

type Source = { label: string; snapshot?: DisplaySnapshot | null }
const props = defineProps<{ sources: Source[] }>()
const now = useSnapshotClock(() => props.sources.map(s => s.snapshot))
const stale = computed(() => props.sources.flatMap(({ label, snapshot }) =>
  snapshot && !snapshotCurrent(snapshot, now.value) ? [{ label, snapshot }] : []))
const single = computed(() => stale.value.length === 1 ? stale.value[0] : undefined)
const failureCount = computed(() => stale.value.filter(source => source.snapshot.state === 'ERROR').length)
const freshness = computed(() => failureCount.value === 0 ? '已过期'
  : failureCount.value === stale.value.length ? '更新失败' : '已过期或更新失败')
const formatter = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium' })
const timestamp = (value: string) => formatter.format(Date.parse(value))
</script>
<template>
  <div v-if="stale.length" class="read-notice snapshot-warning" :role="single ? 'status' : undefined" data-snapshot-warning>
    <p v-if="single">
      {{ single.label }}{{ single.snapshot.state === 'ERROR' ? '更新失败' : '已过期' }}，显示上次结果。
      生成时间（北京）<time :datetime="single.snapshot.generated_at">{{ timestamp(single.snapshot.generated_at) }}</time>
    </p>
    <details v-else>
      <summary><span role="status">{{ stale.length }} 项展示数据{{ freshness }}，显示上次结果（{{ stale.map(source => source.label).join('、') }}）</span>
        <span class="snapshot-toggle"> · 查看时间</span>
      </summary>
      <ul>
        <li v-for="source in stale" :key="source.label">
          {{ source.label }}{{ source.snapshot.state === 'ERROR' ? '更新失败' : '已过期' }}。
          生成时间（北京）<time :datetime="source.snapshot.generated_at">{{ timestamp(source.snapshot.generated_at) }}</time>
        </li>
      </ul>
    </details>
  </div>
</template>
<style scoped>
.snapshot-warning :is(p, details) { margin: 0; font-size: inherit; }
.snapshot-warning summary { color: inherit; }
.snapshot-warning ul { margin: 8px 0 0; padding-inline-start: 1.5em; }
.snapshot-warning time, .snapshot-toggle { white-space: nowrap; }
.snapshot-toggle { color: var(--pam-link); }
</style>
