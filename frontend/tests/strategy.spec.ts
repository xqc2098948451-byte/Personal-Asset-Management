import { expect, test } from '@playwright/test'
import { spawn, spawnSync, execFileSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { randomBytes, randomUUID } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

/** Real reviewed DTO/session/CSRF, synthetic owner and isolated SQLite only. */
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
  const directory = path.join(root, 'ops/local/.artifacts', `wu-029-strategy-${randomUUID()}`)
  mkdirSync(directory, { recursive: true })
  env = { ...process.env, DJANGO_SETTINGS_MODULE: 'pam.config.settings', PAM_ENVIRONMENT: 'test',
    PAM_DB_PATH: path.join(directory, 'strategy.scratch.sqlite3'), PAM_AUTH_DB_PATH: '',
    PAM_SECRET_KEY: randomBytes(48).toString('hex'), PAM_TRANSPORT_MODE: 'loopback_http' }
  runPython(['import django,getpass', 'django.setup()', 'from django.core.management import call_command',
    'call_command("migrate",interactive=False,verbosity=0)',
    `getpass.getpass=lambda prompt: ${JSON.stringify(password)}`, 'call_command("bootstrap_owner",verbosity=0)'].join('\n'))
  let occupied = false
  try { await fetch('http://127.0.0.1:8000/alive/'); occupied = true } catch { /* Refuse unrelated listeners. */ }
  expect(occupied, 'Only a free loopback port can be used for this isolated server.').toBe(false)
  server = spawn(python, ['-m', 'waitress', '--listen=127.0.0.1:8000', 'pam.config.wsgi:application'],
    { cwd: path.join(root, 'backend'), env, windowsHide: true, stdio: 'ignore' })
  for (let attempt = 0; attempt < 50; attempt += 1) {
    try { if ((await fetch('http://127.0.0.1:8000/alive/')).ok) return } catch { /* Bounded readiness. */ }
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
  // Install before the component captures Date.now; only this browser clock is controlled.
  await page.clock.install()
  await page.goto('/strategy')
  await page.getByLabel('用户名').fill('owner')
  await page.getByLabel('密码', { exact: true }).fill(password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/strategy$/)
  await expect(page.locator('[data-strategy-field]')).toHaveCount(75)
  for (const summary of await page.locator('form > details.collapsible-section > summary').all()) await summary.click()
})

test('typed ranges, goal and disclosure edits require summary and independent confirmation; old version stays immutable', async ({ page }, info) => {
  const before = await (await page.request.get('/api/v1/strategies/current/')).json()
  await page.getByLabel('股票 上限 (%)', { exact: true }).fill('60')
  await page.getByLabel('目标资产 (CNY 元)', { exact: true }).fill('3200000')
  await page.getByLabel('QDII 披露周期规则版本 (disclosure_rule_id)', { exact: true }).fill('fixture_disclosure_v1')
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  const summary = page.getByRole('region', { name: '变更摘要' })
  await expect(summary).toBeVisible()
  await expect(summary).toContainText('65%'); await expect(summary).toContainText('60%')
  await expect(summary).toContainText('3200000 CNY 元'); await expect(summary).toContainText('fixture_disclosure_v1')
  await expect(page.getByRole('button', { name: '确认并保存新版本' })).toBeDisabled()
  expect((await (await page.request.get('/api/v1/strategies/current/')).json()).data.id).toBe(before.data.id)
  await page.screenshot({ path: info.outputPath('strategy-preview.png'), fullPage: true })
  await summary.getByRole('heading', { name: '变更摘要' }).scrollIntoViewIfNeeded()
  await page.screenshot({ path: info.outputPath('strategy-preview-viewport.png') })
  const commitRequest = page.waitForRequest(request => request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/strategies/')
  await page.getByLabel('我已核对变更摘要，确认创建新的不可变版本').check()
  await page.getByRole('button', { name: '确认并保存新版本' }).click()
  const commit = await commitRequest
  expect(commit.headers()['idempotency-key']).toMatch(/^[A-Za-z0-9._:-]{1,128}$/)
  expect(commit.headers()['x-csrftoken']).toBeTruthy()
  await expect(page.getByText('新版本已保存：', { exact: false })).toBeVisible()
  const after = await (await page.request.get('/api/v1/strategies/current/')).json()
  expect(after.data.id).not.toBe(before.data.id)
  expect(after.data.parent_version).toBe(before.data.id)
  expect(after.data.configuration.parameters['allocation.equity.upper'].value).toBe('0.6')
  expect(after.data.configuration.goal.target_assets).toBe('3200000')
  expect(after.data.configuration.parameters['freshness.qdii_nav.disclosure_reference'].value).toBe('fixture_disclosure_v1')
  const original = await (await page.request.get(`/api/v1/strategies/${before.data.id}/`)).json()
  expect(original.data).toEqual(before.data)
  const responses = info.outputPath('synthetic-strategy-version-responses.json')
  writeFileSync(responses, JSON.stringify({ usage: 'SYNTHETIC_ISOLATED_TEST_ONLY', before, after, original }, null, 2))
  await info.attach('synthetic-strategy-version-responses', { path: responses, contentType: 'application/json' })
  await page.getByRole('button', { name: '查看版本 ' + before.data.id, exact: true }).click()
  await expect(page.locator('[data-history-detail]')).toContainText('只读')
  await expect(page.locator('[data-history-detail]')).toContainText('65%')
  await expect(page.locator('[data-history-detail] input:not(:disabled)')).toHaveCount(0)
  await page.setViewportSize({ width: 620, height: 850 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.screenshot({ path: info.outputPath('strategy-saved-history-narrow.png'), fullPage: true })
  await page.getByRole('heading', { name: '旧版本只读详情' }).scrollIntoViewIfNeeded()
  await page.screenshot({ path: info.outputPath('strategy-history-narrow-viewport.png') })
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
})

test('server sum-bound rejection, real stale-generation 409 and expired preview preserve drafts without false success', async ({ page }, info) => {
  // Complete individual intervals but sum(lower)>100%: the real server is the oracle.
  await page.getByLabel('股票 下限 (%)', { exact: true }).fill('60')
  await page.getByLabel('债券 下限 (%)', { exact: true }).fill('25')
  await page.getByLabel('黄金 下限 (%)', { exact: true }).fill('20')
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('合计可行性')
  await expect(page.getByRole('region', { name: '变更摘要' })).toHaveCount(0)
  await expect(page.getByText('新版本已保存：', { exact: false })).toHaveCount(0)
  await page.getByLabel('股票 下限 (%)', { exact: true }).fill('55')
  await page.getByLabel('债券 下限 (%)', { exact: true }).fill('15')
  await page.getByLabel('黄金 下限 (%)', { exact: true }).fill('10')
  await page.getByLabel('规划年收益率 (%)', { exact: true }).fill('5.5')
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('region', { name: '变更摘要' })).toBeVisible()
  runPython('import django; django.setup(); from pam.core.transactions import bump_generation; bump_generation()')
  const failure = page.waitForResponse(response => response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/v1/strategies/')
  await page.getByLabel('我已核对变更摘要，确认创建新的不可变版本').check()
  await page.getByRole('button', { name: '确认并保存新版本' }).click()
  const stale = await failure
  expect(stale.status()).toBe(409)
  const staleResponse = info.outputPath('synthetic-stale-generation-response.json')
  writeFileSync(staleResponse, JSON.stringify(await stale.json(), null, 2))
  await info.attach('synthetic-stale-generation-response', { path: staleResponse, contentType: 'application/json' })
  await expect(page.getByRole('alert')).toContainText('重新预览')
  await expect(page.getByLabel('规划年收益率 (%)', { exact: true })).toHaveValue('5.5')
  await expect(page.getByRole('region', { name: '变更摘要' })).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('strategy-409-draft.png'), fullPage: true })
  // Only a synthetic browser clock moves; business dates and archived data are untouched.
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('region', { name: '变更摘要' })).toBeVisible()
  await page.getByLabel('我已核对变更摘要，确认创建新的不可变版本').check()
  await page.clock.fastForward(601000)
  let writes = 0
  page.on('request', request => { if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/strategies/') writes += 1 })
  await page.getByRole('button', { name: '确认并保存新版本' }).click()
  await expect(page.getByRole('alert')).toContainText('重新预览')
  expect(writes).toBe(0)
  await expect(page.getByText('新版本已保存：', { exact: false })).toHaveCount(0)
})

test('lost accepted response requires query then explicit original same-key replay with no extra version', async ({ page }, info) => {
  const before = await (await page.request.get('/api/v1/strategies/?limit=20&offset=0')).json()
  await page.getByLabel('目标资产 (CNY 元)', { exact: true }).fill('3210000')
  await page.getByRole('button', { name: '预览变更', exact: true }).click()
  await expect(page.getByRole('region', { name: '变更摘要' })).toBeVisible()
  const requests: { key: string; body: string }[] = []
  let acceptedId = ''
  await page.route('**/api/v1/strategies/', async route => {
    if (route.request().method() !== 'POST') { await route.continue(); return }
    requests.push({ key: route.request().headers()['idempotency-key']!, body: route.request().postData()! })
    if (requests.length === 1) {
      const accepted = await route.fetch(); expect(accepted.status()).toBe(201)
      acceptedId = (await accepted.json()).data.id
      await route.abort('failed') // Only the response is lost; the real SQLite commit has succeeded.
    } else await route.continue()
  })
  await page.getByLabel('我已核对变更摘要，确认创建新的不可变版本').check()
  await page.getByRole('button', { name: '确认并保存新版本' }).click()
  await expect(page.getByRole('region', { name: '上次保存结果待确认' })).toBeVisible()
  await expect(page.getByText('新版本已保存：', { exact: false })).toHaveCount(0)
  const replayButton = page.getByRole('button', { name: '按原确认内容重发请求', exact: true })
  await expect(replayButton).toBeDisabled(); await expect(page.getByRole('button', { name: '预览变更', exact: true })).toBeDisabled()
  expect(requests).toHaveLength(1)
  await page.getByRole('button', { name: '查询当前版本并保留草稿', exact: true }).click()
  await expect(page.locator('[data-current-version]')).toHaveText(acceptedId)
  await expect(replayButton).toBeEnabled(); expect(requests).toHaveLength(1)
  const replayResponse = page.waitForResponse(r => r.request().method() === 'POST' && new URL(r.url()).pathname === '/api/v1/strategies/')
  await replayButton.click()
  const replay = await replayResponse; expect(replay.status()).toBe(200)
  const result = await replay.json(); expect(result.replayed).toBe(true); expect(result.data.id).toBe(acceptedId)
  await expect(page.getByText('新版本已保存：', { exact: false })).toContainText(acceptedId)
  expect(requests).toHaveLength(2); expect(requests[1]).toEqual(requests[0])
  const after = await (await page.request.get('/api/v1/strategies/?limit=20&offset=0')).json()
  expect(after.pagination.count).toBe(before.pagination.count + 1)
  runPython(`import django; django.setup(); from pam.strategy.models import StrategyVersion,StrategyActivation; assert StrategyVersion.objects.count()==${before.pagination.count + 1}; assert StrategyActivation.objects.count()==${before.pagination.count + 1}`)
  const evidencePath = info.outputPath('synthetic-same-key-replay-response.json')
  writeFileSync(evidencePath, JSON.stringify({ usage: 'SYNTHETIC_ISOLATED_TEST_ONLY', result,
    exactOriginalKeyAndBody: requests[1]!.key === requests[0]!.key && requests[1]!.body === requests[0]!.body,
    versionCount: after.pagination.count }, null, 2))
  await info.attach('synthetic-same-key-replay-response', { path: evidencePath, contentType: 'application/json' })
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
})
