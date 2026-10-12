<script setup lang="ts">
import { watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { api } from './api/client'
import { nextRoute } from './router/index'
const router = useRouter(), route = useRoute()
watch(() => api.state.authenticated, authenticated => {
  if (authenticated === false && route.meta.requiresSession) {
    void router.replace({ name: 'login', query: { next: nextRoute(route.path) } })
  }
})
</script>

<template><RouterView /></template>
