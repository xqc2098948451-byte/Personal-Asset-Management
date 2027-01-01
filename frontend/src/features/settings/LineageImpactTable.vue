<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { operationalLabel } from './format'
import { clusterNames, colors, levels, types } from './monitor-clusters'
import { impactCsv, type ImpactRow } from './monitor-impact'

const props = defineProps<{ rows: ImpactRow[]; label?: string; blocked?: boolean
  serverCsv?: (rows: ImpactRow[], active: () => boolean, save: (blob?: Blob) => void) => Promise<void> }>()
const emit = defineEmits<{ locate: [id: string] }>()
const fields = [
  { label: '实体', key: (r: ImpactRow) => r.node.label },
  { label: '类型 / 分组', key: (r: ImpactRow) => types[r.node.type] + clusterNames[r.group] },
  { label: '跳数', key: (r: ImpactRow) => r.distance },
  { label: '状态', key: (r: ImpactRow) => r.node.status },
  { label: '影响等级', key: (r: ImpactRow) => Object.keys(levels).indexOf(r.level) },
  { label: '证据等级', key: (r: ImpactRow) => r.badges.join() },
]
const sort = ref(2)
const reverse = ref(false)
function order(index: number) {
  exportSequence++
  reverse.value = index === sort.value && !reverse.value
  sort.value = index
}
const ordered = computed(() => {
  const { key } = fields[sort.value]
  return [...props.rows].sort((a, b) => {
    const x = key(a), y = key(b)
    const result = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'zh-CN')
    return (reverse.value ? -result : result) || a.node.id.localeCompare(b.node.id)
  })
})
let exportSequence = 0
onBeforeUnmount(() => { exportSequence++ })
function download() {
  if (props.blocked || !ordered.value.length) return
  const token = ++exportSequence
  const active = () => token === exportSequence && !props.blocked
  if (props.serverCsv) return props.serverCsv(ordered.value, active, save)
  save()
}
function save(blob?: Blob) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob ?? new Blob([impactCsv(ordered.value)], { type: 'text/csv;charset=utf-8' }))
  a.download = 'lineage-impact.csv'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
defineExpose({ download, ordered })
</script>

<template>
  <div class="inventory">
    <p>当前焦点 · <strong>{{ label }}</strong> · 命中 {{ rows.length }} 个唯一实体</p>
    <div class="scroll">
      <table aria-label="影响分析清单">
        <thead><tr>
          <th v-for="(field, i) in fields" :key="field.label" :aria-sort="sort !== i ? 'none' : reverse ? 'descending' : 'ascending'">
            <button type="button" @click="order(i)">{{ field.label }} {{ sort === i ? reverse ? '↓' : '↑' : '↕' }}</button>
          </th>
          <th>操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in ordered" :key="row.node.id" :class="{ active: !row.distance }">
            <td><strong>{{ row.node.label }}</strong><code>{{ row.node.id }}</code></td>
            <td>{{ types[row.node.type] }}<br><span>{{ clusterNames[row.group] }}</span></td>
            <td>{{ row.direction }}{{ row.distance || '' }}</td>
            <td>{{ operationalLabel(row.node.status) }}</td>
            <td><span class="severity" :style="{ color: colors[row.level] }">{{ levels[row.level] }}</span></td>
            <td><span v-for="badge in row.badges" :key="badge" class="badge">{{ badge }}</span></td>
            <td><button type="button" :aria-label="'定位图谱 ' + row.node.label" @click="emit('locate', row.node.id)">定位图谱</button></td>
          </tr>
        </tbody>
      </table>
      <p v-if="!rows.length" role="status">没有符合筛选条件的路径实体</p>
    </div>
  </div>
</template>

<style scoped>
.inventory { font-size: 12px; }
p { padding: 10px 12px; margin: 0; }
.scroll { max-height: 552px; overflow: auto; }
table { border-collapse: collapse; text-align: left; width: 100%; font-size: inherit; }
th, td { padding: 9px 6px; border-bottom: 1px solid var(--pam-border-soft); white-space: nowrap; }
th { position: sticky; top: 0; background: var(--pam-surface); }
td:first-child { min-width: 126px; max-width: 200px; white-space: normal; overflow-wrap: anywhere; }
code { display: block; font-size: 12px; color: var(--pam-muted); }
button { padding: 5px; border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); color: var(--pam-link); cursor: pointer; font: inherit; background: var(--pam-surface); }
th button { border: 0; color: inherit; font-weight: 600; padding-inline: 0; }
.active, tr:hover, button:hover { background: var(--pam-accent-soft); }
span { display: inline-block; color: var(--pam-muted); background: var(--bg-muted, var(--pam-inset)); border-radius: 4px; padding: 2px 4px; }
.severity { border-radius: var(--pam-control-radius); border: 1px solid currentColor; padding-inline: 7px; }
.badge { display: block; color: var(--pam-link); background: var(--pam-accent-soft); margin: 2px 0; }
@media (max-width: 640px) { button { min-height: 44px; } }
</style>
