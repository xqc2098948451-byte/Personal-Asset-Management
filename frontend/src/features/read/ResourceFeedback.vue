<script setup lang="ts">
defineProps<{ busy: boolean; error: string; hasValue: boolean; receivedAt: string | null; showReceivedAt?: boolean }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <p v-if="busy && !hasValue" role="status" class="read-notice">正在读取资料…</p>
  <div v-if="error" role="alert" class="error-message">{{ error }} <button type="button" :disabled="busy" @click="$emit('retry')">重试读取</button>
    <p v-if="hasValue">保留上次成功视图。<template v-if="showReceivedAt">响应接收时间：{{ receivedAt }}。</template></p>
  </div>
</template>
