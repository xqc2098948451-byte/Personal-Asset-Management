import { record } from '../read/decode'

function legacyMissing(bundle: Record<string, unknown>, key: string) {
  return (bundle.scope ?? 'all') === 'all' && bundle[key] === undefined &&
    (key === 'historical_reports' || key === 'dca_deductions')
}
const sections = {
  dca_deductions: ['dca_deductions'],
  cashflow: ['cash_positions','cashflow_events'], holdings: ['holdings','bond_holdings'],
  settlements: ['investment_settlements'], snapshots: ['monthly_snapshots','historical_reports'],
}
function selected(scope:unknown) {
  if (scope == null || scope === 'all') return Object.values(sections).flat()
  if (typeof scope !== 'string' || !Object.hasOwn(sections,scope)) throw new Error()
  return sections[scope as keyof typeof sections]
}

export function csvCell(value: unknown) {
  let text = String(value ?? '')
  if (!/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(text) && /^\s*[=+@\-\t\r\n]/.test(text)) text = "'" + text
  return '"' + text.replaceAll('"', '""') + '"'
}

export function ledgerCsv(bundle: Record<string, unknown>) {
  const blocks:string[] = []
  function add(section:string, rows:Record<string,unknown>[]) {
    if (!rows.length) return
    const keys = [...new Set(rows.flatMap(row=>Object.keys(row)))]
    blocks.push([['section',...keys],...rows.map(row=>[section,...keys.map(key=>row[key])])]
      .map(row=>row.map(csvCell).join(',')).join('\r\n'))
  }
  for (const key of selected(bundle.scope)) {
    const entries = bundle[key]
    if (legacyMissing(bundle, key)) continue
    if (!Array.isArray(entries)) throw new Error()
    add(key,entries.map(entry=>record(entry)))
  }
  if (bundle.performance_summary) {
    const flat: Record<string, unknown> = {}
    for (const [key,value] of Object.entries(record(bundle.performance_summary))) {
      if (value && typeof value === 'object') {
        const metric = record(value)
        flat[key] = metric.value
        flat[key + '_reason'] = metric.not_evaluated_reason
      } else flat[key] = value
    }
    add('performance_summary',[flat])
  }
  if (bundle.unit_notes) add('unit_notes',Object.entries(record(bundle.unit_notes)).map(([field,unit])=>({field,unit})))
  return '\uFEFF' + blocks.join('\r\n\r\n')
}

export function downloadLedger(raw: unknown, format: 'JSON' | 'CSV', scope = 'all') {
  const bundle = record(raw)
  if (bundle.schema_version !== 'ledger-export-v1' || bundle.currency !== 'CNY' ||
    (bundle.scope ?? 'all') !== scope || (scope==='all' && !bundle.performance_summary) ||
    !selected(scope).every(key=>Array.isArray(bundle[key]) || legacyMissing(bundle, key))) throw new Error()
  const csv = format === 'CSV'
  const blob = new Blob([csv ? ledgerCsv(bundle) : JSON.stringify(bundle, null, 2)],
    { type: csv ? 'text/csv;charset=utf-8' : 'application/json;charset=utf-8' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  try {
    link.download = 'pam-ledger-' + scope + '-' + new Date().toISOString().slice(0, 10) + (csv ? '.csv' : '.json')
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  }
}
