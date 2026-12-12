<script setup lang="ts">
const shortTime = new Intl.DateTimeFormat('sv-SE', {
  timeZone:'Asia/Shanghai', year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hour12:false,
})
defineProps<{ source?: string; staleAt?: string; hideLoading?: boolean; busy: boolean; error: string; hasValue: boolean; receivedAt: string | null; showReceivedAt?: boolean }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <p v-if="busy && !hasValue && !hideLoading" role="status" class="read-notice">正在读取资料…</p>
  <div v-if="error" role="alert" class="error-message"><strong v-if="source">{{ source }} · </strong>{{ error }} <button type="button" :disabled="busy" @click="$emit('retry')">重试读取</button>
    <p v-if="hasValue">保留上次成功视图。<time v-if="receivedAt && !showReceivedAt" :datetime="receivedAt">上次成功：{{ shortTime.format(new Date(receivedAt)).slice(5) }}（北京）</time><template v-if="showReceivedAt">响应接收时间：{{ receivedAt }}。</template></p>
  </div>
  <p v-else-if="hasValue && staleAt" class="read-note">{{ source }} · 上次成功：<time :datetime="staleAt">{{ shortTime.format(new Date(staleAt)).slice(5) }}（北京）</time></p>
</template>
