import { expect, test as base } from '@playwright/test'
import type { APIRequestContext, Page, TestInfo } from '@playwright/test'
import { spawn, spawnSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { randomBytes, randomUUID } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import type { ManualCandidate, ManualContext, ManualModule, ConfirmationPreview, ConfirmationRecord } from '../src/features/manual/types'
import { installReads } from './read-support'
import { clone, wire } from './fixtures/read'

const root = fileURLToPath(new URL('../../', import.meta.url))
const backend = 'http://127.0.0.1:8000'
const ownerSetupTimeout = 120_000
const password = `Synthetic-only-030-${randomBytes(16).toString('hex')}!`
const money = (value: string) => ({ value, unit: 'CNY' as const, scale: 2 as const })
const units = (value: string) => ({ value, unit: 'fund_units' as const, scale: 6 as const })

/** Every case owns a newly migrated disk SQLite and synthetic owner. */
const test = base.extend<{ isolatedOwner: void }>({ isolatedOwner: [async ({ request, context: browserContext }, use) => {
  let occupied = false
  try { await fetch(`${backend}/alive/`); occupied = true } catch { /* refuse unrelated listeners */ }
  expect(occupied, 'Test port 8000 must be free.').toBe(false)
  const directory = path.join(process.env.PAM_MANUAL_TEST_SCRATCH ?? path.join(root, 'ops/local/.artifacts'), `wu-030-manual-${randomUUID()}`)
  mkdirSync(directory, { recursive: true })
  const python = process.env.PAM_TEST_PYTHON ?? path.join(root, 'backend/.venv-current', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  const env = { ...process.env, DJANGO_SETTINGS_MODULE: 'pam.config.settings', PAM_ENVIRONMENT: 'test',
    PAM_DB_PATH: path.join(directory, 'manual.scratch.sqlite3'), PAM_AUTH_DB_PATH: '',
    PAM_SECRET_KEY: randomBytes(48).toString('hex'), PAM_TRANSPORT_MODE: 'loopback_http' }
  const setup = spawnSync(python, ['-c', [
    'import django,getpass', 'django.setup()', 'from django.core.management import call_command',
    'call_command("migrate",interactive=False,verbosity=0)',
    `getpass.getpass=lambda prompt: ${JSON.stringify(password)}`, 'call_command("bootstrap_owner",verbosity=0)',
    // The synthetic holdings predate this account's initial cash balance.
    'from django.contrib.auth import get_user_model',
    'from pam.accounts.cashflow import record_cashflow',
    'from tests.database.test_cashflow_book import command',
    'record_cashflow(owner=get_user_model().objects.get(username="owner"), value=command())',
  ].join('\n')], { cwd: path.join(root, 'backend'), env, windowsHide: true, encoding: 'utf8', timeout: ownerSetupTimeout })
  expect(setup.error?.message).toBeUndefined()
  expect(setup.status, setup.stderr).toBe(0)
  const server = spawn(python, ['-m', 'waitress', '--listen=127.0.0.1:8000', 'pam.config.wsgi:application'],
    { cwd: path.join(root, 'backend'), env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
  let serverOutput = ''
  server.stdout.on('data', chunk => { if (serverOutput.length < 8000) serverOutput += chunk.toString().slice(0, 8000 - serverOutput.length) })
  server.stderr.on('data', chunk => { if (serverOutput.length < 8000) serverOutput += chunk.toString().slice(0, 8000 - serverOutput.length) })
  try {
    let ready = false
    for (let attempt = 0; attempt < 200; attempt += 1) {
      try { if ((await fetch(`${backend}/alive/`)).ok) { ready = true; break } } catch { /* bounded startup */ }
      await new Promise(resolve => setTimeout(resolve, 100))
    }
    expect(ready, serverOutput).toBe(true)
    const csrf = await (await request.get('/auth/csrf/')).json()
    const login = await request.post('/auth/login/', { data: { username: 'owner', password }, headers: { 'X-CSRFToken': csrf.csrfToken } })
    expect(login.status()).toBe(200)
    await browserContext.addCookies((await request.storageState()).cookies)
    await use()
  } finally {
    if (server.pid && server.exitCode === null && server.signalCode === null) {
      const exited = new Promise<void>(resolve => server.once('exit', () => resolve()))
      const stopped = process.platform === 'win32'
        && spawnSync('taskkill', ['/PID', String(server.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore', timeout: 5000 }).status === 0
      if (!stopped) server.kill('SIGTERM')
      await exited
    }
    const integrity = spawnSync(python, ['-c', [
      'import os,sqlite3', 'connection=sqlite3.connect(os.environ["PAM_DB_PATH"])',
      'assert connection.execute("PRAGMA foreign_key_check").fetchall()==[]',
      'assert connection.execute("PRAGMA integrity_check").fetchone()==("ok",)', 'connection.close()',
    ].join('\n')], { cwd: path.join(root, 'backend'), env, windowsHide: true, encoding: 'utf8', timeout: 15000 })
    expect(integrity.status, integrity.stderr).toBe(0)
  }
}, { auto: true, timeout: ownerSetupTimeout + 30_000 }] })

async function context(request: APIRequestContext, module: ManualModule): Promise<ManualContext> {
  const response = await request.get(`${backend}/api/v1/manual-confirmations/context/?module=${module}&period=2026-10`)
  expect(response.status()).toBe(200)
  return (await response.json()).data
}
async function post(request: APIRequestContext, endpoint: string, body: unknown, key?: string) {
  const { csrfToken } = await (await request.get('/auth/csrf/')).json()
  return request.post(`${backend}${endpoint}`, { data: body,
    headers: { 'X-CSRFToken': csrfToken, ...(key ? { 'Idempotency-Key': key } : {}) } })
}
async function accept(request: APIRequestContext, candidate: ManualCandidate, bases: ManualContext['base_revisions'] = {}) {
  if (candidate.module !== 'cash') candidate = { ...candidate, funding_source: { kind: 'HISTORICAL' } }
  const current = await context(request, candidate.module)
  const preview = await post(request, '/api/v1/manual-confirmations/preview/', { candidate, base_revisions: bases, base_generation: current.data_generation })
  expect(preview.status()).toBe(200)
  const p: ConfirmationPreview = (await preview.json()).data
  const { candidate: canonical, base_revisions, base_generation, preview_id, content_hash, preview_binding, challenge } = p
  const saved = await post(request, '/api/v1/manual-confirmations/commit/', { candidate: canonical, base_revisions,
    base_generation, preview_id, content_hash, preview_binding, challenge }, randomUUID())
  expect(saved.status()).toBe(201)
  return (await saved.json()).data as ConfirmationRecord
}
function seed(module: ManualModule): ManualCandidate {
  const id = randomUUID()
  const common = { schema_version: 1 as const, module, period: '2026-09', as_of: '2026-09-30', carry_forward: [], dca_changes: [] }
  if (module === 'cash') return { ...common, changes: [{ operation: 'CREATE', position_id: id,
    cash_kind: 'PENDING_ALLOCATION', amount: money('75.01'), currency: 'CNY', intended_asset: null }] }
  if (module === 'bond') return { ...common, changes: [{ operation: 'CREATE', holding_id: id,
    bond_code: 'SYNTH030-BOND', quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('1250') }, total_cost: money('1000.25') }] }
  return { ...common, changes: [{ operation: 'CREATE', holding_id: id, fund_code: `SYNTH030-${module.toUpperCase()}`,
    bucket: module === 'equity' ? 'sp500' : null, units: units('12.5'), total_cost: money('1234.56'), in_transit: { kind: 'NONE' } }],
    dca_changes: [{ operation: 'CREATE', holding_id: id, amount: money('100.00'),
      frequency: { schema_version: 1, kind: 'MONTHLY' }, active: true, effective_date: '2026-09-01' }] }
}
async function open(page: Page, module: ManualModule) {
  await page.goto(`/tests/fixtures/manual.html?module=${module}`)
  await expect(page.getByRole('heading', { name: '共享人工确认 · 隔离测试夹具' })).toBeVisible()
  await page.getByRole('button', { name: '打开人工确认', exact: true }).click()
  await expect(page.getByRole('button', { name: '预览变更', exact: true })).toBeEnabled()
}
async function closeManualDrawer(page: Page) {
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
}
async function selectOpeningBalance(page: Page) {
  await page.getByLabel('持仓成本资金来源').selectOption(JSON.stringify({ kind: 'HISTORICAL' }))
}
async function save(page: Page, high = false, info?: TestInfo) {
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('heading', { name: '变更摘要：原值与新值' })).toBeVisible()
  if (info) await page.locator('.manual-preview').screenshot({ path: info.outputPath('preview-old-new.png'), animations: 'disabled' })
  await page.getByRole('button', { name: '确认保存', exact: true }).click()
  if (high) await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: '人工确认已保存' })).toBeVisible()
}

for (const module of ['equity', 'gold'] as const) test(`${module}: reported fund inputs produce the signed holding cost`, async ({ page, request }) => {
  await page.clock.setFixedTime(new Date('2026-10-12T10:00:00Z'))
  await installReads(page)
  await page.route('**/api/v1/manual-confirmations/**', route => route.continue())
  await page.route('**/auth/**', route => route.continue())
  await page.goto(`/${module}`)
  await page.getByRole('button', { name: '添加持仓', exact: true }).click()
  await page.getByLabel('基金代码', { exact: true }).fill('SYNTH-REPORT')
  if (module === 'equity') await page.getByRole('dialog').getByLabel('基金类别', { exact: true }).selectOption('sp500')
  await page.getByLabel('已持有份额（份）').fill('12.345678')
  await page.getByLabel('当前市值（元）').fill('100.01')
  await page.getByLabel('浮动盈亏（元，可为负）').fill('-0.02')
  await selectOpeningBalance(page)
  const response = page.waitForResponse(r => r.url().endsWith('/api/v1/manual-confirmations/preview/'))
  await save(page)
  const preview = await response
  expect(preview.request().postDataJSON().candidate.changes[0]).not.toHaveProperty('total_cost')
  expect((await preview.json()).data.candidate.changes[0].total_cost).toEqual(money('100.03'))
  const holdings = (await context(request, module)).holdings!
  expect(holdings.find(holding => holding.fund_code === 'SYNTH-REPORT')).toMatchObject({
    units: units('12.345678'), total_cost: money('100.03'),
  })
})

for (const width of [1440, 390]) test(`bond lots ${width}: real signed top-up, historical backfill and trade preserve exact paid costs`, async ({ page, request }, info) => {
  await page.setViewportSize({ width, height: 950 })
  await page.clock.setFixedTime(new Date('2026-10-12T10:00:00Z'))
  await accept(request, seed('bond'))
  const original = (await context(request, 'bond')).holdings![0]!
  const holdings = clone(wire.assets.bonds)
  holdings.data.holdings[0]!.holding_id = original.holding_id!
  Object.assign(holdings.data.holdings[0]!, { cost_xirr: { ...holdings.data.holdings[0]!.ytm, value: '0.0123', state: 'EVALUATED', not_evaluated_reason: null } })
  Object.assign(holdings.data.holdings[0]!.ytm, { value: '0.0987', state: 'EVALUATED', not_evaluated_reason: null })
  Object.assign(holdings.data.portfolio_ytm, { value: '0.0432', state: 'EVALUATED', not_evaluated_reason: null })
  await installReads(page, { '/api/v1/bonds/': holdings })
  // Reads are controlled DTOs; the entire manual protocol goes to the isolated real owner/SQLite server.
  await page.route('**/api/v1/manual-confirmations/**', route => route.continue())
  await page.route('**/auth/**', route => route.continue())
  await page.goto('/bonds')
  const table = page.getByRole('list', { name: '债券持仓明细' })
  const edit = table.getByRole('button', { name: '管理持仓，999000', exact: true })
  await expect(edit).toBeVisible()
  await table.getByRole('button', { name: '持仓详情，999000', exact: true }).click()
  await expect(table).toContainText('成本年化回报 XIRR')
  await expect(table).toContainText('1.23 %')
  await expect(table).not.toContainText('9.87 %')
  await expect(page.getByText('市场组合 YTM', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  expect(await table.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  await edit.click()
  const dates = page.getByRole('dialog').locator('.bond-edit-dates')
  // Measure in one animation frame while the drawer slides in.
  await expect(dates.getByLabel('确认月份')).toBeVisible()
  await expect(dates.getByLabel('本模块事实截至日期')).toBeVisible()
  const { month, cutoff, body } = await dates.evaluate(element => ({
    month: element.querySelector('input[type=month]')!.getBoundingClientRect(),
    cutoff: element.querySelector('input[type=date]')!.getBoundingClientRect(),
    body: element.parentElement!.getBoundingClientRect(),
  }))
  if (width <= 600) {
    expect(cutoff.y).toBeGreaterThanOrEqual(month.bottom)
    expect(cutoff.x).toBeCloseTo(month.x, 0)
    expect(cutoff.width).toBeCloseTo(month.width, 0)
  } else {
    expect(Math.abs(month.y - cutoff.y)).toBeLessThan(1)
    expect(cutoff.x).toBeGreaterThan(month.x)
  }
  expect(Math.abs((month.x + cutoff.x + cutoff.width) / 2 - (body.x + body.width / 2))).toBeLessThan(2)
  await expect(page.getByLabel('本次买入结算日')).toHaveValue('')
  await page.getByLabel('本次买入结算日').fill('2026-10-10')
  await page.getByLabel('本次加仓份额（份，每份面值100元）').fill('1')
  await page.getByLabel('交易总价（元）', { exact: true }).fill('100.01')
  await page.getByLabel('交易单价（元/每百元面额）').fill('99')
  await selectOpeningBalance(page)
  await save(page, true)
  let result = (await context(request, 'bond')).holdings![0]!
  expect(result.purchase_lots).toEqual([
    { settlement_date: null, face_amount: money('1250'), total_cost: money('1000.25') },
    { settlement_date: '2026-10-10', face_amount: money('100'), total_cost: money('100.01') },
  ])
  await closeManualDrawer(page)
  await edit.click()
  await page.getByRole('button', { name: '补录历史批次 / 余额纠错', exact: true }).click()
  await expect(page.getByLabel('批次2结算日', { exact: true })).toHaveValue('2026-10-10')
  await page.getByLabel('批次1结算日', { exact: true }).fill('2026-08-01')
  await page.getByLabel('批次1面额（元）', { exact: true }).fill('500')
  await page.getByLabel('批次1实付成本（元）', { exact: true }).fill('400')
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByText('各批次面额和实付成本合计必须分别等于当前持仓面额和总成本。', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '确认保存', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: '补齐未知日期余额', exact: true }).click()
  await expect(page.getByLabel('批次3结算日', { exact: true })).toHaveValue('')
  await expect(page.getByLabel('批次3面额（元）', { exact: true })).toHaveValue('750')
  await expect(page.getByLabel('批次3实付成本（元）', { exact: true })).toHaveValue('600.25')
  await page.locator('.manual-draft-card').screenshot({ path: info.outputPath(`bond-backfill-${width}.png`) })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await save(page)
  result = (await context(request, 'bond')).holdings![0]!
  expect(result.purchase_lots).toEqual([
    { settlement_date: '2026-08-01', face_amount: money('500'), total_cost: money('400') },
    { settlement_date: '2026-10-10', face_amount: money('100'), total_cost: money('100.01') },
    { settlement_date: null, face_amount: money('750'), total_cost: money('600.25') },
  ])
  await closeManualDrawer(page)
  await page.getByRole('button', { name: '添加持仓', exact: true }).click()
  await expect(page.getByLabel('本次买入结算日')).toHaveValue('')
  await page.getByLabel('债券代码', { exact: true }).fill('NEWLOT')
  await page.getByLabel('成交份额（份，每份面值100元）').fill('1')
  await page.getByLabel('交易单价（元/每百元面额）').fill('99')
  await page.getByLabel('交易总价（元）', { exact: true }).fill('100.01')
  await page.getByLabel('本次买入结算日').fill('2026-10-09')
  await selectOpeningBalance(page)
  await save(page)
  const created = (await context(request, 'bond')).holdings!.find(row => row.bond_code === 'NEWLOT')!
  expect(created.purchase_lots).toEqual([{ settlement_date: '2026-10-09', face_amount: money('100'), total_cost: money('100.01') }])
  await page.screenshot({ path: info.outputPath(`bond-trade-saved-${width}.png`), fullPage: true })
})
test('DCA purchase fees: old unknown, actual direct fee and frozen EID discounted fee survive real saves', async ({ page, request }, info) => {
  const candidate = seed('equity')
  if (!('fund_code' in candidate.changes[0]!)) throw new Error('fund seed required')
  candidate.changes[0]!.fund_code = '017641'
  await accept(request, candidate)
  await open(page, 'equity')
  await page.getByRole('button', { name: '编辑定投计划', exact: true }).click()
  await expect(page.getByText('渠道和申购费用未知，保留旧记录；选择渠道后再确认费用。')).toBeVisible()
  await page.getByLabel('申购渠道').selectOption('MANAGER_OWN_DIRECT')
  await page.getByLabel('申购费用（元 / 笔）').fill('0.35')
  await expect(page.locator('.manual-purchase-quote')).toContainText('99.65 元')
  await save(page)
  expect((await context(request, 'equity')).dca_plans![0]!.purchase_terms).toEqual({ schema_version: 1, channel: 'MANAGER_OWN_DIRECT', fee_amount: '0.35' })
  await closeManualDrawer(page)
  await page.getByRole('button', { name: '打开人工确认', exact: true }).click()
  await page.getByRole('button', { name: '编辑定投计划', exact: true }).click()
  await page.getByLabel('申购渠道').selectOption('OTHER')
  await page.getByLabel('渠道名称').fill('支付宝')
  await page.getByLabel('渠道折扣（折）').fill('1')
  await expect(page.locator('.manual-purchase-quote')).toContainText('0.12 元')
  await expect(page.locator('.manual-purchase-quote')).toContainText('99.88 元')
  await page.locator('.manual-draft-card').screenshot({ path: info.outputPath('dca-channel-fee-desktop.png'), animations: 'disabled' })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.manual-draft-card').screenshot({ path: info.outputPath('dca-channel-fee-narrow.png'), animations: 'disabled' })
  await save(page, false, info)
  const result = (await context(request, 'equity')).dca_plans![0]!.purchase_terms as { channel: string; discount: string; official_summary: { code: string; source_url: string; body_sha256: string } }
  expect(result).toMatchObject({ channel: 'OTHER', discount: '1', official_summary: { code: '017641' } })
  expect(result.official_summary.source_url).toContain('eid.csrc.gov.cn')
  expect(result.official_summary.body_sha256).toMatch(/^[0-9a-f]{64}$/)
})
for (const module of ['equity', 'gold', 'bond', 'cash'] as const) test(`${module}: carry stays draft, dates independent, exact module fields`, async ({ page, request }, info) => {
  const original = await accept(request, seed(module))
  const other = module === 'gold' ? 'equity' : 'gold'
  const untouched = await accept(request, seed(other))
  await context(request, module)
  const pageErrors: string[] = []
  page.on('pageerror', error => pageErrors.push(error.message))
  await open(page, module)
  await expect(page.getByText(/上次确认：/)).toContainText(original.confirmed_at)
  await page.getByRole('button', { name: '沿用为草稿', exact: true }).click()
  expect((await context(request, module)).last_confirmation?.id).toBe(original.id)
  await expect(page.getByText('未保存，事实与确认日期未更新。')).toBeVisible()
  if (module === 'equity') {
    await page.getByLabel('同时沿用当前定投计划').check()
    await page.getByRole('button', { name: '改为编辑', exact: true }).click()
    await page.getByLabel('当前市值（元）').fill('1234.56')
    await page.getByLabel('浮动盈亏（元，可为负）').fill('0')
    await expect(page.locator('[data-derived-cost]')).toContainText('1234.56')
    await page.getByRole('button', { name: '编辑定投计划', exact: true }).last().click()
    await page.getByLabel('当前定投金额（元）').fill('175.00')
    await page.getByLabel('当前定投频率').selectOption('WEEKLY')
    await page.getByLabel('计划生效日期').fill('2026-10-12')
  } else if (module === 'bond') {
    await page.getByRole('button', { name: '改为编辑', exact: true }).click()
    await page.getByLabel('债券余额计量方式').selectOption('UNITS_CONVERSION')
    await expect(page.getByLabel('每份面值（元）')).toHaveValue('')
    await page.getByLabel('债券原始份数（份）').fill('2.5')
    await page.getByLabel('每份面值（元）').fill('500')
    await expect(page.getByLabel('债券面额（元）')).toHaveValue('1250')
  } else if (module === 'cash') {
    await page.getByRole('button', { name: '改为编辑', exact: true }).click()
    const amount = (await page.getByLabel('现金金额（元）').boundingBox())!
    const purpose = (await page.getByLabel('计划用途', { exact: true }).boundingBox())!
    expect(amount.y).toBeCloseTo(purpose.y, 0)
    expect(amount.x).toBeLessThan(purpose.x)
    await expect(page.getByText('币种：人民币（CNY）', { exact: true })).toBeVisible()
    await page.getByLabel('计划用途').selectOption('equity')
    await page.getByLabel('用途基金类别').selectOption('nasdaq100')
    await expect(page.getByText(/待配置资金仍计入现金/)).toBeVisible()
    await expect(page.getByRole('button', { name: '归档', exact: true })).toHaveCount(0)
  }
  await save(page, false, info)
  const result = await context(request, module)
  expect(result.last_confirmation?.as_of_date).toBe('2026-10-12')
  expect(result.last_confirmation?.id).not.toBe(original.id)
  expect((await context(request, other)).last_confirmation).toEqual(expect.objectContaining({ id: untouched.id, as_of_date: untouched.as_of_date, confirmed_at: untouched.confirmed_at }))
  if (module === 'equity') expect(result.dca_plans?.[0]).toMatchObject({ amount: money('175'), frequency: { kind: 'WEEKLY' } })
  if (module === 'bond') expect(result.holdings?.[0]?.quantity).toMatchObject({ basis: 'UNITS_CONVERSION', face_value_per_unit: money('500'), original_units: { value: '2.5' } })
  if (module === 'cash') expect(result.cash_positions?.[0]).toMatchObject({ amount: money('75.01'), intended_asset: { asset_class: 'equity', equity_bucket: 'nasdaq100' } })
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
  expect(pageErrors).toEqual([])
  await page.screenshot({ path: info.outputPath(`${module}-saved.png`), fullPage: true })
})

test('real high-impact archive requires independent action and preserves inactive DCA/history', async ({ page, request }, info) => {
  const cleared = seed('gold')
  const holding = cleared.changes[0]!
  if (!('units' in holding)) throw new Error('Fund holding fixture required')
  holding.units = units('0')
  holding.total_cost = money('0')
  await accept(request, cleared)
  const original = await context(request, 'gold')
  const id = original.holdings![0]!.holding_id!
  await open(page, 'gold')
  await page.getByRole('button', { name: '归档', exact: true }).click()
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('button', { name: '确认保存', exact: true })).toBeEnabled()
  await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '高影响修改：请再次确认' })).toBeVisible()
  expect((await context(request, 'gold')).holdings![0]!.archived).toBe(false)
  await page.getByRole('dialog', { name: '高影响修改：请再次确认' }).screenshot({ path: info.outputPath('archive-independent-confirmation.png'), animations: 'disabled' })
  await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).dblclick()
  await expect(page.getByRole('status').filter({ hasText: '人工确认已保存' })).toBeVisible()
  const result = await context(request, 'gold')
  expect(result.holdings![0]).toMatchObject({ holding_id: id, archived: true, units: original.holdings![0]!.units, total_cost: original.holdings![0]!.total_cost })
  expect(result.dca_plans![0]!.active).toBe(false)
  expect(result.previous_period_facts[0]!.revision_id).toBe(original.holdings![0]!.revision_id)
  await closeManualDrawer(page)
  await page.getByRole('button', { name: '打开人工确认', exact: true }).click()
  await expect(page.getByText('已归档 · 只读')).toBeVisible()
  await expect(page.getByRole('button', { name: '编辑事实', exact: true })).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 844 })
  const drawer = page.locator('.el-drawer').filter({ hasText: '已归档 · 只读' })
  await expect.poll(async () => (await drawer.boundingBox())?.x ?? -1000).toBeGreaterThanOrEqual(0)
  await expect.poll(async () => (await drawer.boundingBox())?.width ?? 1000).toBeLessThanOrEqual(390)
  await expect.poll(async () => { const box = await drawer.boundingBox(); return box ? box.x + box.width : 1000 }).toBeLessThanOrEqual(390.1)
  await page.evaluate(() => window.getSelection()?.removeAllRanges())
  await page.screenshot({ path: info.outputPath('archive-narrow.png'), fullPage: true })
})

test('real 409 preserves draft, compares latest, and explicitly rebases before fresh preview', async ({ page, request }) => {
  await accept(request, seed('gold'))
  await open(page, 'gold')
  await page.getByRole('button', { name: '编辑事实', exact: true }).click()
  await page.getByLabel('当前市值（元）').fill('1300')
  await page.getByLabel('浮动盈亏（元，可为负）').fill('0.01')
  await selectOpeningBalance(page)
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('button', { name: '确认保存', exact: true })).toBeEnabled()
  const latest = await context(request, 'gold'), old = latest.holdings![0]!
  await accept(request, { schema_version: 1, module: 'gold', period: '2026-10', as_of: '2026-10-11',
    changes: [{ operation: 'REVISE', holding_id: old.holding_id!, units: units('13.5'), total_cost: money('1400'), in_transit: { kind: 'NONE' } }],
    carry_forward: [], dca_changes: [] }, { [old.holding_id!]: latest.base_revisions[old.holding_id!]! })
  await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).click()
  await expect(page.getByText('最新事实已变化，草稿未覆盖')).toBeVisible()
  await expect(page.getByLabel('当前市值（元）')).toHaveValue('1300')
  await expect(page.getByLabel('浮动盈亏（元，可为负）')).toHaveValue('0.01')
  await expect(page.locator('[data-derived-cost]')).toContainText('1299.99')
  await expect(page.locator('.manual-conflict')).toContainText('1400 元')
  await expect(page.locator('.manual-conflict')).toContainText('1299.99 元')
  await expect(page.getByRole('button', { name: '确认保存', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: '保留草稿值，采用最新事实基线重新预览' }).click()
  await save(page, true)
  expect((await context(request, 'gold')).holdings![0]!.total_cost).toEqual(money('1299.99'))
})

test('lost real accepted response queries before retry and never duplicates confirmation', async ({ page, request }) => {
  await accept(request, seed('gold'))
  await open(page, 'gold')
  await page.getByRole('button', { name: '沿用为草稿', exact: true }).click()
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('button', { name: '确认保存', exact: true })).toBeEnabled()
  const commits: { body: unknown; key: string | undefined }[] = []
  await page.route('**/api/v1/manual-confirmations/commit/', async route => {
    commits.push({ body: route.request().postDataJSON(), key: route.request().headers()['idempotency-key'] })
    const result = await route.fetch()
    expect(result.status()).toBe(201)
    await route.abort('failed') // Lose only the real accepted response, not its write.
  })
  await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await expect(page.getByRole('button', { name: '查询保存结果，再使用相同操作重试' })).toBeVisible()
  const published = await context(request, 'gold')
  await page.getByRole('button', { name: '查询保存结果，再使用相同操作重试' }).click()
  await expect(page.getByRole('status').filter({ hasText: '人工确认已保存' })).toBeVisible()
  expect(commits).toHaveLength(1)
  expect(commits[0]!.key).toMatch(/^[A-Za-z0-9._:-]{1,128}$/)
  expect((await context(request, 'gold')).last_confirmation?.id).toBe(published.last_confirmation?.id)
})

test('offline unaccepted save queries then retries identical key/body only on explicit action', async ({ page, request }) => {
  const first = await accept(request, seed('gold'))
  await open(page, 'gold')
  await page.getByRole('button', { name: '沿用为草稿', exact: true }).click()
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('button', { name: '确认保存', exact: true })).toBeEnabled()
  const writes: { body: unknown; key: string | undefined }[] = []
  const events: string[] = []
  page.on('request', request => { if (request.url().includes('/manual-confirmations/context/')) events.push('read') })
  let online = false
  await page.route('**/api/v1/manual-confirmations/commit/', async route => {
    writes.push({ body: route.request().postDataJSON(), key: route.request().headers()['idempotency-key'] })
    events.push('write')
    if (!online) await route.abort('internetdisconnected'); else await route.continue()
  })
  await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await expect(page.getByRole('button', { name: '查询保存结果，再使用相同操作重试' })).toBeVisible()
  expect((await context(request, 'gold')).last_confirmation?.id).toBe(first.id)
  online = true
  await page.getByRole('button', { name: '查询保存结果，再使用相同操作重试' }).click()
  await expect(page.getByRole('status').filter({ hasText: '人工确认已保存' })).toBeVisible()
  expect(writes).toHaveLength(2); expect(writes[1]).toEqual(writes[0])
  expect(events).toEqual(['write', 'read', 'write'])
})

test('gold: selected historical day preserves later signed holding in the real database', async ({ page, request }) => {
  await page.clock.setFixedTime(new Date('2026-10-12T10:00:00Z'))
  await accept(request, seed('gold'))
  const latest = (await context(request, 'gold')).holdings![0]!
  const gold = clone(wire.assets.gold)
  gold.data.funds[0]!.holding_id = latest.holding_id!
  await installReads(page, { '/api/v1/gold/': gold })
  await page.route('**/api/v1/manual-confirmations/**', route => route.continue())
  await page.route('**/api/v1/holdings/*/fund-check/**', route => route.continue())
  await page.route('**/auth/**', route => route.continue())
  await page.goto('/gold')
  await page.getByRole('button', { name: '管理持仓，GOLD-HELD', exact: true }).click()
  await page.getByLabel('校对日期').fill('2026-09-25')
  await expect(page.getByRole('heading', { name: '2026-09-25 · 历史校对' })).toBeVisible()
  await expect(page.getByLabel('已持有份额（份）')).toHaveValue('')
  await page.getByLabel('已持有份额（份）').fill('1.25')
  await page.getByLabel('当前市值（元）').fill('102')
  await page.getByLabel('浮动盈亏（元，可为负）').fill('-2')
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: '历史校对已保存' })).toBeVisible()
  const after = (await context(request, 'gold')).holdings![0]!
  expect(after.revision_id).toBe(latest.revision_id)
  const check = await request.get(`${backend}/api/v1/holdings/${latest.holding_id}/fund-check/?as_of=2026-09-25`)
  expect((await check.json()).data.records[0]).toMatchObject({ historical_only: true,
    comparison: { units: { reported: '1.25', expected: null }, total_cost: { reported: '104.00' } } })
})
