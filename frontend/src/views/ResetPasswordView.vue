<script setup lang="ts">
import SessionEntryView from './SessionEntryView.vue'
import ActivateView from './ActivateView.vue'

defineProps<{ token: string | null; clearToken: () => void }>()
</script>

<template>
  <SessionEntryView>
    <ActivateView :token="token" :clear-token="clearToken" reset />
  </SessionEntryView>
</template>
