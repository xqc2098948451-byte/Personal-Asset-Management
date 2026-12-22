<script setup lang="ts">
const status = defineModel<string>('status', { required: true })
const channel = defineModel<string>('channel')
function clear() {
  status.value = 'ALL'
  if (channel.value !== undefined) channel.value = 'ALL'
}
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
  <label v-if="channel !== undefined">
    <select v-model="channel" aria-label="基金池申购渠道">
      <option value="ALL">全部渠道</option>
      <option value="DIRECT_SUSPENDED">直销暂停</option>
      <option value="SPLIT">分渠道公告</option>
    </select>
  </label>
  <button type="button" :disabled="status === 'ALL' && (!channel || channel === 'ALL')" @click="clear">清除筛选</button>
</template>
