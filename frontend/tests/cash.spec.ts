import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'
import { fixturePreview } from '../src/features/manual/manual-fixtures'
import { newState } from '../src/features/finance/contracts'
import type { ManualCandidate, ManualContext } from '../src/features/manual/types'

test('WU035 current cash facts, keyboard focus and responsive viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/cash')
  await expect(page.getByRole('tab', { name: '现金账户' })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByRole('region', { name: '现金账户' }).getByRole('cell', { name: '3,000.00' })).toBeVisible()
  await expect(page.getByRole('region', { name: '月度余额与收支趋势' })).toHaveCount(0)
  await expect(page.getByLabel('现金逐月余额', { exact: true })).toHaveCount(0)
  await expect(page.getByRole('img', { name: /现金月度历史/ })).toHaveCount(0)
  await expect(page.getByText(/月度生活费假设缺失/)).toBeVisible()
  for (const width of [1440, 1280, 1044, 945, 620, 390]) {
    await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`cash-${width}.png`), fullPage: true })
  }
  const calibrate = page.getByRole('button', { name: '余额校对', exact: true })
  await calibrate.focus()
  await page.keyboard.press('Tab')
  await page.keyboard.press('Shift+Tab')
  await expect(calibrate).toBeFocused()
  expect(await calibrate.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})

test('cash and liability headings distinguish asset and neutral badges', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await installReads(page)
  await page.goto('/cash')
  await expect(page.locator('.tone-cash svg').first()).toBeVisible()
  await page.getByRole('tab', { name: '偿债覆盖' }).click()
  await expect(page.locator('.liability-panel .tone-neutral svg')).toBeVisible()
})

test('cash expense dialogs and liability coverage follow their account actions', async ({ page }) => {
  const cash = clone(wire.assets.cash)
  const item = { id: 'fixture-expense', name: '合成固定支出', amount_minor: 20000,
    calibrated_paid_minor: 0, calibration_event_id: null, expense_event_ids: [] }
  const another = { ...item, id: 'another-expense', name: '合成其他支出', amount_minor: 5000 }
  const budget = { month: '2026-10', items: [another, item] }
  const state = { data: { id: 'fixture-revision', content_hash: 'fixture-hash', base_generation: 2,
      payload: { ...newState('2026-10-26'), expense_budget: budget } },
    business_date: '2026-10-26', data_generation: 3, expense_evidence: [] }
  Object.assign(cash.data, { cash_budget: { ...budget, basis: 'CONFIRMED', total_minor: 25000, balance_minor: 400000,
    remaining_fixed_minor: 25000, remaining_dca_minor: 0, available_minor: 375000,
    items: budget.items.map(({ name, amount_minor }) => ({ name, amount_minor, remaining_minor: amount_minor })) } })
  const coverage = { ...cash, data: { net_assets: wire.assets.overview.data.personal_total, forecast: {
    state: 'READY', reason: null, outstanding_principal_minor: 150000, payments: [{ id: 'fixture-debt', name: '合成借款',
      date: '2027-01-15', overdue: false, amount_minor: 150000, available_before_minor: 50000,
      shortfall_minor: 100000, same_day_total_minor: 150000, same_day_count: 1 }] } } }
  await installReads(page, { '/api/v1/cash/': cash, '/api/v1/finance/state/': state, '/api/v1/finance/coverage/': coverage })
  const writes: string[] = []
  page.on('request', request => { if (new URL(request.url()).pathname.startsWith('/api/') && request.method() !== 'GET') writes.push(request.url()) })
  await page.goto('/cash')
  await page.locator('[data-cash-add]').click()
  const addAccount = page.getByRole('dialog', { name: '添加现金账户' })
  await expect(addAccount.getByRole('heading', { name: '添加现金账户', exact: true })).toHaveCount(0)
  await expect(addAccount.getByRole('button', { name: 'Close this dialog' })).toHaveCount(0)
  await expect(addAccount.getByRole('alert')).toBeVisible()
  await page.mouse.click(8, 100)
  await expect(addAccount).toHaveCount(0)
  await page.getByRole('button', { name: '＋ 添加支出' }).click()
  const add = page.getByRole('dialog', { name: '添加固定支出' })
  await expect(add.getByRole('heading', { name: '添加固定支出', exact: true })).toHaveCount(0)
  await expect(add.getByLabel('支出项目', { exact: true })).toHaveCount(1)
  const blank = add.getByLabel('支出项目', { exact: true })
  await expect(blank).toHaveValue('')
  await expect(blank).toBeFocused()
  await add.getByRole('button', { name: '取消' }).click()
  await page.getByRole('button', { name: '管理支出，合成固定支出', exact: true }).click()
  const edit = page.getByRole('dialog', { name: '编辑固定支出' })
  await expect(edit.getByRole('heading', { name: '编辑固定支出', exact: true })).toHaveCount(0)
  await expect(edit.getByLabel('支出项目', { exact: true })).toHaveCount(1)
  await expect(edit.getByLabel('支出项目', { exact: true })).toHaveValue(item.name)
  await expect(edit.getByLabel('人民币（元）', { exact: true })).toBeFocused()
  const expenseAmount = edit.getByLabel('人民币（元）', { exact: true })
  await expect(expenseAmount).toHaveValue('200.00')
  await expect(expenseAmount).toBeFocused()
  await expect(edit.getByLabel('余额校对依据')).not.toBeVisible()
  await edit.getByText('已扣支出依据', { exact: true }).click()
  await expect(edit.getByLabel('余额校对依据')).toBeVisible()
  await expenseAmount.fill('201.23')
  await edit.getByRole('button', { name: '删除支出' }).click()
  const remove = page.getByRole('dialog', { name: '删除固定支出' })
  await expect(remove).toContainText(item.name)
  await expect(remove).toContainText('从固定支出中删除「'+item.name+'」？')
  await expect(remove.getByRole('button', { name:'确认删除' })).toBeVisible()
  await expect(remove.getByRole('button', { name: '返回编辑' })).toBeFocused()
  await remove.getByRole('button', { name: '返回编辑' }).click()
  await expect(expenseAmount).toHaveValue('201.23')
  await edit.getByRole('button', { name: '删除支出' }).click()
  await page.mouse.click(8, 100)
  await expect(remove).toHaveCount(0)
  await page.getByRole('tab', { name: '偿债覆盖' }).click()
  await expect(page.getByRole('heading', { name: '负债到期覆盖' })).toBeVisible()
  const payments = page.getByLabel('负债偿还覆盖表')
  const payment = payments.getByRole('rowheader', { name: /合成借款/ })
  await expect(payment).toContainText('2027-01-15')
  await expect(payments.getByRole('cell', { name: '1,000.00 元', exact: true })).toBeVisible()
  const coveragePanel = page.getByRole('region', { name: '偿债覆盖预测' })
  await expect(coveragePanel.getByText('未偿本金', { exact: true })).toBeVisible()
  await expect(coveragePanel.getByText('已评估最大同日缺口', { exact: true })).toBeVisible()
  await expect(coveragePanel.getByText(/生成时间（北京）/)).toBeVisible()
  const basis = coveragePanel.getByText('预测依据', { exact: true })
  await expect(coveragePanel.getByText(/同日先还后收/)).toBeHidden()
  await basis.click()
  await expect(coveragePanel.getByText(/同日先还后收/)).toBeVisible()
  const editor = page.getByRole('region', { name: '负债明细与偿债预测设置' })
  const addDebt = editor.getByRole('button', { name: '添加负债', exact: true })
  await expect(addDebt).toBeVisible()
  await addDebt.click()
  await expect(editor.getByLabel('名称', { exact: true })).toBeFocused()
  await editor.getByLabel('总期数', { exact: true }).fill('2')
  await editor.getByLabel('还款方式').selectOption('CONTRACT')
  await expect(editor.getByRole('group', { name: '第 2 期' }).getByLabel('利息（元）')).toBeVisible()
  const firstDebt = editor.locator('details.debt-item').first()
  await firstDebt.locator('summary').first().click()
  await expect(firstDebt.getByLabel('总期数', { exact: true })).toBeHidden()
  await addDebt.click()
  const secondDebt = editor.locator('details.debt-item').last()
  await expect(secondDebt.getByLabel('名称', { exact: true })).toBeFocused()
  await firstDebt.locator('summary').first().click()
  await expect(firstDebt.getByLabel('总期数', { exact: true })).toHaveValue('2')
  for (const width of [1044, 945, 390]) {
    await assertViewport(page, width)
    expect(await payments.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    for (const input of await editor.locator('input:visible, select:visible').all()) {
      const rect = await input.boundingBox()
      expect(rect?.width).toBeGreaterThan(0)
      expect(rect!.x + rect!.width).toBeLessThanOrEqual(width)
    }
  }
  expect(writes).toEqual([])
})

test('mobile expense backdrop preserves incomplete fields and saves a valid project', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await installReads(page, { '/api/v1/finance/state/': { data: null, business_date: '2026-10-26',
    data_generation: 3, expense_evidence: [] } })
  let writes = 0
  await page.route('**/api/v1/finance/state/', async route => {
    if (route.request().method() === 'GET') { await route.fallback(); return }
    const { payload } = route.request().postDataJSON()
    expect(payload.expense_budget.items[0]).toMatchObject({ name: '合成手机端支出', amount_minor: 1234 })
    writes++
    await route.fulfill({ status: 201, json: { data: { payload }, data_generation: 4 } })
  })
  await page.goto('/cash')
  await page.getByRole('button', { name: '＋ 添加支出' }).click()
  const form = page.getByRole('dialog', { name: '添加固定支出' })
  const name = form.getByLabel('支出项目', { exact: true })
  await name.fill('合成手机端支出')
  await page.mouse.click(8, 100)
  await expect(form).toHaveCount(0)
  await page.getByRole('button', { name: '＋ 添加支出' }).click()
  await expect(name).toHaveValue('合成手机端支出')
  expect(writes).toBe(0)
  await form.getByLabel('人民币（元）', { exact: true }).fill('12.34')
  await page.mouse.click(8, 100)
  await expect(form).toHaveCount(0)
  expect(writes).toBe(1)
})

test('WU035 loading, ordinary permission denial and empty cash states preserve page recovery', async ({ page }, info) => {
  let empty = false
  await installReads(page)
  await page.route('**/api/v1/cash/', async route => {
    if (!empty) { await new Promise(resolve => setTimeout(resolve, 300)); await route.fulfill({ status: 403, json: { code: 'PERMISSION_DENIED' } }); return }
    const cash = clone(wire.assets.cash); cash.data.categories = []; cash.data.confirmation_date = []
    await route.fulfill({ json: cash })
  })
  await page.goto('/cash'); await expect(page.getByText('正在读取资料…', { exact: true })).toBeVisible()
  await page.screenshot({ path: info.outputPath('cash-loading.png'), fullPage: true })
  await expect(page.getByRole('alert').filter({ hasText: '当前账户没有操作权限' })).toBeVisible()
  expect(new URL(page.url()).pathname).toBe('/cash')
  await expect(page.getByRole('table', { name: '现金分类与存放明细' })).toHaveCount(0)
  await expect(page.getByRole('cell', { name: '3,000.00' })).toHaveCount(0)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  await page.screenshot({ path: info.outputPath('cash-forbidden.png'), fullPage: true })
  empty = true; await page.getByRole('button', { name: '重试读取', exact: true }).click()
  await expect(page.getByText('暂无已确认现金明细。', { exact: true })).toBeVisible()
  expect(new URL(page.url()).pathname).toBe('/cash')
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  await page.screenshot({ path: info.outputPath('cash-empty.png'), fullPage: true })
})

for (const code of ['OWNER_REQUIRED', 'SESSION_EXPIRED'] as const) {
  test(`WU035 ${code} redirects an existing cash view to login and clears financial fields`, async ({ page }) => {
    let denied = false
    await installReads(page)
    await page.route('**/api/v1/cash/', route => denied
      ? route.fulfill({ status: 403, json: { code } })
      : route.fulfill({ json: wire.assets.cash }))
    await page.clock.install()
    await page.goto('/cash')
    await expect(page.getByRole('region', { name: '现金账户' })).toBeVisible()
    await expect(page.getByRole('cell', { name: '3,000.00', exact: true })).toBeVisible()
    expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])

    denied = true
    await page.clock.fastForward(61_000)
    await expect.poll(() => new URL(page.url()).pathname).toBe('/login')
    expect(new URL(page.url()).searchParams.get('next')).toBe('/cash')
    await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
    await expect(page.locator('[data-metric-value]')).toHaveCount(0)
    await expect(page.getByLabel('现金分类与存放明细', { exact: true })).toHaveCount(0)
    await expect(page.getByText('3,000.00', { exact: true })).toHaveCount(0)
    await expect(page.getByText(wire.assets.cash.data.categories[0]!.position_id, { exact: true })).toHaveCount(0)
    if (code === 'SESSION_EXPIRED') await expect(page.getByRole('status')).toContainText('登录已过期')
    expect(await page.evaluate(() => ({ local: Object.entries(localStorage), session: Object.entries(sessionStorage) }))).toEqual({ local: [], session: [] })
  })
}

test('WU035 real drawer previews cash old/new and requires high-impact confirmation', async ({ page }) => {
  const row = wire.assets.cash.data.categories[1]!, id = row.position_id
  await page.clock.setFixedTime(new Date('2026-10-31T04:00:00Z'))
  const period = '2026-10', asOf = '2026-10-31'
  const context = { schema_version: 1, module: 'cash', period, data_generation: 6,
    base_revisions: { [id]: { cash_revision: row.revision_id } }, last_confirmation: null, previous_period: null,
    previous_period_facts: [], carry_forward_candidates: [{ position_id: id, confirmation_id: row.confirmation_id, draft_only: true }],
    cash_positions: [{ position_id: id, revision_id: row.revision_id, confirmation_id: row.confirmation_id, as_of_date: row.as_of_date,
      module: 'cash', cash_kind: 'PENDING_ALLOCATION', currency: 'CNY', amount: { value: row.amount, unit: 'CNY', scale: 2 }, intended_asset: null }] } as unknown as ManualContext
  let commits = 0, reads = 0
  await installReads(page)
  await page.route('**/api/v1/cash/', route => { reads++; return route.fulfill({ json: wire.assets.cash }) })
  await page.route('**/api/v1/manual-confirmations/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname.includes('/context/')) { expect(url.searchParams.get('period')).toBe(period); await route.fulfill({ json: { data: context } }); return }
    const body = route.request().postDataJSON()
    if (url.pathname.endsWith('/preview/')) {
      const candidate = body.candidate as ManualCandidate; expect(candidate.as_of).toBe(asOf)
      await route.fulfill({ json: { data: { ...body, ...fixturePreview(candidate, context), preview_id: id, content_hash: 'a'.repeat(64), preview_binding: 'synthetic.binding', challenge: 'synthetic.challenge', expires_at: Math.floor(Date.now() / 1000) + 600, high_impact: [{ position_id: id, reason: 'CASH_AMOUNT_CHANGE_REVIEW_REQUIRED' }] } } }); return
    }
    commits++; expect(body.candidate.module).toBe('cash')
    await route.fulfill({ status: 201, json: { data: { id, module: 'cash', period, as_of_date: asOf, confirmed_at: '2026-10-31T08:00:00Z', preview_id: id, content_hash: 'a'.repeat(64), published_generation: 7 } } })
  })
  await page.goto('/cash')
  await page.getByRole('region', { name: '现金账户' }).getByRole('row').filter({ hasText: '1,000.00' }).locator('[data-cash-edit]').click()
  await expect(page.getByLabel('现金金额（元）', { exact: true })).toBeVisible()
  await expect(async () => {
    const month = (await page.getByLabel('确认月份', { exact: true }).boundingBox())!
    const cutoff = (await page.getByLabel('本模块事实截至日期', { exact: true }).boundingBox())!
    expect(month.y).toBeCloseTo(cutoff.y, 0)
    expect(month.x).toBeLessThan(cutoff.x)
  }).toPass()
  await expect(page.getByText('提示：每日 17:00 后基金公司结束当日定投扣款；17:00 后校对的余额将视为已扣过款的余额，不会重复扣减。')).toBeVisible()
  await expect(page.getByRole('button', { name: '预览变更' }).locator('..')).toHaveCSS('border-top-width', '1px')
  await page.getByLabel('现金金额（元）', { exact: true }).fill('1200'); await page.getByLabel('计划用途', { exact: true }).selectOption('gold')
  await page.getByRole('button', { name: '预览变更', exact: true }).click(); await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await expect(page.getByRole('button', { name: '我已核对，确认此修改', exact: true })).toBeVisible(); expect(commits).toBe(0)
  await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).click()
  await expect(page.getByText('人工确认已保存。', { exact: true })).toBeVisible(); await expect.poll(() => reads).toBe(2)
})

test('expanded DCA manager batch saves bindings and refreshes cash after a reversal', async ({ page }) => {
  const cash = clone(wire.assets.cash)
  const account = cash.data.categories[0]!
  account.amount = '-25.00'
  const accountName = '合成扣款账户'
  Object.assign(account, { storage_label: accountName })
  const plan = { plan_id: '11111111-1111-4111-8111-111111111111', fund_code: 'TEST001',
    frequency_kind: 'WORKDAY', amount_minor: '10000', cash_position_id: null as string | null }
  const secondPlan = { ...plan, plan_id: '11111111-1111-4111-8111-111111111112', fund_code: 'TEST002' }
  const plans = [plan, secondPlan]
  const record = { id: '22222222-2222-4222-8222-222222222222', plan_id: plan.plan_id, fund_code: plan.fund_code,
    cash_position_id: account.position_id, cash_account_name: accountName, deduction_date: '2026-11-26',
    amount_minor: plan.amount_minor, status: 'PENDING_NAV', skip_reason: null, confirmation_nav_date: null,
    confirmed_units_micro: null, net_amount_minor: null, fee_minor: null, created_at: '2026-11-26T09:00:00Z',
    reversed_at: null as string | null, reversible: true }
  const envelope = { schema_version: 'dca-deductions-v1', request_id: 'synthetic-dca', data_generation: 7 }
  const writes: string[] = []
  let cashReads = 0
  await page.clock.setFixedTime(new Date('2026-11-27T09:00:00Z'))
  await installReads(page)
  await page.route('**/api/v1/cash/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/v1/cash/') {
      cashReads++
      await route.fulfill({ json: cash })
    } else if (path === '/api/v1/cash/dca-deductions/') {
      expect(route.request().method()).toBe('GET')
      await route.fulfill({ json: { ...envelope, data: { plans,
        cash_accounts: [{ id: account.position_id, name: accountName, cash_kind: account.classification }],
        records: [record] } } })
    } else if (path === '/api/v1/cash/dca-bindings/') {
      expect(route.request().method()).toBe('POST')
      expect(route.request().headers()['x-csrftoken']).toBe('synthetic-read-tests')
      const body = route.request().postDataJSON()
      const target = plans.find(row => row.plan_id === body.plan_id)!
      expect(target).toBeDefined()
      expect(body).toEqual({ plan_id: target.plan_id, cash_position_id: account.position_id, expected_cash_position_id: target.cash_position_id })
      target.cash_position_id = body.cash_position_id
      writes.push(target.fund_code)
      await route.fulfill({ json: { ...envelope, data: body } })
    } else if (path === '/api/v1/cash/dca-deductions/' + record.id + '/reverse/') {
      expect(route.request().method()).toBe('POST')
      expect(route.request().postDataJSON()).toEqual({ expected_status: record.status })
      Object.assign(record, { status: 'REVERSED', reversible: false, reversed_at: '2026-11-27T09:00:00Z' })
      account.amount = '75.00'
      writes.push('reversal')
      await route.fulfill({ json: { ...envelope, data: record } })
    } else await route.fallback()
  })

  await page.goto('/cash')
  const accounts = page.getByRole('region', { name: '现金账户' })
  const negative = accounts.getByText('-25.00', { exact: true })
  await expect(negative).toHaveClass('negative-balance')
  await expect(accounts.getByText('余额为负', { exact: true })).toBeVisible()
  expect(await negative.evaluate(el => {
    const probe = document.createElement('span')
    probe.style.color = 'var(--pam-danger)'
    el.append(probe)
    const matches = getComputedStyle(probe).color === getComputedStyle(el).color
    probe.remove()
    return matches
  })).toBe(true)

  const manager = page.getByRole('region', { name: '定投扣款管理' })
  await expect(manager.getByRole('heading', { name: '定投扣款管理', exact: true })).toBeVisible()
  const select = manager.getByRole('combobox', { name: 'TEST001扣款现金账户' })
  const secondSelect = manager.getByRole('combobox', { name: 'TEST002扣款现金账户' })
  const save = manager.getByRole('button', { name: /^批量保存/ })
  await expect(save).toBeDisabled()
  await expect(select).toHaveValue('')
  await expect(select).toHaveCSS('border-radius', '0px')
  await manager.getByRole('combobox', { name: '全部设为' }).selectOption(account.position_id)
  await manager.getByRole('button', { name: '应用到全部' }).click()
  await expect(secondSelect).toHaveValue(account.position_id)
  await expect(select).toHaveValue(account.position_id)
  expect(writes).toEqual([])
  await expect(save).toHaveText('批量保存（已改 2 项）')
  await save.click()
  await expect(manager.getByText('已保存 2 项扣款账户绑定。')).toBeVisible()
  await expect.poll(() => cashReads).toBe(2)
  await expect(save).toBeDisabled()

  const records = manager.getByRole('table', { name: '近期定投扣款流水（近 30 天）' })
  await expect(records.getByText('待净值确认', { exact: true })).toBeVisible()
  await records.getByRole('button', { name: '撤销', exact: true }).click()
  expect(writes).toEqual(['TEST001', 'TEST002'])
  await records.getByRole('button', { name: '确认撤销', exact: true }).click()
  await expect(records.getByText('已撤销', { exact: true })).toBeVisible()
  await expect(records.getByRole('button', { name: '撤销', exact: true })).toHaveCount(0)
  await expect(accounts.getByText('75.00', { exact: true })).toBeVisible()
  await expect(accounts.getByText('余额为负', { exact: true })).toHaveCount(0)
  expect(cashReads).toBe(3)
  expect(writes).toEqual(['TEST001', 'TEST002', 'reversal'])
  await assertViewport(page, 390)

  await page.getByRole('button', { name: '余额校对', exact: true }).click()
  const calibration = page.getByRole('dialog', { name: '余额校对' })
  await expect(calibration.getByText(/当前已过 17:00（北京时间），基金公司已结束当日扣款/)).toBeVisible()
})

test('cash schedule switches ranges without nested mobile scrolling', async ({page}) => {
  await installReads(page)
  await page.goto('/cash')
  await page.getByText('现金日程',{exact:true}).click()
  const schedule = page.locator('.asset-card .schedule')
  await expect(schedule.locator('.schedule-metrics dd')).toHaveCount(3)
  await expect(schedule.getByRole('button',{name:'30天'})).toHaveAttribute('aria-pressed','true')
  for (const width of [1280,390,320]) {
    await page.setViewportSize({width,height:800})
    for (const name of ['7天','90天']) {
      const range = schedule.getByRole('button',{name})
      await range.click()
      await expect(range).toHaveAttribute('aria-pressed','true')
    }
    if (width < 800) await expect(schedule.locator('.days')).toHaveCSS('max-height','none')
    expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
})
