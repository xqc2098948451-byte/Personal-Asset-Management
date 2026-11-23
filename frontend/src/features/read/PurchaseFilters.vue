<script setup lang="ts">
const status = defineModel<string>('status', { required: true })
</script>

<template>
  <label>
    <select v-model="status" aria-label="基金池申购状态">
      <option value="ALL">全部状态</option>
      <option value="OPEN">正常申购</option>
      <option value="LIMITED">限额申购</option>
      <option value="SUSPENDED">暂停申购</option>
      <option value="UNKNOWN">未知 / 未提供</option>
    </select>
  </label>
  <button type="button" :disabled="status === 'ALL'" @click="status = 'ALL'">清除筛选</button>
</template>
