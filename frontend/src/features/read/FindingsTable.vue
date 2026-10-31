<script setup lang="ts">
import type { Finding } from './contracts'
import { explain, label, reason } from './format'
defineProps<{ rows: readonly Finding[]; title: string; compact?: boolean }>()
</script>
<template>
  <div v-if="rows.length" class="table-scroll" tabindex="0" :aria-label="title">
    <table class="findings-table"><caption>{{ title }}</caption><thead><tr><th>状态</th><th>模块 / 范围</th><th>当前值</th><th>目标 / 阈值</th><th>原因</th><th>数据日期</th></tr></thead>
      <tbody><tr v-for="row in rows" :key="`${row.definition.rule_id}:${row.definition.module}:${row.definition.scope}`">
        <td><span class="status-badge" :data-state="row.status">{{ label(row.status) }}</span></td><th scope="row">{{ label(row.definition.module) }} · {{ label(row.definition.scope) }}<small v-if="!compact">{{ row.definition.rule_id }} / {{ row.definition.rule_version }}</small></th>
        <td>{{ explain(row.current, row.definition.unit) }}</td><td>{{ explain(row.target, row.definition.unit) }}</td>
        <td>{{ reason(row.reason) }}<details v-if="!compact"><summary>技术依据</summary><p>{{ row.reason ?? '原因未提供' }}</p><p v-if="row.missing_dependency_ids.length">缺少依赖：{{ row.missing_dependency_ids.join('、') }}</p></details></td>
        <td>{{ [...new Set(row.input_dates.map(item => item.as_of_date))].join('、') || '未提供' }}</td>
      </tr></tbody>
    </table>
  </div>
  <p v-else class="read-empty">{{ title }}：暂无记录。</p>
</template>
