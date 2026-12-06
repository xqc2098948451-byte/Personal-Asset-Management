<script setup lang="ts">
import { when } from '../settings/format'
import { noticeText, type NoticeEvent } from './purchase-monitor'

defineProps<{ status: string; limit: string; checkedAt?: string | null; checkNote?: string;
  reason?: string; events?: NoticeEvent[]; as?: 'td' | 'div' }>()
</script>

<template>
  <component :is="as ?? 'td'" class="purchase-column">
    {{ status }}
    <small>{{ limit }}</small>
    <small v-if="reason">{{ reason }}</small>
    <small v-if="checkedAt">公告目录复核 {{ when(checkedAt) }}<template v-if="checkNote"> · {{ checkNote }}</template></small>
    <small v-else>{{ checkNote || '最近公告目录复核尚未确认' }}</small>
    <details v-if="events?.length" class="purchase-notice-details">
      <summary>公告详情</summary>
      <ul><li v-for="item in events" :key="[item.document_id,item.operation,item.channel,item.customer,item.effect].join('-')">
        {{ noticeText(item) }}
        <small>公告 {{ item.published_on }} · 编号 {{ item.document_id }}</small>
      </li></ul>
    </details>
  </component>
</template>

<style scoped>
.purchase-notice-details { margin-top: 5px; font-size: .8rem; }
.purchase-notice-details summary { cursor: pointer; color: var(--pam-accent); }
.purchase-notice-details ul { margin: 5px 0 0; padding-inline-start: 1em; }
.purchase-notice-details li + li { margin-top: 6px; }
</style>
