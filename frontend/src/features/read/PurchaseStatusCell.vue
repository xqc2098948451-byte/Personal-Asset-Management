<script setup lang="ts">
import { when } from '../settings/format'
import { noticeText, type NoticeEvent } from './purchase-monitor'

defineProps<{ status: string; limit: string; checkedAt?: string | null; checkNote?: string;
  reason?: string; events?: NoticeEvent[]; channelLines?: { label: string; text: string }[]; as?: 'td' | 'div' }>()
</script>

<template>
  <component :is="as ?? 'td'" class="purchase-column">
    <template v-if="channelLines?.length">
      <div v-for="entry in channelLines" :key="entry.label" class="purchase-channel-line">
        <strong>{{ entry.label }}：</strong><span>{{ entry.text }}</span>
      </div>
    </template>
    <template v-else>
      {{ status }}
      <small>{{ limit }}</small>
    </template>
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
.purchase-channel-line { font-size: .84rem; line-height: 1.4; }
.purchase-channel-line + .purchase-channel-line { margin-top: 3px; }
.purchase-notice-details { margin-top: 5px; font-size: .8rem; }
.purchase-notice-details summary { cursor: pointer; color: var(--pam-accent); }
.purchase-notice-details ul { margin: 5px 0 0; padding-inline-start: 1em; }
.purchase-notice-details li + li { margin-top: 6px; }
</style>
