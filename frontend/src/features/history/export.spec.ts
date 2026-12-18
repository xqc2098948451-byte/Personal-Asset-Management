import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { csvCell, ledgerCsv } from './export'
import LedgerExport from './LedgerExport.vue'

const bundle = { schema_version: 'ledger-export-v1', currency: 'CNY', holdings: [], bond_holdings: [],
  cash_positions: [], cashflow_events: [{ label: '=1,"x"', amount_minor: '9007199254740993' }],
  investment_settlements: [], monthly_snapshots: [], performance_summary: { twr: { value: '-0.1' } } }

it('escapes spreadsheet commands, quotes and separators without changing signed decimals', () => {
  for (const prefix of ['=', '+', '-', '@', '\t', '\r', '\n']) {
    expect(csvCell('  ' + prefix + 'cmd')).toBe('"' + "'" + '  ' + prefix + 'cmd"')
  }
  for (const value of ['-1', '+0.01', '-.125']) expect(csvCell(value)).toBe('"' + value + '"')
  const csv = ledgerCsv(bundle)
  expect(csv).toContain(`"'=1,""x""","9007199254740993"`)
  expect(csv).toContain('"-0.1"')
})

it('disables duplicate downloads and reports failures', async () => {
  const request = vi.fn().mockResolvedValueOnce(bundle).mockRejectedValueOnce(new Error())
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  const create = vi.fn(() => 'blob:ledger')
  vi.stubGlobal('URL', { createObjectURL: create, revokeObjectURL: vi.fn() })
  vi.useFakeTimers()
  const view = mount(LedgerExport, { props: { client: { request } } })
  try {
    const [json, csv] = view.findAll('button')
    await json!.trigger('click')
    await flushPromises()
    expect(request).toHaveBeenCalledWith('/api/v1/export/')
    expect(click).toHaveBeenCalledOnce()
    expect(view.text()).toContain('下载已发起')
    await csv!.trigger('click')
    await flushPromises()
    expect(view.get('[role="alert"]').text()).toContain('导出失败')
    expect(click).toHaveBeenCalledOnce()
    vi.runAllTimers()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:ledger')
  } finally {
    view.unmount()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  }
})

it('exports deductions alone or in full bundles and accepts legacy all exports', () => {
  const deductions = { dca_deductions: [{ amount_minor: '9007199254740993' }] }
  for (const data of [{ scope: 'dca_deductions', ...deductions }, { ...bundle, ...deductions }]) {
    expect(ledgerCsv(data)).toContain('"dca_deductions","9007199254740993"')
  }
  expect(ledgerCsv({ ...bundle, scope: 'all' })).not.toContain('dca_deductions')
  expect(() => ledgerCsv({ scope: 'dca_deductions' })).toThrow()
})

it('exports selected sections with their own columns and units',()=>{
  const csv = ledgerCsv({scope:'holdings',holdings:[{units_scaled:'9007199254740993'}],
    bond_holdings:[{face_amount_minor:'10000'}],unit_notes:{money:'分'}})
  expect(csv).toContain('"section","units_scaled"')
  expect(csv).toContain('"section","face_amount_minor"')
  expect(csv).toContain('"unit_notes","money","分"')
  expect(csv).not.toContain('cashflow_events')
})
