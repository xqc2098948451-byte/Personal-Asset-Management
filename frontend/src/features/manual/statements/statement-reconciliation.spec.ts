import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { ApiClient, ApiError } from '../../../api/client'
import { statementPreview } from '../../../../tests/fixtures/statement'
import type { Holding } from '../../read/assets'
import { privacyMode } from '../../theme/privacy'
import { decodeStatementPreview } from './contracts'
import { message } from './format'
import Drawer from './StatementReconciliationDrawer.vue'

describe('fund-statement-preview-v1', () => {
  it('decodes all nested fields without rounding, including pending deductions and paired transfers', () => {
    const preview = statementPreview()
    preview.data.holding_comparison[0].pam_units = '9007199254740993.000001'
    expect(decodeStatementPreview(preview)).toEqual(preview)
  })

  const malformed: [string, (value: any) => void][] = [
    ['version', (v: any) => v.schema_version = 'statement-draft-v1'],
    ['missing generation', (v: any) => delete v.data_generation],
    ['unexpected payload', (v: any) => v.data.raw_pdf = 'unexpected'],
    ['alias', (v: any) => v.data.account_alias = 'not-an-alias'],
    ['invalid date', (v: any) => v.data.period_start = '2026-02-30'],
    ['channel', (v: any) => v.data.channel = 'EMAIL'],
    ['warning keys', (v: any) => v.data.warnings[0].severity = 'WARN'],
    ['warning values', (v: any) => v.data.warnings[1].reported = '12'],
    ['totals', (v: any) => v.data.reported_totals.market_value = 1],
    ['summary', (v: any) => v.data.summary.custody_pairs = -1],
    ['agency label', (v: any) => v.data.agency_labels.AGENCY_CCB = null],
    ['nested shares', (v: any) => v.data.agency_groups[0].holdings[0].shares = '1e3'],
    ['DCA plan', (v: any) => v.data.agency_groups[0].dca_plans[0].amount = '-1'],
    ['status', (v: any) => v.data.tx_diffs[0].status = 'OK'],
    ['diff field', (v: any) => v.data.tx_diffs[0].differences = ['confirmed_shares']],
    ['transaction', (v: any) => v.data.tx_diffs[0].statement.tx_type = 'BUY'],
    ['deduction', (v: any) => v.data.tx_diffs[0].pam.amount = 12],
    ['pair', (v: any) => v.data.tx_diffs[3].statement.pair_id = null],
    ['dividend note', (v: any) => v.data.dividend_diffs[0].already_reflected_note = 'unknown'],
    ['cost flag', (v: any) => v.data.holding_comparison[0].cost_basis_flag = 'OK'],
  ]
  it.each(malformed)('rejects malformed %s', (_, mutate) => {
    const payload = statementPreview()
    mutate(payload)
    expect(() => decodeStatementPreview(payload)).toThrow('INVALID_RESPONSE')
  })
})

enableAutoUnmount(afterEach)
// jsdom lacks native modal methods. The browser suite exercises actual dialog behavior.
HTMLDialogElement.prototype.showModal ??= function () { this.open = true }
HTMLDialogElement.prototype.close ??= function () { this.open = false }
afterEach(() => { privacyMode.value = false })

function open(module: 'equity' | 'gold' = 'equity') {
  const client = new ApiClient()
  client.state.accountId = 15
  const upload = vi.spyOn(client, 'uploadPdf').mockResolvedValue(statementPreview())
  const holding = { holding_id: statementPreview().data.holding_comparison[0].holding_id, module: 'equity' } as Holding
  const onManageHolding = vi.fn()
  const wrapper = mount(Drawer, { props: { client, module, holdings: [holding], onManageHolding } })
  const file = new File(['%PDF-1.7'], 'synthetic.pdf', { type: 'application/pdf' })
  async function select(selected = file) {
    const input = wrapper.get('input[type=file]')
    Object.defineProperty(input.element, 'files', { configurable: true, value: [selected] })
    await input.trigger('change')
    await flushPromises()
  }
  return { client, upload, holding, onManageHolding, wrapper, file, select }
}

describe('官方对账单', () => {
  it('uploads a standard CSV and identifies the parser', async () => {
    const { wrapper, upload, select } = open()
    expect(wrapper.get('input[type=file]').attributes('accept')).toContain('text/csv,.csv')
    const file = new File(['业务分类,基金代码'], 'statement.csv', { type: 'text/csv' })
    const preview = statementPreview()
    Object.assign(preview.data, { parser_id: 'generic_csv_v1' })
    upload.mockResolvedValueOnce(preview)
    await select(file)
    expect(upload).toHaveBeenCalledWith('/api/v1/fund-statements/preview/', file, { channel: 'PDF_UPLOAD' })
    expect(wrapper.text()).toContain('解析器 标准 CSV v1')
    wrapper.unmount()
  })

  it('compares sources, filters rows, folds custody and opens the matching holding', async () => {
    const { wrapper, file, upload, select, onManageHolding, holding } = open()
    await wrapper.get('input[value=WECHAT_DOWNLOAD]').setValue()
    upload.mockResolvedValueOnce(statementPreview('WECHAT_DOWNLOAD'))
    await select()
    expect(upload).toHaveBeenCalledWith('/api/v1/fund-statements/preview/', file, { channel: 'WECHAT_DOWNLOAD' })
    expect(wrapper.text()).toContain('账单不含总成本')
    expect(wrapper.text()).toContain('中国建设银行')
    expect(wrapper.text()).toContain('请勿重复补录')
    const tx = wrapper.get('[aria-label="交易流水核对"]')
    expect(tx.findAll('.changed')).toHaveLength(2)
    expect(tx.text()).not.toContain('赎回')
    const [moneyMarket, custody] = tx.findAll('input')
    await moneyMarket.setValue(false)
    expect(tx.text()).toContain('赎回')
    expect(tx.text()).toContain('已配对 #4')
    await custody.setValue(true)
    expect(tx.text()).not.toContain('转托管转入')
    const [all, review, matched] = tx.findAll('button')
    await matched.trigger('click')
    expect(tx.findAll('article')).toHaveLength(1)
    expect(tx.text()).toContain('定期定额申购')
    await review.trigger('click')
    expect(tx.text()).not.toContain('定期定额申购')
    expect(tx.text()).toContain('等待净值')
    await all.trigger('click')
    expect(tx.findAll('article')).toHaveLength(4)
    await wrapper.get('article button').trigger('click')
    expect(onManageHolding).toHaveBeenCalledWith(holding)
    expect(wrapper.emitted('close')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('核对总览')
  })

  it('masks CNY across warnings, holdings, fees and dividends and excludes cross-module actions', async () => {
    const { wrapper, select, client } = open('gold')
    await select()
    expect(wrapper.text()).not.toContain('去持仓核对')
    expect(wrapper.text()).toContain('¥49.33')
    privacyMode.value = true
    await nextTick()
    expect(wrapper.text()).toContain('****')
    expect(wrapper.text()).not.toMatch(/49\.33|49\.32|24\.66|46\.85|12\.34|12\.35|0\.01|4\.96/)
    expect(wrapper.text()).toContain('19.000000')
    client.state.accountId = 16
    await nextTick()
    expect(wrapper.text()).not.toContain('核对总览')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('discards a response that arrives after Escape', async () => {
    const { wrapper, upload, select } = open()
    let resolve!: (value: unknown) => void
    upload.mockReturnValueOnce(new Promise(done => { resolve = done }))
    await select()
    await wrapper.trigger('cancel')
    resolve(statementPreview())
    await flushPromises()
    expect(wrapper.text()).not.toContain('核对总览')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it.each(['ENCRYPTED_PDF', 'SCANNED_OR_EMPTY_PDF', 'INVALID_PDF', 'STATEMENT_TOO_LARGE',
    'UNSUPPORTED_FORMAT', 'AMBIGUOUS_PARSER', 'INVALID_CHANNEL'])('explains %s without leaking backend data', async code => {
    const { wrapper, upload, select } = open()
    upload.mockRejectedValueOnce(new ApiError(400, code, 'secret'))
    await select()
    expect(wrapper.get('[role=alert]').text()).toBe(message(code))
    expect(wrapper.text()).not.toContain('secret')
    expect(wrapper.text()).not.toContain(code)
    expect(wrapper.text()).not.toContain('检查网络')
  })
})
