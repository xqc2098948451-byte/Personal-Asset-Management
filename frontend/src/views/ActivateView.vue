<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '../api/client'
import { activateAccount } from '../features/managed-accounts/contracts'

const props = defineProps<{ token: string | null; clearActivationToken: () => void }>()
const password = ref('')
const confirmation = ref('')
const busy = ref(false)
const activated = ref(false)
const error = ref('')
const invalidLink = '激活链接无效或已过期。请向管理员索取新的激活链接。'
const passwordGuidance = '请使用至少 12 个字符，并避开常见密码、纯数字和与用户名相似的密码。'

watch(() => props.token, token => {
  if (!token) return
  password.value = confirmation.value = error.value = ''
  activated.value = false
})

async function activate() {
  const token = props.token
  if (busy.value || !token) return
  if (password.value !== confirmation.value) {
    error.value = '两次输入的密码不同，请核对。'
    return
  }
  busy.value = true
  error.value = ''
  try {
    await activateAccount(token, password.value)
    if (token !== props.token) return
    activated.value = true
    props.clearActivationToken()
  } catch (cause) {
    if (token !== props.token) return
    if (cause instanceof ApiError && (cause.status === 404 || cause.code === 'ACTIVATION_INVALID')) {
      error.value = invalidLink
      props.clearActivationToken()
    } else {
      error.value = cause instanceof ApiError && cause.code === 'PASSWORD_POLICY' ? passwordGuidance
        : cause instanceof ApiError && cause.code === 'CSRF_FAILED' ? '激活验证已失效，请重新提交。'
        : '暂时无法激活，请稍后重试。'
    }
  } finally {
    password.value = confirmation.value = ''
    busy.value = false
  }
}
</script>

<template>
  <main class="login-entry">
    <section aria-labelledby="activation-title">
      <h1 id="activation-title">激活账号</h1>
      <p v-if="activated" role="status">账号已激活，可以使用刚设置的密码登录。</p>
      <form v-else-if="token" @submit.prevent="activate">
        <label for="activation-password">新密码
          <input id="activation-password" v-model="password" type="password" name="password"
            autocomplete="new-password" minlength="12" maxlength="1024" required :disabled="busy" />
        </label>
        <label for="activation-confirmation">确认新密码
          <input id="activation-confirmation" v-model="confirmation" type="password" name="password-confirmation"
            autocomplete="new-password" minlength="12" maxlength="1024" required :disabled="busy" />
        </label>
        <p v-if="error" role="alert" class="error-message">{{ error }}</p>
        <button type="submit" class="primary-button" :disabled="busy">{{ busy ? '正在激活…' : '激活账号' }}</button>
      </form>
      <p v-else role="alert" class="error-message">{{ error || invalidLink }}</p>
      <RouterLink v-if="activated || !token" :to="{ name: 'login' }" class="login-link">前往登录</RouterLink>
    </section>
  </main>
</template>

<style scoped src="./session-entry.css"></style>
<style scoped>
.login-link { display: inline-block; color: var(--pam-link); margin-top: 8px; }
</style>
