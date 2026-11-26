<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Ref } from 'vue'
import { ApiError } from '../api/client'
import { disableAccount, issueAccount, listAccounts, reissueAccount } from '../features/managed-accounts/contracts'
import type { AccountFilters, AccountInvitation, ManagedAccount } from '../features/managed-accounts/contracts'
import { when } from '../features/settings/format'

const labels = { PENDING: '待激活', ACTIVE: '已激活', DISABLED: '已停用' }
const quickFilters = [
  { status: '', label: '总数' },
  { status: 'ACTIVE', label: labels.ACTIVE },
  { status: 'PENDING', label: labels.PENDING },
  { status: 'DISABLED', label: labels.DISABLED },
] as const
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
const allAccountStatuses = ref<Map<number, ManagedAccount['status']> | null>(null)
const defaultFilters: AccountFilters = { query: '', status: '' }
const draftFilters = ref({ ...defaultFilters })
const filters = ref(defaultFilters)
const loaded = ref(false)
const nextAfter = ref<number | null>(null)
const busy = ref(false)
const listError = ref('')
const operationError = ref('')
const notice = ref('')
const invite = ref<AccountInvitation | null>(null)
const selected = ref<ManagedAccount | null>(null)
const confirmation = ref<'reissue' | 'disable' | null>(null)
const dialog = ref<HTMLDialogElement | null>(null)
const accountSearch = ref<HTMLInputElement | null>(null)
const usernameInput = ref<HTMLInputElement | null>(null)
const linkInput = ref<HTMLInputElement | null>(null)
const safeAction = ref<HTMLButtonElement | null>(null)
const copyStatus = ref('')
const now = ref(Date.now())
let clock: ReturnType<typeof setInterval>
let disposed = false
const hasFilters = computed(() => Boolean(filters.value.query || filters.value.status))
const accountCounts = computed(() => {
  const counts = { ACTIVE: 0, PENDING: 0, DISABLED: 0 }
  for (const status of allAccountStatuses.value?.values() ?? []) counts[status]++
  return counts
})
const activationLink = computed(() => invite.value
  ? new URL(`/activate#token=${invite.value.token}`, window.location.origin).href : '')
const lifecycleTime = (value: string) => when(value).slice(0, 16)
const inviteExpired = (value: string | null) => value !== null && Date.parse(value) <= now.value

function updateAccounts(rows: ManagedAccount[]) {
  const merged = new Map(accounts.value.map(row => [row.id, row]))
  for (const row of rows) merged.set(row.id, row)
  accounts.value = [...merged.values()].sort((a, b) => a.id - b.id)
}

function updateAccount(row: ManagedAccount) {
  allAccountStatuses.value?.set(row.id, row.status)
  const { query, status } = filters.value
  if ((!query || row.username.toLowerCase().includes(query)) && (!status || status === row.status)) {
    updateAccounts([row])
  } else {
    accounts.value = accounts.value.filter(account => account.id !== row.id)
  }
}

function resetDialog() {
  if (dialog.value?.open) return
  username.value = copyStatus.value = operationError.value = ''
  invite.value = selected.value = confirmation.value = null
}

async function showDialog(account: ManagedAccount | null) {
  if (busy.value || dialog.value?.open) return
  resetDialog()
  selected.value = account
  await nextTick()
  dialog.value?.showModal()
  if (account) safeAction.value?.focus()
  else usernameInput.value?.focus()
}

function closeDialog() {
  if (!busy.value) dialog.value?.close()
}

function dismissBackdrop(event: MouseEvent) {
  const bounds = dialog.value?.getBoundingClientRect()
  if (bounds && (event.clientX < bounds.left || event.clientX > bounds.right
    || event.clientY < bounds.top || event.clientY > bounds.bottom)) closeDialog()
}

async function run(action: () => Promise<void>, error: Ref<string>, failure: string) {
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

function loadAccounts(after: number | null = null, target = filters.value) {
  return run(async () => {
    const page = await listAccounts(after, target)
    if (disposed) return
    if (after === null) {
      filters.value = target
      accounts.value = page.accounts
    } else updateAccounts(page.accounts)
    nextAfter.value = page.next_after
    loaded.value = true
    if (!target.query && !target.status) {
      if (after === null) {
        const statuses = new Map(page.accounts.map(account => [account.id, account.status]))
        let cursor = page.next_after
        // The list API exposes totals through pagination only.
        while (cursor !== null && !disposed) {
          const next = await listAccounts(cursor, target)
          for (const account of next.accounts) statuses.set(account.id, account.status)
          cursor = next.next_after
        }
        if (!disposed) allAccountStatuses.value = statuses
      } else {
        for (const account of page.accounts) allAccountStatuses.value?.set(account.id, account.status)
      }
    }
  }, listError, '账号列表读取失败，请重试。')
}

function searchAccounts() {
  const query = draftFilters.value.query.trim().toLowerCase()
  if (!/^[a-z0-9._-]{0,150}$/.test(query)) {
    listError.value = '搜索支持英文字母、数字、点、下划线和连字符。'
    return
  }
  void loadAccounts(null, { ...draftFilters.value, query })
}

function quickFilter(status: AccountFilters['status']) {
  draftFilters.value.status = status
  searchAccounts()
}

function resetFilters() {
  draftFilters.value = { ...defaultFilters }
  void loadAccounts(null, defaultFilters)
}

async function showInvitation(issue: () => Promise<AccountInvitation>) {
  const result = await issue()
  if (disposed) return
  updateAccount(result.account)
  invite.value = result
  await nextTick()
  linkInput.value?.focus()
}

function openAccount() {
  const entered = username.value.trim()
  if (!entered) return
  return run(() => showInvitation(() => issueAccount(entered)), operationError,
    '开通结果暂时无法确认。请刷新列表并核对后重试。')
}

async function confirm(operation: 'reissue' | 'disable' | null) {
  operationError.value = ''
  confirmation.value = operation
  await nextTick()
  safeAction.value?.focus()
}

async function performOperation() {
  const id = selected.value?.id
  if (!id) return
  if (confirmation.value === 'reissue') {
    return run(() => showInvitation(() => reissueAccount(id)), operationError,
      '签发结果暂时无法确认。请刷新列表并核对后重试。')
  }
  if (confirmation.value !== 'disable') return
  await run(async () => {
    const account = await disableAccount(id)
    if (disposed) return
    updateAccount(account)
    notice.value = `账号 ${account.username} 已停用。`
  }, operationError, '停用结果暂时无法确认。请刷新列表并核对后重试。')
  if (notice.value) {
    closeDialog()
    await nextTick()
    accountSearch.value?.focus()
  }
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

onMounted(() => {
  clock = setInterval(() => { now.value = Date.now() }, 30_000)
  void loadAccounts()
})
onBeforeUnmount(() => { clearInterval(clock); disposed = true; invite.value = null })
</script>

<template>
  <div class="account-admin">
    <header class="page-heading">
      <h1>账号管理</h1>
    </header>
    <section v-if="loaded" class="account-summary" aria-label="账号总数与状态快捷筛选">
      <div class="stat-tiles">
        <button v-for="{ status, label } in quickFilters" :key="status" type="button"
          :disabled="busy" :aria-pressed="draftFilters.status === status" @click="quickFilter(status)">
          <span class="stat-label">{{ label }}</span>
          <span class="stat-value">{{ allAccountStatuses ? (status ? accountCounts[status] : allAccountStatuses.size) : '—' }}</span>
        </button>
      </div>
    </section>
    <section class="account-list" aria-label="投资账号列表">
      <form class="list-tools" aria-label="筛选投资账号" @submit.prevent="searchAccounts">
        <div class="list-filters">
          <input ref="accountSearch" v-model="draftFilters.query" type="search" aria-label="搜索用户名" placeholder="搜索用户名"
            maxlength="150" autocomplete="off" :disabled="busy" />
          <button type="submit" :disabled="busy">查询</button>
          <select v-model="draftFilters.status" aria-label="账号状态" :disabled="busy" @change="searchAccounts">
            <option value="">全部状态</option>
            <option v-for="(label, status) in labels" :key="status" :value="status">{{ label }}</option>
          </select>
          <button type="button" :disabled="busy || !(hasFilters || draftFilters.query || draftFilters.status)"
            @click="resetFilters">重置</button>
        </div>
        <div class="list-actions">
          <button type="button" :disabled="busy" @click="loadAccounts()">刷新列表</button>
          <button type="button" class="action-primary" aria-haspopup="dialog" :disabled="busy" @click="showDialog(null)">开通账号</button>
        </div>
      </form>
      <p v-if="listError" role="alert" class="error-message">{{ listError }}</p>
      <p v-if="notice" role="status" class="status-note">{{ notice }}</p>
      <p v-if="busy && !loaded" role="status">正在读取账号…</p>
      <p v-else-if="loaded && !accounts.length" class="status-note">{{ hasFilters ? '没有匹配的账号。' : '暂无投资账号。' }}</p>
      <table v-if="accounts.length">
        <thead><tr><th scope="col">用户名</th><th scope="col">状态</th><th scope="col">生命周期</th><th scope="col">操作</th></tr></thead>
        <tbody>
          <tr v-for="account in accounts" :key="account.id">
            <th scope="row">{{ account.username }}</th>
            <td><span class="status-badge" :data-state="account.status">{{ labels[account.status] }}</span></td>
            <td>
              <dl class="lifecycle" aria-label="生命周期（北京时间）">
                <div><dt>创建时间</dt><dd>
                  <time v-if="account.created_at" :datetime="account.created_at" :title="when(account.created_at)">{{ lifecycleTime(account.created_at) }}</time>
                  <template v-else>—</template>
                </dd></div>
                <div><dt>最近登录</dt><dd>
                  <time v-if="account.last_login_at" :datetime="account.last_login_at" :title="when(account.last_login_at)">{{ lifecycleTime(account.last_login_at) }}</time>
                  <template v-else>—</template>
                </dd></div>
                <div v-if="account.status === 'PENDING'" :class="{ 'invite-expired': inviteExpired(account.invite_expires_at) }">
                  <dt>{{ inviteExpired(account.invite_expires_at) ? '链接已过期' : '链接到期' }}</dt>
                  <dd><time v-if="account.invite_expires_at" :datetime="account.invite_expires_at" :title="when(account.invite_expires_at)">{{ lifecycleTime(account.invite_expires_at) }}</time>
                    <template v-else>—</template>
                  </dd>
                </div>
              </dl>
            </td>
            <td>
              <button v-if="account.status !== 'DISABLED'" type="button" :aria-label="`管理 ${account.username}`"
                aria-haspopup="dialog" :disabled="busy" @click="showDialog(account)">管理</button>
              <span v-else class="status-note">—</span>
            </td>
          </tr>
        </tbody>
      </table>
      <button v-if="nextAfter !== null" class="load-more" type="button" :disabled="busy" @click="loadAccounts(nextAfter)">载入更多</button>
    </section>
    <dialog ref="dialog" aria-labelledby="account-dialog-title" @close="resetDialog"
      @cancel="busy && $event.preventDefault()" @click.self="dismissBackdrop">
      <template v-if="invite">
        <h2 id="account-dialog-title">激活链接已签发</h2>
        <p>请私下交给 <strong>{{ invite.account.username }}</strong>。关闭后无法再次查看这条链接。</p>
        <label for="activation-link">激活链接
          <input id="activation-link" ref="linkInput" :value="activationLink" type="text" readonly autocomplete="off" />
        </label>
        <p>仅可使用一次，有效期至 <time :datetime="invite.expires_at">{{ when(invite.expires_at) }}</time>。</p>
        <p v-if="copyStatus" role="status">{{ copyStatus }}</p>
        <div class="actions">
          <button type="button" class="action-primary" @click="copyLink">复制链接</button>
          <button type="button" @click="closeDialog">完成</button>
        </div>
      </template>
      <template v-else-if="selected">
        <h2 id="account-dialog-title">{{ selected.username }}</h2>
        <span class="status-badge" :data-state="selected.status">{{ labels[selected.status] }}</span>
        <p v-if="confirmation === 'reissue'">重新签发后，原激活链接立即失效。</p>
        <p v-if="confirmation === 'disable'">停用后，该账号无法登录，现有会话失效。历史数据会保留。</p>
        <p v-if="operationError" role="alert" class="error-message">{{ operationError }}</p>
        <div class="actions" v-if="confirmation">
          <button ref="safeAction" type="button" :disabled="busy" @click="confirm(null)">返回</button>
          <button type="button" :class="confirmation === 'disable' ? 'danger-action' : 'action-primary'"
            :disabled="busy" @click="performOperation">
            {{ busy ? '正在处理…' : confirmation === 'disable' ? '确认停用' : '确认签发' }}
          </button>
        </div>
        <div class="actions" v-else>
          <button v-if="selected.status === 'PENDING'" type="button" @click="confirm('reissue')">重新签发</button>
          <button class="danger-action" type="button" @click="confirm('disable')">停用账号</button>
          <button ref="safeAction" type="button" @click="closeDialog">取消</button>
        </div>
      </template>
      <form v-else class="open-account" @submit.prevent="openAccount">
        <h2 id="account-dialog-title">开通投资账号</h2>
        <label for="managed-username">用户名
          <input id="managed-username" ref="usernameInput" v-model="username" type="text" name="username" maxlength="150"
            placeholder="例如：alice_01（英文字母或数字开头）"
            autocapitalize="none" autocomplete="off" spellcheck="false" required :disabled="busy" />
        </label>
        <p>用户通过激活链接自行设置密码。</p>
        <p v-if="operationError" role="alert" class="error-message">{{ operationError }}</p>
        <div class="actions">
          <button type="button" :disabled="busy" @click="closeDialog">取消</button>
          <button class="action-primary" type="submit" :disabled="busy || !username.trim()">
            {{ busy ? '正在签发…' : '签发激活链接' }}
          </button>
        </div>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
.account-admin { display: grid; gap: 20px; width: 100%; min-width: 0; }
h1, h2, p { margin: 0; }
h1 { font-size: 24px; }
h2 { font-size: 18px; overflow-wrap: anywhere; }
.stat-tiles > button { min-width: 0; padding: 10px clamp(6px, 1.6vw, 20px); border: 0; text-align: left; }
.stat-tiles > button + button { border-left: 1px solid var(--pam-border); }
.stat-tiles > button:hover:not(:disabled) { background: var(--pam-paper); }
.stat-tiles > button[aria-pressed="true"] { background: var(--pam-paper); box-shadow: inset 0 -2px var(--pam-sage); }
.stat-tiles > button:focus-visible { outline-offset: -2px; }
.account-summary .stat-value { font: 650 25px/1.2 var(--pam-numeric-font); font-variant-numeric: tabular-nums; }
.account-list, .open-account { display: grid; gap: 12px; }
.list-tools, .list-filters, .list-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.list-tools { justify-content: space-between; column-gap: 16px; }
.list-filters { flex: 1 1 390px; min-width: 0; }
.list-actions { justify-content: flex-end; margin-left: auto; }
.actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
label { display: grid; gap: 6px; font-size: 13px; font-weight: 600; }
input, select { width: 100%; min-width: 0; min-height: 38px; padding: 8px 10px; color: inherit; background: var(--pam-surface);
  border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); font: inherit; }
.list-tools :is(input, select, button) { height: 32px; min-height: 32px; padding: 4px 8px; font-size: 12px; }
:is(input, select):is(:focus, :focus-visible) { border-color: var(--pam-ink); }
.list-filters input { flex: 1 1 125px; min-width: 100px; max-width: 320px; }
.list-filters select { width: auto; }
.list-tools .action-primary:hover:not(:disabled) { background: var(--pam-ink); border-color: var(--pam-ink); }
.danger-action, .danger-action:hover:not(:disabled) { color: var(--pam-danger); border-color: var(--pam-danger-border); }
.danger-action:hover:not(:disabled) { background: var(--pam-danger-soft); }
table { margin: 0; width: 100%; }
thead th, .status-badge, td button { white-space: nowrap; }
th:last-child, td:last-child { text-align: right; }
tbody th { font-weight: 600; overflow-wrap: anywhere; }
.lifecycle { display: grid; gap: 3px; margin: 0; font-size: 12px; }
.lifecycle > div { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0 8px; }
.lifecycle dt { color: var(--pam-muted); min-width: 5em; }
.lifecycle dd { margin: 0; font-variant-numeric: tabular-nums; }
.invite-expired dt { color: var(--pam-danger); font-weight: 650; }
.status-note, dialog p:not(.error-message) { font-size: 13px; color: var(--pam-muted); overflow-wrap: anywhere; }
.status-badge[data-state="ACTIVE"] { background: var(--pam-success-soft); color: var(--pam-success); border-color: var(--pam-success-border); }
.status-badge[data-state="PENDING"] { background: var(--pam-warning-soft); color: var(--pam-warning); border-color: var(--pam-warning-border); }
.status-badge[data-state="DISABLED"] { background: var(--pam-paper); color: var(--pam-muted); border-color: var(--pam-border); }
.load-more { justify-self: start; }
dialog { width: min(460px, calc(100% - 24px)); max-height: calc(100% - 24px); padding: clamp(16px, 4vw, 24px);
  color: var(--pam-text); background: var(--pam-surface); border: 1px solid var(--pam-border-soft);
  border-top: 3px solid var(--pam-sage); border-radius: var(--pam-radius); box-shadow: var(--pam-dialog-shadow); }
dialog[open] { display: grid; gap: 14px; }
dialog::backdrop { background: var(--pam-backdrop); }
dialog > .status-badge { justify-self: start; }
dialog input[readonly] { background: var(--pam-paper); }
dialog time { font-variant-numeric: tabular-nums; }
dialog .actions { margin-top: 4px; padding-top: 12px; border-top: 1px solid var(--pam-border-soft); }
@media (max-width: 650px) {
  th, td { padding-inline: 5px; }
  td button { padding-inline: 8px; }
}
</style>
