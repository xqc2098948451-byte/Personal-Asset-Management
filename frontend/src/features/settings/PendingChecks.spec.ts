import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import PendingChecks from './PendingChecks.vue'
import type { MonitorIssue } from './monitoring'

const policy: MonitorIssue = { id: 'policy', category: '估值与账户', source: '执行约束', section: 'pending',
  status: '待配置', detail: 'EXECUTION_POLICY_MISSING', checkedAt: '2026-11-21T03:00:00Z', businessDate: '2026-11-20',
  rules: [{ module: 'EXECUTION', rule_id: 'purchase_execution', rule_version: 'v1', scope: 'holding_test' }],
  dependencies: ['configuration'] }
const purchase: MonitorIssue = { ...policy, id: 'purchase', detail: 'PURCHASE_CONSTRAINT_MISSING', status: '待确认',
  dependencies: ['current'], businessDate: null }
const delivery: MonitorIssue = { id: 'backup', category: '备份与维护', source: '备份与恢复', status: '待交付', section: 'pending',
  detail: 'INDEPENDENT_COPY_NOT_DELIVERED', businessDate: null, checkedAt: null }

describe('pending diagnostics', () => {
  it('leads with the two distinct execution issues and retains their own technical evidence', () => {
    const snapshot: MonitorIssue = { ...delivery, id: 'snapshot', detail: 'NO_SNAPSHOT_RECORD', source: '月度快照', status: '待确认' }
    const maintenance: MonitorIssue = { ...delivery, id: 'maintenance', detail: 'NO_MAINTENANCE_RECORD', source: '维护记录', status: '待确认' }
    const w = mount(PendingChecks, { props: { rows: [snapshot, delivery, maintenance, purchase, policy], complete: true } })
    const items = w.findAll('li.pending-item')
    expect(items.map(item => item.get('h4').text())).toEqual(['申购状态的风险提示规则待补全', '基金申购状态缺少依据',
      '月末资产记录', '最近一次系统维护', '备份与恢复'])
    expect(items[0]!.text()).toContain('正常、限额或暂停')
    expect(items[1]!.text()).toContain('申购公告')
    expect(items[2]!.text()).toContain('查看某个月末的资产情况')
    expect(items[3]!.text()).toContain('最近一次维护的时间和内容')
    expect(items[4]!.text()).toContain('独立副本尚未交付')
    const evidence = items[0]!.get('details')
    expect(evidence.attributes('open')).toBeUndefined()
    for (const fact of ['purchase_execution', 'holding_test', 'configuration', 'EXECUTION_POLICY_MISSING', '2026-11-21 11:00:00', '2026-11-20']) {
      expect(evidence.text()).toContain(fact)
    }
    expect(items[1]!.get('details').text()).toMatch(/业务日期\s*未提供/)
    expect(items[1]!.text()).not.toContain('2026-11-20')
  })
  it('reports only confirmed coverage on an empty, complete read', () => {
    const w = mount(PendingChecks, { props: { rows: [], complete: true } })
    expect(w.text()).toContain('本次检查没有发现待办事项')
    expect(w.findAll('li')).toHaveLength(0)
  })
  it('keeps confirmed tasks visible across partial and empty reads', async () => {
    const w = mount(PendingChecks, { props: { rows: [delivery], complete: false } })
    expect(w.text()).toContain('部分资料尚未取得或已过期')
    expect(w.text()).toContain('独立副本尚未交付')
    await w.setProps({ rows: [] })
    expect(w.text()).toContain('暂时无法判断还有哪些待办事项')
    expect(w.text()).not.toContain('没有发现待办事项')
  })
})
