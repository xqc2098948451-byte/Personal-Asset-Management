import { oneOf, text, type Decoded } from './decode'

const mode = oneOf('SCHEDULED', 'ON_DEMAND')
const status = oneOf('ACCEPTED', 'MISSING', 'NOT_AVAILABLE', 'UNVERIFIED', 'CONFLICT')
export const optionalReason = (value: unknown) => value == null ? null : text(value)
export const navFields = {
  nav_collection_mode: (value: unknown) => value == null ? null : mode(value),
  nav_status: (value: unknown) => value == null ? null : status(value),
  nav_reason: optionalReason,
}

export const navLabels: Record<string, string> = {
  ON_DEMAND_NOT_HELD: '省流量按需（未持仓不日更）',
  NAV_CONFLICT: '净值存在冲突，暂不显示数值',
  NAV_IDENTITY_UNVERIFIED: '净值份额身份待核验',
  OFFICIAL_NAV_NOT_COLLECTED: '应采待取得',
  ACCEPTED_CANDIDATE_NAV_UNAVAILABLE: '应采待取得',
}

type Metadata = { [K in keyof typeof navFields]?: Decoded<typeof navFields[K]> }
type Reading = Metadata & { status?: string; reason?: string | null }

export function poolNav(value: string | null | undefined, row: Metadata,
  reading: Reading | null | undefined, label: (reason: string) => string) {
  const states = [reading?.status, reading?.nav_status, row.nav_status]
  const reasons = [reading?.reason, reading?.nav_reason, row.nav_reason]
  const reason = reasons.find(Boolean)
  const collection = reading?.nav_collection_mode ?? row.nav_collection_mode
  if (states.includes('CONFLICT') || reasons.some(r => r === 'NAV_CONFLICT' || r === 'CANDIDATE_NAV_CONFLICT')) {
    return { navValue: null, navReason: label('NAV_CONFLICT') }
  }
  if (value != null) return { navValue: value }
  if (reason) return { navValue: null, navReason: label(reason) }
  if (states.includes('UNVERIFIED')) return { navValue: null, navReason: '净值待核验' }
  return { navValue: null, navReason: collection === 'ON_DEMAND' ? label('ON_DEMAND_NOT_HELD')
    : collection === 'SCHEDULED' ? '应采待取得' : '暂无净值' }
}
