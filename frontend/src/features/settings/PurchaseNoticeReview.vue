<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../../api/client'
import { operationalReason } from './format'

type Notice = {
  parent_code: string
  document_id: string
  title: string | null
  published_on: string
  reason: string
  source_url: string
}
type Decision = 'OPEN' | 'LIMITED' | 'SUSPENDED' | 'SKIP'
const props = defineProps<{ pool: 'DIVIDEND' | 'GOLD' }>()
const emit = defineEmits<{ committed: [] }>()
const path = '/api/v1/system/purchase-overrides/'
const notices = ref<Notice[]>([])
const selected = ref<Notice | null>(null)
const operation = ref<Decision | ''>('')
const amount = ref('')
const effective = ref('')
const note = ref('')
const loading = ref(true)
const saving = ref(false)
const loadFailed = ref(false)
const saveError = ref('')
const title = (notice: Notice) => notice.title || `公告 ${notice.document_id}`

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const response = await api.request<{ data: { notices: Notice[] } }>(`${path}?pool=${props.pool}`)
    notices.value = response.data.notices
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

function review(notice: Notice) {
  selected.value = notice
  operation.value = ''
  amount.value = ''
  effective.value = ''
  note.value = ''
  saveError.value = ''
}

async function submit() {
  const notice = selected.value
  const decision = operation.value
  if (!notice || saving.value || !decision || !note.value.trim()) return
  const skip = decision === 'SKIP'
  if ((!skip && !effective.value) || (decision === 'LIMITED'
        && (!/^(?:0|[1-9][0-9]{0,10})(?:\.[0-9]{1,4})?$/.test(amount.value) || !/[1-9]/.test(amount.value)))) {
    saveError.value = '请填写生效日期。限额须为正数，整数最多 11 位，小数最多 4 位。'
    return
  }
  saving.value = true
  saveError.value = ''
  try {
    await api.request(path, { method: 'POST', body: {
      parent_code: notice.parent_code, document_id: notice.document_id,
      disposition: skip ? 'SKIP' : 'APPLICABLE', operation: skip ? 'NONE' : decision,
      limit_amount: decision === 'LIMITED' ? amount.value : null,
      effective_date: skip ? null : effective.value, note: note.value.trim(),
    } })
    notices.value = notices.value.filter(item => item !== notice)
    selected.value = null
    emit('committed')
  } catch {
    saveError.value = '提交结果待核对。请刷新监控后检查公告是否仍待复核。'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="notice-review" aria-label="公告人工复核">
    <h3>公告人工复核</h3>
    <p v-if="loading" role="status">正在读取待复核公告…</p>
    <p v-else-if="loadFailed" role="alert">暂时无法读取待复核公告。<button type="button" @click="load">重试</button></p>
    <p v-else-if="!notices.length" role="status">暂无待复核公告。</p>
    <ul v-else>
      <li v-for="notice in notices" :key="`${notice.parent_code}:${notice.document_id}`">
        <div class="notice-heading">
          <div>
            <a :href="notice.source_url" target="_blank" rel="noopener noreferrer">{{ title(notice) }}</a>
            <small>{{ notice.parent_code }} · {{ notice.published_on }} · {{ operationalReason(notice.reason) }}</small>
          </div>
          <button type="button" :aria-label="`复核${title(notice)}`" :disabled="saving" @click="review(notice)">复核</button>
        </div>
        <form v-if="selected === notice" @submit.prevent="submit">
          <fieldset :disabled="saving">
            <label>复核结论<select v-model="operation" aria-label="复核结论" required>
              <option disabled value="">选择结论</option>
              <option value="OPEN">开放申购</option>
              <option value="LIMITED">限额申购</option>
              <option value="SUSPENDED">暂停申购</option>
              <option value="SKIP">跳过公告</option>
            </select></label>
            <template v-if="operation && operation !== 'SKIP'">
              <p>适用于该母基金下全部监控人民币份额的个人申购。</p>
              <label>生效日期<input v-model="effective" type="date" aria-label="生效日期" required /></label>
              <label v-if="operation === 'LIMITED'">每日限额（元）
                <input v-model.trim="amount" type="text" inputmode="decimal" maxlength="16" aria-label="每日限额（元）" required />
              </label>
            </template>
            <label>复核说明<input v-model="note" type="text" maxlength="500" aria-label="复核说明" required /></label>
            <p v-if="saveError" role="alert">{{ saveError }}</p>
            <div class="review-actions">
              <button type="button" @click="selected = null">取消</button>
              <button type="submit" :disabled="!operation || !note.trim()">{{ saving ? '提交中…' : '提交复核' }}</button>
            </div>
          </fieldset>
        </form>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.notice-review { margin: 12px 0; font-size: 13px; }
.notice-review h3 { margin: 0 0 6px; font-size: 14px; }
.notice-review ul { padding: 0; margin: 0; list-style: none; }
.notice-review li { border-top: 1px solid var(--pam-border); padding: 8px 0; }
.notice-heading, .review-actions { display: flex; gap: 8px; align-items: start; justify-content: space-between; }
.notice-heading button { flex-shrink: 0; }
.notice-heading a { color: var(--pam-link); overflow-wrap: anywhere; }
.notice-heading small { display: block; margin-top: 3px; color: var(--pam-muted); }
.notice-review fieldset { display: grid; gap: 8px; padding: 8px; margin: 8px 0 0; border: 1px solid var(--pam-border); }
.notice-review fieldset p { margin: 0; }
.notice-review label { display: grid; gap: 3px; }
.notice-review :is(input, select) { min-width: 0; width: 100%; }
.review-actions { justify-content: end; }
</style>
