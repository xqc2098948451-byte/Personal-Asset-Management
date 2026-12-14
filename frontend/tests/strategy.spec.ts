import { expect, test } from '@playwright/test'
import { spawn, spawnSync, execFileSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { createServer } from 'node:net'
import { randomBytes, randomUUID } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

/** Real strategy API, synthetic owner and isolated scratch SQLite only. */
const root = fileURLToPath(new URL('../../', import.meta.url))
const password = 'Synthetic fixture password WU029 only!'
const python = process.env.PAM_TEST_PYTHON ?? path.join(root, 'backend/.venv-current', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
let server: ChildProcess | undefined, env: NodeJS.ProcessEnv
function runPython(code: string) {
  const result = spawnSync(python, ['-c', code], { cwd: path.join(root, 'backend'), env,
    windowsHide: true, encoding: 'utf8', timeout: 30000 })
  expect(result.status, result.stderr).toBe(0)
}
test.beforeAll(async () => {
  // Fail before touching the scratch fixture if the fixed proxy target is busy.
  await new Promise<void>((resolve, reject) => {
    const probe = createServer()
    probe.once('error', () => reject(new Error('Port 8000 is occupied; no existing process was stopped.')))
    probe.listen(8000, '127.0.0.1', () => probe.close(() => resolve()))
  })
  const directory = path.join(process.env.PAM_TEST_SCRATCH ?? path.join(root, 'ops/local/.artifacts'), `strategy-inline-${randomUUID()}`)
  mkdirSync(directory, { recursive: true })
  env = { ...process.env, DJANGO_SETTINGS_MODULE: 'pam.config.settings', PAM_ENVIRONMENT: 'test',
    PAM_DB_PATH: path.join(directory, 'strategy.scratch.sqlite3'), PAM_AUTH_DB_PATH: '',
    PAM_SECRET_KEY: randomBytes(48).toString('hex'), PAM_TRANSPORT_MODE: 'loopback_http' }
  runPython(['import django,getpass', 'django.setup()', 'from django.core.management import call_command',
    'call_command("migrate",interactive=False,verbosity=0)',
    `getpass.getpass=lambda prompt: ${JSON.stringify(password)}`, 'call_command("bootstrap_owner",verbosity=0)'].join('\n'))
  let occupied = false
  try { await fetch('http://127.0.0.1:8000/alive/'); occupied = true } catch { /* Require free port. */ }
  expect(occupied).toBe(false)
  server = spawn(python, ['-m', 'waitress', '--listen=127.0.0.1:8000', 'pam.config.wsgi:application'],
    { cwd: path.join(root, 'backend'), env, windowsHide: true, stdio: 'ignore' })
  for (let attempt = 0; attempt < 50; attempt++) {
    try { if ((await fetch('http://127.0.0.1:8000/alive/')).ok) return } catch { /* Wait for readiness. */ }
    await new Promise(resolve => setTimeout(resolve, 100))
  }
  throw new Error('Synthetic strategy server did not become ready.')
})
test.afterAll(() => {
  if (!server?.pid || server.exitCode !== null) return
  if (process.platform === 'win32') {
    try { execFileSync('taskkill', ['/PID', String(server.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' }) }
    catch { if (server.exitCode === null) server.kill() }
  } else server.kill('SIGTERM')
})
test.beforeEach(async ({ page }) => {
  await page.goto('/strategy')
  await page.getByLabel('账户').fill('owner')
  await page.getByLabel('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/strategy$/)
  await expect(page.locator('[data-current-version]')).toBeVisible()
  await expect(page.locator('[data-strategy-tab]')).toHaveText(['配置目标','执行与试算','债券控制','长期目标','收入假设'])
  await expect(page.locator('.execution')).toHaveCount(0)
  await expect(page.locator('[data-strategy-tab="allocation"]')).toHaveAttribute('aria-pressed', 'true')
})

async function current(page: import('@playwright/test').Page) {
  const response = await page.request.get('/api/v1/strategies/current/')
  expect(response.ok()).toBe(true)
  return (await response.json()).data
}

test('income assumptions autosave through the real API and survive leaving and returning', async ({ page }, info) => {
  await page.locator('[data-strategy-tab="income"]').click()
  const card = page.locator('.income-assumptions')
  await expect(card.locator('[data-income-status]')).toContainText('已读取')
  const salary = card.getByLabel('预计月工资（元）'), salaryDay = card.getByLabel('每月发薪日')
  await salary.fill('12000')
  await salaryDay.fill('10')
  await expect(salaryDay).toBeFocused()
  await expect(card.locator('[data-income-status]')).toContainText('已自动保存')
  const response = await page.request.get('/api/v1/finance/state/')
  expect(response.ok()).toBe(true)
  const saved = (await response.json()).data.payload
  expect(saved.salary_minor).toBe(1200000)
  expect(saved.salary_day).toBe(10)
  expect(saved.liabilities_confirmed).toBe(false)
  await page.getByRole('link', { name: '现金', exact: true }).click()
  await expect(page.locator('.strategy-page')).toHaveCount(0)
  await expect(page.getByRole('heading', { name:'现金', exact:true })).toBeAttached()
  await page.getByRole('link', { name: /计算参数/ }).click()
  await page.locator('[data-strategy-tab="income"]').click()
  await expect(salary).toHaveValue('12000.00')
  await expect(salaryDay).toHaveValue('10')
  await expect(page.locator('.strategy-status')).toContainText('收入假设已读取')
  await page.route('**/api/v1/finance/state/', route => route.request().method() === 'POST'
    ? route.fulfill({ status: 503, json: { code: 'UNKNOWN_RESULT' } }) : route.continue())
  await salary.fill('13000')
  await expect(card.locator('[data-income-status]')).toContainText('保存结果待确认')
  const warning = page.waitForEvent('dialog')
  // A cancelled reload has no load event; bound the navigation wait separately.
  const reload = page.reload({ waitUntil: 'commit', timeout: 1500 }).catch(() => null)
  const dialog = await warning
  expect(dialog.type()).toBe('beforeunload')
  await dialog.dismiss()
  await reload
  await expect(salary).toHaveValue('13000')
  await page.unroute('**/api/v1/finance/state/')
  await card.getByRole('button', { name: '按原请求重试', exact: true }).click()
  await expect(card.locator('[data-income-status]')).toContainText('已自动保存')
  await page.screenshot({ path: info.outputPath('income-autosaved-real-api.png'), fullPage: true })
})
async function versionCount(page: import('@playwright/test').Page) {
  const response = await page.request.get('/api/v1/strategies/?limit=20&offset=0')
  expect(response.ok()).toBe(true)
  return (await response.json()).pagination.count as number
}
async function edit(page: import('@playwright/test').Page, name: string, text: string) {
  const field = page.locator(`[data-strategy-field="${name}"]`)
  const editor = field.getByRole('textbox')
  if (!await editor.count()) await field.getByRole('button').click()
  await editor.fill(text)
  return editor
}
function writes(page: import('@playwright/test').Page) {
  const requests: { path: string; body: unknown }[] = []
  page.on('request', request => {
    const pathname = new URL(request.url()).pathname
    if (request.method() === 'POST' && pathname.startsWith('/api/v1/strategies/'))
      requests.push({ path: pathname, body: request.postDataJSON() })
  })
  return requests
}

test('continuous edits autosave one real schema3 version and preserve the focused input in the visible duration section', async ({ page }, info) => {
  const before = await current(page), count = await versionCount(page), sent = writes(page)
  await expect(page.getByText('策略版本历史（只读）')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '保存并应用全部修改' })).toHaveCount(0)
  await page.locator('[data-strategy-tab="bond"]').click()
  const duration = page.locator('[data-bond-group="duration"]')
  await expect(duration.locator('h3')).toHaveText('久期设置')
  await edit(page, 'bond.duration.target', '2.4')
  await edit(page, 'bond.duration.lower', '1')
  const input = await edit(page, 'bond.duration.upper', '3')
  const originalInput = await input.elementHandle()
  const originalDisclosure = await duration.elementHandle()
  const scroll = await page.evaluate(() => window.scrollY)
  await expect(input).toBeFocused()
  // The browser exercises the real 900ms debounce; the API must still be unchanged mid-window.
  await page.waitForTimeout(500)
  expect(sent).toHaveLength(0)
  expect((await current(page)).id).toBe(before.id)
  await page.waitForTimeout(500)
  await expect.poll(async () => (await current(page)).id).not.toBe(before.id)
  await expect(page.locator('.strategy-status')).toContainText('已自动保存')
  const saved = await current(page)
  expect(saved.schema_version).toBe(3)
  expect(saved.parent_version).toBe(before.id)
  for (const [part, value] of Object.entries({ target: '2.4', lower: '1', upper: '3' }))
    expect(saved.configuration.parameters[`bond.duration.${part}`].value).toBe(value)
  expect(await versionCount(page)).toBe(count + 1)
  expect(sent.map(request => request.path)).toEqual(['/api/v1/strategies/preview/', '/api/v1/strategies/'])
  await expect(input).toHaveValue('3')
  await expect(input).toBeFocused()
  expect(await input.evaluate((node, old) => node === old, originalInput)).toBe(true)
  expect(await duration.evaluate((node, old) => node === old, originalDisclosure)).toBe(true)
  await expect(duration.locator('h3')).toBeVisible()
  expect(await page.evaluate(() => window.scrollY)).toBe(scroll)
  const oldResponse = await page.request.get(`/api/v1/strategies/${before.id}/`)
  expect(oldResponse.ok()).toBe(true)
  expect((await oldResponse.json()).data).toEqual(before)
  await page.screenshot({ path: info.outputPath('strategy-autosaved-schema3.png'), fullPage: true })
})

test('invalid paired limits remain an unpublished draft and save after the entire interval is repaired', async ({ page }, info) => {
  const before = await current(page), count = await versionCount(page), sent = writes(page)
  await page.locator('[data-strategy-tab="bond"]').click()
  const duration = page.locator('[data-bond-group="duration"]')
  // Establish the paired values locally so this case also works when selected on its own.
  await edit(page, 'bond.duration.upper', '3')
  await edit(page, 'bond.duration.target', '2.4')
  const lower = await edit(page, 'bond.duration.lower', '4')
  await page.waitForTimeout(1100)
  await expect(page.locator('.strategy-status')).toContainText('需检查输入')
  await expect(page.locator('[data-validation-summary]')).toContainText('下限不能高于上限')
  await expect(lower).toHaveValue('4')
  await expect(lower).toBeFocused()
  expect((await current(page)).id).toBe(before.id)
  expect(await versionCount(page)).toBe(count)
  expect(sent).toHaveLength(0)
  await expect(duration.locator('header')).toContainText('需检查输入')
  await expect(lower).toHaveValue('4')
  await edit(page, 'bond.duration.target', '5')
  const upper = await edit(page, 'bond.duration.upper', '6')
  const focused = await upper.elementHandle()
  await page.waitForTimeout(1100)
  await expect.poll(async () => (await current(page)).id).not.toBe(before.id)
  const saved = await current(page)
  expect(saved.schema_version).toBe(3)
  for (const [part, value] of Object.entries({ target: '5', lower: '4', upper: '6' }))
    expect(saved.configuration.parameters[`bond.duration.${part}`].value).toBe(value)
  await expect(page.locator('.strategy-status')).toContainText('已自动保存')
  await expect(page.locator('[data-validation-summary]')).toHaveCount(0)
  await expect(upper).toBeFocused()
  expect(await upper.evaluate((node, old) => node === old, focused)).toBe(true)
  await expect(duration.locator('h3')).toBeVisible()
  expect(await versionCount(page)).toBe(count + 1)
  expect(sent.map(request => request.path)).toEqual(['/api/v1/strategies/preview/', '/api/v1/strategies/'])
  expect((await (await page.request.get(`/api/v1/strategies/${before.id}/`)).json()).data).toEqual(before)
  await page.screenshot({ path: info.outputPath('strategy-repaired-paired-draft.png'), fullPage: true })
})
