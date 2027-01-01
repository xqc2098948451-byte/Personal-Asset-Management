import { parseMinor, showMinor } from '../finance/contracts'
import type { CaptureBalance, CaptureDraft } from '../mobile/asset-capture'
import type { calibrationContext } from './contracts'

export type CashPosition = ReturnType<typeof calibrationContext>['cash_positions'][number]
export type ImportedBalances = { revisionKey: string; amounts: Record<string, string>; basis?: string }
type Source = CaptureBalance['source'] | 'WECHAT' | 'CMB'
const channels: { source: Source; title: string; pattern: RegExp }[] = [
  { source: 'ALIPAY', title: '支付宝 · 余额 + 余额宝', pattern: /支付宝|余额宝|\bALIPAY\b/ },
  { source: 'CCB', title: '建行 · 活钱', pattern: /建设银行|建行|\bCCB\b/ },
  { source: 'ABC', title: '农行 · 活期 + 存款', pattern: /农业银行|农行|\bABC\b/ },
  { source: 'MORGAN_000857', title: '摩根天添盈E（000857）', pattern: /(?:^|\D)000857(?!\d)|摩根天添盈E(?![A-Z])/ },
  { source: 'WECHAT', title: '微信 · 零钱 + 零钱通', pattern: /微信|零钱通|\bWECHAT\b/ },
  { source: 'CMB', title: '招行 · 活钱 + 存款', pattern: /招商银行|招行|\bCMB\b/ },
]

export function matchCashLabel(label: string | null) {
  const normalized = (label ?? '').normalize('NFKC').toUpperCase().replace(/[_\s]+/g, ' ').trim()
  const matches = channels.filter(channel => channel.pattern.test(normalized))
  // Never assign one app's total to a joint account.
  return matches.length === 1 ? matches[0].source : null
}

export function reviewRows(positions: CashPosition[], draft?: CaptureDraft) {
  const accounts = positions.filter(row => row.cash_kind !== 'FIXED_EXPENSE')
  const items = draft ? [...draft.cashItems, ...draft.mmfItems] : []
  const grouped = accounts.map(position => ({ position, source: matchCashLabel(position.storage_label) }))
  const rows = channels.map(({ source, title }) => {
    const candidates = grouped.filter(row => row.source === source)
    return { source, title, ambiguous: candidates.length > 1,
      position: candidates.length === 1 ? candidates[0].position : undefined,
      capture: items.find(item => item.source === source),
      manual: source === 'WECHAT' || source === 'CMB' }
  })
  const matched = new Set(rows.map(row => row.position))
  const extra = accounts.filter(row => !matched.has(row)).map(position => ({
    source: null, title: position.storage_label || '未命名存放位置', position,
    capture: undefined, ambiguous: false, manual: true,
  }))
  return { rows: [...rows, ...extra], missingMorgan: rows.some(row => row.source === 'MORGAN_000857' && !row.position) }
}

export function calibrationBasis(generation: number, positions: CashPosition[]) {
  return JSON.stringify([generation, positions.filter(p => p.cash_kind !== 'FIXED_EXPENSE')
    .map(p => [p.position_id, p.revision_id]).sort()])
}

export function validBalance(value: string) {
  if (!/^(?:0|[1-9]\d{0,16})(?:\.\d{1,2})?$/.test(value)) return false
  try { parseMinor(value); return true } catch { return false }
}

// An explicit blank overrides a capture. The recorded balance is never a default.
export function buildCalibrationHandoff(review: ReturnType<typeof reviewRows>, edits: ReadonlyMap<string, string>) {
  if (review.missingMorgan) return null
  const amounts = new Map<string, string>()
  for (const { position, capture } of review.rows) {
    if (!position) continue
    const id = position.position_id
    const input = edits.get(id) ?? capture?.amount
    if (!id || amounts.has(id) || !input || !validBalance(input)) return null
    amounts.set(id, showMinor(parseMinor(input)))
  }
  return amounts.size ? Object.fromEntries(amounts) : null
}
