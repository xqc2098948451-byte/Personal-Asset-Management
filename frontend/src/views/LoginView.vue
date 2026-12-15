<script setup lang="ts">
import BrandMark from '../components/BrandMark.vue'
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError } from '../api/client'
import AndroidDownloadQr from '../components/AndroidDownloadQr.vue'
import { isAndroid } from '../features/mobile/android'
import { nextRoute } from '../router/index'
const showPassword = ref(false)
const route = useRoute(), router = useRouter()
const passwordInput = ref<HTMLInputElement>()
const username = ref(''), password = ref(''), busy = ref(false), error = ref('')
const android = isAndroid()
const viewport = window.matchMedia?.('(max-width: 650px)')
const mobile = ref(viewport?.matches ?? false)
const downloadOpen = ref(false)
const remember = ref(android)
const legacySavedLoginKey = 'pam.saved_login'
const savedUsernameKey = 'pam.saved_username'

function resize(event: MediaQueryListEvent) {
  mobile.value = event.matches
  if (event.matches) downloadOpen.value = false
}

onMounted(() => {
  viewport?.addEventListener('change', resize)
  try {
    // Scrub any legacy plaintext credentials stored by Stage 4.4.
    localStorage.removeItem(legacySavedLoginKey)
    const savedUsername = localStorage.getItem(savedUsernameKey)
    if (!savedUsername) return
    username.value = savedUsername
    remember.value = true
  } catch {
    // The form remains usable with unavailable storage.
  }
})
onUnmounted(() => viewport?.removeEventListener('change', resize))

function toggleDownload(event: Event) {
  downloadOpen.value = (event.currentTarget as HTMLDetailsElement).open
}

async function login() {
  if (busy.value) return
  const credentials = { username: username.value, password: password.value }
  busy.value = true; error.value = ''
  try {
    await api.login(credentials.username, credentials.password)
    try {
      localStorage.removeItem(legacySavedLoginKey)
      if (remember.value) localStorage.setItem(savedUsernameKey, credentials.username)
      else localStorage.removeItem(savedUsernameKey)
    } catch {
      // Storage access is optional for signing in.
    }
    await router.replace(nextRoute(route.query.next))
  } catch (problem) {
    error.value = problem instanceof ApiError && problem.code === 'INVALID_CREDENTIALS' ? '账户或密码不正确。'
      : problem instanceof ApiError && problem.code === 'LOGIN_COOLDOWN' ? '登录暂时不可用，请稍后重试。'
      : problem instanceof ApiError && problem.code === 'CSRF_FAILED' ? '登录验证已失效，请重新提交。'
      : '暂时无法登录，请检查连接后重试。'
    void nextTick(() => passwordInput.value?.focus())
  } finally { showPassword.value = false; password.value = ''; busy.value = false }
}
</script>

<template>
  <main class="login-entry login-entry-split">
    <div class="login-visual">
      <div class="login-editorial">
        <div class="login-signature">
          <span class="brand-mark" aria-hidden="true"><BrandMark :size="28" /></span>
          <span lang="en">Personal Asset Management</span>
        </div>
        <p class="login-headline">理性配置<br />敬畏风险</p>
        <p class="login-subtitle">投资有风险，历史净值不代表未来收益；本系统估值与偏离度仅作个人记录与核验参考，不构成任何投资建议。</p>
        <p class="login-subtitle">市场波动与流动性风险始终存在，请结合自身风险承受能力与偿债周期独立决策。</p>
      </div>
    </div>
    <div class="login-mobile-hero">
      <BrandMark variant="hero" />
      <p class="login-mobile-brand">个人资产管理</p>
      <p class="login-mobile-tagline">理性配置 · 敬畏风险</p>
    </div>
    <div class="login-form-area">
      <section class="login-card bento-card" :aria-labelledby="mobile ? 'login-mobile-title' : 'login-title'">
        <header class="login-card-header">
          <div class="login-lockup">
            <span class="brand-mark login-mark" aria-hidden="true">
              <BrandMark />
            </span>
            <h1 id="login-title">个人资产管理</h1>
          </div>
          <p class="login-card-subtitle">登录您的个人资产工作台</p>
        </header>
        <h1 id="login-mobile-title" class="login-mobile-title">欢迎登录</h1>
        <p v-if="api.state.accountChanged" role="status" class="session-message">浏览器会话已切换账号，请重新登录。</p>
        <p v-else-if="api.state.expired" role="status" class="session-message">登录已过期，请重新登录。当前未提交草稿保留在本页内存中。</p>
        <p v-else-if="route.query.unavailable" role="status" class="session-message">暂时无法验证登录状态，请稍后重试。</p>
        <form @submit.prevent="login">
          <label for="username">账户<input id="username" v-model="username" name="username" autocomplete="username" maxlength="150" required :disabled="busy" /></label>
          <div class="password-field">
            <label for="password">密码</label>
            <input ref="passwordInput" id="password" v-model="password" name="password" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" maxlength="1024" required :disabled="busy" />
            <button type="button" :disabled="busy" aria-controls="password" :aria-label="showPassword ? '隐藏密码' : '显示密码'"
              @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
          </div>
          <label class="login-remember"><input v-model="remember" type="checkbox" :disabled="busy" />记住账号</label>
          <p v-if="error" role="alert" class="error-message">{{ error }}</p>
          <button type="submit" class="primary-button" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
        </form>
        <details v-if="!android && !mobile" class="login-download" @toggle="toggleDownload">
          <summary>下载 Android 应用</summary>
          <AndroidDownloadQr v-if="downloadOpen" />
        </details>
        <footer class="login-mobile-risk">投资有风险，历史净值不代表未来收益。<br />本系统仅供个人记录与核验参考，不构成投资建议。</footer>
      </section>
    </div>
  </main>
</template>

<style scoped src="./session-entry.css"></style>
