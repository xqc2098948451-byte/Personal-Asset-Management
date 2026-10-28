import { expect, test } from '@playwright/test'
import { spawn, spawnSync, execFileSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'
import { copyFileSync, readFileSync, readlinkSync, realpathSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import rc02 from '../../docs/implementation/evidence/WU-041/rc02-cases.json' with { type: 'json' }

/** No routes are intercepted: real session/CSRF, Waitress, API and disk DB. */
const root = fileURLToPath(new URL('../../', import.meta.url))
const python = process.env.PAM_TEST_PYTHON ?? path.join(root, 'backend/.venv-current', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
const hash = (file: string) => createHash('sha256').update(readFileSync(file)).digest('hex')
let server: ChildProcess | undefined

async function stopOwnedServer() {
  const owned = server; server = undefined
  if (!owned?.pid || owned.exitCode !== null) return
  const exited = new Promise<void>(resolve => owned.once('exit', () => resolve()))
  if (process.platform === 'win32') {
    execFileSync('taskkill', ['/PID', String(owned.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' })
  } else owned.kill('SIGTERM')
  await Promise.race([exited, new Promise<never>((_, reject) => setTimeout(() => reject(new Error('Owned RC02 server did not stop')), 5000))])
}

test.afterEach(stopOwnedServer)
for (const vector of rc02.cases) {
  test(`RC02 ${vector.case_id}: real HTTP persisted oracle and browser`, async ({ page }, info) => {
    const fixtureRoot = process.env.PAM_RELEASE_FIXTURE_ROOT
    expect(fixtureRoot, 'Full backend fixture export must precede real HTTP browser qualification').toBeTruthy()
    const directory = realpathSync(path.join(fixtureRoot!, vector.case_id))
    const manifest = JSON.parse(readFileSync(path.join(directory, 'private-fixture.json'), 'utf8')) as {
      usage: string; case_id: string; database: string; database_sha256: string; username: string; password: string
    }
    const exportedDatabase = realpathSync(manifest.database)
    expect(path.dirname(exportedDatabase)).toBe(directory)
    expect(manifest.usage).toBe('SYNTHETIC_RC02_ONLY')
    expect(manifest.case_id).toBe(vector.case_id)
    const before = hash(exportedDatabase)
    expect(before).toBe(manifest.database_sha256)
    const database = info.outputPath('http.scratch.sqlite3')
    copyFileSync(exportedDatabase, database)
    const env = { ...process.env, DJANGO_SETTINGS_MODULE: 'pam.config.settings', PAM_ENVIRONMENT: 'test',
      PAM_DB_PATH: database, PAM_AUTH_DB_PATH: '', PAM_SECRET_KEY: randomBytes(48).toString('hex'), PAM_TRANSPORT_MODE: 'loopback_http' }
    const check = spawnSync(python, ['-c', ['import sqlite3,os', 'db=sqlite3.connect(os.environ["PAM_DB_PATH"])',
      `assert db.execute("SELECT case_id,usage FROM release_synthetic_marker").fetchall()==[(${JSON.stringify(vector.case_id)},"SYNTHETIC_RC02_ONLY")]`,
      'assert db.execute("SELECT 1 FROM jobs_jobdefinition WHERE enabled=1").fetchone() is None',
      'assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)', 'assert db.execute("PRAGMA foreign_key_check").fetchall()==[]',
      'db.close()'].join('\n')], { cwd: path.join(root, 'backend'), env, windowsHide: true, encoding: 'utf8', timeout: 30000 })
    expect(check.status, check.stderr).toBe(0)
    let occupied = false
    try { await fetch('http://127.0.0.1:8000/alive/'); occupied = true } catch { /* Bounded owned loopback only. */ }
    expect(occupied, 'Refuse an unrelated listener on the proxy backend port').toBe(false)
    server = spawn(python, ['-m', 'waitress', '--listen=127.0.0.1:8000', 'pam.config.wsgi:application'],
      { cwd: path.join(root, 'backend'), env, windowsHide: true, stdio: 'ignore' })
    const pid = server.pid
    let ready = false
    for (let attempt = 0; attempt < 50; attempt += 1) {
      if (server.exitCode !== null) throw new Error('Owned RC02 server exited during startup')
      try { if ((await fetch('http://127.0.0.1:8000/alive/')).ok) { ready = true; break } } catch { /* Readiness only. */ }
      await new Promise(resolve => setTimeout(resolve, 100))
    }
    expect(ready).toBe(true)
    await page.goto('/risk')
    await page.getByLabel('用户名').fill(manifest.username)
    await page.getByLabel('密码', { exact: true }).fill(manifest.password)
    const actualRiskResponse = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/risk/' && response.request().method() === 'GET')
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await expect(page).toHaveURL(/\/risk$/)
    const response = await actualRiskResponse
    expect(response.status()).toBe(200)
    expect(response.headers()['cache-control']).toBe('no-store')
    const dto = await response.json(), data = dto.data, expected = vector.expected
    expect(data.investment_risk_status).toBe(expected.risk)
    expect(data.worst_known_risk).toBe(expected.worst)
    expect(data.data_status).toBe(vector.data_status)
    expect(data.reason).toBe(expected.reason)
    expect(dto.valuation_date).toBe(rc02.valuation_date)
    expect(data.known_findings.map((row: { rule_id: string }) => row.rule_id)).toEqual(expected.known_ids)
    expect(data.unknown_rules.map((row: { rule_id: string }) => row.rule_id)).toEqual(expected.unknown_ids)
    expect(data.known_findings.map((row: { level: string }) => row.level)).toEqual(expected.levels)
    for (const [key, value] of Object.entries(expected.coverage)) expect(data.evaluation_coverage[key]).toBe(value)
    const rows = [...data.known_findings, ...data.unknown_rules].sort((a, b) => a.rule_id.localeCompare(b.rule_id))
    expect(rows.map(row => row.reason)).toEqual(expected.rule_reasons)
    expect(rows.map(row => row.data_date)).toEqual(Array(vector.values.length).fill(rc02.valuation_date))
    expect(rows.flatMap(row => row.input_dates.map((day: { as_of_date: string }) => day.as_of_date))).toEqual(Array(vector.values.length).fill(rc02.valuation_date))
    const labels: Record<string, string> = { RED: '需人工检查', YELLOW: '需关注', GREEN: '区间内', NOT_EVALUATED: '无法可靠评估' }
    await expect(page.locator('[aria-label^="投资风险："]')).toHaveAttribute('aria-label', `投资风险：${labels[expected.risk]}`)
    for (const details of await page.locator('details').all()) await details.evaluate(node => { (node as HTMLDetailsElement).open = true })
    await expect(page.locator('.dual-status .data-status .status-badge')).toHaveAttribute('data-state', vector.data_status)
    await expect(page.locator('.read-page')).toContainText(expected.coverage.complete ? '全部可评估' : '部分覆盖')
    for (const id of [...expected.known_ids, ...expected.unknown_ids]) await expect(page.getByRole('heading', { name: new RegExp(`^${id} ·`) })).toBeVisible()
    await expect(page.locator('.read-page')).toContainText(`当前规则 ${expected.coverage.total_current_rules} 项`)
    await expect(page.locator('.read-page')).toContainText(`可评估 ${expected.coverage.evaluable_applicable_rules} 项`)
    await expect(page.locator('.read-page')).toContainText(`关键未知 ${expected.coverage.critical_unknown_rules} 项`)
    await expect(page.locator('.read-page')).toContainText(rc02.valuation_date)
    for (const reason of new Set(expected.rule_reasons)) await expect(page.locator('.read-page')).toContainText(reason)
    const artifact = info.outputPath(`rc02-${vector.case_id}-actual-http.json`)
    writeFileSync(artifact, JSON.stringify({ usage: 'SYNTHETIC_RC02_ONLY', case_id: vector.case_id,
      database, database_before_sha256: before, database_after_sha256: hash(database),
      pid, port: 8000, namespace: process.platform === 'linux' ? readlinkSync('/proc/self/ns/net') : process.platform,
      url: response.url(), status: response.status(), dto }, null, 2))
    await info.attach('actual-http-disk-fixture', { path: artifact, contentType: 'application/json' })
  })
}
