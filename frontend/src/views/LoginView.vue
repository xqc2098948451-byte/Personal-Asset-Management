<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError } from '../api/client'
import { nextRoute } from '../router/index'
const route = useRoute(), router = useRouter()
const username = ref(''), password = ref(''), busy = ref(false), error = ref('')
async function login() {
  if (busy.value) return
  busy.value = true; error.value = ''
  try { await api.login(username.value, password.value); await router.replace(nextRoute(route.query.next)) }
  catch (problem) {
    error.value = problem instanceof ApiError && problem.code === 'INVALID_CREDENTIALS' ? '用户名或密码不正确。'
      : problem instanceof ApiError && problem.code === 'LOGIN_COOLDOWN' ? '登录暂时不可用，请稍后重试。'
      : problem instanceof ApiError && problem.code === 'CSRF_FAILED' ? '登录验证已失效，请重新提交。'
      : '暂时无法登录，请检查连接后重试。'
  } finally { password.value = ''; busy.value = false }
}
</script>

<template>
  <main class="login-page">
    <section class="login-card" aria-labelledby="login-title">
      <span class="brand-mark" aria-hidden="true">资</span><p class="eyebrow">PERSONAL ASSETS</p>
      <h1 id="login-title">个人资产管理</h1><p class="login-intro">查看资产状态、配置检查与历史记录</p>
      <p v-if="api.state.expired" role="status" class="session-message">登录已过期，请重新登录。当前未提交草稿保留在本页内存中。</p>
      <p v-else-if="route.query.unavailable" role="status" class="session-message">暂时无法验证登录状态，请稍后重试。</p>
      <form @submit.prevent="login">
        <label for="username">用户名</label><input id="username" v-model="username" name="username" autocomplete="username" maxlength="150" required :disabled="busy" />
        <label for="password">密码</label><input id="password" v-model="password" name="password" type="password" autocomplete="current-password" maxlength="1024" required :disabled="busy" />
        <p v-if="error" role="alert" class="error-message">{{ error }}</p>
        <button type="submit" class="primary-button" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
      </form>
    </section>
  </main>
</template>
