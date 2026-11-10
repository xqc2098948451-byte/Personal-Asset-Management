<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../../api/client'
import { useAutoRefresh } from '../read/auto-refresh'
import { useResource } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import { fundChecksData, checkFields as fields, checkReasons as reasons, checkStatus as status } from './fund-checks'
import { readSystem } from './contracts'
import { amount, label } from '../read/format'

const props = defineProps<{ transport?: ReadTransport }>()
const resource = useResource(async () => readSystem(await (props.transport ?? api).request('/api/v1/system/fund-checks/'), fundChecksData), { key: 'monitor:fund-checks', transport: props.transport ?? api, freshForMs: 0 })
defineExpose({ refresh: resource.refresh })
useAutoRefresh(resource.refresh, () => resource.busy.value)
const rows = computed(() => resource.value.value?.rows ?? [])
const pending = computed(() => rows.value.filter(row => Object.values(row.comparison).some(value => value.status !== 'MATCH')))
const months = computed(() => [...new Set(pending.value.map(row => row.period))].map(month => ({ month, rows: pending.value.filter(row => row.period === month) })))
</script>

<template>
  <details class="common-card collapsible-section" data-fund-checks>
    <summary><h2>基金计算核验 · {{ resource.value.value ? `${pending.length} 项待核对` : '状态未获取' }}</h2></summary>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!resource.value.value" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <p class="read-note">按每月人工确认核对系统预测。预测假定定投按计划成功申请；临时加减仓、分红等也可能造成差异。原始预测和差异保留，人工更新不会覆盖它们。</p>
    <p class="read-note">月度数值一致不代表 T+1 / T+2 已获单笔验证；确认时效还需实际申请日与份额确认日。</p>
    <div v-if="resource.value.value?.upcoming.length" class="table-scroll"><table><thead><tr><th>基金</th><th class="numeric">计划金额</th><th>计划申请日期</th><th>预计确认日期</th></tr></thead><tbody>
      <tr v-for="plan in resource.value.value.upcoming" :key="plan.plan_id"><th scope="row">{{ label(plan.module) }} · {{ plan.fund_code }}<small class="read-note"> · {{ plan.fee_status === 'FEE_CONFIRMED' ? '申购费用已确认' : '申购费用未知' }}</small></th><td class="numeric">{{ amount(plan.amount, 'CNY', 2) }}</td>
        <td>{{ plan.confirmation?.application_date ?? '无法推算' }}</td><td>{{ plan.confirmation?.expected_confirmation_date ?? '无法推算' }}</td></tr>
    </tbody></table><p class="read-note">以上是按计划和开放日历推算的日期，不代表申请已发起或份额已确认。</p></div>
    <p v-if="resource.value.value && !rows.length" class="read-empty">尚无月度核验记录。下次保存股票或黄金持仓时自动记录。</p>
    <p v-else-if="resource.value.value && !pending.length" class="read-empty">当前已记录的指标均一致。</p>
    <section v-for="group in months" :key="group.month">
      <h3>{{ group.month }}</h3>
      <article v-for="row in group.rows" :key="row.id" class="source-entry">
        <h3>{{ label(row.module) }} · {{ row.fund_code }} <small>事实截至 {{ row.as_of_date }}</small></h3>
        <p v-for="reason in row.prediction.reasons" :key="reason" class="read-note">{{ reasons[reason] ?? '计算所需资料不完整，需核对输入依据' }}</p>
        <div class="table-scroll"><table><thead><tr><th>指标</th><th class="numeric">系统预测</th><th class="numeric">人工确认</th><th class="numeric">差额（人工 − 系统）</th><th>结果</th></tr></thead><tbody>
          <tr v-for="field in fields" :key="field.key"><th scope="row">{{ field.title }}</th>
            <td class="numeric">{{ amount(row.comparison[field.key].expected, field.unit, 2) }}</td>
            <td class="numeric">{{ amount(row.comparison[field.key].reported, field.unit, 2) }}</td>
            <td class="numeric">{{ amount(row.comparison[field.key].difference, field.unit, 2) }}</td><td>{{ status(row.comparison[field.key].status) }}</td></tr>
        </tbody></table></div>
        <details v-if="row.prediction.applications.length"><summary>申请与预计确认</summary>
          <div class="table-scroll"><table><thead><tr><th>申请日期</th><th class="numeric">计划金额</th><th>预计确认日期</th></tr></thead><tbody>
            <tr v-for="application in row.prediction.applications" :key="application.date"><td>{{ application.date }}</td><td class="numeric">{{ amount(application.amount, 'CNY', 2) }}</td>
              <td>{{ application.confirmation.expected_confirmation_date ?? '无法推算' }}</td></tr>
          </tbody></table></div>
        </details>
      </article>
    </section>
  </details>
</template>
