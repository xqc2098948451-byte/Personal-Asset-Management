/** Display-only comparison. Never replace the ledger balance with legacy account facts. */
export function balanceBasis(total: string | null, rows: readonly { classification: string; amount: string | null; unit: string }[]) {
  const minor = (value: string | null) => value !== null && /^\d+(?:\.\d{1,2})?$/.test(value)
    ? BigInt(value.split('.')[0]!) * 100n + BigInt((value.split('.')[1] ?? '').padEnd(2, '0')) : null
  const target = minor(total)
  const balances = rows.filter(row => row.classification !== 'FIXED_EXPENSE')
  if ((!balances.length && target !== 0n) || balances.some(row => row.unit !== 'CNY' || minor(row.amount) === null)) return null
  const sum = balances.reduce((value, row) => value + minor(row.amount)!, 0n)
  return { accountTotal: `${sum / 100n}.${String(sum % 100n).padStart(2, '0')}`, mismatch: target !== null && sum !== target }
}
