<script setup lang="ts">
import { computed } from 'vue'
import type { Health } from './contracts'
import OperationalState from './OperationalState.vue'
import { label } from '../read/format'
import { when, present, operationalReason } from './format'
const props = defineProps<{ curve?: Health['collectors']['weighted_yield'] }>()
const capture = computed(() => props.curve?.latest_capture)
const curveNames = { CYCC000: '国债', CYCC021: '国开债', CYCC023: '农发行债', CYCC024: '进出口行债', CYCC84A: '地方债 AAA' }
</script>
<template>
  <article v-if="curve" data-yield-health class="source-entry"><h3>收盘收益率曲线</h3>
          <OperationalState :status="curve.status" :reason="curve.reason" />
          <dl class="fact-list"><dt>来源标识</dt><dd>{{ curve.source_key }}</dd>
            <dt>最近尝试时间 / 结果</dt><dd>{{ when(curve.last_attempt_at) }} / {{ label(curve.last_outcome) }}</dd>
            <dt>本次请求凭证数</dt><dd>{{ present(curve.request_count, '次') }}</dd>
            <dt>上次完整基准业务日期</dt><dd>{{ present(curve.business_date) }}</dd>
            <dt>最近成功时间</dt><dd>{{ when(curve.last_success_at) }}</dd></dl>
          <p class="read-note">独立记录最近采集结果与请求凭证；检查时间不表示来源更新，保留旧业务日期不代表今日新鲜。</p>
          <details v-if="capture">
            <summary>{{ capture.business_date }}：已保留 {{ capture.retained_count }} / {{ capture.expected_count }} 个期限点</summary>
            <p class="read-note">这里只列本轮已核验数据。缺点不补零、不跨日拼接；加权基准仍以完整发布为准。</p>
            <div class="table-scroll"><table><thead><tr><th>曲线</th><th>期限（月）</th><th>收益率（%）</th><th>状态</th></tr></thead>
              <tbody v-for="series in capture.curves" :key="series.curve_id">
                <tr v-if="series.failure"><th scope="row">{{ curveNames[series.curve_id] }}</th><td colspan="3">{{ operationalReason(series.failure) }}</td></tr>
                <tr v-for="tenor in series.tenors" :key="tenor.months"><th scope="row">{{ curveNames[series.curve_id] }}</th>
                  <td>{{ tenor.months }}</td><td>{{ tenor.source_percent ?? '—' }}</td><td>{{ tenor.reason ? operationalReason(tenor.reason) : '已保留' }}</td></tr>
              </tbody>
            </table></div>
          </details>
        </article>
</template>
