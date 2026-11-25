<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { api, ApiError } from '../api/client'
import { adminNavigation, navigation } from '../router/index'
const signingOut = ref(false)
const error = ref('')
const desktopCollapsed = ref(localStorage.getItem('pam-sidebar-collapsed') === 'true')
const route = useRoute()
const viewport = window.matchMedia?.('(max-width: 650px)')
const narrow = ref(viewport?.matches ?? false)
const mobileOpen = ref(false)
const collapsed = computed(() => narrow.value ? !mobileOpen.value : desktopCollapsed.value)
const toggleLabel = computed(() => collapsed.value ? '展开侧栏' : '收起侧栏')

function resize(event: MediaQueryListEvent) {
  narrow.value = event.matches
  mobileOpen.value = false
}
onMounted(() => viewport?.addEventListener('change', resize))
onUnmounted(() => viewport?.removeEventListener('change', resize))
watch(() => route.fullPath, () => { mobileOpen.value = false })

const icons = ['▦', '↗', '▤', '◇', '▣', '☷', '▧', '⌁']
const items = navigation.map(({ path, label }, index) => ({ path, label, icon: icons[index] }))
const groups = computed(() => {
  const role = api.state.role
  if (role === 'ACCOUNT_ADMIN') return [{ label: '', items: adminNavigation }]
  return [
    { label: '', items: items.slice(0, 1) },
    { label: '资产', items: items.slice(1, 5) },
    { label: '管理', items: items.slice(5).filter(item => role !== 'INVESTOR' || item.path !== '/settings') },
  ]
})

function toggleSidebar() {
  if (narrow.value) {
    mobileOpen.value = !mobileOpen.value
    return
  }
  desktopCollapsed.value = !desktopCollapsed.value
  localStorage.setItem('pam-sidebar-collapsed', String(desktopCollapsed.value))
}
function toggleFromSurface(event: MouseEvent) {
  if (event.target instanceof Element && !event.target.closest('a,button')) toggleSidebar()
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
  <div class="app-shell" :class="{ 'sidebar-collapsed': collapsed }">
    <a class="skip-link" href="#main-content">跳到页面内容</a>
    <aside class="sidebar" @click="toggleFromSurface">
      <div class="brand">
        <button class="nav-toggle" type="button" aria-controls="main-nav" :aria-expanded="!collapsed"
          :aria-label="toggleLabel" :title="toggleLabel" @click="toggleSidebar"><i></i><i></i><i></i></button>
        <span class="brand-name">个人资产管理</span>
      </div>
      <nav id="main-nav" aria-label="主导航">
        <div v-for="group in groups" :key="group.label" class="nav-group">
          <span v-if="group.label" class="nav-title">{{ group.label }}</span>
          <RouterLink v-for="item in group.items" :key="item.path" class="nav-item"
            :to="item.path" :title="item.label" :aria-label="item.label" @click="mobileOpen = false">
            <span class="nav-icon" aria-hidden="true">{{ item.icon }}</span><span class="nav-label">{{ item.label }}</span>
          </RouterLink>
        </div>
      </nav>
      <button class="sidebar-account nav-item" type="button" :disabled="signingOut" title="退出登录" aria-label="退出登录" @click="logout">
        <span class="nav-icon" aria-hidden="true">↪</span><span class="nav-label">{{ signingOut ? '正在退出…' : '退出登录' }}</span>
      </button>
    </aside>
    <div class="workspace">
      <p v-if="error" role="alert" class="error-message">{{ error }}</p>
      <main id="main-content" tabindex="-1"><RouterView v-if="api.state.authenticated" :key="api.state.accountId ?? 'trial'" /></main>
    </div>
  </div>
</template>

<style scoped src="./app-shell.css"></style>
