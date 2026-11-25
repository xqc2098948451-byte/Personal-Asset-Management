<script setup lang="ts">
import { computed, ref } from 'vue'
import { problemGroups, type MonitorProblem as Problem } from './problem-first'
import MonitorProblem from './MonitorProblem.vue'
import { when } from './format'

const props = defineProps<{
  inspectionDay?: string | null
  inspectedAt?: string | null
  schedulerLabel: string
  databaseLabel: string
  problems: Problem[]
  unavailable: boolean
  busy: boolean
  problemNote: string
  summary: string
  staleMessage?: string
  staleTitle?: string
  refreshButton?: boolean
  formal?: boolean
}>()
defineEmits<{ recheck: [] }>()

const groups = computed(() => problemGroups(props.problems))
const issueDrawer = ref<HTMLDialogElement | null>(null)
function dismissIssueBackdrop(event: MouseEvent) {
  const drawer = issueDrawer.value
  if (drawer && event.clientX < drawer.getBoundingClientRect().left) drawer.close()
}
</script>

<template>
  <h1 class="monitor-sr">系统监控</h1>
  <div class="monitor-dateline">
    <span>检查日 <time>{{ inspectionDay ?? '—' }}</time></span>
    <small v-if="staleMessage" role="status" data-snapshot-stale :title="staleTitle">{{ staleMessage }}</small>
    <button v-if="refreshButton" type="button" :disabled="busy" @click="$emit('recheck')">刷新状态</button>
  </div>
  <section class="monitor-summary" data-monitor-summary aria-labelledby="monitor-overview-title">
    <h2 id="monitor-overview-title">运行概况与需处理事项</h2>
    <div class="monitor-stats">
      <div><span>调度与租约</span><strong>{{ schedulerLabel }}</strong></div>
      <div><span>数据库</span><strong>{{ databaseLabel }}</strong></div>
      <div>
        <span id="issue-count-label">需处理事项</span>
        <button class="issue-count" type="button" data-open-problems aria-haspopup="dialog"
          aria-controls="monitor-problems" aria-labelledby="issue-count-label issue-count-value"
          @click="issueDrawer?.showModal()">
          <strong id="issue-count-value">{{ unavailable ? (problems.length ? '已知 ' + problems.length + ' 项' : '待核验') : problems.length + ' 项' }}</strong>
        </button>
      </div>
      <div><span>最近检查（北京）</span><strong>{{ inspectedAt ? when(inspectedAt).slice(11,19) : '—' }}</strong></div>
    </div>
    <span class="monitor-sr">{{ summary }}</span>
    <slot />
    <dialog ref="issueDrawer" class="monitor-issues" id="monitor-problems" data-current-problems
      aria-label="当前运行问题" @click.self="dismissIssueBackdrop">
      <header class="issue-heading">
        <h2>需处理事项</h2>
        <button class="drawer-close" type="button" aria-label="关闭异常详情" autofocus @click="issueDrawer?.close()">×</button>
      </header>
      <p class="read-note" data-monitor-day>{{ problemNote }}</p>
      <p v-if="!problems.length" class="read-empty">{{ busy ? '正在读取监控资料…' : unavailable ? '尚未取得完整监控资料，请重新读取。' : '当前没有需要关注的问题。' }}</p>
      <div v-for="category in groups" :key="category.kind" class="monitor-category">
        <h3>{{ category.kind }} <span>{{ category.count }} 项</span></h3>
        <MonitorProblem v-for="problem in category.rows" :key="problem.id" :problem="problem" :formal="formal">
          <slot name="problem-evidence" :problem="problem" />
        </MonitorProblem>
      </div>
      <button v-if="unavailable || problems.length" type="button" data-monitor-refresh :disabled="busy"
        @click="$emit('recheck')">{{ busy ? '正在读取' : '重新读取' }}</button>
    </dialog>
  </section>
</template>

<style scoped>
.monitor-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); margin:-1px; }
.monitor-dateline { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:6px 12px; margin:0 0 18px; padding-bottom:11px; border-bottom:1px solid var(--pam-border); color:var(--pam-muted); font-size:12px; }
.monitor-dateline span { display:flex; align-items:center; gap:8px; }
.monitor-dateline small { font-size:11px; }
.monitor-dateline time { font:14px/1.55 Bahnschrift, "Segoe UI", sans-serif; color:var(--pam-ink); }
.monitor-stats { display:grid; grid-template-columns:1.2fr .9fr .9fr 1.25fr; gap:0; padding:3px 0 13px; margin-bottom:13px; }
.monitor-stats > div { padding:1px 16px; border-left:1px solid var(--pam-border); min-width:0; }
.monitor-stats > div:first-child { padding-left:0; border:0; }
.monitor-stats span { display:block; font-size:12px; color:var(--pam-muted); }
.monitor-stats strong { display:block; margin-top:3px; font-size:15px; line-height:1.55; color:var(--pam-ink); font-weight:650; }
.monitor-stats .issue-count { display:block; padding:0; min-height:0; background:transparent; border:0; border-radius:0; }
.issue-count strong { color:var(--pam-link); }
.issue-count:hover strong { text-decoration:underline; }
.monitor-issues { position:fixed; inset:0 0 0 auto; box-sizing:border-box; width:min(100%, 580px); max-width:none; height:100dvh; max-height:none; margin:0; padding:24px; overflow:auto; overscroll-behavior:contain; border:0; border-left:1px solid var(--pam-border); background:var(--pam-surface); color:var(--pam-ink); }
.monitor-issues::backdrop { background:rgb(36 39 36 / 28%); }
.issue-heading { display:flex; align-items:center; justify-content:space-between; gap:12px 24px; }
.issue-heading h2 { margin:0; font-size:20px; }
.issue-heading .drawer-close { flex-shrink:0; width:34px; height:34px; padding:0; font:24px/1 "Segoe UI", sans-serif; }
.monitor-category { margin:16px 0; }
.monitor-category > h3 { margin:0; padding:6px 8px; background:var(--pam-paper); font-size:13px; }
.monitor-category > h3 span { font-size:12px; color:var(--pam-muted); font-weight:400; margin-left:8px; }
#monitor-overview-title { margin:0 0 12px; font-size:16px; font-weight:650; }
@media(max-width: 650px) {
  .monitor-stats { grid-template-columns: 1fr 1fr; gap: 12px; padding:3px 0 12px; }
  .monitor-stats > div { padding:0 0 0 8px; }
  .monitor-stats > div:nth-child(3) { border:0; padding-left:0; }
  .monitor-dateline { margin-bottom:12px; }
  .monitor-issues { padding:16px; }
}
</style>
