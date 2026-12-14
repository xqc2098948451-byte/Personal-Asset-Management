export const kinds = ['固定支出预算', '年付账单预算', '还款', '预计定投', '债券付息', '债券到期回款', '债券回款'] as const
export type Entry = { date: string; kind: typeof kinds[number]; minor: bigint }
export type Expense = { cadence: 'MONTHLY' | 'ANNUAL'; due_month: number | null; amount_minor: string | number; paid: bigint; status: string }

export function plusDays(date: string, days: number) {
  return new Date(Date.parse(date) + days * 86400000).toISOString().slice(0, 10)
}

export function due(date: string, start: string, frequency: string) {
  if (date < start) return false
  const weekday = new Date(date).getUTCDay()
  if (frequency === 'WORKDAY') return weekday > 0 && weekday < 6
  if (frequency === 'WEEKLY') return weekday === new Date(start).getUTCDay()
  if (frequency === 'MONTHLY') return date.slice(8) === start.slice(8) ||
    (date.slice(8) < start.slice(8) && plusDays(date, 1).endsWith('-01'))
  return frequency === 'DAILY'
}

export function budgets(start: string, days: number, expenses: Expense[]) {
  const rows: Entry[] = []
  for (let i = 0; i < days; i++) {
    const date = plusDays(start, i)
    if (i && !date.endsWith('-01')) continue
    for (const item of expenses) {
      const annual = item.cadence === 'ANNUAL'
      if (annual && item.due_month !== Number(date.slice(5, 7))) continue
      const current = annual ? date.slice(0, 4) === start.slice(0, 4) : i === 0
      if (current && item.status === 'PAID') continue
      const remaining = BigInt(item.amount_minor) - (current ? item.paid : 0n)
      if (remaining > 0n) rows.push({ date, kind: annual ? '年付账单预算' : '固定支出预算', minor: -remaining })
    }
  }
  return rows
}

// Only fixed labels and validated dates cross the export boundary. All lines fit 75 octets.
export function calendar(rows: Entry[], now = new Date()) {
  const stamp = now.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PAM//Cash Schedule//ZH', 'CALSCALE:GREGORIAN']
  const seen = new Set<string>()
  for (const row of rows) {
    const index = kinds.indexOf(row.kind)
    if (index < 0 || !/^\d{4}-\d{2}-\d{2}$/.test(row.date) || plusDays(row.date, 0) !== row.date) continue
    const date = row.date.replaceAll('-', ''), uid = date + '-' + index + '@schedule.pam'
    if (seen.has(uid)) continue
    seen.add(uid)
    lines.push('BEGIN:VEVENT', 'UID:' + uid, 'DTSTAMP:' + stamp, 'DTSTART;VALUE=DATE:' + date,
      'DTEND;VALUE=DATE:' + plusDays(row.date, 1).replaceAll('-', ''), 'SUMMARY:' + row.kind, 'TRANSP:TRANSPARENT', 'END:VEVENT')
  }
  return [...lines, 'END:VCALENDAR', ''].join('\r\n')
}
