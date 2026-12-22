import contract from './read-contract.json' with { type: 'json' }
import goldPool from '../../../backend/tests/fixtures/gold-fund-pool-v1.json' with { type: 'json' }

/** Exported from isolated integrated backend fixtures; never production fallback data. */
export const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T
export const wire = contract
export const bootstrap = { ...wire.assets.overview, data: { ...wire.assets.overview.data,
  emergency_in_strategic_denominator: wire.assets.cash.data.emergency_in_strategic_denominator,
  asset_returns: { bonds: { ...wire.assets.gold.data.unrealized_return, metric_key: 'bond_portfolio.cost_xirr', unit: 'DECIMAL_RATE' },
    gold: wire.assets.gold.data.unrealized_return, equity: wire.assets.equity.data.unrealized_return } } }
export function fixtureTransport(overrides: Record<string, unknown> = {}) {
  const assets: Record<string, unknown> = wire.assets
  const routes: Record<string, unknown> = {
    '/api/v1/overview/': assets.overview, '/api/v1/equity/': assets.equity,
    '/api/v1/gold/': assets.gold, '/api/v1/cash/': assets.cash, '/api/v1/bonds/': assets.bonds,
    '/api/v1/system/fund-checks/': { schema_version: 'system-read-v1', data: { rule_status: 'USER_RULE_UNVERIFIED', rows: [], upcoming: [] } },
    '/api/v1/gold/fund-pool/?kind=quarter': goldPool,
    '/api/v1/bonds/quotes/?limit=50&offset=0': assets.quotes,
    '/api/v1/bonds/cashflows/?limit=50&offset=0': assets.cashflows,
    '/api/v1/risk/': assets.risk, '/api/v1/goals/': assets.goals,
    '/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=0': assets.resolved,
    '/api/v1/system/health/': assets.health, '/api/v1/system/settings/': assets.settings,
    '/api/v1/history/?limit=100&offset=0': wire.history.list,
    ...overrides,
  }
  const calls: Array<{ path: string; options: unknown }> = []
  return { calls, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
    calls.push({ path, options })
    if (path.endsWith('&category=SNAPSHOT') && !(path in routes)) path = path.replace('&category=SNAPSHOT', '')
    if (path in routes) {
      const value = routes[path]
      if (value instanceof Error) throw value
      return clone(value) as T
    }
    if (path.startsWith('/api/v1/equity/fund-pool/')) {
      const url = new URL(path, 'http://synthetic.invalid'), pool = clone(wire.assets.pool)
      const members = pool.data.members.filter(row => row.target_index === url.searchParams.get('bucket'))
      const limit = Number(url.searchParams.get('limit')), offset = Number(url.searchParams.get('offset'))
      pool.data.members = members.slice(offset, offset + limit); pool.pagination = { limit, offset, count: members.length }
      return pool as T
    }
    const snapshot = wire.history.snapshot_original.data.artifact_id
    if (path.startsWith(`/api/v1/history/snapshots/${snapshot}/`)) return clone(wire.history.snapshot_original) as T
    throw new Error(`No synthetic fixture for ${path}`)
  } }
}
