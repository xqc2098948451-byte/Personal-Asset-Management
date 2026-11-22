<script setup lang="ts">
import { computed } from 'vue'
import { snapshotCurrent, useSnapshotClock } from './display-snapshot'
import type { DisplaySnapshot } from './display-snapshot'

type Source = { label: string; snapshot?: DisplaySnapshot | null }
const props = defineProps<{ sources: Source[] }>()
const now = useSnapshotClock(() => props.sources.map(s => s.snapshot))
const stale = computed(() => props.sources.filter(s => s.snapshot && !snapshotCurrent(s.snapshot, now.value)))
const formatter = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium' })
</script>
<template>
  <div v-if="stale.length" class="read-notice" role="status" data-snapshot-warning>
    <p v-for="source in stale" :key="source.label">
      {{ source.label }}{{ source.snapshot!.state === 'ERROR' ? '更新失败' : '已过期' }}，显示上次结果。
      生成时间（北京）<time :datetime="source.snapshot!.generated_at">{{ formatter.format(Date.parse(source.snapshot!.generated_at)) }}</time>
    </p>
  </div>
</template>
