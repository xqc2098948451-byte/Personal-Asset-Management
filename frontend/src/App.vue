<script setup lang="ts">
import { onMounted, onBeforeUnmount, watch, watchEffect } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { api, unresolvedMutations } from './api/client'
import { installFinancialUnload } from './api/financial-unload'
import SeasonalBackdrop from './components/SeasonalBackdrop.vue'
import { installAndroidAdapters } from './features/mobile/android'
import { applySeasonalTheme, refreshCalendarSeason, seasonMode } from './features/theme/seasonal-theme'
import { nextRoute, prefetchMainRoutes } from './router/index'
import SessionEntryView from './views/SessionEntryView.vue'
const router = useRouter(), route = useRoute()
let removeUnload: (() => void) | undefined
let removeAndroidAdapters: (() => void) | undefined
let seasonTimer: number | undefined
let prefetchTimer: number | undefined
watchEffect(applySeasonalTheme, { flush: 'sync' })
watch(seasonMode, mode => {
  window.clearInterval(seasonTimer)
  if (mode === 'auto') seasonTimer = window.setInterval(refreshCalendarSeason, 60_000)
}, { immediate: true })
onMounted(() => {
  removeUnload = installFinancialUnload(window, () => unresolvedMutations)
  removeAndroidAdapters = installAndroidAdapters(router)
  document.addEventListener('visibilitychange', refreshCalendarSeason)
})
onBeforeUnmount(() => {
  removeUnload?.()
  removeAndroidAdapters?.()
  window.clearInterval(seasonTimer)
  window.clearTimeout(prefetchTimer)
  document.removeEventListener('visibilitychange', refreshCalendarSeason)
})
watch(() => api.state.authenticated, authenticated => {
  if (authenticated === false && route.meta.requiresSession) {
    void router.replace({ name: 'login', query: { next: nextRoute(route.path) } })
  } else if (authenticated === true && api.state.role !== 'ACCOUNT_ADMIN') {
    window.clearTimeout(prefetchTimer)
    if (typeof window.requestIdleCallback === 'function') {
      window.requestIdleCallback(() => prefetchMainRoutes(), { timeout: 2000 })
    } else {
      prefetchTimer = window.setTimeout(prefetchMainRoutes, 1500)
    }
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
