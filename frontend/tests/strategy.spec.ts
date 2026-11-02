import { expect, test } from '@playwright/test'
import { spawn, spawnSync, execFileSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { mkdirSync } from 'node:fs'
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
  const directory = path.join(root, 'ops/local/.artifacts', `strategy-inline-${randomUUID()}`)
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
  await page.getByLabel('用户名').fill('owner')
  await page.getByLabel('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/strategy$/)
  await expect(page.locator('[data-strategy-field]')).toHaveCount(55)
})

test('group switch and inline number publish together, old version remains read only', async ({ page }, info) => {
  const before = (await (await page.request.get('/api/v1/strategies/current/')).json()).data
  await expect(page.getByRole('heading', { name: '启用设置' })).toBeVisible()
  await expect(page.getByText('数据新鲜度', { exact: true })).toHaveCount(0)
  await page.locator('.toggle-row').filter({ hasText: '股票子类区间' }).getByRole('checkbox').uncheck()
  const field = page.locator('[data-strategy-field="allocation.equity.upper"]')
  await field.getByRole('button', { name: /修改股票 上限/ }).click()
  await field.getByRole('textbox').fill('60')
  await field.getByRole('textbox').blur()
  await expect(page.getByText('已修改 2 项，尚未应用')).toBeVisible()
  expect((await (await page.request.get('/api/v1/strategies/current/')).json()).data.id).toBe(before.id)
  await page.getByRole('button', { name: '保存并应用全部修改' }).click()
  await expect.poll(async () => (await (await page.request.get('/api/v1/strategies/current/')).json()).data.id).not.toBe(before.id)
  const saved = (await (await page.request.get('/api/v1/strategies/current/')).json()).data
  expect(saved.schema_version).toBe(2)
  expect(saved.configuration.parameters['settings.equity.enabled']?.value).toBe(false)
  expect(saved.configuration.parameters['allocation.equity.upper'].value).toBe('0.6')
  expect(saved.parent_version).toBe(before.id)
  await expect(field.getByRole('button', { name: /修改股票 上限/ })).toContainText('60%')
  const old = (await (await page.request.get(`/api/v1/strategies/${before.id}/`)).json()).data
  expect(old).toEqual(before)
  await page.getByText('策略版本历史（只读）').click()
  await page.getByRole('button', { name: '查看版本 ' + before.id }).click()
  await expect(page.locator('[data-history-detail]')).toContainText('65%')
  await page.screenshot({ path: info.outputPath('strategy-inline-saved.png'), fullPage: true })
})

test('invalid paired values remain on the page and do not publish', async ({ page }) => {
  const before = (await (await page.request.get('/api/v1/strategies/current/')).json()).data
  const field = page.locator('[data-strategy-field="allocation.equity.lower"]')
  await field.getByRole('button', { name: /修改股票 下限/ }).click()
  await field.getByRole('textbox').fill('70')
  await field.getByRole('textbox').blur()
  await page.getByRole('button', { name: '保存并应用全部修改' }).click()
  await expect(page.locator('.error-message')).toContainText('下限不能高于上限')
  const after = (await (await page.request.get('/api/v1/strategies/current/')).json()).data
  expect(after.id).toBe(before.id)
  await expect(field.getByRole('textbox')).toHaveValue('70')
})
