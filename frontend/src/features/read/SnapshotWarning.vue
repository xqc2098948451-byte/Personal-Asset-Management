<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { snapshotCurrent } from './display-snapshot'
import type { DisplaySnapshot } from './display-snapshot'

type Source = { label: string; snapshot?: DisplaySnapshot | null }
const props = defineProps<{ sources: Source[] }>()
const now = ref(Date.now())
const stale = computed(() => props.sources.filter(s => s.snapshot && !snapshotCurrent(s.snapshot, now.value)))
const formatter = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium' })
watch(() => props.sources, (sources, _, cleanup) => {
  let timer: ReturnType<typeof setTimeout> | undefined
  const update = () => {
    now.value = Date.now()
    const deadlines = sources.flatMap(s => s.snapshot?.state === 'CURRENT' ? [Date.parse(s.snapshot.valid_until)] : [])
    const next = Math.min(...deadlines.filter(t => t > now.value))
    if (Number.isFinite(next)) timer = setTimeout(update, Math.min(2147483647, next - now.value))
  }
  update()
  cleanup(() => clearTimeout(timer))
}, { immediate: true })
</script>
<template>
  <div v-if="stale.length" class="read-notice" role="status" data-snapshot-warning>
    <p v-for="source in stale" :key="source.label">
      {{ source.label }}{{ source.snapshot!.state === 'ERROR' ? '更新失败' : '已过期' }}，显示上次结果。
      生成时间（北京）<time :datetime="source.snapshot!.generated_at">{{ formatter.format(Date.parse(source.snapshot!.generated_at)) }}</time>
    </p>
  </div>
</template>
