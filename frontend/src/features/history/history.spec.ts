import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import HistoryView from '../../views/HistoryView.vue'
import ChartPanel from '../../components/ChartPanel.vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { chartOptionsForKind, periodChartColors } from '../../charts/options'
import { clone, wire } from '../../../tests/fixtures/read'
import { readDetail, readIndex, validId } from './contracts'
import { wealthBridge, frozenPositions, grossShare, months, reportPeriodTitle } from './presentation'

type Call = { path: string; options?: { method?: string; body?: unknown; idempotencyKey?: string } }
function transport(overrides: Record<string, unknown> = {}) {
  const calls: Call[] = []
  return { calls, async request<T = unknown>(path: string, options?: Call['options']): Promise<T> {
    calls.push({ path, options })
    let value: unknown
    if (path in overrides) value = overrides[path]
    else if (path.startsWith('/api/v1/history/?')) value = wire.history.list
    else if (path.endsWith('/preview/')) value = path.includes('/snapshots/') ? wire.history.snapshot_preview : wire.history.report_preview
    else if (path.endsWith('/commit/')) value = path.includes('/snapshots/') ? wire.history.snapshot_commit : wire.history.report_commit
    else if (path.includes('/snapshots/')) value = path.includes('mode=ORIGINAL') ? wire.history.snapshot_original : wire.history.snapshot_corrected
    else if (path.includes(wire.history.annual_original.data.artifact_id)) value = wire.history.annual_original
    else value = path.includes('mode=ORIGINAL') ? wire.history.report_original : wire.history.report_corrected
    if (typeof value === 'function') value = await value()
    if (value instanceof Error) throw value
    return clone(value) as T
  } }
}
function mountPage(client = transport()) { return mount(HistoryView, { props: { transport: client }, global: { stubs: { ChartPanel: true } } }) }
async function monthly(w: ReturnType<typeof mountPage>) { await flushPromises(); await w.get('[data-history-kind="MONTHLY"]').trigger('click'); await flushPromises(); await w.get('[data-artifact]').trigger('click'); await flushPromises() }
async function fillSnapshot(w: ReturnType<typeof mountPage>) {
  await w.get('[name="revision-0"]').setValue(wire.history.snapshot_request.corrections[0]!.revision_id)
  await w.get('[name="correction-reason"]').setValue(wire.history.snapshot_request.reason)
}
afterEach(() => { draftMemory.clear(); unresolvedMutations.clear(); api.state.authenticated = null })
describe('WU037 immutable history and explicit correction workflow', () => {
  it.each([
    ['SEMIANNUAL','2026-01','2026-06','2026 年上半年'],
    ['SEMIANNUAL','2026-07','2026-12','2026 年下半年'],
    ['ANNUAL','2026-01','2026-12','2026 年度'],
    ['SEMIANNUAL','2026-05','2026-10','2026-05 至 2026-10 半年度'],
    ['ANNUAL','2025-11','2026-10','2025-11 至 2026-10 年度'],
  ] as const)('labels %s frozen from %s to %s accurately', (kind, start, end, expected) => {
    expect(reportPeriodTitle(kind, start, end)).toBe(expected)
  })
  it('uses exact period-end gross assets as a separate denominator and preserves unknown ratios',()=>{
    expect(grossShare('33.335','100')).toBe('33.34%')
    expect(grossShare('9007199254740993.00','18014398509481986.00')).toBe('50.00%')
    expect(grossShare('0','100')).toBe('0.00%')
    expect(grossShare('-1','100')).toBe('-1.00%')
    expect(grossShare('1','0')).toBeNull()
    expect(grossShare(null,'100')).toBeNull()
  })
  it('lists balances and holdings only from frozen revisions and their exact valuation metrics',()=>{
    const original=wire.history.snapshot_original
    const item=readIndex(wire.history.list).data.find(row=>row.artifact_id===original.data.artifact_id)!
    const snapshot=months(readDetail(original,item,'ORIGINAL',0))[0]!.snapshot!
    const cash=snapshot.accounts[0]!
    const account=(id:string,type:string,data:Record<string,string|number>)=>({...cash,reference:{...cash.reference,id,entity_type:type},data})
    snapshot.accounts=[
      account('a','cash_position_revision',{cash_kind:'INVESTMENT',storage_label:'账户一',currency:'CNY',amount_minor:'9007199254740993'}),
      account('b','cash_position_revision',{cash_kind:'FIXED_EXPENSE',currency:'CNY',amount_minor:100}),
      account('c','cash_position_revision',{currency:'CNY',amount_minor:100}),
      account('d','holding_revision',{operation:'ARCHIVE'}),
      {...account('e','holding_revision',{}),module:'equity'},
      account('f','dca_plan_revision',{}),
    ]
    snapshot.publication!.metrics.push({...snapshot.publication!.metrics[0]!,metric_key:'fund.e.market_value',state:'EVALUATED',unit:'CNY',value:'1234.56',as_of_date:'2026-10-30'})
    expect(frozenPositions(snapshot)).toEqual([{id:'a',name:'账户一',basis:'最近校对余额',date:null,amount:'90071992547409.93'},
      {id:'c',name:'现金记录 · c',basis:'最近校对余额',date:null,amount:null},{id:'e',name:'股票基金 · e',basis:'冻结持仓估值',date:'2026-10-30',amount:'1234.56'}])
  })
  it('distinguishes an earlier per-account calibration from the end-of-month ledger after salary arrives',async()=>{
    const original=clone(wire.history.snapshot_original),id=original.data.artifact_id
    for (const snapshot of [original.data.effective,original.data.original.payload]) {
      Object.assign(snapshot.accounts[0]!.data,{storage_label:'合成工资账户',cash_kind:'INVESTMENT',as_of_date:'2026-10-22',amount_minor:85000})
    }
    Object.assign(original.data,{period_review:{
      opening_period:'2026-09',closing_period:'2026-10',opening_date:'2026-09-30',closing_date:'2026-10-31',movement_after:'2026-09-30',opening_hash:null,
      assets:[{scope:'cash',opening:'850',closing:'1000',change:'150',strategy_weight:null,target:null,status:null}],
      totals:{gross:{closing:'1000',change:'150'},net:{closing:null,change:null}},cash_movements:{SALARY:'150'},unexplained_cash_change:'0',liabilities:null,
    }})
    const w=mountPage(transport({['/api/v1/history/snapshots/'+id+'/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0']:original}))
    await monthly(w)
    const account=w.get('[aria-label="月末持仓与现金"] tbody tr')
    expect(account.text()).toContain('最近校对余额2026-10-22');expect(account.text()).toContain('850.00')
    expect(account.text()).not.toContain('2026-10-31')
    const movements=w.get('[aria-label="报告期资金变化"]')
    expect(w.get('.attribution').text()).toContain('部分依据缺失')
    expect(w.get('.attribution').text()).toContain('净外部流入+150.00')
    expect(movements.text()).toContain('工资到账+150.00')
    expect(movements.text()).toContain('本月末现金（账本）1,000.00')
    const chart = w.getComponent({ name: 'ChartPanel' })
    expect(chart.props('kind')).toBe('bar')
    expect(chart.props('chart').series.map(({ name, values }: { name: string; values: string[] }) => [name, values])).toEqual([
      ['上期末', [null, null, null, '850']], ['本期末', [null, null, null, '1000']],
    ])
    expect(w.get('.report-balances .delta-badge.gain').text()).toContain('↑ +150.00 元')
    expect(w.get('.asset-breakdown li:last-child .delta-badge.gain').text()).toContain('↑ +150.00')
    expect(w.find('.baseline-badge').exists()).toBe(false)
    w.unmount()
  })
  it('reuses the catalog and artifact details across mounts', async () => {
    const client = transport()
    const first = mountPage(client)
    await monthly(first)
    first.unmount()
    const requestCount = client.calls.length
    const second = mountPage(client)
    await monthly(second)
    expect(second.get('dialog[open]').text()).toContain('月度报告')
    expect(client.calls).toHaveLength(requestCount)
    second.unmount()
  })
  it.each([true, false])('opens the first incomplete November 2026 snapshot with daily data present = %s', async hasDailyData => {
    const fixture = wire.history.snapshot_original
    const period = '2026-11', periodEnd = '2026-11-30', capturedAt = '2026-12-02T01:00:00+00:00'
    const original = fixture.data.original.payload, publication = original.publication!
    const sample = publication.metrics[0]!
    const inputDates = Array.from({ length: 64 }, (_, index) => ({
      kind: 'account', as_of_date: { $date: periodEnd },
      reference: { $ref: { entity_type: 'holding_revision',
        id: `00000000-0000-0000-0000-${String(index + 1).padStart(12, '0')}`, version: 1 } },
    }))
    const holdingMetrics = Array.from({ length: 80 }, (_, index) => ({ ...sample,
      metric_key: `fund.${index}.market_value`, input_dates: inputDates,
      provenance: inputDates.map(date => date.reference),
    }))
    const snapshot = { ...original, period, period_end: periodEnd, captured_at: capturedAt,
      coverage_status: 'INCOMPLETE', missing_reasons: ['HISTORICAL_ASSESSMENT_INCOMPLETE'],
      publication: { ...publication, valuation_date: periodEnd, metrics: [...publication.metrics, ...holdingMetrics],
        valuation_date_vector: holdingMetrics.flatMap(metric => metric.input_dates) },
    }
    const metadata = { period, period_end: periodEnd, captured_at: capturedAt, coverage_status: snapshot.coverage_status,
      strategy_bindings: { [period]: snapshot.strategy }, business_dates: snapshot.publication.valuation_date_vector }
    const originalIndex = wire.history.list.data.find(row => row.artifact_id === fixture.data.artifact_id)!
    const index = { ...wire.history.list, data: [{ ...originalIndex, ...metadata, has_corrections: false, amendment_count: 0,
      valuation_date: periodEnd, personal_total: '528' }],
      pagination: { limit: 50, offset: 0, count: 1 } }
    const response = { ...fixture, data: { ...fixture.data, ...metadata, effective: snapshot, amendment_chain: [],
      amendment_pagination: { limit: 50, offset: 0, count: 0 },
      original: { ...fixture.data.original, ...metadata, payload: null, payload_matches_effective: true },
      period_review: {
        opening_period: '2026-10', opening_date: null, opening_hash: null,
        closing_period: period, closing_date: periodEnd, movement_after: '2026-10-31',
        daily_series: hasDailyData ? [
          { business_date: '2026-11-27', net_worth: '390', total_assets: '490', debt_principal: '100', equity: '100', bond: '100', gold: '100', cash: '190' },
          { business_date: periodEnd, net_worth: '428', total_assets: '528', debt_principal: '100', equity: '100', bond: '100', gold: '100', cash: '228' },
        ] : [],
        assets: ['equity', 'bond', 'gold', 'cash'].map(scope => ({
          scope, opening: null, closing: scope === 'cash' ? '200' : '100',
          change: null, strategy_weight: null, target: null, status: null,
        })),
        cash_movements: null, unexplained_cash_change: null, liabilities: null,
        pending_investment: { opening: null, closing: '30', change: null },
        simulated_pending_investment: { opening: null, closing: '30', change: null },
        cash_reconciliation: { opening: null, closing: '-2', change: null },
        totals: { gross: { closing: '528', change: null }, net: { closing: null, change: null } },
      },
    } }
    const path = `/api/v1/history/snapshots/${fixture.data.artifact_id}/?mode=ORIGINAL`
    const modalPath = path + '&review=1&amendment_limit=50&amendment_offset=0'
    const client = transport({ '/api/v1/history/?limit=50&offset=0&category=SNAPSHOT': index, [modalPath]: response })
    const w = mountPage(client)
    try {
      await flushPromises()
      expect(w.get('.monthly-index tbody').text()).toContain('2026-11-30528.00')
      expect(client.calls.map(call => call.path)).toEqual(['/api/v1/history/?limit=50&offset=0&category=SNAPSHOT'])
      await monthly(w)
      expect(client.calls.map(call => call.path)).toEqual(['/api/v1/history/?limit=50&offset=0&category=SNAPSHOT', modalPath])
      const dialog = w.get('dialog[open]')
      expect(dialog.get('#history-report-title').text()).toBe('2026-11 · 月度报告')
      expect(dialog.text()).not.toContain('返回数据不符合已发布合同')
      expect(dialog.get('.period-header .report-meta').text()).toContain('冻结原件')
      expect(dialog.get('.report-net .baseline-badge').text()).toBe('首期基线')
      expect(dialog.find('.delta-badge').exists()).toBe(false)
      expect(dialog.find('.donut-total').exists()).toBe(false)
      expect(dialog.get('.report-balances').text()).toContain('528.00')
      expect(dialog.find('[aria-label="报告期资金变化"]').exists()).toBe(false)
      expect(dialog.text()).toContain('资金变化暂缺期初现金及冻结流水。')
      expect(dialog.text()).not.toContain('环图按四类资产余额绘制，占比以冻结总资产为分母。')
      expect(dialog.get('[aria-label="期末资产明细"]').findAll('li')).toHaveLength(4)
      expect(dialog.get('.asset-breakdown li:last-child .asset-share').text()).toContain('37.88%')
      expect(dialog.get('details:has([aria-label="总资产核对"])').attributes('open')).toBeUndefined()
      const chart = dialog.getComponent({ name: 'ChartPanel' })
      expect(chart.props('kind')).toBe('donut')
      expect(chart.props('chart').dates).toEqual(['股票基金', '债券', '黄金基金', '现金'])
      const daily = dialog.find('[aria-label="日度资产走势"]')
      expect(daily.exists()).toBe(hasDailyData)
      if (hasDailyData) {
        expect(daily.element.previousElementSibling?.getAttribute('aria-label')).toBe('期末资产构成')
        const dailyChart = w.findAllComponents(ChartPanel).find(item => item.props('chart').title === '日度资产走势')!
        expect(dailyChart.props('chart').series).toEqual([{ name: '净资产', values: ['390', '428'] }])
        await dialog.get('[aria-label="日度资产走势"] .asset-trend-controls button:last-child').trigger('click')
        expect(dailyChart.props('chart').series).toEqual([{ name: '现金', values: ['190', '228'] }])
      }
      for (const theme of ['light', 'dark'] as const) {
        const options = chartOptionsForKind(chart.props('chart'), theme, 'donut')
        expect(options.aria.decal.show).toBe(false)
        expect(options.color).toEqual([...periodChartColors[theme]])
      }
      expect(dialog.get('[data-pending-investment]').text()).toContain('30.00')
      const rows = dialog.get('[aria-label="总资产核对"]').findAll('tbody tr')
      expect(rows.filter(row => row.text().includes('528.00'))).toHaveLength(2)
      expect(rows.filter(row => row.text().includes('30.00'))).toHaveLength(2)
      expect(dialog.get('[data-effective-hash]').text()).toBe(fixture.data.original_hash)
    } finally { w.unmount() }
  })
  it('lists monthly business dates and exact original totals before opening a report', async () => {
    const w = mountPage()
    await flushPromises()
    const table = w.get('[aria-label="月度报告列表"]')
    expect(table.findAll('thead th').map(node => node.text())).toEqual(['报告期', '业务日期', '总资产（元）', '完整性', '操作'])
    expect(table.text()).toContain('2026-10-31')
    expect(table.text()).toContain('1,000.00')
    expect(w.find('dialog[open]').exists()).toBe(false)
    await table.get('button').trigger('click')
    await flushPromises()
    const dialog = w.get('dialog[open]')
    expect(dialog.text()).toContain('期末资产构成')
    expect(dialog.text()).toContain('资金变化')
    expect(dialog.find('[aria-label="关闭月度报告"]').exists()).toBe(false)
    await dialog.get('.period-report').trigger('click')
    expect(w.find('dialog[open]').exists()).toBe(true)
    await dialog.trigger('click')
    expect(w.find('dialog[open]').exists()).toBe(false)
    await table.get('button').trigger('click')
    await w.get('dialog[open]').trigger('cancel')
    expect(w.find('dialog[open]').exists()).toBe(false)
    w.unmount()
  })
  it('limits correction fields to the chosen revision type', async () => {
    const w = mountPage()
    await monthly(w)
    await fillSnapshot(w)
    await w.get('[name="entity-0"]').setValue('bond_holding')
    expect(w.findAll('[name="field-0"] option').map(option => option.attributes('value')))
      .toEqual(['face_amount_minor', 'total_cost_minor'])
    expect(w.get<HTMLInputElement>('[name="revision-0"]').element.value).toBe('')
    await w.get('[name="entity-0"]').setValue('dca_plan')
    expect(w.get('[name="field-0"]').text()).toBe('每期定投金额')
    w.unmount()
  })
  it('opens the selected period in a dialog and retains missing months in the trend and table', async () => {
    const w = mountPage()
    await flushPromises()
    await w.get('[data-history-kind="SEMIANNUAL"]').trigger('click')
    await flushPromises()
    expect((w.get('select[aria-label="报告期"]').element as HTMLSelectElement).value).toBe(wire.history.report_original.data.artifact_id)
    expect(w.find('dialog').exists()).toBe(false)
    await w.get('[data-artifact]').trigger('click'); await flushPromises()
    const dialog = w.get('dialog[open]')
    const charts = w.findAllComponents(ChartPanel)
    expect(charts.find(chart => chart.classes().includes('report-trend'))?.props('kind')).toBe('line')
    const months = dialog.get('[aria-label="月度数值表"]').findAll('tbody tr')
    expect(months).toHaveLength(6)
    expect(months[0]!.text()).toContain('缺月')
    w.unmount()
  })
  it('accepts every canonical nonzero UUID permitted by the actual backend contract', () => {
    const id = '00000000-0000-0000-0000-000000000001', index = clone(wire.history.list)
    expect(validId(id)).toBe(true); index.data[0]!.artifact_id = id
    expect(readIndex(index).data[0]!.artifact_id).toBe(id)
    expect(readIndex(index).data[0]!.original_hash).toBe(wire.history.list.data[0]!.original_hash)
  })
  it('rejects zero and noncanonical UUID input', () => {
    for (const id of ['00000000-0000-0000-0000-000000000000', 'ABCDEF01-2345-6789-abcd-123456789abc', 'not-a-uuid']) expect(validId(id)).toBe(false)
  })
  it('renders all three history classes, frozen metrics, unavailable fields and original strategy', async () => {
    const w = mountPage(); await monthly(w)
    for (const text of ['月度报告', '半年度报告', '年度报告', '总资产', '债券 YTM', 'DV01', '权益内部比例', '长期目标', '原件完整性', '精确重放', '证据文件', '历史策略', '2026-10-31']) expect(w.text()).toContain(text)
    expect(w.text()).toContain(wire.history.snapshot_original.data.original_hash)
    expect(w.text()).toContain('历史未保存该指标')
    expect(w.text()).not.toContain('功能尚未开放'); w.unmount()
  })
  it('switches corrected and original views without replacing immutable hash or historical statuses', async () => {
    const w = mountPage(); await monthly(w)
    await w.get('[data-view-mode="CURRENT_CORRECTED_VIEW"]').trigger('click'); await flushPromises()
    expect(w.text()).toContain(wire.history.snapshot_corrected.data.effective_hash)
    expect(w.text()).toContain('原估值结果未重算')
    await w.get('[data-view-mode="ORIGINAL"]').trigger('click'); await flushPromises()
    expect(w.get('[data-effective-hash]').text()).toContain(wire.history.snapshot_original.data.original_hash)
    expect(w.text()).toContain('数据缺失'); w.unmount()
  })
  it('preserves report missing months as null trend gaps and shows monthly source chain', async () => {
    const w = mountPage(); await flushPromises(); await w.get('[data-history-kind="SEMIANNUAL"]').trigger('click'); await flushPromises(); await w.get('[data-artifact]').trigger('click'); await flushPromises()
    const chart = w.findAllComponents(ChartPanel).find(chart => chart.classes().includes('report-trend'))!.props('chart')
    expect(chart.series[0].values).toEqual([null, null, null, null, null, '1000'])
    expect(w.text()).toContain('2026-05'); expect(w.text()).toContain('缺月'); expect(w.text()).toContain('月度原件来源'); w.unmount()
  })
  it('previews snapshot accepted revision references then commits exact two-key body once explicitly confirmed', async () => {
    const client = transport(), w = mountPage(client); await monthly(w); await fillSnapshot(w)
    await w.get('form').trigger('submit'); await flushPromises()
    expect(client.calls.filter(c => c.path.endsWith('/commit/'))).toHaveLength(0)
    expect(client.calls.find(c => c.path.endsWith('/preview/'))?.options?.body).toEqual(wire.history.snapshot_request)
    await w.get('[name="confirm-correction"]').setValue(true); await w.get('[data-commit]').trigger('click'); await flushPromises()
    const write = client.calls.find(c => c.path.endsWith('/commit/'))!
    expect(Object.keys(write.options!.body as object).sort()).toEqual(['correction_request', 'preview'])
    expect(write.options?.idempotencyKey).toMatch(/^history-/)
    expect(w.text()).toContain('更正已保存'); w.unmount()
  })
  it('previews report amendment IDs with explicit source and confirms separately', async () => {
    const client = transport(), w = mountPage(client); await flushPromises(); await w.get('[data-history-kind="SEMIANNUAL"]').trigger('click'); await flushPromises(); await w.get('[data-artifact]').trigger('click'); await flushPromises()
    await w.get('[name="snapshot-amendment-0"]').setValue(wire.history.report_request.snapshot_amendment_ids[0])
    await w.get('[name="correction-reason"]').setValue(wire.history.report_request.reason)
    await w.get('form').trigger('submit'); await flushPromises()
    expect(client.calls.find(c => c.path.endsWith('/preview/'))?.options?.body).toEqual(wire.history.report_request)
    await w.get('[name="confirm-correction"]').setValue(true); await w.get('[data-commit]').trigger('click'); await flushPromises()
    expect(w.text()).toContain('更正已保存'); w.unmount()
  })
  it('retains exact unresolved body and idempotency key for recovery, including old challenges', async () => {
    let attempts = 0
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/commit/`
    const client = transport({ [path]: () => ++attempts === 1 ? new ApiError(503, 'PERSISTENCE_BUSY') : { ...wire.history.snapshot_commit, replayed: true } })
    const w = mountPage(client); await monthly(w); await fillSnapshot(w); await w.get('form').trigger('submit'); await flushPromises()
    await w.get('[name="confirm-correction"]').setValue(true); await w.get('[data-commit]').trigger('click'); await flushPromises()
    expect(w.text()).toContain('提交结果尚未确认'); expect(w.get('[data-history-kind="ANNUAL"]').attributes('disabled')).toBeDefined(); expect(unresolvedMutations.has('history-unresolved-correction-v1')).toBe(true)
    await w.get('[data-exact-retry]').trigger('click'); await flushPromises()
    const writes = client.calls.filter(c => c.path === path)
    expect(writes).toHaveLength(2); expect(writes[1]?.options).toEqual(writes[0]?.options)
    expect(w.text()).toContain('已恢复原成功回执'); expect(unresolvedMutations.size).toBe(0); w.unmount()
  })
  it.each(['PREVIEW_EXPIRED', 'AMENDMENT_CHAIN_CONFLICT'])('reports %s without creating a replacement correction', async code => {
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/commit/`
    const client = transport({ [path]: new ApiError(409, code) }), w = mountPage(client); await monthly(w); await fillSnapshot(w)
    await w.get('form').trigger('submit'); await flushPromises(); await w.get('[name="confirm-correction"]').setValue(true)
    await w.get('[data-commit]').trigger('click'); await flushPromises(); expect(w.text()).toContain(code)
    expect(client.calls.filter(c => c.path.endsWith('/commit/'))).toHaveLength(1); w.unmount()
  })
  it('blocks recomputation-unavailable preview and labels the limitation', async () => {
    const p = clone(wire.history.snapshot_preview); p.data.status = 'RECOMPUTE_UNAVAILABLE'
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/preview/`
    const client = transport({ [path]: p }), w = mountPage(client); await monthly(w); await fillSnapshot(w)
    await w.get('form').trigger('submit'); await flushPromises(); expect(w.text()).toContain('无法重算')
    expect(w.get('[data-commit]').attributes('disabled')).toBeDefined(); w.unmount()
  })
  it.each([403, 503])('shows honest history read HTTP %s failure', async status => {
    const client = transport({ '/api/v1/history/?limit=50&offset=0&category=SNAPSHOT': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'HISTORY_UNAVAILABLE') })
    const w = mountPage(client); await flushPromises(); expect(w.find('[role="alert"]').exists()).toBe(true); expect(w.find('[data-artifact]').exists()).toBe(false); w.unmount()
  })
  it('shows loading and empty list without manufacturing historical facts', async () => {
    let finish!: (value: unknown) => void
    const client = transport({ '/api/v1/history/?limit=50&offset=0&category=SNAPSHOT': () => new Promise(resolve => { finish = resolve }) }), w = mountPage(client)
    await flushPromises(); expect(w.text()).toContain('正在读取'); finish({ ...wire.history.list, data: [], pagination: { limit: 50, offset: 0, count: 0 } }); await flushPromises()
    expect(w.text()).toContain('暂无历史记录'); w.unmount()
  })
  it('invalidates in-flight detail after logout and does not persist financial data', async () => {
    let finish!: (value: unknown) => void
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0`
    const w = mountPage(transport({ [path]: () => new Promise(resolve => { finish = resolve }) })); await monthly(w)
    api.state.sessionEpoch++; api.state.authenticated = false; finish(wire.history.snapshot_original); await flushPromises()
    expect(w.find('[data-effective-hash]').exists()).toBe(false); expect(localStorage.length + sessionStorage.length).toBe(0); w.unmount()
  })
  it('paginates the actual correction chain and does not infer an empty history', async () => {
    const first = clone(wire.history.snapshot_corrected), second = clone(first)
    first.data.mode = 'ORIGINAL'; first.data.effective_hash = first.data.original_hash; first.data.effective = clone(wire.history.snapshot_original.data.effective)
    first.data.amendment_pagination = { limit: 50, offset: 0, count: 51 }
    second.data.mode = 'ORIGINAL'; second.data.effective_hash = second.data.original_hash; second.data.effective = clone(wire.history.snapshot_original.data.effective)
    second.data.amendment_pagination = { limit: 50, offset: 50, count: 51 }; second.data.amendment_chain[0]!.reason = '第五十一条明确来源'
    const base = `/api/v1/history/snapshots/${first.data.artifact_id}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=`
    const client = transport({ [base + '0']: first, [base + '50']: second }), w = mountPage(client); await monthly(w)
    const disclosure = w.get('.technical-details')
    ;(disclosure.element as HTMLDetailsElement).open = true
    await disclosure.trigger('toggle')
    await w.get('[aria-label="下一页更正链"]').trigger('click'); await flushPromises()
    expect((w.get('.technical-details').element as HTMLDetailsElement).open).toBe(true)
    expect(w.text()).toContain('第五十一条明确来源'); expect(w.text()).toContain('第 2 / 2 页')
    expect(client.calls.some(c => c.path === base + '50')).toBe(true); w.unmount()
  })
  it('paginates all history classes and reads the annual original', async () => {
    const first = clone(wire.history.list), next = clone(first); first.pagination.count = 51; next.pagination = { limit: 50, offset: 50, count: 51 }
    const client = transport({ '/api/v1/history/?limit=50&offset=0&category=SNAPSHOT': first, '/api/v1/history/?limit=50&offset=50&category=SNAPSHOT': next }), w = mountPage(client); await flushPromises()
    await w.get('[aria-label="下一页历史索引"]').trigger('click'); await flushPromises(); await w.get('[data-history-kind="ANNUAL"]').trigger('click'); await flushPromises(); await w.get('[data-artifact]').trigger('click'); await flushPromises()
    expect(w.text()).toContain('应有 12 月'); expect(w.text()).toContain(wire.history.annual_original.data.original_hash); w.unmount()
  })
  it.each(['STALE', 'CONFLICT'])('retains historical %s with RED plus unknown, independent of today', async status => {
    const saved = clone(wire.history.snapshot_original)
    saved.data.effective.data_status = status; saved.data.original.payload.data_status = status
    saved.data.effective.investment_risk_status = 'RED'; saved.data.original.payload.investment_risk_status = 'RED'
    const base = `/api/v1/history/snapshots/${saved.data.artifact_id}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0`
    const w = mountPage(transport({ [base]: saved })); await monthly(w)
    expect(w.text()).toContain(status === 'STALE' ? '数据陈旧' : '数据冲突'); expect(w.text()).toContain('需人工检查'); expect(w.text()).toContain('历史未知与不可评估'); expect(w.text()).toContain('2026-10-31'); w.unmount()
  })
  it.each(['hash', 'metric'])('rejects malformed %s before displaying financial data', async scenario => {
    const saved = clone(wire.history.snapshot_original)
    if (scenario === 'hash') saved.data.original_hash = 'a'.repeat(64)
    else saved.data.effective.publication!.metrics[0]!.value = 'NaN'
    const path = `/api/v1/history/snapshots/${saved.data.artifact_id}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0`
    const w = mountPage(transport({ [path]: saved })); await monthly(w)
    expect(w.text()).toContain('返回数据不符合已发布合同'); expect(w.find('[data-effective-hash]').exists()).toBe(false); w.unmount()
  })
  it('keeps the ambiguous correction recoverable after unmount and remount', async () => {
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/commit/`
    const client = transport({ [path]: new ApiError(503, 'HISTORY_UNAVAILABLE') }), first = mountPage(client); await monthly(first); await fillSnapshot(first)
    await first.get('form').trigger('submit'); await flushPromises(); await first.get('[name="confirm-correction"]').setValue(true); await first.get('[data-commit]').trigger('click'); await flushPromises(); first.unmount()
    const recovery = mountPage(transport({ [path]: { ...wire.history.snapshot_commit, replayed: true } })); await flushPromises()
    expect(recovery.text()).toContain('提交结果尚未确认'); await recovery.get('[data-exact-retry]').trigger('click'); await flushPromises()
    expect(recovery.text()).toContain('已恢复原成功回执'); expect(draftMemory.size).toBe(0); recovery.unmount()
  })
  it('shows the frozen rebalance assessment fields and funding order rather than a generic object label', async () => {
    const w = mountPage(); await monthly(w)
    for (const text of ['历史配置偏离', '新增资金', '票息或自然到期资金', '已有资产', '尚未纳入现金流', '只作评估']) expect(w.text()).toContain(text)
    expect(w.text()).not.toContain('历史再平衡：见具体说明'); w.unmount()
  })
  it('coalesces rapid edits and flushes the final value on unmount', async () => {
    const page = mountPage()
    await monthly(page)
    vi.useFakeTimers()
    try {
      const input = page.get('[name="correction-reason"]')
      await input.setValue('first')
      vi.advanceTimersByTime(200)
      await input.setValue('second')
      vi.advanceTimersByTime(299)
      expect(draftMemory.has('history-edit-drafts')).toBe(false)
      vi.advanceTimersByTime(1)
      expect(draftMemory.has('history-edit-drafts')).toBe(true)
      await input.setValue('last')
    } finally {
      page.unmount()
      vi.useRealTimers()
    }
    const restored = mountPage()
    await flushPromises()
    expect(restored.get<HTMLTextAreaElement>('[name="correction-reason"]').element.value).toBe('last')
    restored.unmount()
  })
  it('restores edited snapshot sources and reason after session expiry, revalidates the original, and obtains a new preview', async () => {
    const firstClient = transport(), first = mountPage(firstClient); await monthly(first); await fillSnapshot(first)
    await first.get('form').trigger('submit'); await flushPromises(); expect(first.find('[data-commit]').exists()).toBe(true)
    api.state.sessionEpoch++; api.state.authenticated = false; first.unmount()
    api.state.authenticated = true
    let finish!: (value: unknown) => void
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0`
    const client = transport({ [path]: () => new Promise(resolve => { finish = resolve }) }), restored = mountPage(client); await flushPromises()
    expect(restored.text()).toContain('已恢复未提交更正草稿'); expect(restored.find('[data-commit]').exists()).toBe(false)
    expect(client.calls.filter(c => c.path.endsWith('/preview/'))).toHaveLength(0)
    finish(wire.history.snapshot_original); await flushPromises()
    expect((restored.get('[name="revision-0"]').element as HTMLInputElement).value).toBe(wire.history.snapshot_request.corrections[0]!.revision_id)
    expect((restored.get('[name="correction-reason"]').element as HTMLTextAreaElement).value).toBe(wire.history.snapshot_request.reason)
    await restored.get('form').trigger('submit'); await flushPromises()
    expect(client.calls.filter(c => c.path.endsWith('/preview/'))).toHaveLength(1)
    expect(client.calls.filter(c => c.path.endsWith('/commit/'))).toHaveLength(0)
    expect(localStorage.length + sessionStorage.length).toBe(0); restored.unmount()
  })
  it('restores report amendment IDs, include-new choice and reason after leaving the page', async () => {
    const first = mountPage(); await flushPromises(); await first.get('[data-history-kind="SEMIANNUAL"]').trigger('click'); await flushPromises(); await first.get('[data-artifact]').trigger('click'); await flushPromises()
    await first.get('[name="snapshot-amendment-0"]').setValue(wire.history.report_request.snapshot_amendment_ids[0])
    await first.get('[name="include-new-snapshots"]').setValue(true); await first.get('[name="correction-reason"]').setValue('恢复报告更正草稿'); first.unmount()
    const restored = mountPage(); await flushPromises()
    expect(restored.text()).toContain('已恢复未提交更正草稿')
    expect((restored.get('[name="snapshot-amendment-0"]').element as HTMLInputElement).value).toBe(wire.history.report_request.snapshot_amendment_ids[0])
    expect((restored.get('[name="include-new-snapshots"]').element as HTMLInputElement).checked).toBe(true)
    expect((restored.get('[name="correction-reason"]').element as HTMLTextAreaElement).value).toBe('恢复报告更正草稿'); restored.unmount()
  })
  it.each(['hash', 'strategy', 'kind'])('blocks a restored correction when original %s changed', async scenario => {
    const first = mountPage(); await monthly(first); await fillSnapshot(first); first.unmount()
    const changed = clone(wire.history.snapshot_original)
    if (scenario === 'hash') changed.data.original_hash = 'a'.repeat(64)
    else if (scenario === 'kind') changed.data.artifact_kind = 'REPORT'
    else {
      const bindings = changed.data.strategy_bindings as Record<string, { id: string }>
      bindings['2026-10']!.id = '00000000-0000-0000-0000-000000000001'
      changed.data.effective.strategy!.id = bindings['2026-10']!.id; changed.data.original.payload.strategy!.id = bindings['2026-10']!.id
    }
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0`
    const client = transport({ [path]: changed }), restored = mountPage(client); await flushPromises()
    expect(restored.text()).toContain('已恢复未提交更正草稿'); expect(restored.find('[data-preview]').exists()).toBe(false)
    expect(client.calls.some(c => c.options?.method === 'POST')).toBe(false)
    expect(restored.text()).toContain('返回数据不符合已发布合同'); restored.unmount()
  })
  it('clears the old edit draft when the user chooses a new target or explicitly abandons it', async () => {
    const first = mountPage(); await monthly(first); await fillSnapshot(first)
    await first.get('[data-history-kind="SEMIANNUAL"]').trigger('click'); await flushPromises(); await first.get('[data-artifact]').trigger('click'); await flushPromises()
    expect((first.get('[name="correction-reason"]').element as HTMLTextAreaElement).value).toBe('')
    await first.get('[name="correction-reason"]').setValue('明确放弃此草稿'); await first.get('[data-discard-draft]').trigger('click'); first.unmount()
    const restored = mountPage(); await flushPromises(); expect(restored.text()).not.toContain('已恢复未提交更正草稿'); expect(restored.find('[name="correction-reason"]').exists()).toBe(false); restored.unmount()
  })
  it('does not recreate an explicitly logged-out edit draft during unmount', async () => {
    const first = mountPage(); await monthly(first); await fillSnapshot(first)
    api.state.sessionEpoch++; api.state.authenticated = false; draftMemory.clear(); first.unmount()
    api.state.authenticated = true
    const restored = mountPage(); await flushPromises(); expect(restored.find('[name="revision-0"]').exists()).toBe(false); expect(draftMemory.size).toBe(0); restored.unmount()
  })
  it('does not restore the prior account draft after the client clears account memory', async () => {
    const first = mountPage(); await monthly(first); await fillSnapshot(first)
    draftMemory.clear(); unresolvedMutations.clear(); api.state.sessionEpoch++
    expect(draftMemory.size).toBe(0)
    first.unmount()
    const next = mountPage(); await monthly(next)
    expect(next.get<HTMLInputElement>('[name="revision-0"]').element.value).toBe('')
    expect(next.get<HTMLTextAreaElement>('[name="correction-reason"]').element.value).toBe('')
    next.unmount()
  })
  it.each([new ApiError(409, 'PREVIEW_EXPIRED'), new ApiError(503, 'PERSISTENCE_BUSY')])(
    'ignores stale %s commit failures after switching accounts', async failure => {
      let finish!: (value: ApiError) => void
      const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/commit/`
      const first = mountPage(transport({ [path]: () => new Promise<ApiError>(resolve => { finish = resolve }) }))
      await monthly(first); await fillSnapshot(first)
      await first.get('form').trigger('submit'); await flushPromises()
      await first.get('[name="confirm-correction"]').setValue(true); await first.get('[data-commit]').trigger('click')
      expect(unresolvedMutations.size).toBe(1)
      draftMemory.clear(); unresolvedMutations.clear(); api.state.sessionEpoch++
      await flushPromises()
      expect(first.find('[data-exact-retry]').exists()).toBe(false)
      const next = mountPage(); await monthly(next)
      await next.get('[name="correction-reason"]').setValue('当前账号草稿')
      finish(failure); await flushPromises()
      expect(first.find('[data-exact-retry]').exists()).toBe(false)
      expect(first.text()).not.toContain(failure.code)
      expect(unresolvedMutations.size).toBe(0)
      first.unmount(); next.unmount()
      const restored = mountPage(); await flushPromises()
      expect(restored.get<HTMLTextAreaElement>('[name="correction-reason"]').element.value).toBe('当前账号草稿')
      restored.unmount()
    },
  )
  it('keeps the exact request recoverable across same-account expiry while ignoring the stale response', async () => {
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/commit/`
    const first = mountPage(transport({ [path]: () => {
      api.state.sessionEpoch++; api.state.authenticated = false
      return new ApiError(403, 'SESSION_EXPIRED')
    } }))
    await monthly(first); await fillSnapshot(first); await first.get('form').trigger('submit'); await flushPromises()
    await first.get('[name="confirm-correction"]').setValue(true); await first.get('[data-commit]').trigger('click'); await flushPromises()
    first.unmount(); api.state.authenticated = true
    const restored = mountPage(transport({ [path]: { ...wire.history.snapshot_commit, replayed: true } })); await flushPromises()
    expect(unresolvedMutations.size).toBe(1)
    await restored.get('[data-exact-retry]').trigger('click'); await flushPromises()
    expect(restored.text()).toContain('已恢复原成功回执')
    expect(unresolvedMutations.size).toBe(0)
    restored.unmount()
  })
  it('keeps independent drafts when switching report periods and categories', async () => {
    const first = clone(wire.history.report_original), index = clone(wire.history.list)
    const secondId = '00000000-0000-0000-0000-000000000002'
    const entry = index.data.find(row => row.artifact_id === first.data.artifact_id)!
    index.data.push({ ...entry, artifact_id: secondId })
    const second = clone(first); second.data.artifact_id = secondId; second.data.original.artifact_id = secondId
    const secondPath = `/api/v1/history/reports/${secondId}/?mode=ORIGINAL&review=1&amendment_limit=50&amendment_offset=0`
    const w = mountPage(transport({ '/api/v1/history/?limit=50&offset=0&category=SEMI_ANNUAL': index, [secondPath]: second }))
    await flushPromises(); await w.get('[data-history-kind="SEMIANNUAL"]').trigger('click'); await flushPromises()
    expect(w.find('dialog').exists()).toBe(false)
    await w.get('[data-artifact]').trigger('click'); await flushPromises()
    const reason = () => w.get<HTMLTextAreaElement>('[name="correction-reason"]')
    const amendment = () => w.get<HTMLInputElement>('[name="snapshot-amendment-0"]')
    const choose = async (id: string) => { await w.get('select[aria-label="报告期"]').setValue(id); await flushPromises() }
    await reason().setValue('第一期更正依据')
    await amendment().setValue(wire.history.report_request.snapshot_amendment_ids[0])
    await choose(secondId)
    expect(reason().element.value).toBe('')
    expect(amendment().element.value).toBe('')
    await reason().setValue('第二期更正依据')
    await w.get('[data-history-kind="ANNUAL"]').trigger('click'); await flushPromises()
    expect(w.find('dialog').exists()).toBe(false)
    await w.get('[data-artifact]').trigger('click'); await flushPromises()
    expect(reason().element.value).toBe('')
    await w.get('[data-history-kind="SEMIANNUAL"]').trigger('click'); await flushPromises()
    await w.get('[data-artifact]').trigger('click'); await flushPromises()
    expect(reason().element.value).toBe('第一期更正依据')
    expect(amendment().element.value).toBe(wire.history.report_request.snapshot_amendment_ids[0])
    await choose(secondId)
    expect(reason().element.value).toBe('第二期更正依据')
    expect(amendment().element.value).toBe('')
    w.unmount()
  })
  it('retains editable sources after a known commit rejection within the same epoch without retaining its preview', async () => {
    const path = `/api/v1/history/snapshots/${wire.history.snapshot_original.data.artifact_id}/amendments/commit/`
    const client = transport({ [path]: new ApiError(409, 'PREVIEW_EXPIRED') })
    const first = mountPage(client); await monthly(first); await fillSnapshot(first); await first.get('form').trigger('submit'); await flushPromises()
    await first.get('[name="confirm-correction"]').setValue(true); await first.get('[data-commit]').trigger('click'); await flushPromises(); first.unmount()
    const restored = mountPage(); await flushPromises()
    expect((restored.get('[name="revision-0"]').element as HTMLInputElement).value).toBe(wire.history.snapshot_request.corrections[0]!.revision_id)
    expect((restored.get('[name="correction-reason"]').element as HTMLTextAreaElement).value).toBe(wire.history.snapshot_request.reason)
    expect(restored.find('[data-commit]').exists()).toBe(false); expect(unresolvedMutations.size).toBe(0); restored.unmount()
  })
})

it('bridges frozen totals, real positions and signed ledger entries at their original scales',()=>{
  const review = {
    totals:{gross:{change:'9007199254740993.000001'},net:{change:'9007199254740992.99'}},
    assets:['gold','equity','bond','cash'].map((scope,i)=>({scope,change:['0.000001','9007199254740990','1','4'][i]!})),
    pending_investment:{change:'1.00'},cash_reconciliation:{change:'-3'},
    simulated_pending_investment:{change:'80'},unexplained_cash_change:'0.125',
    cash_movements:{SALARY:'10',EXPENSE:'-2.125',INVESTMENT_BUY:'-6',BOND_COUPON:'2'},
  }
  const result = wealthBridge(review)
  expect(result.layer1.debt_impact).toBe('-0.010001')
  expect(result.layer2.real_sum).toBe(result.layer1.gross_change)
  expect(result.layer2.simulated_pending_investment_change).toBe('80')
  expect(result.layer3).toMatchObject({external_flow_F:'7.875',internal_flow_I:'-4',residual_R:'0.125'})
  expect(wealthBridge({...review,pending_investment:null}).layer2.real_sum).toBeNull()
  expect(wealthBridge({...review,assets:[]}).layer2.real_sum).toBeNull()
  expect(wealthBridge({...review,cash_movements:null}).layer3.external_flow_F).toBeNull()
  expect(wealthBridge(null).layer1.debt_impact).toBeNull()
})
