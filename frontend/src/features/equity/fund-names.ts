import catalog from './confirmed-fund-names.json'
import { goldLabels } from '../gold/names'

type Identity = { share_code: string; parent_code: string; share_class: string; currency: string; manager_name: string | null; target_index: string; share_name?: string | null }
const names = new Map(catalog.members.map(row => [row.share_code, row]))
export function displayFund(code: string | null | undefined): boolean {
  return names.get(code ?? '')?.currency !== 'USD'
}
// Exact official share names already accepted in backend/pam/market/data/source01-v1.json.
const heldNames: Record<string, string> = {
  '000307': '易方达黄金ETF联接A',
  '020602': '易方达中证红利低波动ETF联接发起式A',
  '021707': '富国中证红利低波动ETF发起式联接A',
}

/** Code-bound display label only; never infers the owner's bucket or valuation eligibility. */
export function holdingFundName(code: string | null | undefined): string {
  const saved = names.get(code ?? '')
  if (saved) return saved.kind === 'PARENT' ? `${saved.name}（主基金名称）` : saved.name
  return heldNames[code ?? ''] ?? goldLabels[code ?? '']?.name ?? '名称未提供'
}

/** Display enrichment only. Never supplies eligibility, NAV or valuation inputs. */
export function fundName(row: Identity): string {
  const saved = names.get(row.share_code)
  if (!saved || (['parent_code', 'share_class', 'currency', 'target_index'] as const).some(key => saved[key] !== row[key])) return '名称未提供'
  if (row.share_name?.trim()) return row.share_name
  if (saved.manager_name !== row.manager_name) return '名称未提供'
  return saved.kind === 'PARENT' ? `${saved.name}（主基金名称）` : saved.name
}
