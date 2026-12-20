<script setup lang="ts">
import '../features/settings/console.css'
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Ref } from 'vue'
import { ApiError } from '../api/client'
import { deleteAccount, disableAccount, enableAccount, issueAccount, issuePasswordReset, listAccounts,
  reissueAccount, saveAccountNote } from '../features/managed-accounts/contracts'
import type { AccountCounts, AccountFilters, AccountLink, ManagedAccount } from '../features/managed-accounts/contracts'
import { when } from '../features/settings/format'

const labels = { PENDING: '待激活', ACTIVE: '已激活', DISABLED: '已停用' }
const quickFilters = [
  { status: '', label: '总数' },
  { status: 'ACTIVE', label: labels.ACTIVE },
  { status: 'PENDING', label: labels.PENDING },
  { status: 'DISABLED', label: labels.DISABLED },
] as const
const accountErrors: Record<string, string> = {
  USERNAME_TAKEN: '该账号已被占用。',
  INVALID_USERNAME: '账号须以英文字母或数字开头，其余字符可使用英文字母、数字、点、下划线或连字符。',
  INVALID_NOTE: '备注最多 120 个字符，且不能包含控制字符。',
  ACCOUNT_NOT_PENDING: '该账号当前无法重新签发，请刷新后核对状态。',
  ACCOUNT_NOT_ACTIVE: '该账号当前无法签发密码重置链接，请刷新后核对状态。',
  ACCOUNT_NOT_DISABLED: '该账号当前并未停用，请刷新后核对状态。',
  ACCOUNT_NOT_FOUND: '未找到该账号，请刷新列表。',
  ACCOUNT_ADMIN_REQUIRED: '当前会话没有账号管理权限。',
  CONFIRMATION_MISMATCH: '输入的账号与待删除的账号不一致。',
  CSRF_FAILED: '操作验证已失效，请重新提交。',
}
const confirmationLabels = { reissue: '确认签发', reset: '确认签发', disable: '确认停用', delete: '确认彻底删除' }
type Operation = keyof typeof confirmationLabels
const username = ref('')
const note = ref('')
const deleteName = ref('')
const accounts = ref<ManagedAccount[]>([])
const accountCounts = ref<AccountCounts | null>(null)
const defaultFilters: AccountFilters = { query: '', status: '' }
const draftFilters = ref({ ...defaultFilters })
const filters = ref(defaultFilters)
const nextAfter = ref<number | null>(null)
const busy = ref(false)
const listError = ref('')
const operationError = ref('')
const notice = ref('')
const dialogNotice = ref('')
const issued = ref<{ result: AccountLink; kind: 'activate' | 'reset-password' } | null>(null)
const selected = ref<ManagedAccount | null>(null)
const confirmation = ref<Operation | null>(null)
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
const linkLabel = computed(() => issued.value?.kind === 'reset-password' ? '密码重置链接' : '激活链接')
const linkUrl = computed(() => issued.value
  ? new URL(`/${issued.value.kind}#token=${issued.value.result.token}`, window.location.origin).href : '')
const deleteMismatch = computed(() => deleteName.value !== selected.value?.username)
const lifecycleTime = (value: string) => when(value).slice(0, 16)
const inviteExpired = (value: string | null) => value !== null && Date.parse(value) <= now.value
const resetPending = (value: string | null) => value !== null && Date.parse(value) > now.value

function updateAccounts(rows: ManagedAccount[]) {
  const merged = new Map(accounts.value.map(row => [row.id, row]))
  for (const row of rows) merged.set(row.id, row)
  accounts.value = [...merged.values()].sort((a, b) => a.id - b.id)
}

function updateCounts(previous: ManagedAccount['status'] | null, current: ManagedAccount['status'] | null) {
  const counts = accountCounts.value
  if (!counts || previous === current) return
  if (previous) counts[previous] = Math.max(0, counts[previous] - 1)
  if (current) counts[current]++
  counts.total = Math.max(0, counts.total + Number(current !== null) - Number(previous !== null))
}

function updateAccount(row: ManagedAccount, previous: ManagedAccount | null) {
  updateCounts(previous?.status ?? null, row.status)
  const { query, status } = filters.value
  const term = query.toLowerCase()
  if ((!status || status === row.status)
    && (!term || row.username.toLowerCase().includes(term) || row.note.toLowerCase().includes(term))) {
    updateAccounts([row])
  } else {
    accounts.value = accounts.value.filter(account => account.id !== row.id)
  }
}

function resetDialog() {
  if (dialog.value?.open) return
  username.value = note.value = deleteName.value = ''
  copyStatus.value = operationError.value = dialogNotice.value = ''
  issued.value = selected.value = confirmation.value = null
}

async function showDialog(account: ManagedAccount | null) {
  if (busy.value || dialog.value?.open) return
  resetDialog()
  selected.value = account
  note.value = account?.note ?? ''
  await nextTick()
  dialog.value?.showModal()
  if (account) safeAction.value?.focus()
  else usernameInput.value?.focus()
}

function closeDialog() {
  if (busy.value) return
  dialog.value?.close()
  resetDialog()
}

function dismissBackdrop(event: MouseEvent) {
  if (issued.value !== null) return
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
    accountCounts.value = page.counts
  }, listError, '账号列表读取失败，请重试。')
}

function searchAccounts() {
  const query = draftFilters.value.query.trim()
  void loadAccounts(null, { ...draftFilters.value, query })
}

function quickFilter(status: AccountFilters['status']) {
  draftFilters.value.status = status
  searchAccounts()
}

async function resetFilters() {
  draftFilters.value = { ...defaultFilters }
  await loadAccounts(null, defaultFilters)
  await nextTick()
  accountSearch.value?.focus()
}

async function showLink(issue: () => Promise<AccountLink>, kind: 'activate' | 'reset-password') {
  const result = await issue()
  if (disposed) return
  updateAccount(result.account, selected.value)
  issued.value = { result, kind }
  await nextTick()
  linkInput.value?.focus()
}

function openAccount() {
  const entered = username.value.trim()
  if (!entered) return
  return run(() => showLink(() => issueAccount(entered, note.value.trim()), 'activate'), operationError,
    '开通结果暂时无法确认。请刷新列表并核对后重试。')
}

async function confirm(operation: Operation | null) {
  operationError.value = dialogNotice.value = deleteName.value = ''
  confirmation.value = operation
  await nextTick()
  safeAction.value?.focus()
}

function saveNote() {
  const previous = selected.value
  if (!previous || note.value.trim() === previous.note) return
  return run(async () => {
    dialogNotice.value = ''
    const account = await saveAccountNote(previous.id, note.value.trim())
    if (disposed) return
    updateAccount(account, previous)
    selected.value = account
    note.value = account.note
    dialogNotice.value = '备注已保存。'
  }, operationError, '保存备注失败，请刷新列表并核对后重试。')
}

function enableSelected() {
  const previous = selected.value
  if (previous?.status !== 'DISABLED') return
  return run(async () => {
    dialogNotice.value = ''
    const account = await enableAccount(previous.id)
    if (disposed) return
    updateAccount(account, previous)
    selected.value = account
    dialogNotice.value = '账号已重新启用。可签发密码重置链接，供用户设置新密码。'
    await nextTick()
    safeAction.value?.focus()
  }, operationError, '启用结果暂时无法确认。请刷新列表并核对后重试。')
}

async function performOperation() {
  const previous = selected.value
  if (!previous || !confirmation.value) return
  const { id, username } = previous
  const operation = confirmation.value
  const failure = '操作结果暂时无法确认。请刷新列表并核对后重试。'
  if (operation === 'reissue') return run(() => showLink(() => reissueAccount(id), 'activate'), operationError, failure)
  if (operation === 'reset') return run(() => showLink(() => issuePasswordReset(id), 'reset-password'), operationError, failure)
  if (operation === 'delete' && (previous.status !== 'DISABLED' || deleteMismatch.value)) return
  await run(async () => {
    if (operation === 'delete') {
      await deleteAccount(id, deleteName.value)
      if (disposed) return
      accounts.value = accounts.value.filter(account => account.id !== id)
      updateCounts(previous.status, null)
      notice.value = `账号 ${username} 已彻底删除。`
    } else {
      const account = await disableAccount(id)
      if (disposed) return
      updateAccount(account, previous)
      notice.value = `账号 ${username} 已停用。`
    }
  }, operationError, failure)
  if (notice.value) {
    closeDialog()
    await nextTick()
    accountSearch.value?.focus()
  }
}

async function copyLink() {
  const current = issued.value
  if (!current) return
  try {
    await navigator.clipboard.writeText(linkUrl.value)
    if (current === issued.value) copyStatus.value = `${linkLabel.value}已复制。`
  } catch {
    if (current !== issued.value) return
    linkInput.value?.focus()
    linkInput.value?.select()
    copyStatus.value = `请复制已选中的${linkLabel.value}。`
  }
}

onMounted(() => {
  clock = setInterval(() => { now.value = Date.now() }, 30_000)
  void loadAccounts()
})
onBeforeUnmount(() => { clearInterval(clock); disposed = true; issued.value = null })
</script>

<template>
  <div class="account-admin ops-console">
    <h1 class="sr-only">账号管理</h1>
    <section v-if="accountCounts" class="account-summary" aria-label="账号总数与状态快捷筛选">
      <div class="stat-tiles" role="group" aria-label="快速筛选">
        <button v-for="{ status, label } in quickFilters" :key="status" type="button"
          :disabled="busy" :aria-pressed="draftFilters.status === status" @click="quickFilter(status)">
          <span class="stat-label">{{ label }}</span>
          <span class="stat-value">{{ accountCounts[status || 'total'] }}</span>
        </button>
      </div>
    </section>
    <section class="account-list bento-card" aria-label="投资账号列表">
      <form class="list-tools" aria-label="筛选投资账号" @submit.prevent="searchAccounts">
        <div class="list-filters">
          <input ref="accountSearch" v-model="draftFilters.query" type="search" aria-label="搜索账号或备注" placeholder="搜索账号或备注"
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
      <p v-if="listError" role="alert" class="error-message">{{ listError }}
        <span v-if="accounts.length" class="stale-list">上次结果 · 可能与当前筛选不符</span>
      </p>
      <p v-if="notice" role="status" class="status-note">{{ notice }}</p>
      <p v-if="busy && !accountCounts" role="status">正在读取账号…</p>
      <div v-else-if="accountCounts && !accounts.length" class="account-empty">
        <p class="status-note" role="status">{{ hasFilters ? '没有匹配的账号。' : '暂无投资账号。' }}</p>
        <button v-if="hasFilters" type="button" :disabled="busy" @click="resetFilters">重置筛选</button>
      </div>
      <div v-if="accounts.length" class="account-table">
      <table role="table">
        <thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">账号</th><th scope="col" role="columnheader">状态</th><th scope="col" role="columnheader">生命周期</th><th scope="col" role="columnheader">操作</th></tr></thead>
        <tbody role="rowgroup">
          <tr v-for="account in accounts" :key="account.id" role="row">
            <th scope="row" role="rowheader">
              <span :class="{ 'phone-username': /^\d{11}$/.test(account.username) }">{{ account.username }}</span>
              <span v-if="account.note" class="account-note">{{ account.note }}</span>
            </th>
            <td role="cell">
              <div class="row-status">
                <span class="status-badge" :data-state="account.status">{{ labels[account.status] }}</span>
                <span class="status-badge row-hint">{{ account.has_asset_data ? '有资产记录' : '空账号' }}</span>
                <span v-if="account.status === 'PENDING' && inviteExpired(account.invite_expires_at)"
                  class="status-badge row-hint expired">激活链接已过期</span>
                <span v-if="account.status === 'ACTIVE' && resetPending(account.reset_expires_at)"
                  class="status-badge row-hint">重置链接有效</span>
              </div>
            </td>
            <td role="cell">
              <dl class="lifecycle" aria-label="生命周期（北京时间）">
                <div><dt>创建时间</dt><dd>
                  <time v-if="account.created_at" :datetime="account.created_at" :title="when(account.created_at)">{{ lifecycleTime(account.created_at) }}</time>
                  <template v-else>—</template>
                </dd></div>
                <div><dt>最近登录</dt><dd>
                  <time v-if="account.last_login_at" :datetime="account.last_login_at" :title="when(account.last_login_at)">{{ lifecycleTime(account.last_login_at) }}</time>
                  <template v-else>—</template>
                </dd></div>
                <div v-if="account.status === 'PENDING'">
                  <dt>链接到期</dt>
                  <dd><time v-if="account.invite_expires_at" :datetime="account.invite_expires_at" :title="when(account.invite_expires_at)">{{ lifecycleTime(account.invite_expires_at) }}</time>
                    <template v-else>—</template>
                  </dd>
                </div>
              </dl>
            </td>
            <td class="account-action" role="cell">
              <button type="button" :aria-label="`管理 ${account.username}`"
                aria-haspopup="dialog" :disabled="busy" @click="showDialog(account)">管理</button>
            </td>
          </tr>
        </tbody>
      </table>
      </div>
      <button v-if="nextAfter !== null" class="load-more" type="button" :disabled="busy" @click="loadAccounts(nextAfter)">载入更多</button>
    </section>
    <dialog ref="dialog" :aria-label="issued ? linkLabel + '已签发' : selected ? '管理账号 · ' + selected.username : '开通账号'" @close="resetDialog"
      @cancel="busy && $event.preventDefault()" @click.self="dismissBackdrop">
      <template v-if="issued">
        <h2>{{ linkLabel }}已签发</h2>
        <p>请私下交给 <strong>{{ issued.result.account.username }}</strong>。关闭后无法再次查看这条链接。</p>
        <label for="account-link">{{ linkLabel }}
          <input id="account-link" ref="linkInput" :value="linkUrl" type="text" readonly autocomplete="off" />
        </label>
        <p>仅可使用一次，有效期至 <time :datetime="issued.result.expires_at">{{ when(issued.result.expires_at) }}</time>。</p>
        <p v-if="issued.kind === 'reset-password'">用户完成密码重置后，旧会话将失效。</p>
        <p v-if="copyStatus" role="status">{{ copyStatus }}</p>
        <div class="actions">
          <button type="button" class="action-primary" @click="copyLink">复制链接</button>
          <button type="button" @click="closeDialog">完成</button>
        </div>
      </template>
      <template v-else-if="selected">
        <div class="account-identity"><strong>{{ selected.username }}</strong>
          <span class="status-badge" :data-state="selected.status">{{ labels[selected.status] }}</span>
        </div>
        <form v-if="confirmation" class="dialog-form" @submit.prevent="performOperation">
          <p v-if="confirmation === 'reissue'">重新签发后，原激活链接立即失效。</p>
          <p v-else-if="confirmation === 'reset'">签发后，之前的密码重置链接立即失效。用户完成密码重置后，旧会话将失效。</p>
          <p v-else-if="confirmation === 'disable'">停用后，该账号无法登录，现有会话失效。历史数据会保留。</p>
          <div v-else class="danger-zone">
            <p id="delete-warning">此操作将永久清除该账号的全部金融数据，包括持仓、现金、定投和历史记录，且无法恢复。</p>
            <label for="delete-account-name">输入完整账号以确认删除
              <input id="delete-account-name" v-model="deleteName" type="text" autocomplete="off" autocapitalize="none"
                spellcheck="false" required :disabled="busy" :aria-invalid="Boolean(deleteName && deleteMismatch)"
                aria-describedby="delete-warning" />
            </label>
            <p v-if="deleteName && deleteMismatch" class="error-message">输入的账号与待删除的账号不一致。</p>
          </div>
          <div class="actions">
            <button ref="safeAction" type="button" :disabled="busy" @click="confirm(null)">返回</button>
            <button type="submit" :class="confirmation === 'disable' || confirmation === 'delete' ? 'danger-action' : 'action-primary'"
              :disabled="busy || (confirmation === 'delete' && deleteMismatch)">
              {{ busy ? '正在处理…' : confirmationLabels[confirmation] }}
            </button>
          </div>
        </form>
        <template v-else>
          <form class="note-form" @submit.prevent="saveNote">
            <label for="edit-account-note">备注
              <input id="edit-account-note" v-model="note" type="text" maxlength="120" autocomplete="off" :disabled="busy" />
            </label>
            <button type="submit" :disabled="busy || note.trim() === selected.note">保存备注</button>
          </form>
          <p v-if="dialogNotice" role="status">{{ dialogNotice }}</p>
          <template v-if="selected.status === 'DISABLED'">
            <p>重新启用后，可签发密码重置链接，供用户设置新密码。</p>
            <div class="danger-zone">
              <button class="danger-action" type="button" :disabled="busy" @click="confirm('delete')">彻底删除账号</button>
            </div>
          </template>
          <div class="actions">
            <button v-if="selected.status === 'PENDING'" type="button" :disabled="busy"
              @click="confirm('reissue')">重新签发激活链接</button>
            <button v-else-if="selected.status === 'ACTIVE'" type="button" :disabled="busy"
              @click="confirm('reset')">签发密码重置链接</button>
            <button v-else class="action-primary" type="button" :disabled="busy" @click="enableSelected">重新启用账号</button>
            <button v-if="selected.status !== 'DISABLED'" class="danger-action" type="button" :disabled="busy"
              @click="confirm('disable')">停用账号</button>
            <button ref="safeAction" type="button" :disabled="busy" @click="closeDialog">关闭</button>
          </div>
        </template>
        <p v-if="operationError" role="alert" class="error-message">{{ operationError }}</p>
      </template>
      <form v-else class="open-account" @submit.prevent="openAccount">
        <label for="managed-username">账号
          <input id="managed-username" ref="usernameInput" v-model="username" type="text" name="username" maxlength="150"
            placeholder="例如：alice_01（英文字母或数字开头）"
            autocapitalize="none" autocomplete="off" spellcheck="false" required :disabled="busy" />
        </label>
        <label for="open-account-note">备注（可选）
          <input id="open-account-note" v-model="note" type="text" maxlength="120" autocomplete="off" :disabled="busy" />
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
.account-admin { display: grid; gap: 10px; width: 100%; min-width: 0; }
.sr-only { position: absolute; width: 1px; height: 1px; margin: -1px; overflow: hidden; clip-path: inset(50%); }
h1, h2, p { margin: 0; }
h2 { font-size: 18px; overflow-wrap: anywhere; }

.account-summary .stat-tiles { display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0;background:var(--pam-surface);border:1px solid var(--pam-border-soft);border-radius:8px;overflow:hidden; }
.stat-tiles > button { border:0;border-radius:0;display:flex;gap:14px;align-items:center;justify-content:center;background:transparent;padding:12px 4px;min-width:0; }
.stat-tiles > button + button { border-left:1px solid var(--pam-border-soft); }
.stat-tiles > button:hover:not(:disabled) { background: var(--pam-paper); }
.stat-tiles > button[aria-pressed="true"] { color:var(--pam-link);background:var(--pam-accent-soft);box-shadow:inset 0 -3px var(--pam-accent); }
.account-admin button:not(.stat-tiles > button) { border-radius: var(--pam-pill-radius); }
.stat-tiles > button:focus-visible { outline-offset: -2px; }
.account-summary .stat-value { font: 650 25px/1.2 var(--pam-numeric-font); font-variant-numeric: tabular-nums; }
.account-list, .open-account, .dialog-form { display: grid; gap: 12px; min-width: 0; }
.account-list { padding: clamp(12px, 2vw, 20px); }
.list-tools, .list-filters, .list-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.list-tools { justify-content: space-between; column-gap: 16px; }
.list-filters { flex: 1 1 390px; min-width: 0; }
.list-actions { justify-content: flex-end; margin-left: auto; }
.actions { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; }
label { display: grid; gap: 6px; font-size: 13px; font-weight: 600; }
input, select { width: 100%; min-width: 0; min-height: 38px; padding: 8px 10px; color: inherit; background: var(--pam-surface);
  border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); font: inherit; }
.list-tools :is(input, select, button) { min-height: 36px; padding: 5px 10px; font-size: 12px; }
:is(input, select):focus { border-color: var(--pam-focus); outline: 1px solid var(--pam-focus); outline-offset: 0; }
.list-filters input { flex: 1 1 125px; min-width: 100px; max-width: 320px; }
.list-filters select { width: auto; }
.danger-action, .danger-action:hover:not(:disabled) { color: var(--pam-danger); border-color: var(--pam-danger-border); }
.danger-action:hover:not(:disabled) { background: var(--pam-danger-soft); }
.account-empty { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; padding: 16px; }
.account-empty button { background: transparent; color: var(--pam-link); padding: 5px 9px; font-size: 12px; }
.account-table { min-width: 0; overflow-x: auto; }
table { margin: 0; width: 100%; }
thead th { border-top: 0; background: var(--pam-paper); }
tbody tr:last-child > * { border-bottom: 0; }
thead th, .status-badge, td button { white-space: nowrap; }
th:last-child, td:last-child { text-align: right; }
tbody th { font-weight: 600; overflow-wrap: anywhere; }
.phone-username { white-space: nowrap; }
.account-note { display: block; margin-top: 3px; color: var(--pam-muted); font-size: 12px; font-weight: 400; }
.row-status { display: grid; justify-items: start; gap: 4px; }
.row-hint { background: var(--pam-paper); color: var(--pam-muted); font-size: 11px; }
.row-hint.expired { color: var(--pam-danger); }
.lifecycle { display: grid; gap: 3px; margin: 0; font-size: 12px; }
.lifecycle > div { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0 8px; }
.lifecycle dt { color: var(--pam-muted); min-width: 5em; }
.lifecycle dd { margin: 0; font-variant-numeric: tabular-nums; }
.lifecycle time { white-space: nowrap; }
.status-note, dialog p:not(.error-message) { font-size: 13px; color: var(--pam-muted); overflow-wrap: anywhere; }
.status-badge { border-radius: var(--pam-pill-radius); }
.status-badge[data-state="ACTIVE"] { background: var(--pam-success-soft); color: var(--pam-success); border-color: var(--pam-success-border); }
.status-badge[data-state="PENDING"] { background: var(--pam-warning-soft); color: var(--pam-warning); border-color: var(--pam-warning-border); }
.status-badge[data-state="DISABLED"] { background: var(--pam-paper); color: var(--pam-muted); border-color: var(--pam-border); }
.load-more { justify-self: start; }
dialog { width: min(460px, calc(100% - 24px)); max-height: calc(100% - 24px); padding: clamp(16px, 4vw, 24px);
  color: var(--pam-text); background: var(--pam-surface-solid, var(--pam-surface)); border: 1px solid var(--pam-border-soft);
  border-radius: var(--pam-radius); box-shadow: var(--pam-dialog-shadow); }
dialog[open] { display: grid; gap: 14px; }
.account-identity { display: flex; align-items: center; gap: 8px; }
.account-identity strong { min-width: 0; overflow-wrap: anywhere; }
dialog input[readonly] { background: var(--pam-paper); }
dialog time { font-variant-numeric: tabular-nums; }
dialog .actions { margin-top: 4px; padding-top: 12px; border-top: 1px solid var(--pam-border-soft); }
.note-form { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 8px; }
.note-form button { min-height: 38px; }
.danger-zone { display: grid; justify-items: start; gap: 8px; padding: 10px 12px;
  border: 1px solid var(--pam-danger-border); border-radius: var(--pam-control-radius); }
.danger-zone label { width: 100%; }
@media (max-width: 650px) {
  .account-admin { gap: 10px; }

  .stat-tiles > button { display: grid; justify-items: center; gap: 2px; padding: 6px 0; text-align: center; background: transparent; border-color: transparent; box-shadow: none; }
  .stat-tiles > button[aria-pressed=true] { background: var(--pam-accent-soft); }
  .account-summary .stat-label { font-size: 12px; }
  #main-content .account-summary .stat-value { font-size: 18px; }
  .account-admin .list-tools :is(input,select,button), .account-admin .account-action button { min-height: 44px; }
  .list-filters { display: grid; grid-template-columns: minmax(0, 1fr) auto; flex-basis: 100%; }
  .list-filters input, .list-filters select { width: 100%; max-width: none; min-width: 0; }
  .account-table { overflow: visible; border: 0; background: none; }
  table { display: block; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  tbody { display: grid; gap: 10px; }
  tbody tr {
    display: grid;
    gap: 8px;
    padding: 12px;
    border: 1px solid var(--pam-border-soft);
    border-radius: var(--pam-control-radius);
  }
  tbody :is(th, td) { min-width: 0; padding: 0; border: 0; }
  .row-status { display: flex; flex-wrap: wrap; align-items: center; }
  .lifecycle { padding-top: 8px; border-top: 1px solid var(--pam-border-soft); }
  tbody tr { grid-template-columns:minmax(0,1fr) auto; }
  tbody td:has(.lifecycle) { grid-column:1/-1; }
  .account-action { grid-area:1/2/3/3;align-self:center; }
  .account-action button { min-height: 36px; }
}
.stale-list { display: inline-block; padding: 2px 8px; border: 1px solid currentColor; border-radius: var(--pam-pill-radius); font-size: 12px; }

@media(min-width:651px){
  .account-list {padding:12px 14px;gap:8px;}
  .list-tools :is(input,select,button), .account-action button { min-height:34px; padding-block:4px; }
  .account-table :is(th,td) {font-size:13px;}
}
</style>
