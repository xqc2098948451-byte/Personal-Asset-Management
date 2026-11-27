<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const beijingHour = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Shanghai', hour: 'numeric', hourCycle: 'h23' })
const afterCutoff = () => Number(beijingHour.format(new Date())) >= 17
const closed = ref(afterCutoff())
let timer: ReturnType<typeof setInterval>
onMounted(() => { timer = setInterval(() => { closed.value = afterCutoff() }, 1_000) })
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <p class="cash-cutoff-notice">{{ closed
    ? '当前已过 17:00（北京时间），基金公司已结束当日扣款，下一笔定投将顺延至下一周期；此时校对的余额即视为扣过款的余额，不会重复扣减。'
    : '提示：每日 17:00 后基金公司结束当日定投扣款；17:00 后校对的余额将视为已扣过款的余额，不会重复扣减。' }}</p>
</template>

<style scoped>
.cash-cutoff-notice { margin: 8px 0; padding: 8px 12px; border-inline-start: 2px solid var(--pam-border); background: var(--pam-inset); color: var(--pam-muted); font-size: 13px; line-height: 1.55; }
</style>
