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
  <main class="login-entry">
    <section aria-labelledby="login-title">
      <h1 id="login-title">个人资产管理</h1>
      <p v-if="api.state.expired" role="status" class="session-message">登录已过期，请重新登录。当前未提交草稿保留在本页内存中。</p>
      <p v-else-if="route.query.unavailable" role="status" class="session-message">暂时无法验证登录状态，请稍后重试。</p>
      <form @submit.prevent="login">
        <label for="username">用户名<input id="username" v-model="username" name="username" autocomplete="username" maxlength="150" required :disabled="busy" /></label>
        <label for="password">密码<input id="password" v-model="password" name="password" type="password" autocomplete="current-password" maxlength="1024" required :disabled="busy" /></label>
        <p v-if="error" role="alert" class="error-message">{{ error }}</p>
        <button type="submit" class="primary-button" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
      </form>
    </section>
  </main>
</template>

<style scoped>
.login-entry {
  min-height: 100dvh;
  background: #fbfaf8;
  padding: calc(clamp(48px, 15vh, 150px) + 54px) 16px 20px;
  color: #242724;
  font: 14px/1.55 "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
}
.login-entry section { width: min(100%, 340px); margin-inline: auto; }
h1 { margin: 0 0 23px; font-size: 28px; line-height: 1.55; }
form { display: grid; gap: 16px; }
label { display: grid; gap: 5px; font-size: 12px; color: #5c615a; }
input { width: 100%; min-height: 35px; padding: 7px 8px; background: #fdfcfb; color: #242724; border: 1px solid #c9cdc5; border-radius: 4px; font-size: 14px; }
.primary-button { margin-top: 5px; padding: 7px 12px; background: #42594e; color: #fff; border: 1px solid #42594e; border-radius: 4px; }
.primary-button:hover:not(:disabled) { background: #35493f; }
@media (max-width: 650px) {
  .login-entry { padding-top: calc(clamp(48px, 15vh, 150px) + 44px); }
}
</style>
