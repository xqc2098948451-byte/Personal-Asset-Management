<script setup lang="ts">
import { fixedDecimal } from './format'

defineProps<{ value?: string | null; date?: string | null; showLabel?: boolean }>()
</script>

<template>
  <span class="nav-reading"><template v-if="showLabel">最新净值 </template><template v-if="value != null">{{ fixedDecimal(value, 4) }}（<time v-if="date" :datetime="date">{{ date }}</time><template v-else>日期未提供</template>）</template><template v-else>—</template></span>
</template>

<style scoped>
.nav-reading { font-variant-numeric: tabular-nums; }
time { white-space: nowrap; }
</style>
