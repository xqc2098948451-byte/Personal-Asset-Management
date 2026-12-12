import { bool, decimal, dictionary, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'

const floor = (value:unknown) => record(value).state === 'UNKNOWN' ? { state:'UNKNOWN' as const } :
  shape({ state:oneOf('SHORTFALL','COVERED'), tier1_minor:integer, tier2_minor:integer,
    cash_used_minor:integer, bond_used_minor:integer, tier1_gap_minor:integer, shortfall_minor:integer })(value)
const plan = shape({
  buy_minor:shape({ equity:integer, bond:integer, gold:integer }),
  q1_minor:dictionary(integer), unallocated_minor:integer,
  q1_destinations:v=>v == null ? [] : list(oneOf('MMF','SHORT_BOND'))(v),
})
const signal = shape({ drawdown:decimal, date:text })
function fmsa(value:unknown) {
  if (value == null) return null
  const snapshot = record(value)
  const signals = dictionary(signal)(snapshot.signals ?? {})
  const valuation = Object.entries(record(snapshot.valuation ?? {})).filter(([,item]) =>
    typeof item === 'number' || typeof item === 'string')
  return { signals:Object.entries(signals).filter(([name])=>/^(sp500|ndx100)/i.test(name)), valuation }
}
const decode = shape({
  assessment_id:text, current:bool, can_confirm:bool, phase:oneOf('ACTIVE','DOWNSHIFT','REARM_PENDING'),
  report:shape({ floor, plan:nullable(plan), tactical_reserved_minor:integer,
    resumed:v=>v == null ? false : bool(v), anomaly:v=>v == null ? false : bool(v), fmsa }),
})
export function capitalStatus(raw:unknown, version:string) {
  const envelope = record(raw)
  if (envelope.strategy_version_id !== version) return invalid()
  const data = decode(envelope.data)
  if (!data.assessment_id) return invalid()
  return data
}
