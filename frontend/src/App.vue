<script setup lang="ts">
import { onMounted, onBeforeUnmount, watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { api, unresolvedMutations } from './api/client'
import { installFinancialUnload } from './api/financial-unload'
import { nextRoute } from './router/index'
const router = useRouter(), route = useRoute()
let removeUnload: (() => void) | undefined
onMounted(() => { removeUnload = installFinancialUnload(window, () => unresolvedMutations) })
onBeforeUnmount(() => removeUnload?.())
watch(() => api.state.authenticated, authenticated => {
  if (authenticated === false && route.meta.requiresSession) {
    void router.replace({ name: 'login', query: { next: nextRoute(route.path) } })
  }
})
</script>

<template><RouterView /></template>
