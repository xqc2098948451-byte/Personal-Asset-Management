<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError } from '../api/client'
import AndroidDownloadQr from '../components/AndroidDownloadQr.vue'
import { isAndroid } from '../features/mobile/android'
import { nextRoute } from '../router/index'
const route = useRoute(), router = useRouter()
const username = ref(''), password = ref(''), busy = ref(false), error = ref('')
const android = isAndroid()
const downloadOpen = ref(false)

function toggleDownload(event: Event) {
  downloadOpen.value = (event.currentTarget as HTMLDetailsElement).open
}

async function login() {
  if (busy.value) return
  busy.value = true; error.value = ''
  try { await api.login(username.value, password.value); await router.replace(nextRoute(route.query.next)) }
  catch (problem) {
    error.value = problem instanceof ApiError && problem.code === 'INVALID_CREDENTIALS' ? '账户或密码不正确。'
      : problem instanceof ApiError && problem.code === 'LOGIN_COOLDOWN' ? '登录暂时不可用，请稍后重试。'
      : problem instanceof ApiError && problem.code === 'CSRF_FAILED' ? '登录验证已失效，请重新提交。'
      : '暂时无法登录，请检查连接后重试。'
  } finally { password.value = ''; busy.value = false }
}
</script>

<template>
  <main class="login-entry login-entry-split">
    <div class="login-visual">
      <div class="login-editorial">
        <div class="login-signature">
          <svg class="brand-prism" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
            <path fill="#BCD0FF" d="M16 2 17 19 3 24Z" />
            <path fill="#7094F5" d="M16 2 29 24 17 19Z" />
            <path fill="#4268D7" d="M3 24 17 19 29 24 16 30Z" />
          </svg>
          <span lang="en">Personal Asset Management</span>
        </div>
        <p class="login-headline">让资产<br />有迹可循</p>
        <p class="login-subtitle">在同一处掌握持仓、现金流与长期目标。</p>
        <ul class="login-features" role="list">
          <li><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v14h16M8 14l4-4 3 2 5-6" /></svg>资产总览</li>
          <li><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16v10H4zM8 12h.01m8 0h.01m-5 0h2" /></svg>现金管理</li>
          <li><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 11a7 7 0 1 1-6-6m-1 7 8-8m-5 0h5v5" /></svg>长期目标</li>
        </ul>
      </div>
    </div>
    <div class="login-form-area">
      <section class="login-card bento-card" aria-labelledby="login-title">
        <span class="brand-mark login-mark" aria-hidden="true">
          <svg class="brand-prism" viewBox="0 0 32 32" focusable="false">
            <path fill="#BCD0FF" d="M16 2 17 19 3 24Z" />
            <path fill="#7094F5" d="M16 2 29 24 17 19Z" />
            <path fill="#4268D7" d="M3 24 17 19 29 24 16 30Z" />
          </svg>
        </span>
        <h1 id="login-title">个人资产管理</h1>
        <p v-if="api.state.accountChanged" role="status" class="session-message">浏览器会话已切换账号，请重新登录。</p>
        <p v-else-if="api.state.expired" role="status" class="session-message">登录已过期，请重新登录。当前未提交草稿保留在本页内存中。</p>
        <p v-else-if="route.query.unavailable" role="status" class="session-message">暂时无法验证登录状态，请稍后重试。</p>
        <form @submit.prevent="login">
          <label for="username">账户<input id="username" v-model="username" name="username" autocomplete="username" maxlength="150" required :disabled="busy" /></label>
          <label for="password">密码<input id="password" v-model="password" name="password" type="password" autocomplete="current-password" maxlength="1024" required :disabled="busy" /></label>
          <p v-if="error" role="alert" class="error-message">{{ error }}</p>
          <button type="submit" class="primary-button" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
        </form>
        <details v-if="!android" class="login-download" @toggle="toggleDownload">
          <summary>下载 Android 应用</summary>
          <AndroidDownloadQr v-if="downloadOpen" />
        </details>
      </section>
    </div>
  </main>
</template>

<style scoped src="./session-entry.css"></style>
