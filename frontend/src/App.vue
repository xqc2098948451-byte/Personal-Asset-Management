<script setup lang="ts">
import { onMounted, onBeforeUnmount, watch, watchEffect } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { api, unresolvedMutations } from './api/client'
import { installFinancialUnload } from './api/financial-unload'
import SeasonalBackdrop from './components/SeasonalBackdrop.vue'
import { installAndroidAdapters } from './features/mobile/android'
import { applyTheme } from './features/theme/seasonal-theme'
import { nextRoute } from './router/index'
import SessionEntryView from './views/SessionEntryView.vue'
const router = useRouter(), route = useRoute()
let removeUnload: (() => void) | undefined
let removeAndroidAdapters: (() => void) | undefined
watchEffect(applyTheme, { flush: 'sync' })
onMounted(() => {
  removeUnload = installFinancialUnload(window, () => unresolvedMutations)
  removeAndroidAdapters = installAndroidAdapters(router)
})
onBeforeUnmount(() => {
  removeUnload?.()
  removeAndroidAdapters?.()
})
watch(() => api.state.authenticated, authenticated => {
  if (authenticated === false && route.meta.requiresSession) {
    void router.replace({ name: 'login', query: { next: nextRoute(route.path) } })
  }
}, { immediate: true })
</script>

<template>
  <SeasonalBackdrop />
  <RouterView v-slot="{ Component }">
    <SessionEntryView v-if="route.name === 'login' || route.name === 'activate'">
      <component :is="Component" />
    </SessionEntryView>
    <component :is="Component" v-else />
  </RouterView>
</template>
