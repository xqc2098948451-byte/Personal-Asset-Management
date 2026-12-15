<script setup lang="ts">
import BrandMark from '../components/BrandMark.vue'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '../api/client'
import { activateAccount, resetPassword } from '../features/managed-accounts/contracts'
const showConfirmation = ref(false)
const showPassword = ref(false)

const props = defineProps<{ token: string | null; clearToken: () => void; reset?: boolean }>()
const password = ref('')
const confirmation = ref('')
const busy = ref(false)
const completed = ref(false)
const error = ref('')
const title = computed(() => props.reset ? '重置密码' : '激活账号')
const action = computed(() => props.reset ? '重置' : '激活')
const linkLabel = computed(() => props.reset ? '密码重置链接' : '激活链接')
const invalidLink = computed(() => `${linkLabel.value}无效或已过期。请向管理员索取新的${linkLabel.value}。`)
const passwordGuidance = '请使用至少 12 个字符，并避开常见密码、纯数字和与账号相似的密码。'

watch(() => props.token, token => {
  if (!token) return
  showPassword.value = showConfirmation.value = false
  password.value = confirmation.value = error.value = ''
  completed.value = false
})

async function submitPassword() {
  const token = props.token
  if (busy.value || !token) return
  if (password.value !== confirmation.value) {
    error.value = '两次输入的密码不同，请核对。'
    return
  }
  const length = [...password.value].length
  if (length < 12 || length > 1024) {
    error.value = '请输入 12 至 1024 个字符的密码。'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const submit = props.reset ? resetPassword : activateAccount
    await submit(token, password.value)
    if (token !== props.token) return
    completed.value = true
    props.clearToken()
  } catch (cause) {
    if (token !== props.token) return
    const invalidCode = props.reset ? 'RESET_INVALID' : 'ACTIVATION_INVALID'
    if (cause instanceof ApiError && (cause.status === 404 || cause.code === invalidCode)) {
      error.value = invalidLink.value
      props.clearToken()
    } else {
      error.value = cause instanceof ApiError && cause.code === 'PASSWORD_POLICY' ? passwordGuidance
        : cause instanceof ApiError && cause.code === 'CSRF_FAILED' ? `${action.value}验证已失效，请重新提交。`
        : `暂时无法${action.value}，请稍后重试。`
    }
  } finally {
    showPassword.value = showConfirmation.value = false
    password.value = confirmation.value = ''
    busy.value = false
  }
}
</script>

<template>
  <main class="login-entry password-entry">
    <section class="login-card bento-card" aria-labelledby="password-entry-title">
      <span class="brand-mark login-mark" aria-hidden="true"><BrandMark :size="32" /></span>
      <h1 id="password-entry-title">{{ title }}</h1>
      <p v-if="completed" role="status">{{ reset ? '密码已重置，可以使用新密码登录。' : '账号已激活，可以使用刚设置的密码登录。' }}</p>
      <form v-else-if="token" @submit.prevent="submitPassword">
        <div class="password-field">
          <label for="entry-password">新密码</label>
          <input id="entry-password" v-model="password" :type="showPassword ? 'text' : 'password'" name="password"
            autocomplete="new-password" minlength="12" maxlength="1024" required :disabled="busy" />
          <button type="button" :disabled="busy" aria-controls="entry-password" :aria-label="showPassword ? '隐藏新密码' : '显示新密码'"
            @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
        </div>
        <div class="password-field">
          <label for="entry-confirmation">确认新密码</label>
          <input id="entry-confirmation" v-model="confirmation" :type="showConfirmation ? 'text' : 'password'" name="password-confirmation"
            autocomplete="new-password" minlength="12" maxlength="1024" required :disabled="busy" />
          <button type="button" :disabled="busy" aria-controls="entry-confirmation" :aria-label="showConfirmation ? '隐藏确认新密码' : '显示确认新密码'"
            @click="showConfirmation = !showConfirmation">{{ showConfirmation ? '隐藏' : '显示' }}</button>
        </div>
        <p v-if="error" role="alert" class="error-message">{{ error }}</p>
        <button type="submit" class="primary-button" :disabled="busy">{{ busy ? `正在${action}…` : title }}</button>
      </form>
      <p v-else role="alert" class="error-message">{{ error || invalidLink }}</p>
      <RouterLink v-if="completed || !token" :to="{ name: 'login' }" class="login-link">前往登录</RouterLink>
    </section>
  </main>
</template>

<style scoped src="./session-entry.css"></style>
<style scoped>
.login-link { display: inline-flex; align-items: center; min-height: 40px; margin-top: 8px; padding-inline: 14px; border-radius: var(--pam-pill-radius); background: var(--pam-accent-soft); color: var(--pam-link); text-decoration: none; }
.login-link:hover { text-decoration: underline; }
</style>
