import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { api, ApiError } from '../../api/client'
import OverviewView from '../../views/OverviewView.vue'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import CashView from '../../views/CashView.vue'
import RiskView from '../../views/RiskView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import type { DataStatus } from '../../api/types'
import type { ReadTransport } from './resource'

const cases = [
  { unit: 'WU031', view: OverviewView, key: 'overview', path: '/api/v1/overview/' },
  { unit: 'WU032', view: EquityView, key: 'equity', path: '/api/v1/equity/' },
  { unit: 'WU033', view: BondsView, key: 'bonds', path: '/api/v1/bonds/' },
  { unit: 'WU034', view: GoldView, key: 'gold', path: '/api/v1/gold/' },
  { unit: 'WU035', view: CashView, key: 'cash', path: '/api/v1/cash/' },
  { unit: 'WU036', view: RiskView, key: 'risk', path: '/api/v1/risk/' },
] as const
const states: Array<[DataStatus, string]> = [['FRESH', '数据有效'], ['STALE', '数据陈旧'], ['MISSING', '数据缺失'], ['CONFLICT', '数据冲突']]
const stubs = { ChartPanel: true, ManualConfirmationDrawer: true }
afterEach(() => { api.state.authenticated = null })
for (const item of cases) describe(`${item.unit} common acceptance matrix`, () => {
  it.each(states)('retains server data status %s and Chinese meaning %s', async (state, expected) => {
    const root = clone(wire.assets[item.key]), risk = clone(wire.assets.risk)
    Object.assign(root.data, { data_status: state }); risk.data.data_status = state
    if (item.key === 'overview') Object.assign(root.data, {
      personal_total: { ...wire.assets.overview.data.personal_total, data_status: state },
    })
    const overrides: Record<string, unknown> = { [item.path]: root }
    if (item.key !== 'risk') overrides['/api/v1/risk/'] = risk
    const w = mount(item.view, { props: { transport: fixtureTransport(overrides) }, global: { stubs } }); await flushPromises()
    expect(w.findAll('[role="status"]').some(node => node.attributes('aria-label') === `数据状态：${expected}`)).toBe(true)
    if (item.key === 'overview') expect(w.find('.dual-status').exists()).toBe(false)
    expect(w.find('input[type="search"]').exists()).toBe(false)
    expect(w.text()).not.toContain('功能尚未开放')
    if (item.key === 'cash') expect(w.find('[aria-label^="投资风险："]').exists()).toBe(false)
    w.unmount()
  })
  it.each([['AUTH_REQUIRED', 403], ['OWNER_REQUIRED', 403], ['CURRENT_ASSESSMENT_UNAVAILABLE', 503]] as const)(
    'does not expose fabricated values after %s', async (code, status) => {
      const w = mount(item.view, { props: { transport: fixtureTransport({ [item.path]: new ApiError(status, code) }) }, global: { stubs } }); await flushPromises()
      expect(w.find('[role="alert"]').exists()).toBe(true)
      expect(w.find('[data-metric-value]').exists()).toBe(false)
      w.unmount()
    })
  it('shows explicit loading before any response', async () => {
    const fallback = fixtureTransport()
    const transport: ReadTransport = { request<T>(path: string) {
      return path === item.path ? new Promise<T>(() => {}) : fallback.request<T>(path)
    } }
    const w = mount(item.view, { props: { transport }, global: { stubs } }); await flushPromises()
    expect(w.text()).toContain('正在读取资料…'); expect(w.find('[data-metric-value]').exists()).toBe(false)
    w.unmount()
  })
})
describe('cross-WU publication binding', () => {
  it.each([
    { view: EquityView, path: '/api/v1/equity/fund-pool/?bucket=sp500&limit=50&offset=0', value: wire.assets.pool },
    { view: BondsView, path: '/api/v1/bonds/quotes/?limit=50&offset=0', value: wire.assets.quotes },
  ])('rejects secondary resource from another strategy on $path', async ({ view, path, value }) => {
    const secondary = clone(value); secondary.strategy_version_id = 'other-strategy'
    const w = mount(view, { props: { transport: fixtureTransport({ [path]: secondary }) }, global: { stubs } }); await flushPromises()
    expect(w.text()).toContain('数据批次或策略不一致')
    w.unmount()
  })
  it('preserves an enabled goal with missing assumptions as not evaluated', async () => {
    const goal = clone(wire.assets.goals); goal.data.assumptions.enabled = true; goal.data.not_evaluated_reason = 'TARGET_MISSING'
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/goals/': goal }) }, global: { stubs } }); await flushPromises()
    expect(w.text()).not.toContain('目标已关闭'); expect(w.text()).toContain('无法可靠评估')
    expect(w.text()).toContain('未提供'); w.unmount()
  })
  it('keeps server unknown aggregate with a known yellow finding', async () => {
    const root = clone(wire.assets.risk); Object.assign(root.data, wire.risk_cases[1]!.data)
    const w = mount(RiskView, { props: { transport: fixtureTransport({ '/api/v1/risk/': root }) }, global: { stubs } }); await flushPromises()
    expect(w.find('[aria-label="投资风险：无法可靠评估"]').exists()).toBe(true)
    expect(w.findAll('[data-state="YELLOW"]').length).toBeGreaterThan(0)
    w.unmount()
  })
})
