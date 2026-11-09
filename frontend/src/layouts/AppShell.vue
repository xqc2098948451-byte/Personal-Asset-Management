<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { api, ApiError } from '../api/client'
import { navigation } from '../router/index'
const signingOut = ref(false)
const error = ref('')
const collapsed = ref(localStorage.getItem('pam-sidebar-collapsed') === 'true')
const icons = ['▦', '↗', '▥', '◇', '▣', '☷', '▤', '⌁']
function toggleSidebar(event: MouseEvent) {
  if ((event.target as HTMLElement).closest('a, .sidebar-account')) return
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
  <div class="app-shell" :class="{ 'sidebar-collapsed': collapsed }">
    <a class="skip-link" href="#main-content">跳到页面内容</a>
    <aside class="sidebar" @click="toggleSidebar">
      <button class="sidebar-surface" type="button" :aria-label="collapsed ? '展开侧栏' : '收起侧栏'" :aria-expanded="!collapsed"></button>
      <div class="brand"><span class="brand-mark" aria-hidden="true">资</span><div>个人资产管理<small>资产 · 配置 · 风险</small></div></div>
      <nav aria-label="主导航"><RouterLink v-for="(item, index) in navigation" :key="item.path" :to="item.path" :title="item.label" :aria-label="item.label">
        <span class="nav-index" aria-hidden="true">{{ collapsed ? icons[index] : String(index + 1).padStart(2, '0') }}</span><span class="nav-label">{{ item.label }}</span>
      </RouterLink></nav>
      <p class="sidebar-note">个人资产记录与检查</p>
      <button class="sidebar-account" type="button" :disabled="signingOut" title="退出登录" @click="logout">{{ collapsed ? '↪' : signingOut ? '正在退出…' : '退出登录' }}</button>
    </aside>
    <div class="workspace">
      <p v-if="error" role="alert" class="error-message">{{ error }}</p>
      <main id="main-content" tabindex="-1"><RouterView /></main>
    </div>
  </div>
</template>
