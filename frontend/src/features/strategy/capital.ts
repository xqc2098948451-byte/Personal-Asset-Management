import { sameRun } from '../read/contracts'
import { bool, day, decimal, dictionary, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'

const floor = (value:unknown) => record(value).state === 'UNKNOWN' ? { state:'UNKNOWN' as const } :
  shape({ state:oneOf('SHORTFALL','COVERED'), tier1_minor:integer, tier2_minor:integer,
    cash_used_minor:integer, bond_used_minor:integer, tier1_gap_minor:integer, shortfall_minor:integer })(value)
const optionalFlag = (v:unknown) => v == null ? false : bool(v)
const optionalDecimal = (v:unknown) => v == null ? null : decimal(v)
const equity = shape({ sp500:integer, nasdaq100:integer, china_low_vol_dividend:integer })
const barbell = shape({ short:integer, med:integer, long:integer })
const plan = shape({
  equity_minor:v=>v == null ? null : equity(v),
  barbell_minor:v=>v == null ? null : barbell(v),
  us_equity_capped:optionalFlag, us_equity_share:optionalDecimal,
  buy_minor:shape({ equity:integer, bond:integer, gold:integer }),
  q1_minor:dictionary(integer), unallocated_minor:integer,
  q1_destinations:v=>v == null ? [] : list(oneOf('MMF','SHORT_BOND'))(v),
})
const signal = shape({
  drawdown:decimal, data_date:text, fetched_at:nullable(text),
  freshness:oneOf('FRESH','STALE','MISSING','CONFLICT','UNKNOWN'), reason:nullable(text),
})
function fmsa(value:unknown) {
  if (value == null) return null
  const snapshot = record(value)
  const signals = Object.entries(record(snapshot.signals ?? {})).flatMap(([name,raw])=>{
    if (!/^(sp500|ndx100|nasdaq100)/i.test(name) || !raw || typeof raw !== 'object' || Array.isArray(raw)) return []
    const item = record(raw)
    if (item.available === false || item.drawdown == null || !(item.data_date ?? item.date)) return []
    return [[name,signal({ ...item, data_date:item.data_date ?? item.date,
      fetched_at:item.fetched_at ?? snapshot.fetched_at ?? null,
      freshness:item.freshness ?? 'UNKNOWN', reason:item.reason ?? null })] as const]
  })
  const valuation = Object.entries(record(snapshot.valuation ?? {})).filter(([,item]) =>
    typeof item === 'number' || typeof item === 'string')
  return { signals, valuation }
}
const saving = shape({
  event_key:v=>text(v) || invalid(), as_of_date:day, kind:oneOf('SALARY','INCOME'),
  label:nullable(text), amount_minor:v=>integer(v) || invalid(),
})
const decode = shape({
  downshift_mode:v=>v == null ? null : oneOf('AUTO','MANUAL','OFF')(v),
  pending_savings:v=>v == null ? [] : list(saving)(v),
  assessment_id:text, current:bool, can_confirm:bool, phase:oneOf('ACTIVE','DOWNSHIFT','REARM_PENDING'),
  report:shape({ floor, plan:nullable(plan), tactical_reserved_minor:integer,
    drawdown_alert:optionalFlag, portfolio_drawdown:optionalDecimal, drawdown_threshold:optionalDecimal,
    tactical_frozen:optionalFlag,
    limit_conflicts:v=>v == null ? [] : list(shape({ reason:text, codes:list(text), buckets:list(text) }))(v),
    resumed:v=>v == null ? false : bool(v), anomaly:v=>v == null ? false : bool(v), fmsa }),
})
export function capitalStatus(raw:unknown, version:string, expected?:Parameters<typeof sameRun>[0]) {
  const envelope = record(raw)
  if (expected) sameRun(expected, {
    run_id:text(envelope.run_id), strategy_version_id:text(envelope.strategy_version_id),
    data_generation:integer(envelope.data_generation),
  })
  if (envelope.strategy_version_id !== version) return invalid()
  const data = decode(envelope.data)
  if (!data.assessment_id) return invalid()
  return data
}
