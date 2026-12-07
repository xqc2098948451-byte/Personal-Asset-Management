<script setup lang="ts">
import { onMounted, onUnmounted, ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError } from '../api/client'
import AndroidDownloadQr from '../components/AndroidDownloadQr.vue'
import { isAndroid } from '../features/mobile/android'
import { nextRoute } from '../router/index'
const route = useRoute(), router = useRouter()
const username = ref(''), password = ref(''), busy = ref(false), error = ref('')
const android = isAndroid()
const viewport = window.matchMedia?.('(max-width: 650px)')
const mobile = ref(viewport?.matches ?? false)
const downloadOpen = ref(false)
const remember = ref(android)
const legacySavedLoginKey = 'pam.saved_login'
const savedUsernameKey = 'pam.saved_username'
const markGradient = useId()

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
        <p class="login-headline">理性配置<br />敬畏风险</p>
        <p class="login-subtitle">投资有风险，历史净值不代表未来收益；本系统估值与偏离度仅作个人记录与核验参考，不构成任何投资建议。</p>
        <p class="login-subtitle">市场波动与流动性风险始终存在，请结合自身风险承受能力与偿债周期独立决策。</p>
      </div>
    </div>
    <div class="login-mobile-hero">
      <svg class="login-wealth-mark" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient :id="markGradient" x1="0%" y1="100%" x2="100%" y2="0%">
            <stop stop-color="#2a66ff" />
            <stop offset=".75" stop-color="#20c9f3" />
            <stop offset="1" stop-color="#a5efff" />
          </linearGradient>
        </defs>
        <path :fill="`url(#${markGradient})`"
          d="M7 46 26 26 36 36 57 14V6L36 28 26 18 7 38ZM7 58h13V39L7 52Zm19 0h13V39l-3 3-10-10Zm18 0h13V20L44 34Z" />
      </svg>
      <p class="login-mobile-brand">个人资产管理</p>
      <p class="login-mobile-tagline">理性配置 · 敬畏风险</p>
    </div>
    <div class="login-form-area">
      <section class="login-card bento-card" :aria-labelledby="mobile ? 'login-mobile-title' : 'login-title'">
        <header class="login-card-header">
          <div class="login-lockup">
            <span class="brand-mark login-mark" aria-hidden="true">
              <svg class="brand-prism" viewBox="0 0 32 32" focusable="false">
                <path fill="#BCD0FF" d="M16 2 17 19 3 24Z" />
                <path fill="#7094F5" d="M16 2 29 24 17 19Z" />
                <path fill="#4268D7" d="M3 24 17 19 29 24 16 30Z" />
              </svg>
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
          <label for="password">密码<input id="password" v-model="password" name="password" type="password" autocomplete="current-password" maxlength="1024" required :disabled="busy" /></label>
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
