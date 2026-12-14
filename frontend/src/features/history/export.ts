import { record } from '../read/decode'

const sections = ['cash_positions', 'holdings', 'bond_holdings', 'cashflow_events',
  'investment_settlements', 'monthly_snapshots'] as const

export function csvCell(value: unknown) {
  let text = String(value ?? '')
  if (!/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(text) && /^\s*[=+@\-\t\r\n]/.test(text)) text = "'" + text
  return '"' + text.replaceAll('"', '""') + '"'
}

export function ledgerCsv(bundle: Record<string, unknown>) {
  const columns = new Set<string>(['section'])
  const rows: Record<string, unknown>[] = []
  function add(section: string, row: Record<string, unknown>) {
    for (const key of Object.keys(row)) columns.add(key)
    rows.push({ ...row, section })
  }
  for (const key of sections) {
    const entries = bundle[key]
    if (!Array.isArray(entries)) throw new Error()
    for (const entry of entries) add(key, record(entry))
  }
  const summary = record(bundle.performance_summary)
  const flat: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(summary)) {
    if (value && typeof value === 'object') {
      const metric = record(value)
      flat[key] = metric.value
      flat[key + '_reason'] = metric.not_evaluated_reason
    } else flat[key] = value
  }
  add('performance_summary', flat)
  const keys = [...columns]
  return '\uFEFF' + [keys.map(csvCell).join(','), ...rows.map(row =>
    keys.map(key => csvCell(row[key])).join(','))].join('\r\n')
}

export function downloadLedger(raw: unknown, format: 'JSON' | 'CSV') {
  const bundle = record(raw)
  if (bundle.schema_version !== 'ledger-export-v1' || bundle.currency !== 'CNY' ||
    !sections.every(key => Array.isArray(bundle[key])) || !bundle.performance_summary) throw new Error()
  const csv = format === 'CSV'
  const blob = new Blob([csv ? ledgerCsv(bundle) : JSON.stringify(bundle, null, 2)],
    { type: csv ? 'text/csv;charset=utf-8' : 'application/json;charset=utf-8' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  try {
    link.download = 'pam-ledger-' + new Date().toISOString().slice(0, 10) + (csv ? '.csv' : '.json')
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  }
}
