import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

/** Dedicated strategy run; Vite's existing proxy reaches the isolated server on 8000. */
export default defineConfig({
  testDir: './tests',
  testMatch: 'strategy.spec.ts',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45_000,
  outputDir: './test-results/strategy-autosave',
  reporter: [['list'], ['json', { outputFile: './test-results/strategy-autosave/results.json' }]],
  use: { baseURL: 'http://127.0.0.1:4188', browserName: 'chromium',
    viewport: { width: 1280, height: 900 }, screenshot: 'only-on-failure', trace: 'retain-on-failure' },
  webServer: { command: `"${process.execPath}" "${fileURLToPath(new URL('./node_modules/vite/bin/vite.js', import.meta.url))}" --host 127.0.0.1 --port 4188`,
    url: 'http://127.0.0.1:4188', reuseExistingServer: false, timeout: 30_000 },
})
