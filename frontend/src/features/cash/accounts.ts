import { decimal, integer, invalid, list, nullable, record, text } from '../read/decode'
import { useResource, type ReadTransport } from '../read/resource'

export async function readCashAccounts(transport: ReadTransport) {
  const response = record(await transport.request('/api/v1/cash/calibration-context/'))
  const accounts = list(record)(record(response.data).cash_positions)
    .filter(row => row.cash_kind !== 'FIXED_EXPENSE' && row.archived !== true)
    .map(row => {
      const amount = record(row.amount)
      if (amount.unit !== 'CNY' || amount.scale !== 2) return invalid()
      return { id: text(row.position_id), revision: text(row.revision_id),
        name: row.storage_label === undefined ? null : nullable(text)(row.storage_label), balance: decimal(amount.value) }
    })
  return { generation: integer(response.data_generation), accounts }
}

export function useCashAccounts(transport: ReadTransport, immediate = true) {
  const resource = useResource(() => readCashAccounts(transport), undefined, { immediate })
  function ensure() {
    if (!resource.value.value && !resource.busy.value) void resource.refresh()
  }
  return { ...resource, ensure }
}

export type CashAccount = Awaited<ReturnType<typeof readCashAccounts>>['accounts'][number]
