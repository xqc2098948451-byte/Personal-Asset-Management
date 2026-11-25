<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError } from '../api/client'
import { disableAccount, issueAccount, listAccounts, reissueAccount } from '../features/managed-accounts/contracts'
import type { AccountInvitation, ManagedAccount } from '../features/managed-accounts/contracts'
import { when } from '../features/settings/format'

const labels = { PENDING: '待激活', ACTIVE: '已激活', DISABLED: '已停用' }
const accountErrors: Record<string, string> = {
  USERNAME_TAKEN: '该用户名已被占用。',
  INVALID_USERNAME: '请以英文字母或数字开头，其余字符可使用英文字母、数字、点、下划线或连字符。',
  ACCOUNT_NOT_PENDING: '该账号当前无法重新签发，请刷新后核对状态。',
  ACCOUNT_NOT_FOUND: '未找到该账号，请刷新列表。',
  ACCOUNT_ADMIN_REQUIRED: '当前会话没有账号管理权限。',
  CSRF_FAILED: '操作验证已失效，请重新提交。',
}
const username = ref('')
const accounts = ref<ManagedAccount[]>([])
const loaded = ref(false)
const nextAfter = ref<number | null>(null)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const invite = ref<AccountInvitation | null>(null)
const pendingDisable = ref<number | null>(null)
const linkInput = ref<HTMLInputElement | null>(null)
const copyStatus = ref('')
let disposed = false
const activationLink = computed(() => invite.value
  ? new URL(`/activate#token=${invite.value.token}`, window.location.origin).href : '')

function updateAccounts(rows: ManagedAccount[]) {
  const merged = new Map(accounts.value.map(row => [row.id, row]))
  for (const row of rows) merged.set(row.id, row)
  accounts.value = [...merged.values()].sort((a, b) => a.id - b.id)
}

function clearInvite() {
  invite.value = null
  copyStatus.value = ''
}

async function run(action: () => Promise<void>, failure: string) {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try {
    await action()
  } catch (cause) {
    if (!disposed) error.value = (cause instanceof ApiError && accountErrors[cause.code]) || failure
  } finally {
    busy.value = false
  }
}

function loadAccounts(after: number | null = null) {
  return run(async () => {
    const page = await listAccounts(after)
    if (disposed) return
    if (after === null) accounts.value = page.accounts
    else updateAccounts(page.accounts)
    nextAfter.value = page.next_after
    loaded.value = true
  }, '账号列表读取失败，请重试。')
}

async function showInvitation(issue: () => Promise<AccountInvitation>) {
  clearInvite()
  const result = await issue()
  if (disposed) return
  updateAccounts([result.account])
  invite.value = result
  await nextTick()
  linkInput.value?.focus()
}

function openAccount() {
  const entered = username.value
  if (!entered) return
  return run(async () => {
    await showInvitation(() => issueAccount(entered))
    username.value = ''
  }, '开通结果暂时无法确认。请刷新列表并核对后重试。')
}

function reissue(id: number) {
  return run(() => showInvitation(() => reissueAccount(id)), '签发结果暂时无法确认。请刷新列表并核对后重试。')
}

function disable(id: number) {
  pendingDisable.value = null
  return run(async () => {
    if (invite.value?.account.id === id) clearInvite()
    const account = await disableAccount(id)
    if (disposed) return
    updateAccounts([account])
    notice.value = `账号 ${account.username} 已停用。`
  }, '停用结果暂时无法确认。请刷新列表并核对后重试。')
}

async function copyLink() {
  const current = invite.value
  try {
    await navigator.clipboard.writeText(activationLink.value)
    if (current === invite.value) copyStatus.value = '激活链接已复制。'
  } catch {
    if (current !== invite.value) return
    linkInput.value?.focus()
    linkInput.value?.select()
    copyStatus.value = '请复制已选中的激活链接。'
  }
}

onMounted(() => { void loadAccounts() })
onBeforeUnmount(() => { disposed = true; clearInvite() })
</script>

<template>
  <div class="account-admin">
    <h1>账号管理</h1>
    <section class="common-card" aria-labelledby="open-account-title">
      <h2 id="open-account-title">开通新账号</h2>
      <form class="open-account" @submit.prevent="openAccount">
        <label for="managed-username">用户名
          <input id="managed-username" v-model="username" type="text" name="username" maxlength="150"
            autocapitalize="none" autocomplete="off" spellcheck="false" required :disabled="busy" />
        </label>
        <button class="action-primary" type="submit" :disabled="busy">开通账号</button>
      </form>
      <div v-if="invite" class="invitation">
        <label for="activation-link">激活链接</label>
        <p>请将链接私下交给 {{ invite.account.username }}。链接仅在本次操作后显示，可使用一次。</p>
        <p>有效期至 <time :datetime="invite.expires_at">{{ when(invite.expires_at) }}</time>。</p>
        <input id="activation-link" ref="linkInput" :value="activationLink" type="text" readonly autocomplete="off" />
        <div class="actions">
          <button type="button" @click="copyLink">复制链接</button>
          <button type="button" @click="clearInvite">隐藏链接</button>
        </div>
        <p v-if="copyStatus" role="status">{{ copyStatus }}</p>
      </div>
    </section>
    <p v-if="error" role="alert" class="error-message">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <section class="common-card" aria-labelledby="account-list-title">
      <div class="list-heading">
        <h2 id="account-list-title">已开通账号</h2>
        <button type="button" :disabled="busy" @click="loadAccounts()">刷新列表</button>
      </div>
      <p v-if="busy && !loaded" role="status">正在读取账号…</p>
      <p v-else-if="loaded && !accounts.length" class="empty-list">暂无账号。</p>
      <div v-if="accounts.length" class="table-scroll">
        <table>
          <thead><tr><th scope="col">用户名</th><th scope="col">状态</th><th scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="account in accounts" :key="account.id">
              <th scope="row">{{ account.username }}</th>
              <td><span class="status-badge" :data-state="account.status">{{ labels[account.status] }}</span></td>
              <td>
                <template v-if="pendingDisable === account.id">
                  <p class="disable-explanation">停用将阻止该账号登录并撤销现有会话。</p>
                  <div class="actions">
                    <button class="danger-action" type="button" :disabled="busy" @click="disable(account.id)">确认停用</button>
                    <button type="button" @click="pendingDisable = null">取消</button>
                  </div>
                </template>
                <div v-else class="actions">
                  <button v-if="account.status === 'PENDING'" type="button" :disabled="busy" @click="reissue(account.id)">重新签发</button>
                  <button v-if="account.status !== 'DISABLED'" type="button" :disabled="busy" @click="pendingDisable = account.id">停用</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <button v-if="nextAfter !== null" class="load-more" type="button" :disabled="busy" @click="loadAccounts(nextAfter)">载入更多</button>
    </section>
  </div>
</template>

<style scoped>
.account-admin { display: grid; gap: 16px; width: min(100%, 860px); }
h1, h2, p { margin: 0; }
section { display: grid; gap: 14px; }
.open-account, .actions, .list-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.open-account { align-items: end; }
.open-account label { width: min(100%, 300px); }
.list-heading { justify-content: space-between; }
label { display: grid; gap: 4px; font-size: 13px; font-weight: 600; }
input { width: 100%; min-height: 36px; padding: 7px 9px; color: inherit; background: var(--pam-surface);
  border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); font-size: 14px; }
.action-primary { background: var(--pam-accent); border-color: var(--pam-accent); color: white; }
.action-primary:hover:not(:disabled) { background: var(--pam-link); color: white; }
.invitation { display: grid; gap: 8px; border: 1px solid var(--pam-accent-border); padding: 12px;
  border-radius: var(--pam-radius); background: var(--pam-accent-soft); }
.invitation p, .empty-list, .disable-explanation { font-size: 13px; color: var(--pam-muted); overflow-wrap: anywhere; }
.disable-explanation { margin-bottom: 6px; }
.actions button, .list-heading button, .load-more { padding: 6px 9px; }
.danger-action { color: var(--pam-danger); border-color: var(--pam-danger-border); }
table { margin: 0; }
thead th, .status-badge, td button { white-space: nowrap; }
tbody th { font-weight: 550; overflow-wrap: anywhere; }
.status-badge[data-state="ACTIVE"] { background: var(--pam-success-soft); color: var(--pam-success); border-color: var(--pam-success-border); }
.status-badge[data-state="PENDING"] { background: var(--pam-warning-soft); color: var(--pam-warning); border-color: var(--pam-warning-border); }
.load-more { justify-self: start; }
@media (max-width: 650px) {
  section { padding: 14px; }
  th, td { padding-inline: 6px; }
}
</style>
