import catalog from './confirmed-fund-names.json'

type Identity = { share_code: string; parent_code: string; share_class: string; currency: string; manager_name: string; target_index: string }
const names = new Map(catalog.members.map(row => [row.share_code, row]))

/** Display enrichment only. Never supplies eligibility, NAV or valuation inputs. */
export function fundName(row: Identity): string {
  const saved = names.get(row.share_code)
  if (!saved || (['parent_code', 'share_class', 'currency', 'manager_name', 'target_index'] as const).some(key => saved[key] !== row[key])) return '名称未提供'
  return saved.kind === 'PARENT' ? `${saved.name}（主基金名称）` : saved.name
}
