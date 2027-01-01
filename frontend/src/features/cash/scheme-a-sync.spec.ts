import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import { fixtureTransport } from '../../../tests/fixtures/read'
import CashView from '../../views/CashView.vue'
import { privacyMode } from '../theme/privacy'
import { decodeCaptureDraft, getCaptureDraft } from '../mobile/asset-capture'
import { buildCalibrationHandoff, matchCashLabel, reviewRows, type CashPosition } from './scheme-a-sync'
import CashCalibration from './CashCalibration.vue'

const native = vi.hoisted(() => ({
  getEnvironmentStatus: vi.fn(), getCaptureDraft: vi.fn(), clearCaptureDraft: vi.fn(),
  openAccessibilitySettings: vi.fn(), openAppDetailsSettings: vi.fn(), requestAddTile: vi.fn(),
  disableAccessibilityService: vi.fn(), startCaptureSession: vi.fn(),
}))
const device = vi.hoisted(() => ({
  android: true, register: vi.fn(() => native), listen: vi.fn(), remove: vi.fn(), add: vi.fn(),
}))
vi.mock('@capacitor/core', async importOriginal => ({
  ...await importOriginal<typeof import('@capacitor/core')>(), registerPlugin: device.register,
}))
vi.mock('../mobile/android', async importOriginal => ({
  ...await importOriginal<typeof import('../mobile/android')>(), isAndroid: () => device.android,
}))
vi.mock('@capacitor/app', () => ({ App: { addListener: device.listen } }))

const empty = { active: false, cashItems: [], mmfItems: [], fundPreviews: [], flags: [] }
const alipay = { source: 'ALIPAY', currency: 'CNY', amountFen: '9007199254740993', inTransit: false,
  breakdown: [{ label: '余额', amountFen: '9007199254740992' }, { label: '余额宝', amountFen: '1' }] }
const morgan = { source: 'MORGAN_000857', code: '000857', currency: 'CNY', amountFen: '100', inTransit: true,
  breakdown: [{ label: '000857', amountFen: '100' }] }
const fund = { source: 'EFUND', code: '000001', currency: 'CNY', marketValueFen: '501',
  holdingProfitFen: '-235', cumulativeOnly: false, inTransit: false, navDate: '12-15', unitNav: '1.2345' }
const wire = {
  active: true, flags: ['MASKED_AMOUNTS_DETECTED', 'PARTIAL_CLIPPED'], fundPreviews: [fund],
  cashItems: [alipay, { source: 'CCB', currency: 'CNY', amountFen: '0', inTransit: false,
    breakdown: [{ label: '活钱', amountFen: '0' }] },
  { source: 'ABC', currency: 'CNY', amountFen: '123', inTransit: false,
    breakdown: [{ label: '活期', amountFen: '23' }, { label: '存款', amountFen: '100' }] }],
  mmfItems: [morgan],
}
const positions: CashPosition[] = ['支付宝', '中国建设银行', '农行', '摩根天添盈E（000857）', '微信', '招行', '备用金'].map(
  (storage_label, index) => ({ storage_label, cash_kind: 'INVESTMENT', as_of_date: '2026-12-01',
    position_id: 'p' + index, revision_id: 'r' + index, amount: { value: '88.88', unit: 'CNY', scale: 2 } }))
const context = { data_generation: 5, data: { today: '2026-12-28', last_calibration_date: null, salary_day: 10,
  salary_in_balance: true, salary_balance_month: '2026-12', cash_positions: positions } }
const environment = { sdkInt: 35, installedPackages: [], accessibilityConnected: true, sessionActive: true, canRequestAddTile: true }
const calibrationPath = '/api/v1/cash/calibration/'
const contextPath = '/api/v1/cash/calibration-context/'

let wrapper: VueWrapper
function openView(cash_positions = positions) {
  const transport = fixtureTransport({ [contextPath]: { ...context, data: { ...context.data, cash_positions } },
    [calibrationPath]: { schema_version: 'cash-calibration-v1', data_generation: 6, data: {
      confirmation_id: 'saved', salary_in_balance: false, as_of_date: context.data.today,
    } } })
  wrapper = mount(CashView, { props: { transport }, global: { stubs: { CashflowForm: true,
    ManualControls: { template: '<div/>', setup: () => ({ addHolding: device.add }) },
    ExpenseBudgetEditor: true, InvestmentHistory: true } } })
  return transport
}
function button(name: string) {
  const found = wrapper.findAll('button').find(item => item.text() === name)
  if (!found) throw new Error('未找到按钮 ' + name)
  return found
}
async function click(name: string) {
  await button(name).trigger('click')
  await flushPromises()
}
function resume(isActive = true) { device.listen.mock.calls[0][1]({ isActive }) }
beforeEach(() => {
  vi.clearAllMocks()
  device.android = true
  device.listen.mockResolvedValue({ remove: device.remove })
  native.getCaptureDraft.mockResolvedValue(wire)
  native.getEnvironmentStatus.mockResolvedValue(environment)
  native.clearCaptureDraft.mockResolvedValue(undefined)
})
afterEach(() => {
  wrapper?.unmount()
  device.android = false
  api.state.accountId = null
  privacyMode.value = false
  draftMemory.clear()
  unresolvedMutations.clear()
})

it('decodes all monetary fields as exact yuan, preserving codes, nullable profit and int64 bounds', () => {
  const data = decodeCaptureDraft(wire)
  expect(data.cashItems[0]).toMatchObject({ amount: '90071992547409.93',
    breakdown: [{ amount: '90071992547409.92' }, { amount: '0.01' }] })
  expect(data.mmfItems[0]).toMatchObject({ amount: '1.00', code: '000857', inTransit: true })
  expect(data.fundPreviews[0]).toMatchObject({ marketValue: '5.01', holdingProfit: '-2.35' })
  expect(decodeCaptureDraft({ ...empty, fundPreviews: [
    { ...fund, holdingProfitFen: null, navDate: null, unitNav: null },
    { ...fund, code: '000002', marketValueFen: '9223372036854775807', holdingProfitFen: '-9223372036854775808' },
  ] }).fundPreviews).toMatchObject([{ holdingProfit: null },
    { marketValue: '92233720368547758.07', holdingProfit: '-92233720368547758.08' }])
})
it.each([null, 0, 1.5, '', '001', '-0', '-1', '+1', '1.01', ' 1', '1e2', '9223372036854775808'])(
  'rejects noncanonical or out of range fen %j', value => {
    expect(() => decodeCaptureDraft({ ...wire, fundPreviews: [{ ...fund, marketValueFen: value }] })).toThrow()
  })
it.each([
  { active: 1 }, { flags: ['UNKNOWN'] }, { flags: null }, { fundPreviews: undefined }, { cashItems: {} },
  { mmfItems: [{ ...morgan, code: '857' }] }, { cashItems: [morgan] }, { cashItems: [alipay, alipay] },
  { cashItems: [{ ...alipay, currency: 'USD' }] }, { cashItems: [{ ...alipay, inTransit: 0 }] },
  { cashItems: [{ ...alipay, breakdown: [] }] }, { cashItems: [{ ...alipay, amountFen: '1' }] },
  { cashItems: [{ ...alipay, breakdown: [{ label: '余额', amountFen: 0 }] }] },
  { fundPreviews: [{ ...fund, code: 1 }] }, { fundPreviews: [{ ...fund, holdingProfitFen: '-9223372036854775809' }] },
  { fundPreviews: [{ ...fund, source: 'ABC' }] }, { fundPreviews: [{ ...fund, navDate: false }] },
])('rejects malformed draft %#', change => {
  expect(() => decodeCaptureDraft({ ...wire, ...change })).toThrow()
})

it('maps only unambiguous labels, separates 000857 and routes duplicate accounts to manual input', () => {
  expect(['余额宝', '建行活钱', '农业银行', '000857', '零钱通', '招商银行', 'ＣＣＢ', 'abc', '摩根天添盈E',
    '微信＋支付宝', '摩根', '10008570', null].map(matchCashLabel)).toEqual([
    'ALIPAY', 'CCB', 'ABC', 'MORGAN_000857', 'WECHAT', 'CMB', 'CCB', 'ABC', 'MORGAN_000857',
    null, null, null, null,
  ])
  const review = reviewRows([...positions, { ...positions[1], position_id: 'other' }], decodeCaptureDraft(wire))
  expect(review.rows.filter(row => row.position && row.capture)).toHaveLength(3)
  expect(review.rows.filter(row => row.manual && row.position)).toHaveLength(5)
  expect(review.rows.find(row => row.source === 'CCB')?.ambiguous).toBe(true)
  const missing = reviewRows(positions.map(p => p.position_id === 'p3' ? { ...p, cash_kind: 'FIXED_EXPENSE' } : p))
  expect(missing.missingMorgan).toBe(true)
  expect(buildCalibrationHandoff(missing, new Map(positions.map(p => [p.position_id, '1'])))).toBeNull()
})

it('requires an edit for every manual, missing or explicitly cleared balance', () => {
  const data = decodeCaptureDraft({ ...wire, cashItems: wire.cashItems.slice(0, 2) })
  const review = reviewRows(positions, data)
  const edits = new Map<string, string>()
  for (const id of ['p4', 'p5', 'p6', 'p2']) {
    expect(buildCalibrationHandoff(review, edits)).toBeNull()
    edits.set(id, '0')
  }
  expect(buildCalibrationHandoff(review, edits)).toEqual({ p0: '90071992547409.93', p1: '0.00',
    p2: '0.00', p3: '1.00', p4: '0.00', p5: '0.00', p6: '0.00' })
  for (const value of ['', '0.123', '92233720368547758.08', '12e3', '-1']) {
    edits.set('p0', value)
    expect(buildCalibrationHandoff(review, edits)).toBeNull()
  }
})

it('hides the entry and prevents native access on web', async () => {
  device.android = false
  openView()
  await flushPromises()
  expect(wrapper.text()).not.toContain('手机自动采数校对')
  await expect(getCaptureDraft()).rejects.toThrow()
  expect(native.getCaptureDraft).not.toHaveBeenCalled()
  expect(device.listen).not.toHaveBeenCalled()
})

it('opens Android controls, refreshes on foreground, preserves manual edits and masks amounts', async () => {
  native.getCaptureDraft.mockResolvedValueOnce(empty)
  openView()
  await click('手机自动采数校对')
  expect(device.register).toHaveBeenCalledWith('AssetCapture')
  expect(device.listen).toHaveBeenCalledWith('appStateChange', expect.any(Function))
  await click('HyperOS 3 应用详情')
  await click('无障碍设置')
  await click('添加快捷设置磁贴')
  expect(native.openAppDetailsSettings).toHaveBeenCalledOnce()
  expect(native.openAccessibilitySettings).toHaveBeenCalledOnce()
  expect(native.requestAddTile).toHaveBeenCalledOnce()
  await click('开启本次采数')
  expect(native.startCaptureSession).toHaveBeenCalledWith({ targetCodes: [] })
  await wrapper.get('[data-capture-id="p4"]').setValue('3.21')
  resume(false)
  expect(native.getCaptureDraft).toHaveBeenCalledTimes(2)
  resume()
  await flushPromises()
  expect(native.getCaptureDraft).toHaveBeenCalledTimes(3)
  expect(wrapper.get<HTMLInputElement>('[data-capture-id="p4"]').element.value).toBe('3.21')
  for (const label of ['余额宝', '隐藏金额', '截断', '在途', '基金预览', '-2.35', '000001']) {
    expect(wrapper.get('.capture-sheet').text()).toContain(label)
  }
  privacyMode.value = true
  await flushPromises()
  expect(wrapper.get('.capture-sheet').html()).not.toMatch(/90071992547409|3\.21|-2\.35|88\.88/)
  expect(wrapper.find('[data-capture-id]').exists()).toBe(false)
  await click('临时显示金额')
  expect(wrapper.find('[data-capture-id]').exists()).toBe(true)
  await click('关闭')
  expect(device.remove).toHaveBeenCalledOnce()
})

it('preserves reviewed amounts after disable, clears native draft and waits for salary and explicit POST', async () => {
  const transport = openView()
  const posted = () => transport.calls.filter(call => call.path === calibrationPath)
  await click('手机自动采数校对')
  native.getEnvironmentStatus.mockResolvedValue({ ...environment, accessibilityConnected: false, sessionActive: false })
  await click('关闭无障碍（可安全开招行）')
  expect(native.disableAccessibilityService).toHaveBeenCalledOnce()
  native.getCaptureDraft.mockResolvedValue(empty)
  resume()
  await flushPromises()
  expect(wrapper.get<HTMLInputElement>('[data-capture-id="p0"]').element.value).toBe('90071992547409.93')
  expect(wrapper.get<HTMLInputElement>('[data-capture-id="p4"]').element.value).toBe('')
  await wrapper.get('[data-capture-id="p4"]').setValue('12.34')
  await wrapper.get('[data-capture-id="p5"]').setValue('0')
  expect(button('填入余额校对').attributes('disabled')).toBeDefined()
  const extra = wrapper.findAll('.channel').find(row => row.text().includes('备用金'))!
  await extra.get('button').trigger('click')
  await click('填入余额校对')
  expect(native.clearCaptureDraft).toHaveBeenCalledOnce()
  expect(wrapper.find('.capture-sheet').exists()).toBe(false)
  const values = ['90071992547409.93', '0.00', '1.23', '1.00', '12.34', '0.00', '88.88']
  expect(wrapper.findAll<HTMLInputElement>('[data-account-amount]').map(item => item.element.value)).toEqual(values)
  expect(wrapper.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
  await wrapper.get('[data-salary-status="not-arrived"]').setValue(true)
  expect(posted()).toEqual([])
  await wrapper.get('.calibration-dialog form').trigger('submit')
  await flushPromises()
  expect(posted()).toHaveLength(1)
  expect(posted()[0].options).toMatchObject({ method: 'POST', body: { salary_in_balance: false, base_generation: 5,
    accounts: positions.map((row, index) => ({ position_id: row.position_id, revision_id: row.revision_id,
      amount: { value: values[index], unit: 'CNY', scale: 2 } })) } })
})

it('offers standalone account creation for missing Morgan and respects tile availability', async () => {
  native.getEnvironmentStatus.mockResolvedValue({ ...environment, canRequestAddTile: false })
  openView(positions.slice(0, 3))
  await click('手机自动采数校对')
  expect(wrapper.text()).toContain('单独添加')
  expect(wrapper.text()).not.toContain('添加快捷设置磁贴')
  expect(button('填入余额校对').attributes('disabled')).toBeDefined()
  await click('添加账户')
  expect(device.add).toHaveBeenCalledOnce()
})

it('never reports disconnection before the system confirms the service state', async () => {
  openView()
  await click('手机自动采数校对')
  await click('关闭无障碍（可安全开招行）')
  expect(wrapper.text()).toContain('仍处于连接状态')
  native.getEnvironmentStatus.mockRejectedValueOnce(new Error('unavailable'))
  await click('关闭无障碍（可安全开招行）')
  expect(wrapper.text()).toContain('未能确认无障碍已关闭')
  expect(wrapper.text()).not.toContain('无障碍已断开')
})

it('does not silently fall back to the book balances when the baseline has changed', async () => {
  const transport = fixtureTransport({ [contextPath]: context })
  const importedBalances = { revisionKey: 'new', basis: 'old', amounts: { p0: '1.23' } }
  wrapper = mount(CashCalibration, { props: { transport, importedBalances } })
  await flushPromises()
  expect(wrapper.text()).toContain('未填入采数')
  expect(wrapper.findAll<HTMLInputElement>('[data-account-amount]').every(field => !field.element.value)).toBe(true)
  await wrapper.get('[data-salary-status="arrived"]').setValue(true)
  expect(wrapper.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
})

it.each(['epoch', 'account'])('clears native state on %s change and drops late callbacks', async change => {
  openView()
  await click('手机自动采数校对')
  let complete!: (result: typeof wire) => void
  native.getCaptureDraft.mockReturnValueOnce(new Promise(resolve => { complete = resolve }))
  resume()
  await flushPromises()
  if (change === 'epoch') api.state.sessionEpoch++
  else api.state.accountId = 99
  complete(wire)
  await flushPromises()
  expect(native.clearCaptureDraft).toHaveBeenCalledOnce()
  expect(wrapper.find('.capture-sheet').exists()).toBe(false)
  expect(device.remove).toHaveBeenCalledOnce()
  expect(wrapper.text()).not.toContain('90071992547409')
})

it('blocks handoff on failed clear and wipes imported memory even after leaving calibration', async () => {
  openView(positions.slice(0, 4))
  await click('手机自动采数校对')
  native.clearCaptureDraft.mockRejectedValueOnce(new Error('native'))
  await click('填入余额校对')
  expect(wrapper.text()).toContain('清除原生草稿失败')
  expect(wrapper.findComponent(CashCalibration).exists()).toBe(false)
  await click('填入余额校对')
  await wrapper.get('[data-cancel-calibration]').trigger('click')
  expect(draftMemory.get('cash-calibration-v1')).toMatchObject({ dirty: true })
  api.state.sessionEpoch++
  await flushPromises()
  expect(draftMemory.has('cash-calibration-v1')).toBe(false)
})

it('closes a reopened imported calibration on account-only changes', async () => {
  openView(positions.slice(0, 4))
  await click('手机自动采数校对')
  await click('填入余额校对')
  await wrapper.get('[data-cancel-calibration]').trigger('click')
  await click('余额校对')
  expect(wrapper.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('90071992547409.93')
  api.state.accountId = 42
  await flushPromises()
  expect(wrapper.findComponent(CashCalibration).exists()).toBe(false)
  expect(draftMemory.has('cash-calibration-v1')).toBe(false)
})

it('isolates an uncertain submitted command and allows only the original owner to retry it', async () => {
  api.state.accountId = 42
  const transport = openView(positions.slice(0, 4))
  const original = transport.request
  const request = vi.spyOn(transport, 'request').mockImplementation(async (path, options) => {
    if (path === calibrationPath) throw new Error('lost response')
    return original(path, options)
  })
  await click('手机自动采数校对')
  await click('填入余额校对')
  await wrapper.get('[data-salary-status="not-arrived"]').setValue(true)
  await wrapper.get('.calibration-dialog form').trigger('submit')
  await flushPromises()
  const first = request.mock.calls.find(([path]) => path === calibrationPath)
  expect(first).toBeDefined()
  api.state.sessionEpoch++
  api.state.accountId = null
  await flushPromises()
  api.state.accountId = 77
  expect(draftMemory.has('cash-calibration-v1')).toBe(false)
  api.state.accountId = 42
  await click('余额校对')
  expect(button('重试原请求')).toBeDefined()
  await wrapper.get('.calibration-dialog form').trigger('submit')
  await flushPromises()
  expect(request.mock.calls.filter(([path]) => path === calibrationPath)).toEqual([first, first])
})

it('fails closed when native clearing fails across accounts, then retries before reading', async () => {
  native.clearCaptureDraft.mockRejectedValueOnce(new Error('reset')).mockRejectedValueOnce(new Error('retry'))
  api.state.accountId = 42
  openView()
  await click('手机自动采数校对')
  expect(native.getCaptureDraft).not.toHaveBeenCalled()
  expect(wrapper.text()).toContain('无法读取采数草稿')
  await click('刷新草稿')
  expect(native.getCaptureDraft).toHaveBeenCalledOnce()
  expect(native.clearCaptureDraft).toHaveBeenCalledTimes(3)
})

it('blanks unconfirmed accounts, consumes an import once and rejects stale revisions', async () => {
  const transport = fixtureTransport({ [contextPath]: context })
  const importedBalances = { revisionKey: 'first', amounts: { p1: '12.32' } }
  wrapper = mount(CashCalibration, { props: { transport, importedBalances }, attachTo: document.body })
  await flushPromises()
  const fields = wrapper.findAll<HTMLInputElement>('[data-account-amount]')
  expect(fields[0].element.value).toBe('')
  expect(document.activeElement).toBe(fields[0].element)
  expect(fields[1].element.value).toBe('12.32')
  await fields[1].setValue('55.22')
  await wrapper.setProps({ importedBalances: { ...importedBalances } })
  expect(fields[1].element.value).toBe('55.22')
  await wrapper.setProps({ importedBalances: { ...importedBalances, revisionKey: 'second', basis: 'stale' } })
  expect(wrapper.text()).toContain('未填入采数')
  expect(fields[1].element.value).toBe('55.22')
})

it.each(['pending', 'needsRebase'])('does not overwrite a %s calibration draft', async state => {
  const transport = fixtureTransport({ [contextPath]: context })
  const stored = { dirty: true, generation: 5, needsRebase: state === 'needsRebase',
    pending: state === 'pending' ? { key: 'existing', body: {} } : null,
    form: { date: '2026-12-28', salary: false, accounts: [{ position_id: 'p0', revision_id: 'r0', label: '支付宝', amount: '23' }] } }
  draftMemory.set('cash-calibration-v1', stored)
  wrapper = mount(CashCalibration, { props: { transport, importedBalances: { revisionKey: 'new', amounts: { p0: '5' } } } })
  await flushPromises()
  expect(wrapper.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('23')
  expect(stored.form.salary).toBe(false)
  expect(transport.calls).toHaveLength(1)
})
