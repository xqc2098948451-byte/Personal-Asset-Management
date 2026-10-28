import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import RiskView from '../../views/RiskView.vue'
import { api, ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import rc02 from '../../../../docs/implementation/evidence/WU-041/rc02-cases.json'

afterEach(() => { api.state.authenticated = null })
describe('WU036 persisted risk display', () => {
  it.each(rc02.cases)('preserves independent release RC02 $case_id with exact rules, coverage and real dates', async vector => {
    const dto = clone(wire.risk_cases[0]!)
    const known = dto.data.known_findings[0]!, unknown = dto.data.unknown_rules[0]!
    dto.data.known_findings = vector.expected.known_ids.map((id, index) => {
      const row = clone(known)
      Object.assign(row, { rule_id: id, status: vector.expected.levels[index], level: vector.expected.levels[index],
        current: vector.values[Number(id.split('_')[1])], reason: vector.expected.rule_reasons[Number(id.split('_')[1])] })
      row.definition.rule_id = id
      return row
    })
    dto.data.unknown_rules = vector.expected.unknown_ids.map(id => {
      const row = clone(unknown); row.rule_id = id; row.definition.rule_id = id
      return row
    })
    Object.assign(dto.data, { investment_risk_status: vector.expected.risk, worst_known_risk: vector.expected.worst,
      data_status: vector.data_status, reason: vector.expected.reason, data_issues: [] })
    Object.assign(dto.data.evaluation_coverage, vector.expected.coverage)
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': dto }) } })
    await flushPromises()
    const labels: Record<string, string> = { RED: '需人工检查', YELLOW: '需关注', GREEN: '区间内', NOT_EVALUATED: '无法可靠评估' }
    expect(w.get('[aria-label^="投资风险："]').attributes('aria-label')).toBe(`投资风险：${labels[vector.expected.risk]}`)
    expect(w.getComponent({ name: 'RiskSummary' }).props('summary').data_status).toBe(vector.data_status)
    expect(w.text()).toContain(vector.expected.coverage.complete ? '全部可评估' : '部分覆盖')
    const evidence = w.getComponent({ name: 'FindingsEvidence' }).props('rows')
    expect(evidence.map((row: typeof known) => row.definition.rule_id)).toEqual([...vector.expected.known_ids, ...vector.expected.unknown_ids])
    expect(evidence.flatMap((row: typeof known) => row.input_dates.map(day => day.as_of_date))).toEqual(
      Array(vector.values.length).fill('2026-10-12'))
    expect(w.text()).toContain(`当前规则 ${vector.expected.coverage.total_current_rules} 项`)
    expect(w.text()).toContain(`可评估 ${vector.expected.coverage.evaluable_applicable_rules} 项`)
    expect(w.text()).toContain(`关键未知 ${vector.expected.coverage.critical_unknown_rules} 项`)
    expect(w.find('[role="alert"]').exists()).toBe(false)
    w.unmount()
  })
  it.each([
    [0, '需人工检查', 'RED', false], [1, '无法可靠评估', 'YELLOW', false],
    [2, '区间内', 'GREEN', true], [3, '需关注', 'YELLOW', true],
  ] as const)('preserves server aggregate case %s, known risk and coverage', async (index, status, worst, complete) => {
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': wire.risk_cases[index] }) } })
    await flushPromises()
    expect(w.get('[aria-label^="投资风险："]').attributes('aria-label')).toBe(`投资风险：${status}`)
    expect(w.text()).toContain(complete ? '全部可评估' : '部分覆盖')
    expect(w.text()).toContain(`已知最严重风险：${{ RED: '需人工检查', YELLOW: '需关注', GREEN: '区间内' }[worst]}`)
    expect(w.text()).toContain('数据状态')
    w.unmount()
  })
  it('keeps red/yellow/info order, six finding fields, true dates and independent data issues', async () => {
    const root = clone(wire.risk_cases[0]!)
    const yellow = clone(root.data.known_findings[0]!); yellow.status = 'YELLOW'; yellow.definition.rule_id = 'yellow_rule'
    root.data.known_findings.unshift(yellow)
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': root }) } })
    await flushPromises()
    const text = w.text(), headings = w.findAll('h2').map(row => row.text())
    expect(headings.indexOf('当前红色事项')).toBeLessThan(headings.indexOf('当前黄色事项'))
    expect(headings.indexOf('当前黄色事项')).toBeLessThan(headings.indexOf('信息事项'))
    for (const value of ['模块 / 范围', '当前值', '目标 / 阈值', '原因', '数据日期', '2026-10-12', '60 %', 'MANUAL_REVIEW_DEVIATION', '数据问题', 'INPUT_MISSING', 'BEHIND', '输入证据', 'strategy_version', '下方容忍带：5 %', '上方容忍带：10 %']) expect(text).toContain(value)
    expect(w.get('[data-count="RED"]').text()).toContain('1')
    expect(w.get('[data-count="YELLOW"]').text()).toContain('1')
    expect(w.get('[data-count="INFO"]').text()).toContain('1')
    const information = w.findAll('details.collapsible-section').find(section => section.find('h2').text() === '信息事项')!
    expect(information.get('p').text()).not.toContain('INFO')
    w.unmount()
  })
  it('paginates resolved evidence without leaking it into current risk', async () => {
    const resolved = clone(wire.assets.resolved)
    const finding = clone(wire.risk_cases[0]!.data.known_findings[0]!)
    Object.assign(resolved.data, { resolved_findings: [{ id: 'event-1', previous_finding_id: finding.finding_id,
      previous_assessment_id: 'old-assessment', previous_run_id: 'old-run', previous_strategy_version_id: 'old-strategy',
      rule_id: finding.rule_id, rule_version: finding.rule_version, module: finding.module, scope: finding.scope,
      finding, resolution_reason: 'STRATEGY_SUPERSEDED', resolved_at: '2026-10-13T09:30:00+08:00',
      created_at: '2026-10-13T09:30:00+08:00', new_assessment_id: 'new-assessment', new_run_id: 'new-run',
      new_strategy_version_id: 'new-strategy', valuation_date: '2026-10-13', calculated_at: '2026-10-13T08:00:00+08:00' }] })
    resolved.pagination.count = 51
    const next = clone(wire.assets.resolved); next.pagination.offset = 50; next.pagination.count = 51
    const transport = fixtureTransport({ '/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=0': resolved,
      '/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=50': next })
    const w = mount(RiskView, { props: { transport } }); await flushPromises()
    expect(w.text()).not.toContain('STRATEGY_SUPERSEDED')
    await w.get('button[data-mode="resolved"]').trigger('click'); await flushPromises()
    expect(w.text()).toContain('策略版本替代'); expect(w.text()).toContain('old-strategy'); expect(w.text()).toContain('2026-10-13')
    expect(w.get('.resolved-event h3').text()).toBe('策略版本替代')
    expect(w.get('.resolved-event details').text()).toContain('STRATEGY_SUPERSEDED')
    expect(w.find('[data-count="RED"]').exists()).toBe(false)
    await w.get('button[aria-label="下一页已解除事项"]').trigger('click'); await flushPromises()
    expect(w.text()).toContain('暂无记录')
    await w.get('button[data-mode="current"]').trigger('click'); await flushPromises()
    expect(w.text()).not.toContain('STRATEGY_SUPERSEDED')
    expect(transport.calls.every(row => row.options === undefined)).toBe(true)
    w.unmount()
  })
  it.each([403, 503])('shows HTTP %s without a normal risk state', async status => {
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'READ_UNAVAILABLE') }) } })
    await flushPromises(); expect(w.find('[role="alert"]').exists()).toBe(true)
    expect(w.find('[aria-label^="投资风险："]').exists()).toBe(false); w.unmount()
  })
  it('shows loading, rejects malformed evidence and preserves old view on failed refresh', async () => {
    let done!: (value: unknown) => void, failing = false
    const transport = { request: async <T,>() => {
      if (failing) throw new ApiError(503, 'READ_UNAVAILABLE')
      return await new Promise<unknown>(resolve => { done = resolve }) as T
    } }
    const w = mount(RiskView, { props: { transport } }); await nextTick(); expect(w.text()).toContain('正在读取')
    done(wire.risk_cases[0]); await flushPromises(); failing = true
    await w.get('button').trigger('click'); await flushPromises()
    expect(w.text()).toContain('保留上次成功视图'); expect(w.text()).toContain('需人工检查'); w.unmount()
    const bad = clone(wire.risk_cases[0]!); Object.assign(bad.data.known_findings[0]!.input_dates[0]!, { as_of_date: 'today' })
    const broken = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': bad }) } }); await flushPromises()
    expect(broken.text()).toContain('不符合已发布合同'); broken.unmount()
  })
  it.each([
    ['all-critical-unknown', 'NOT_EVALUATED', '无法可靠评估', 'MISSING'],
    ['green-with-noncritical-unknown', 'GREEN', '区间内', 'STALE'],
    ['yellow-with-noncritical-unknown', 'YELLOW', '需关注', 'CONFLICT'],
  ] as const)('preserves additional RC-02 matrix %s without client aggregation', async (scenario, overall, expected, dataStatus) => {
    const root = clone(wire.risk_cases[0]!)
    root.data.investment_risk_status = overall; root.data.data_status = dataStatus
    if (scenario === 'all-critical-unknown') Object.assign(root.data, { known_findings: [], worst_known_risk: null })
    else { root.data.known_findings[0].status = overall; root.data.worst_known_risk = overall; root.data.unknown_rules[0].definition.critical = false; root.data.evaluation_coverage.critical_unknown_rules = 0 }
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': root }) } }); await flushPromises()
    expect(w.get('[aria-label^="投资风险："]').attributes('aria-label')).toBe(`投资风险：${expected}`)
    expect(w.getComponent({ name: 'RiskSummary' }).props('summary').data_status).toBe(dataStatus)
    expect(w.text()).toContain('部分覆盖'); w.unmount()
  })
  it('accepts explicitly not-applicable null status and preserves its reason', async () => {
    const root = clone(wire.risk_cases[2]!)
    const inactive = clone(root.data.known_findings[0]!); Object.assign(inactive, { status: null, applicable: false, reason: 'YTM_DISABLED' }); inactive.definition.rule_id = 'inactive_ytm'
    Object.assign(root.data, { not_applicable_rules: [inactive] })
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': root }) } }); await flushPromises()
    expect(w.text()).toContain('YTM_DISABLED'); expect(w.text()).toContain('不适用'); expect(w.find('[role="alert"]').exists()).toBe(false); w.unmount()
  })
  it.each(['lifecycle', 'status'])('rejects invalid current finding %s rather than hiding it from current lists', async key => {
    const root = clone(wire.risk_cases[0]!)
    Object.assign(root.data.known_findings[0]!, { [key]: key === 'lifecycle' ? 'RESOLVED' : 'UNKNOWN_LEVEL' })
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': root }) } }); await flushPromises()
    expect(w.text()).toContain('不符合已发布合同'); expect(w.find('[data-count="RED"]').exists()).toBe(false); w.unmount()
  })
})
