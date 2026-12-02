<script setup lang="ts">
import { amount } from '../read/format'
import type { CashAccount } from './accounts'

const value = defineModel<string | null>({ required: true })
defineProps<{ label: string; empty: string; accounts: readonly CashAccount[]; disabled?: boolean }>()
</script>

<template>
  <label>{{ label }}
    <select v-model="value" :aria-label="label" :disabled="disabled">
      <option :value="null">{{ empty }}</option>
      <option v-if="value && !accounts.some(row => row.id === value)" :value="value" disabled>原绑定账户（当前列表不可用）</option>
      <option v-for="(row, index) in accounts" :key="row.id" :value="row.id">
        {{ row.name || '现金账户 ' + (index + 1) }} · {{ amount(row.balance, 'CNY', 2) }}
      </option>
    </select>
  </label>
</template>
