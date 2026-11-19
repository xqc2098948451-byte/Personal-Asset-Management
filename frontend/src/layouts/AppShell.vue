<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { api, ApiError } from '../api/client'
import { navigation } from '../router/index'
const signingOut = ref(false)
const error = ref('')
const collapsed = ref(localStorage.getItem('pam-sidebar-collapsed') === 'true')
const route = useRoute()
const viewport = window.matchMedia?.('(max-width: 760px)')
const narrow = ref(viewport?.matches ?? false)
function resize(event: MediaQueryListEvent) { narrow.value = event.matches; mobileOpen.value = false }
onMounted(() => viewport?.addEventListener('change', resize))
onUnmounted(() => viewport?.removeEventListener('change', resize))
const mobileOpen = ref(false)
watch(() => route?.fullPath, () => { mobileOpen.value = false })
const icons = ['▦', '↗', '▥', '◇', '▣', '☷', '▤', '⌁']
function toggleSidebar(event: MouseEvent) {
  if ((event.target as HTMLElement).closest('a, .sidebar-account')) return
  if (narrow.value) { mobileOpen.value = !mobileOpen.value; return }
  collapsed.value = !collapsed.value
  localStorage.setItem('pam-sidebar-collapsed', String(collapsed.value))
}
async function logout() {
  signingOut.value = true; error.value = ''
  try { await api.logout() } catch (cause) {
    error.value = cause instanceof ApiError && cause.code === 'UNRESOLVED_MUTATION'
      ? '历史更正结果尚待核实。请返回历史页面使用原请求重试，确认结果后再退出。' : '退出未成功，请重试。'
  }
  finally { signingOut.value = false }
}
</script>

<template>
  <div class="app-shell" :class="{ 'sidebar-collapsed': collapsed, 'mobile-open': mobileOpen }">
    <a class="skip-link" href="#main-content">跳到页面内容</a>
    <aside class="sidebar" @click="toggleSidebar">
      <button class="brand sidebar-surface" type="button" :aria-label="(narrow ? !mobileOpen : collapsed) ? '展开侧栏' : '收起侧栏'" :aria-expanded="narrow ? mobileOpen : !collapsed"><span class="brand-mark" aria-hidden="true">☰</span><span class="brand-name">个人资产管理</span></button>
      <nav aria-label="主导航"><template v-for="(item, index) in navigation" :key="item.path"><span v-if="index === 1 || index === 5" class="nav-group">{{ index === 1 ? '资产' : '管理' }}</span><RouterLink :to="item.path" :title="item.label" :aria-label="item.label">
        <span class="nav-index" aria-hidden="true">{{ icons[index] }}</span><span class="nav-label">{{ item.label }}</span>
      </RouterLink></template></nav>
      <button class="sidebar-account" type="button" :disabled="signingOut" title="退出登录" aria-label="退出登录" @click="logout">{{ collapsed ? '↪' : signingOut ? '正在退出…' : '退出登录' }}</button>
    </aside>
    <div class="workspace">
      <p v-if="error" role="alert" class="error-message">{{ error }}</p>
      <main id="main-content" tabindex="-1"><RouterView /></main>
    </div>
  </div>
</template>
