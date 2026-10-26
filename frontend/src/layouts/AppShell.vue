<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { api, ApiError } from '../api/client'
import { navigation } from '../router/index'
const signingOut = ref(false)
const error = ref('')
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
  <div class="app-shell">
    <a class="skip-link" href="#main-content">跳到页面内容</a>
    <aside class="sidebar">
      <div class="brand"><span class="brand-mark" aria-hidden="true">资</span><div>个人资产管理<small>资产 · 配置 · 风险</small></div></div>
      <nav aria-label="主导航"><RouterLink v-for="(item, index) in navigation" :key="item.path" :to="item.path">
        <span class="nav-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>{{ item.label }}
      </RouterLink></nav>
      <p class="sidebar-note">个人资产记录与检查</p>
    </aside>
    <div class="workspace">
      <header class="shell-header"><span>个人工作空间</span><button type="button" :disabled="signingOut" @click="logout">{{ signingOut ? '正在退出…' : '退出登录' }}</button></header>
      <p v-if="error" role="alert" class="error-message">{{ error }}</p>
      <main id="main-content" tabindex="-1"><RouterView /></main>
      <footer class="shell-footer">资产状态与数据日期分别展示</footer>
    </div>
  </div>
</template>
